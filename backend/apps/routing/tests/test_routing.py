"""Routing tests with a fake OpenRouteService (no network, deterministic)."""

import copy
from datetime import timedelta
from unittest import mock

import pytest
from django.contrib.gis.geos import LineString, MultiPolygon, Point, Polygon
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import MobilityProfile
from apps.barriers.models import BarrierStatus, Permanence
from apps.routing.avoid import barrier_polygon, within_provider_limits
from apps.routing.models import RouteRequest, RouteWarning
from apps.routing.ors import ORSClient, ORSNoRoute, ORSNotConfigured, ORSPointNotFound, ORSQuota, ORSRejected

pytestmark = pytest.mark.django_db

# A trip along an east-west street in the CBD study area.
ORIGIN = {"lat": -1.28800, "lng": 36.82000}
DEST = {"lat": -1.28800, "lng": 36.82600}
ROUTE_COORDS = [[36.82000, -1.28800, 1661.0], [36.82200, -1.28800, 1662.0], [36.82400, -1.28800, 1664.0],
                [36.82600, -1.28800, 1666.0]]


def ors_feature(coords=ROUTE_COORDS, distance=668.0, duration=600.0, extras=None):
    return {"type": "Feature", "bbox": [36.82, -1.288, 36.826, -1.288],
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": {"summary": {"distance": distance, "duration": duration}, "ascent": 5.0, "descent": 0.0,
                           "segments": [{"steps": [
                               {"distance": 400, "duration": 360, "type": 11, "instruction": "Head east on Test Street",
                                "name": "Test Street", "way_points": [0, 2]},
                               {"distance": 268, "duration": 240, "type": 10, "instruction": "Arrive at destination",
                                "name": "-", "way_points": [3, 3]}]}],
                           "extras": extras or {"surface": {"summary": [{"value": 3, "distance": 668, "amount": 100}]},
                                                "steepness": {"values": [[0, 3, 1]]}},
                           "warnings": []}}


class FakeORS:
    def __init__(self, responses=None):
        self.responses = list(responses or [])
        self.calls: list[tuple[str, dict]] = []

    def directions(self, profile, body):
        self.calls.append((profile, copy.deepcopy(body)))
        r = self.responses.pop(0) if self.responses else ors_feature()
        if isinstance(r, Exception):
            raise r
        from apps.routing.ors import ORSResponse
        return ORSResponse(r, 120, "9.x")


@pytest.fixture
def ors():
    fake = FakeORS()
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        yield fake


def post(api, **extra):
    return api.post("/api/routes/", {"origin": ORIGIN, "destination": DEST, **extra}, format="json")


def approve(report, moderator, **extra):
    report.status, report.moderated_by, report.moderated_at = BarrierStatus.APPROVED, moderator, timezone.now()
    for k, v in extra.items():
        setattr(report, k, v)
    report.save()
    return report


# ------------------------------------------------------------------ request building
def test_wheelchair_request_uses_documented_options(api, ors, coverage_areas):
    res = post(api)
    assert res.status_code == 200 and res.json()["status"] == "ok"
    profile, body = ors.calls[0]
    assert profile == "wheelchair"
    assert body["coordinates"] == [[36.82, -1.288], [36.826, -1.288]]   # lng, lat order
    assert body["options"]["avoid_features"] == ["steps", "ferries"]
    assert body["options"]["profile_params"]["restrictions"] == {"maximum_incline": 6, "maximum_sloped_kerb": 0.06}
    assert "avoid_polygons" not in body["options"]
    assert body["elevation"] is True and set(body["extra_info"]) == {"steepness", "surface"}


def test_any_limits_are_omitted_not_invented(api, ors, coverage_areas):
    post(api, preferences={"maximum_incline": "any", "maximum_sloped_kerb": "any", "minimum_width_m": "1.20",
                           "smoothness_type": "good"})
    restr = ors.calls[0][1]["options"]["profile_params"]["restrictions"]
    assert restr == {"minimum_width": 1.2, "smoothness_type": "good"}


def test_signed_in_users_saved_preferences_are_used(api, ors, user, coverage_areas):
    MobilityProfile.objects.create(user=user, maximum_incline="3", maximum_sloped_kerb="0.03")
    api.force_authenticate(user)
    post(api)
    assert ors.calls[0][1]["options"]["profile_params"]["restrictions"] == {"maximum_incline": 3,
                                                                            "maximum_sloped_kerb": 0.03}


