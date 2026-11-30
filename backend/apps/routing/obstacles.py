"""
Known obstacles along a computed route, ordered by distance from the start.

Two sources, always labelled:
- "report": approved, active barrier reports near the route (or ones the route could not avoid).
- "osm": raised kerbs and steps mapped in OpenStreetMap close to the route line.

`along_m` lets the navigation screen warn the user shortly before reaching each obstacle.
"""

from django.db.models import Q

from apps.core.spatial import dwithin_m
from apps.osm_import.models import PedestrianWay

from .avoid import METRIC_SRID

ON_ROUTE_M = {"report": 15, "steps": 3, "kerb": 5}
OSM_SEARCH_M = 8


def _metric(geom):
    return geom.transform(METRIC_SRID, clone=True)


def _latlng(point) -> dict:
    return {"lat": round(point.y, 6), "lng": round(point.x, 6)}


def obstacles_along(route2d, reported_barriers) -> list[dict]:
    route_m = _metric(route2d)
    out, seen = [], set()

    for b in reported_barriers:
        if b.pk in seen:
            continue
        seen.add(b.pk)
        geom = b.affected_geometry or b.reported_location
        dist = _metric(geom).distance(route_m)
        out.append({
            "source": "report", "kind": b.category, "label": b.get_category_display(),
            "reference": b.reference, "permanence": b.permanence, "location": _latlng(b.reported_location),
            "distance_from_route_m": round(dist, 1),
            "along_m": round(route_m.project(_metric(b.reported_location)), 1),
            "on_route": dist <= ON_ROUTE_M["report"],
        })

    ways = PedestrianWay.objects.filter(Q(kind="steps") | Q(kind="kerb", tags__kerb="raised")) \
        .filter(dwithin_m("geometry", route2d, OSM_SEARCH_M))
    for w in ways:
        geom_m = _metric(w.geometry)
        dist = geom_m.distance(route_m)
        anchor = geom_m.centroid if w.kind == "steps" else geom_m
        point = w.geometry.centroid if w.kind == "steps" else w.geometry
        label = "Steps (mapped in OpenStreetMap)" if w.kind == "steps" else "Raised kerb (mapped in OpenStreetMap)"
        out.append({
            "source": "osm", "kind": "stairs" if w.kind == "steps" else "raised_kerb", "label": label,
            "reference": f"{w.osm_type}/{w.osm_id}", "permanence": "permanent", "location": _latlng(point),
            "distance_from_route_m": round(dist, 1), "along_m": round(route_m.project(anchor), 1),
            "on_route": dist <= ON_ROUTE_M["steps" if w.kind == "steps" else "kerb"],
        })

    return sorted(out, key=lambda o: o["along_m"])
