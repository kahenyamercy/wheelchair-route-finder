"""
Wheelchair route planning.

1. Validate points  2. Resolve preferences  3. Find approved, active barriers near the trip
4. Build avoid polygons  5. Ask ORS (wheelchair profile)  6. If ORS rejects the avoid areas,
retry without them and warn about every barrier not accounted for  7. Check the result
against barriers, coverage and data gaps  8. Store minimal metadata, return a structured result.

Never: fall back to ordinary walking directions, or call a route safe.
"""

import json
import logging
from dataclasses import dataclass, field

from django.contrib.gis.geos import LineString, Point
from django.db import transaction
from django.db.models import Q

from apps.accounts.models import MobilityProfile
from apps.accounts.preferences import MaxIncline, MaxSlopedKerb
from apps.barriers.models import BarrierReport
from apps.core.models import CoverageArea
from apps.core.spatial import dwithin_m

from .avoid import METRIC_SRID, build_avoid_plan, within_provider_limits
from .obstacles import obstacles_along
from .models import RouteProfile, RouteRequest, RouteStatus, RouteWarning, rounded_point
from .ors import ORSClient, ORSError, ORSNoRoute, ORSPointNotFound, ORSRejected

logger = logging.getLogger(__name__)

DISCLAIMER = ("This route is calculated from OpenStreetMap data and reported barriers. It is not guaranteed to be "
              "safe or step-free. Conditions change and some paths are not mapped — check before you travel.")
COMPARISON_LABEL = "Ordinary walking route — shown for comparison only. Not recommended for wheelchair use."
ATTRIBUTION = "Routing © openrouteservice.org by HeiGIT | Map data © OpenStreetMap contributors"
MAX_STRAIGHT_LINE_M = 40_000
NEAR_ROUTE_M = 15
STEEPNESS_LIMIT_ID = {"3": 2, "6": 3, "10": 4, "15": 5}  # first ORS steepness class above the user's limit
STEEPNESS_LABEL = {2: "4%", 3: "7%", 4: "10%", 5: "16%"}


class RouteInputError(Exception):
    pass


@dataclass
class Prefs:
    preset: str = "manual_standard"
    wheelchair_type: str = "manual"
    maximum_incline: str = MaxIncline.PCT_6
    maximum_sloped_kerb: str = MaxSlopedKerb.CM_6
    minimum_width_m: float | None = None
    smoothness_type: str | None = None
    avoid_steps: bool = True

    @classmethod
    def from_profile(cls, p: MobilityProfile) -> "Prefs":
        return cls(p.preset, p.wheelchair_type, p.maximum_incline, p.maximum_sloped_kerb,
                   float(p.minimum_width_m) if p.minimum_width_m is not None else None, p.smoothness_type,
                   p.avoid_steps)

    def ors_options(self) -> dict:
        restrictions = {}
        if self.maximum_incline != MaxIncline.ANY:
            restrictions["maximum_incline"] = int(self.maximum_incline)
        if self.maximum_sloped_kerb != MaxSlopedKerb.ANY:
            restrictions["maximum_sloped_kerb"] = float(self.maximum_sloped_kerb)
        if self.minimum_width_m is not None:
            restrictions["minimum_width"] = float(self.minimum_width_m)
        if self.smoothness_type:
            restrictions["smoothness_type"] = self.smoothness_type
        options = {"avoid_features": ["steps", "ferries"] if self.avoid_steps else ["ferries"]}
        if restrictions:
            options["profile_params"] = {"restrictions": restrictions}
        return options

    def describe(self) -> list[str]:
        out = [f"Wheelchair: {self.wheelchair_type}",
               "Steps avoided" if self.avoid_steps else "Steps allowed"]
        out.append("Slopes up to any steepness" if self.maximum_incline == MaxIncline.ANY
                   else f"Slopes up to {self.maximum_incline}%")
        out.append("Sloped kerbs of any height" if self.maximum_sloped_kerb == MaxSlopedKerb.ANY
                   else f"Sloped kerbs up to {round(float(self.maximum_sloped_kerb) * 100)} cm")
        if self.minimum_width_m:
            out.append(f"Paths at least {self.minimum_width_m:g} m wide (where width is mapped)")
        if self.smoothness_type:
            out.append(f"Surface smoothness at least “{self.smoothness_type}” (where mapped)")
        return out