@pytest.mark.parametrize("payload,msg", [
    ({"origin": ORIGIN, "destination": ORIGIN}, "same place"),
    ({"origin": ORIGIN, "destination": {"lat": -1.0, "lng": 37.3}}, "too far apart"),
])
def test_invalid_trips_rejected_without_calling_provider(api, ors, payload, msg):
    res = api.post("/api/routes/", payload, format="json")
    assert res.status_code == 400 and msg in res.json()["error"]["message"]
    assert ors.calls == []


def test_coordinates_outside_kenya_rejected(api, ors):
    res = api.post("/api/routes/", {"origin": {"lat": 51.5, "lng": -0.1}, "destination": DEST}, format="json")
    assert res.status_code == 400 and ors.calls == []


def test_response_shape_and_disclaimer(api, ors, coverage_areas):
    body = post(api).json()
    assert body["route"]["distance_m"] == 668.0 and body["route"]["duration_s"] == 600
    assert body["route"]["geometry"]["coordinates"][0] == [36.82, -1.288]       # 2-D for the map
    assert body["route"]["elevation_available"] is True
    assert body["route"]["instructions"][0]["instruction"] == "Head east on Test Street"
    assert "Slopes up to 6%" in body["restrictions_applied"]
    assert "not guaranteed to be safe" in body["disclaimer"]
    assert "openrouteservice" in body["provider"]["attribution"]
    assert "guaranteed safe" not in str(body).replace("not guaranteed to be safe", "")


# ------------------------------------------------------------------ barriers ↔ routing (spec E2E 5, 8, 10)
def test_only_approved_active_barriers_become_avoid_polygons(api, ors, make_report, moderator, coverage_areas):
    pending = make_report(lat=-1.2884, lng=36.8230)   # ~45 m off the route line: avoided, not "near"
    expired = approve(make_report(lat=-1.2881, lng=36.8231, permanence=Permanence.TEMPORARY), moderator,
                      expires_at=timezone.now() - timedelta(hours=1))
    far_away = approve(make_report(lat=-1.2614, lng=36.8023), moderator)   # Westlands
    post(api)
    assert "avoid_polygons" not in ors.calls[-1][1]["options"]

    active = approve(pending, moderator)  # moderator approves → next request avoids it
    body = post(api).json()
    poly = ors.calls[-1][1]["options"]["avoid_polygons"]
    assert poly["type"] == "MultiPolygon" and len(poly["coordinates"]) == 1
    assert [b["reference"] for b in body["barriers"]["avoided"]] == [active.reference]
    assert body["barriers"]["considered"] == 1
    assert expired.reference not in str(body) and far_away.reference not in str(body)

    active.status, active.resolved_at = BarrierStatus.RESOLVED, timezone.now()  # resolved → no longer avoided
    active.save()
    post(api)
    assert "avoid_polygons" not in ors.calls[-1][1]["options"]


def test_avoid_polygon_size_follows_category(make_report, moderator):
    stairs = approve(make_report(category="stairs"), moderator)             # 8 m default
    construction = approve(make_report(category="construction"), moderator)  # 25 m default
    a1 = barrier_polygon(stairs).transform(21037, clone=True).area
    a2 = barrier_polygon(construction).transform(21037, clone=True).area
    assert 150 < a1 < 210                 # ≈ π·8²
    assert 1700 < a2 < 2000               # ≈ π·25²
    stairs.avoid_buffer_m = 3             # moderator narrows it
    assert barrier_polygon(stairs).transform(21037, clone=True).area < 30


def test_line_and_polygon_barriers(make_report, moderator):
    line = approve(make_report(category="blocked_sidewalk"), moderator,
                   affected_geometry=LineString((36.8220, -1.2879), (36.8230, -1.2879), srid=4326))
    poly = barrier_polygon(line)
    assert poly.geom_type == "Polygon" and poly.valid
    assert poly.contains(Point(36.8225, -1.2879, srid=4326))
    assert within_provider_limits(MultiPolygon(poly, srid=4326))
    site = approve(make_report(category="construction"), moderator, affected_geometry=Polygon(
        ((36.8220, -1.2880), (36.8222, -1.2880), (36.8222, -1.2878), (36.8220, -1.2880)), srid=4326))
    grown = barrier_polygon(site)
    assert grown.contains(site.affected_geometry)            # polygon kept, plus a small margin
    assert grown.transform(21037, clone=True).area < 400       # not the 25 m point buffer


