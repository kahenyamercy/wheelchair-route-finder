"""
Turn approved, active barriers into avoid polygons for OpenRouteService.

Rules (category-specific, adjustable per report by moderators via `avoid_buffer_m`):
- Point barrier (no geometry drawn): circle of `avoid_buffer_m` around the reported point.
- Line barrier (e.g. a blocked pavement section): corridor of `avoid_buffer_m` either side.
- Polygon barrier (e.g. a construction site): the polygon plus a 1 m margin.

Buffers are computed in metres in Arc 1960 / UTM zone 37S (EPSG:21037), which covers
Nairobi and Juja, then returned to WGS 84. Provider limits (hosted ORS): avoid polygon
area 200 km², extent 20 km.
"""

from dataclasses import dataclass

from django.contrib.gis.geos import GEOSGeometry, MultiPolygon, Point

METRIC_SRID = 21037
MAX_AREA_KM2 = 200
MAX_EXTENT_KM = 20
POLYGON_MARGIN_M = 1
MIN_CLEARANCE_FROM_ENDPOINT_M = 3  # an endpoint inside an avoid area makes the route impossible


@dataclass
class AvoidArea:
    barrier: object
    polygon: GEOSGeometry  # Polygon or MultiPolygon in 4326


@dataclass
class AvoidPlan:
    areas: list[AvoidArea]
    skipped_at_endpoint: list[object]   # barriers too close to the start/end to avoid
    multipolygon: MultiPolygon | None


def barrier_polygon(barrier) -> GEOSGeometry:
    geom = barrier.affected_geometry or barrier.reported_location
    metric = geom.transform(METRIC_SRID, clone=True)
    if metric.geom_type in ("Polygon", "MultiPolygon"):
        buffered = metric.buffer(POLYGON_MARGIN_M)
    else:
        buffered = metric.buffer(max(1, barrier.avoid_buffer_m), quadsegs=4)
    if not buffered.valid:
        buffered = buffered.make_valid()
    out = buffered.transform(4326, clone=True)
    return out.simplify(0.000005, preserve_topology=True)  # ~0.5 m; keeps requests small


def _metric_distance(a: GEOSGeometry, b: GEOSGeometry) -> float:
    return a.transform(METRIC_SRID, clone=True).distance(b.transform(METRIC_SRID, clone=True))


def build_avoid_plan(barriers, origin: Point, destination: Point) -> AvoidPlan:
    areas, skipped = [], []
    for b in barriers:
        poly = barrier_polygon(b)
        if min(_metric_distance(poly, origin), _metric_distance(poly, destination)) < MIN_CLEARANCE_FROM_ENDPOINT_M:
            skipped.append(b)
            continue
        areas.append(AvoidArea(b, poly))

    polys = []
    for a in areas:
        polys.extend(list(a.polygon) if a.polygon.geom_type == "MultiPolygon" else [a.polygon])
    multipolygon = MultiPolygon(*polys, srid=4326) if polys else None
    return AvoidPlan(areas=areas, skipped_at_endpoint=skipped, multipolygon=multipolygon)


def within_provider_limits(mp: MultiPolygon) -> bool:
    metric = mp.transform(METRIC_SRID, clone=True)
    xmin, ymin, xmax, ymax = metric.extent
    return metric.area / 1e6 <= MAX_AREA_KM2 and max(xmax - xmin, ymax - ymin) / 1000 <= MAX_EXTENT_KM