@dataclass
class Warning_:
    kind: str
    message: str
    barrier: object = None


@dataclass
class Outcome:
    status: str
    http_status: int = 200
    body: dict = field(default_factory=dict)


def _metric_length(geom) -> float:
    return geom.transform(METRIC_SRID, clone=True).length


def _barrier_dict(b) -> dict:
    loc = b.reported_location
    return {"id": str(b.id), "reference": b.reference, "category": b.category,
            "category_label": b.get_category_display(), "permanence": b.permanence,
            "location": {"lat": round(loc.y, 6), "lng": round(loc.x, 6)},
            "geometry": json.loads(b.affected_geometry.geojson) if b.affected_geometry else None,
            "avoid_buffer_m": b.avoid_buffer_m}


def candidate_barriers(origin: Point, destination: Point):
    """Approved, active barriers in a corridor around the straight line between the points."""
    line = LineString(origin, destination, srid=4326)
    corridor = max(500.0, 0.5 * _metric_length(line))
    return list(BarrierReport.objects.active().filter(
        Q(dwithin_m("affected_geometry", line, corridor))
        | (Q(affected_geometry__isnull=True) & Q(dwithin_m("reported_location", line, corridor)))))


def _validate(origin: Point, destination: Point):
    d = _metric_length(LineString(origin, destination, srid=4326))
    if d < 5:
        raise RouteInputError("Start and destination are the same place.")
    if d > MAX_STRAIGHT_LINE_M:
        raise RouteInputError("These points are too far apart for wheelchair routing in this app (over 40 km).")


def _coverage_warning(route2d: LineString) -> Warning_ | None:
    areas = list(CoverageArea.objects.filter(is_active=True))
    if not areas:
        return None
    union = areas[0].boundary
    for a in areas[1:]:
        union = union.union(a.boundary)
    inside = _metric_length(route2d.intersection(union)) if route2d.intersects(union) else 0.0
    total = _metric_length(route2d)
    outside_pct = 100 * (1 - inside / total) if total else 0
    if outside_pct >= 5:
        return Warning_("outside_coverage", f"About {outside_pct:.0f}% of this route is outside the areas this app "
                                            "maps. Barrier reports and building data there may be missing.")
    return None


def _extras_warnings(props: dict, prefs: Prefs, coords2d: list) -> list[Warning_]:
    out = []
    extras = props.get("extras") or {}
    surface = extras.get("surface", {}).get("summary") or []
    unknown = sum(s.get("amount", 0) for s in surface if s.get("value") == 0)
    if unknown >= 5:
        out.append(Warning_("missing_data", f"About {unknown:.0f}% of this route has no recorded surface type "
                                            "in OpenStreetMap. It may be unpaved or uneven."))
    limit_id = STEEPNESS_LIMIT_ID.get(prefs.maximum_incline)
    if limit_id is not None:
        steep_m = 0.0
        for start, end, value in (extras.get("steepness", {}).get("values") or []):
            if abs(value) >= limit_id and end > start:
                seg = LineString(coords2d[start:end + 1], srid=4326)
                steep_m += _metric_length(seg)
        if steep_m >= 5:
            out.append(Warning_("missing_data", f"About {steep_m:.0f} m of this route may be steeper than "
                                                f"{STEEPNESS_LABEL[limit_id]} (up or down), above your "
                                                f"{prefs.maximum_incline}% limit. This is estimated from elevation "
                                                "data because slopes are rarely mapped."))
    return out