def test_barrier_at_endpoint_is_reported_not_silently_dropped(api, ors, make_report, moderator, coverage_areas):
    at_start = approve(make_report(lat=ORIGIN["lat"], lng=ORIGIN["lng"]), moderator)
    body = post(api).json()
    assert "avoid_polygons" not in ors.calls[-1][1]["options"]
    assert body["barriers"]["not_avoided"][0]["reference"] == at_start.reference
    assert any(w["kind"] == "barrier_not_avoided" and at_start.reference in w["message"] for w in body["warnings"])


def test_rejected_avoid_area_retries_and_warns(api, make_report, moderator, coverage_areas):
    b = approve(make_report(lat=-1.2881, lng=36.8230), moderator)
    fake = FakeORS([ORSRejected("avoid_polygons invalid", 2003, 400), ors_feature()])
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        body = post(api).json()
    assert len(fake.calls) == 2
    assert "avoid_polygons" in fake.calls[0][1]["options"] and "avoid_polygons" not in fake.calls[1][1]["options"]
    assert body["status"] == "ok"
    assert body["barriers"]["avoided"] == [] and body["barriers"]["not_avoided"][0]["reference"] == b.reference
    assert any(w["kind"] == "barrier_not_avoided" for w in body["warnings"])
    assert RouteRequest.objects.get(id=body["id"]).barriers_not_avoided == 1


def test_barrier_near_final_route_is_flagged(api, ors, make_report, moderator, coverage_areas):
    # Approved barrier 6 m from the returned route; the fake provider "ignores" it.
    near = approve(make_report(lat=-1.28795, lng=36.8210), moderator, avoid_buffer_m=1)
    body = post(api).json()
    assert [b["reference"] for b in body["barriers"]["near_route"]] == [near.reference]
    assert any(w["kind"] == "barrier_near_route" for w in body["warnings"])


# ------------------------------------------------------------------ no route / errors (no silent fallback)
@pytest.mark.parametrize("exc,reason", [(ORSNoRoute("no", 2009, 404), "no_route"),
                                        (ORSPointNotFound("pt", 2010, 404), "point_not_found")])
def test_no_route_is_explained_and_never_falls_back(api, exc, reason, coverage_areas):
    fake = FakeORS([exc])
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        body = api.post("/api/routes/", {"origin": ORIGIN, "destination": DEST, "compare": True,
                                         "preferences": {"maximum_incline": "3"}}, format="json").json()
    assert body["status"] == "no_route" and body["reason"] == reason
    assert "route" not in body
    # No walking fallback, not even for comparison. A no-route may trigger one diagnostic wheelchair
    # request without personal limits, but its route is never returned.
    assert {p for p, _ in fake.calls} == {"wheelchair"}
    assert len(fake.calls) == (2 if reason == "no_route" else 1)
    assert any("slope limit is 3%" in s for s in body["suggestions"])
    assert RouteRequest.objects.get(id=body["id"]).status == "no_route"


@pytest.mark.parametrize("probe,diagnosis,text", [
    (None, "settings", "A step-free route does exist"),          # FakeORS default: the probe succeeds
    (ORSNoRoute("no", 2009, 404), "map", "no step-free path"),
    (ORSQuota("q", None, 429), None, None),
])
def test_no_route_says_whether_settings_or_the_map_blocked_it(api, coverage_areas, probe, diagnosis, text):
    fake = FakeORS([ORSNoRoute("no", 2009, 404)] + ([probe] if probe else []))
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        body = api.post("/api/routes/", {"origin": ORIGIN, "destination": DEST,
                                         "preferences": {"maximum_incline": "3"}}, format="json").json()
    assert body["status"] == "no_route" and body["diagnosis"] == diagnosis and "route" not in body
    probe_options = fake.calls[1][1]["options"]
    assert probe_options == {"avoid_features": ["steps", "ferries"]}     # steps still avoided, limits dropped
    if text:
        assert text in body["suggestions"][0]


def test_no_route_without_limits_skips_the_probe(api, coverage_areas):
    fake = FakeORS([ORSNoRoute("no", 2009, 404)])
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        body = api.post("/api/routes/", {"origin": ORIGIN, "destination": DEST,
                                         "preferences": {"maximum_incline": "any", "maximum_sloped_kerb": "any"}},
                        format="json").json()
    assert body["diagnosis"] == "map" and len(fake.calls) == 1


@pytest.mark.parametrize("exc,status,code", [(ORSQuota("q", None, 429), 502, "routing_quota"),
                                             (ORSNotConfigured("k"), 503, "routing_not_configured")])
def test_provider_failures(api, exc, status, code, coverage_areas):
    with mock.patch("apps.routing.service.ORSClient", return_value=FakeORS([exc])):
        res = post(api)
    assert res.status_code == status and res.json()["error"]["code"] == code