def _instructions(props: dict) -> list[dict]:
    steps = []
    for seg in props.get("segments") or []:
        for s in seg.get("steps") or []:
            steps.append({"instruction": s.get("instruction", ""), "name": s.get("name", ""),
                          "distance_m": round(s.get("distance", 0), 1), "duration_s": round(s.get("duration", 0)),
                          "type": s.get("type"), "way_points": s.get("way_points")})
    return steps


def _call(client: ORSClient, profile: str, body: dict):
    return client.directions(profile, body)


def plan_route(origin: Point, destination: Point, prefs: Prefs, user=None, compare=False,
               client: ORSClient | None = None) -> Outcome:
    client = client or ORSClient()
    _validate(origin, destination)

    barriers = candidate_barriers(origin, destination)
    plan = build_avoid_plan(barriers, origin, destination)
    warnings: list[Warning_] = [
        Warning_("barrier_not_avoided", f"A reported {b.get_category_display().lower()} ({b.reference}) is at your "
                                        "start or destination, so the route cannot go around it.", b)
        for b in plan.skipped_at_endpoint]
    avoided = [a.barrier for a in plan.areas]
    not_avoided = list(plan.skipped_at_endpoint)

    base_body = {"coordinates": [[origin.x, origin.y], [destination.x, destination.y]], "instructions": True,
                 "elevation": True, "extra_info": ["steepness", "surface"], "language": "en", "units": "m"}
    options = prefs.ors_options()
    if plan.multipolygon is not None and not within_provider_limits(plan.multipolygon):
        warnings += [Warning_("provider_limit", "Too many or too large barrier areas to send to the routing "
                              "service; this barrier was not avoided.", b) for b in avoided]
        not_avoided += avoided
        avoided = []
    elif plan.multipolygon is not None:
        options = {**options, "avoid_polygons": json.loads(plan.multipolygon.geojson)}
        options["avoid_polygons"].pop("crs", None)

    restrictions_sent = {k: v for k, v in options.items() if k != "avoid_polygons"}
    record = RouteRequest(user=user if getattr(user, "is_authenticated", False) else None,
                          origin_rounded=rounded_point(origin.y, origin.x),
                          destination_rounded=rounded_point(destination.y, destination.x),
                          profile=RouteProfile.WHEELCHAIR, restrictions_applied=restrictions_sent,
                          barriers_considered=len(barriers))
    try:
        try:
            resp = _call(client, "wheelchair", {**base_body, "options": options})
        except ORSRejected:
            if "avoid_polygons" not in options:
                raise
            logger.warning("ORS rejected avoid polygons; retrying without them")
            options = {k: v for k, v in options.items() if k != "avoid_polygons"}
            resp = _call(client, "wheelchair", {**base_body, "options": options})
            warnings += [Warning_("barrier_not_avoided", f"The routing service could not accept the area for "
                                  f"{b.get_category_display().lower()} ({b.reference}), so this route does not "
                                  "account for it.", b) for b in avoided]
            not_avoided += avoided
            avoided = []
    except (ORSNoRoute, ORSPointNotFound) as exc:
        record.status = RouteStatus.NO_ROUTE
        record.barriers_not_avoided = len(not_avoided)
        _save(record, warnings)
        diagnosis = _diagnose(client, base_body, options) if isinstance(exc, ORSNoRoute) else None
        return Outcome(RouteStatus.NO_ROUTE, 200, {
            "id": str(record.id), "status": "no_route", "reason": exc.kind, "message": exc.user_message,
            "diagnosis": diagnosis,
            "suggestions": _diagnosis_text(diagnosis) + _suggestions(prefs, exc, bool(avoided)),
            "restrictions_applied": prefs.describe(), "disclaimer": DISCLAIMER,
            "barriers": {"considered": len(barriers), "avoided": [_barrier_dict(b) for b in avoided],
                         "not_avoided": [_barrier_dict(b) for b in not_avoided], "near_route": []},
            "warnings": [{"kind": w.kind, "message": w.message} for w in warnings]})
    except ORSError as exc:
        record.status = RouteStatus.PROVIDER_ERROR
        _save(record, warnings)
        raise

    feature = resp.feature
    props = feature.get("properties", {})
    coords = feature["geometry"]["coordinates"]
    coords2d = [(c[0], c[1]) for c in coords]
    route2d = LineString(coords2d, srid=4326)
    summary = props.get("summary", {})

    near = [b for b in BarrierReport.objects.active().filter(pk__in=[b.pk for b in barriers])
            if b.pk not in {x.pk for x in not_avoided} and _near(b, route2d)]
    warnings += [Warning_("barrier_near_route", f"Reported {b.get_category_display().lower()} ({b.reference}) is "
                          f"within {NEAR_ROUTE_M} m of this route. Take care here.", b) for b in near]
    # A barrier that was sent as an avoid area but still lies beside the route was not really
    # avoided (often there is no other mapped path). Never claim it was.
    near_ids = {b.pk for b in near}
    still_close = [b for b in avoided if b.pk in near_ids]
    if still_close:
        avoided = [b for b in avoided if b.pk not in near_ids]
        warnings += [Warning_("barrier_not_avoided", f"The route still passes close to the reported "
                              f"{b.get_category_display().lower()} ({b.reference}); there may be no other mapped "
                              "path.", b) for b in still_close]
    obstacles = obstacles_along(route2d, near + list(not_avoided))
    osm_on_route = [o for o in obstacles if o["source"] == "osm" and o["on_route"]]
    if osm_on_route:
        warnings.append(Warning_("missing_data", f"{len(osm_on_route)} raised kerb(s) or step(s) mapped in "
                                 "OpenStreetMap are on or right next to this route. Check them as you go."))
    cov = _coverage_warning(route2d)
    if cov:
        warnings.append(cov)
    warnings += _extras_warnings(props, prefs, coords2d)

    record.status = RouteStatus.OK
    record.distance_m = summary.get("distance", 0.0)
    record.duration_s = summary.get("duration", 0.0)
    record.barriers_not_avoided = len(not_avoided)
    record.provider_latency_ms = resp.latency_ms
    _save(record, warnings)

    body = {
        "id": str(record.id), "status": "ok", "profile": "wheelchair",
        "route": {"geometry": {"type": "LineString", "coordinates": [[round(x, 6), round(y, 6)] for x, y in coords2d]},
                  "distance_m": round(record.distance_m, 1), "duration_s": round(record.duration_s),
                  "ascent_m": props.get("ascent"), "descent_m": props.get("descent"),
                  "elevation_available": bool(coords) and len(coords[0]) == 3,
                  "instructions": _instructions(props), "bbox": feature.get("bbox") or props.get("bbox")},
        "restrictions_applied": prefs.describe(),
        "barriers": {"considered": len(barriers), "avoided": [_barrier_dict(b) for b in avoided],
                     "not_avoided": [_barrier_dict(b) for b in not_avoided],
                     "near_route": [_barrier_dict(b) for b in near]},
        "obstacles": obstacles,
        "warnings": [{"kind": w.kind, "message": w.message} for w in warnings],
        "provider_notes": [w.get("message", "") for w in props.get("warnings") or []],
        "disclaimer": DISCLAIMER,
        "provider": {"name": "openrouteservice", "attribution": ATTRIBUTION, "latency_ms": resp.latency_ms,
                     "engine_version": resp.engine_version},
    }
    if compare:
        body["comparison"] = _comparison(client, base_body, origin, destination, user, record)
    return Outcome(RouteStatus.OK, 200, body)