# ------------------------------------------------------------------ data warnings
def test_missing_surface_and_steepness_warnings(api, coverage_areas):
    extras = {"surface": {"summary": [{"value": 0, "distance": 400, "amount": 60}, {"value": 3, "amount": 40}]},
              "steepness": {"values": [[0, 1, 0], [1, 3, 3]]}}     # 7–10% on the last ~440 m
    fake = FakeORS([ors_feature(extras=extras)])
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        body = post(api).json()
    msgs = " ".join(w["message"] for w in body["warnings"])
    assert "60% of this route has no recorded surface" in msgs
    assert "steeper than 7%" in msgs and "estimated from elevation" in msgs


def test_outside_coverage_warning(api, coverage_areas):
    # Route that leaves the CBD study area to the west.
    coords = [[36.8170, -1.2880], [36.8100, -1.2880], [36.8050, -1.2880]]
    fake = FakeORS([ors_feature(coords=coords)])
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        body = api.post("/api/routes/", {"origin": {"lat": -1.288, "lng": 36.817},
                                         "destination": {"lat": -1.288, "lng": 36.805}}, format="json").json()
    assert any(w["kind"] == "outside_coverage" for w in body["warnings"])


# ------------------------------------------------------------------ comparison
def test_comparison_is_a_labelled_baseline(api, coverage_areas):
    fake = FakeORS([ors_feature(distance=900, duration=800), ors_feature(distance=620, duration=450)])
    with mock.patch("apps.routing.service.ORSClient", return_value=fake):
        body = post(api, compare=True).json()
    profile, walk_body = fake.calls[1]
    assert profile == "foot-walking" and "options" not in walk_body
    c = body["comparison"]
    assert c["available"] and "comparison only" in c["label"] and "Not recommended" in c["label"]
    assert c["difference"] == {"distance_m": 280.0, "duration_s": 350}
    assert RouteRequest.objects.filter(profile="foot-walking").count() == 1


# ------------------------------------------------------------------ storage + privacy
def test_stored_metadata_is_rounded_and_owner_only(api, ors, user, coverage_areas):
    api.force_authenticate(user)
    rid = api.post("/api/routes/", {"origin": {"lat": -1.288412, "lng": 36.820317}, "destination": DEST},
                   format="json").json()["id"]
    r = RouteRequest.objects.get(id=rid)
    assert (r.origin_rounded.y, r.origin_rounded.x) == (-1.288, 36.82)
    assert api.get(f"/api/routes/{rid}/").status_code == 200
    api.force_authenticate(None)
    assert api.get(f"/api/routes/{rid}/").status_code == 404


def test_purge_command(ors, api, coverage_areas):
    post(api)
    RouteRequest.objects.update(purge_after=timezone.now() - timedelta(minutes=1))
    call_command("purge_route_requests")
    assert not RouteRequest.objects.exists() and not RouteWarning.objects.exists()


def test_api_key_never_returned(api, coverage_areas, settings):
    settings.ORS_API_KEY = "secret-key-123"
    session = mock.Mock()
    session.post.return_value = mock.Mock(status_code=200, json=lambda: {"type": "FeatureCollection",
                                                                         "features": [ors_feature()]})
    with mock.patch("apps.routing.service.ORSClient", lambda: ORSClient(session=session)):
        res = post(api)
    assert "secret-key-123" not in res.content.decode()
    assert session.post.call_args.kwargs["headers"]["Authorization"] == "secret-key-123"
    assert session.post.call_args.args[0].endswith("/v2/directions/wheelchair/geojson")


# ------------------------------------------------------------------ ORS client error mapping
@pytest.mark.parametrize("status,body,exc", [
    (401, {"error": "Access to this API has been disallowed"}, ORSNotConfigured),
    (429, {"error": "Rate limit exceeded"}, ORSQuota),
    (404, {"error": {"code": 2009, "message": "Route could not be found"}}, ORSNoRoute),
    (404, {"error": {"code": 2010, "message": "Could not find routable point"}}, ORSPointNotFound),
    (400, {"error": {"code": 2003, "message": "Parameter 'avoid_polygons' has incorrect value"}}, ORSRejected),
])
def test_client_maps_provider_errors(status, body, exc):
    session = mock.Mock()
    session.post.return_value = mock.Mock(status_code=status, json=lambda: body)
    with pytest.raises(exc):
        ORSClient(api_key="k", session=session).directions("wheelchair", {})