def _near(barrier, route2d) -> bool:
    geom = barrier.affected_geometry or barrier.reported_location
    metric_route = route2d.transform(METRIC_SRID, clone=True)
    return geom.transform(METRIC_SRID, clone=True).distance(metric_route) <= NEAR_ROUTE_M


def _diagnose(client, base_body, options) -> str | None:
    """Why was there no route? One extra wheelchair request with only steps avoided (no personal
    limits, no barrier areas). Its route is never shown: it only tells the user what blocked them.

    "settings": a step-free route exists, but not within the user's limits or around reported barriers.
    "map": even then nothing connects, so the place is probably reachable only by steps, a gate, or a
           path missing from OpenStreetMap.
    """
    if "profile_params" not in options and "avoid_polygons" not in options:
        return "map"
    try:
        _call(client, "wheelchair", {**base_body, "options": {"avoid_features": ["steps", "ferries"]}})
    except ORSNoRoute:
        return "map"
    except ORSError:
        return None
    return "settings"


def _diagnosis_text(diagnosis: str | None) -> list[str]:
    if diagnosis == "settings":
        return [("A step-free route does exist, but not within your limits or around the reported barriers. "
                 "Only relax a limit if that is safe for you.")]
    if diagnosis == "map":
        return [("Even without any limits, the map has no step-free path between these points. The place may "
                 "only be reachable by steps, through a gate, or by a path missing from OpenStreetMap. Try a point "
                 "on the nearest street.")]
    return []


def _suggestions(prefs: Prefs, exc, had_avoid_areas: bool) -> list[str]:
    out = []
    if isinstance(exc, ORSPointNotFound):
        out.append("Move the start or destination onto or next to a road or footway on the map.")
    if prefs.maximum_incline in (MaxIncline.PCT_3, MaxIncline.PCT_6):
        out.append(f"Your slope limit is {prefs.maximum_incline}%. If a steeper slope is safe for you, raising it "
                   "may make a route possible.")
    if prefs.maximum_sloped_kerb in (MaxSlopedKerb.CM_3,):
        out.append("Your kerb limit is 3 cm. A higher limit may allow more crossings, if that is safe for you.")
    if had_avoid_areas:
        out.append("Reported barriers are being avoided. One of them may block the only mapped path.")
    out.append("Footways here may be missing from OpenStreetMap. You can report a barrier or missing path.")
    return out


@transaction.atomic
def _save(record: RouteRequest, warnings: list[Warning_]):
    record.save()
    RouteWarning.objects.bulk_create([
        RouteWarning(route_request=record, kind=w.kind, message=w.message[:300], barrier=w.barrier)
        for w in warnings])


def _comparison(client, base_body, origin, destination, user, wheelchair_record) -> dict:
    record = RouteRequest(user=user if getattr(user, "is_authenticated", False) else None,
                          origin_rounded=wheelchair_record.origin_rounded,
                          destination_rounded=wheelchair_record.destination_rounded,
                          profile=RouteProfile.FOOT_COMPARISON, restrictions_applied={})
    try:
        resp = client.directions("foot-walking", {**base_body, "instructions": False, "elevation": False,
                                                  "extra_info": []})
    except ORSError as exc:
        record.status = RouteStatus.NO_ROUTE if isinstance(exc, (ORSNoRoute, ORSPointNotFound)) \
            else RouteStatus.PROVIDER_ERROR
        record.save()
        return {"label": COMPARISON_LABEL, "available": False, "message": exc.user_message}
    s = resp.feature.get("properties", {}).get("summary", {})
    record.status, record.distance_m, record.duration_s = RouteStatus.OK, s.get("distance", 0.0), s.get("duration", 0.0)
    record.provider_latency_ms = resp.latency_ms
    record.save()
    coords = [[round(c[0], 6), round(c[1], 6)] for c in resp.feature["geometry"]["coordinates"]]
    return {"label": COMPARISON_LABEL, "available": True, "profile": "foot-walking",
            "distance_m": round(record.distance_m, 1), "duration_s": round(record.duration_s),
            "geometry": {"type": "LineString", "coordinates": coords},
            "difference": {"distance_m": round(wheelchair_record.distance_m - record.distance_m, 1),
                           "duration_s": round(wheelchair_record.duration_s - record.duration_s)},
            "restrictions": "No wheelchair limits were applied and reported barriers were not avoided."}