def test_client_without_key():
    with pytest.raises(ORSNotConfigured):
        ORSClient(api_key="").directions("wheelchair", {})


# ------------------------------------------------------------------ preferences API
def test_preference_options_public(api):
    body = api.get("/api/preferences/options/").json()
    assert [p["value"] for p in body["presets"]] == ["manual_cautious", "manual_standard", "powered_standard"]
    assert {c["value"] for c in body["maximum_incline"]} == {"3", "6", "10", "15", "any"}


def test_preferences_require_login_and_validate(api, user):
    assert api.get("/api/preferences/").status_code == 401
    api.force_authenticate(user)
    assert api.get("/api/preferences/").json()["maximum_incline"] == "6"
    ok = api.put("/api/preferences/", {"preset": "custom", "wheelchair_type": "powered", "maximum_incline": "10",
                                       "maximum_sloped_kerb": "0.06", "minimum_width_m": "0.90",
                                       "smoothness_type": None, "avoid_steps": True}, format="json")
    assert ok.status_code == 200 and ok.json()["wheelchair_type"] == "powered"
    bad = api.put("/api/preferences/", {**ok.json(), "maximum_incline": "8"}, format="json")
    assert bad.status_code == 400


def test_default_provider_address_is_current(settings):
    # api.openrouteservice.org was shut off on 28 Sep 2026.
    from django.conf import settings as s
    assert "api.openrouteservice.org" not in s.ORS_BASE_URL
    session = mock.Mock()
    session.post.return_value = mock.Mock(status_code=200, json=lambda: {"features": [ors_feature()]})
    ORSClient(api_key="k", base_url="https://api.heigit.org/openrouteservice/", session=session).directions("wheelchair", {})
    assert session.post.call_args.args[0] == "https://api.heigit.org/openrouteservice/v2/directions/wheelchair/geojson"


# ------------------------------------------------------------------ obstacles along the route
def test_obstacles_listed_in_route_order_with_source(api, ors, make_report, moderator, coverage_areas):
    from apps.osm_import.models import PedestrianWay
    from apps.core.models import CoverageArea
    cbd = CoverageArea.objects.get(slug="nairobi-cbd")
    # Raised kerb 2 m from the route, 450 m along; lowered kerb nearby (not an obstacle); steps 300 m away.
    PedestrianWay.objects.create(osm_type="node", osm_id=1, kind="kerb", tags={"kerb": "raised"}, coverage_area=cbd,
                                 geometry=Point(36.82405, -1.28801, srid=4326))
    PedestrianWay.objects.create(osm_type="node", osm_id=2, kind="kerb", tags={"kerb": "lowered"}, coverage_area=cbd,
                                 geometry=Point(36.82300, -1.28800, srid=4326))
    PedestrianWay.objects.create(osm_type="way", osm_id=3, kind="steps", tags={"highway": "steps"}, coverage_area=cbd,
                                 geometry=LineString((36.8230, -1.2855), (36.8231, -1.2856), srid=4326))
    barrier = approve(make_report(lat=-1.28795, lng=36.8210, category="open_drainage"), moderator, avoid_buffer_m=1)

    body = post(api).json()
    obs = body["obstacles"]
    assert [(o["source"], o["kind"]) for o in obs] == [("report", "open_drainage"), ("osm", "raised_kerb")]
    assert obs[0]["reference"] == barrier.reference and obs[0]["on_route"]
    assert 100 < obs[0]["along_m"] < 120      # ~111 m from the start
    assert 440 < obs[1]["along_m"] < 460 and obs[1]["label"].endswith("(mapped in OpenStreetMap)")
    assert any("raised kerb(s) or step(s)" in w["message"] for w in body["warnings"])


def test_no_obstacles_key_is_empty_list_when_clear(api, ors, coverage_areas):
    assert post(api).json()["obstacles"] == []


def test_barrier_sent_as_avoid_area_but_still_on_route_is_not_called_avoided(api, ors, make_report, moderator,
                                                                           coverage_areas):
    # The fake provider ignores avoid areas, like ORS when no other path exists.
    b = approve(make_report(lat=-1.28801, lng=36.8230, category="blocked_sidewalk"), moderator)
    body = post(api).json()
    assert "avoid_polygons" in ors.calls[-1][1]["options"]
    assert body["barriers"]["avoided"] == []
    assert any(w["kind"] == "barrier_not_avoided" and b.reference in w["message"] for w in body["warnings"])
    assert body["obstacles"][0]["reference"] == b.reference and body["obstacles"][0]["on_route"]
