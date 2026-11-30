from unittest import mock

import pytest
from django.contrib.gis.geos import Point
from django.db import DatabaseError

from apps.core.models import CoverageArea

pytestmark = pytest.mark.django_db

# Known reference points (approximate)
KICC = (-1.2884, 36.8233)          # Kenyatta International Convention Centre, CBD
SARIT = (-1.2614, 36.8023)         # Sarit Centre, Westlands
JUJA = (-1.1015, 37.0132)          # Juja town centre
KAREN = (-1.3197, 36.7073)         # Karen — outside the study area
MOMBASA = (-4.0435, 39.6682)       # Kenya, far away


def test_health_ok(api):
    res = api.get("/api/health/")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "ok", "postgis": "ok"}


def test_health_reports_database_failure_without_leaking_details(api):
    with mock.patch("apps.core.views.connection.cursor", side_effect=DatabaseError("password=secret")):
        res = api.get("/api/health/")
    assert res.status_code == 503
    assert "secret" not in res.content.decode()
    assert res.json()["database"] == "unavailable"


def test_coverage_areas_loaded_and_valid(coverage_areas):
    areas = CoverageArea.objects.all()
    assert {a.slug for a in areas} == {"nairobi-cbd", "westlands", "juja"}
    for area in areas:
        assert area.boundary.valid
        assert area.boundary.srid == 4326


def test_load_coverage_areas_is_idempotent(coverage_areas):
    from django.core.management import call_command
    call_command("load_coverage_areas", verbosity=0)
    assert CoverageArea.objects.count() == 3


def test_spatial_contains_query(coverage_areas):
    cbd = CoverageArea.objects.get(slug="nairobi-cbd")
    assert cbd.boundary.contains(Point(KICC[1], KICC[0], srid=4326))
    assert CoverageArea.objects.filter(boundary__intersects=Point(SARIT[1], SARIT[0], srid=4326)).get().slug == "westlands"


def test_coverage_list_returns_geojson(api, coverage_areas):
    res = api.get("/api/coverage-areas/")
    assert res.status_code == 200
    body = res.json()
    assert [a["slug"] for a in body] == ["nairobi-cbd", "westlands", "juja"]
    assert body[0]["boundary"]["type"] == "MultiPolygon"
    assert "Not an official boundary" in body[0]["boundary_source"]


@pytest.mark.parametrize("point,slug", [(KICC, "nairobi-cbd"), (SARIT, "westlands"), (JUJA, "juja")])
def test_coverage_check_inside(api, coverage_areas, point, slug):
    res = api.get("/api/coverage-areas/check/", {"lat": point[0], "lng": point[1]})
    assert res.status_code == 200
    assert res.json()["inside"] is True
    assert res.json()["area"]["slug"] == slug


def test_coverage_check_outside_returns_nearest_with_distance(api, coverage_areas):
    res = api.get("/api/coverage-areas/check/", {"lat": KAREN[0], "lng": KAREN[1]})
    body = res.json()
    assert body["inside"] is False
    assert body["nearest_area"]["slug"] == "westlands"
    assert 8_000 < body["distance_m"] < 15_000  # Karen is roughly 10 km from Westlands


def test_coverage_check_far_point(api, coverage_areas):
    res = api.get("/api/coverage-areas/check/", {"lat": MOMBASA[0], "lng": MOMBASA[1]})
    assert res.json()["inside"] is False
    assert res.json()["distance_m"] > 400_000


@pytest.mark.parametrize("params", [{"lat": 95, "lng": 36.8}, {"lat": "abc", "lng": 36.8},
                                    {"lat": 51.5, "lng": -0.12}, {}])
def test_coverage_check_rejects_invalid_coordinates(api, coverage_areas, params):
    res = api.get("/api/coverage-areas/check/", params)
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "validation_error"


def test_api_schema_available(api):
    assert api.get("/api/schema/").status_code == 200


def test_coverage_areas_do_not_overlap(coverage_areas):
    areas = list(CoverageArea.objects.all())
    for i, a in enumerate(areas):
        for b in areas[i + 1:]:
            assert not a.boundary.intersects(b.boundary), f"{a.slug} overlaps {b.slug}"


def test_thika_road_between_nairobi_and_juja_is_outside(api, coverage_areas):
    # Ruiru (about halfway along Thika Road) is in neither area; the nearest is Juja.
    res = api.get("/api/coverage-areas/check/", {"lat": -1.1478, "lng": 36.9606})
    body = res.json()
    assert body["inside"] is False
    assert body["nearest_area"]["slug"] == "juja"


def test_metric_helpers_match_known_distance():
    from apps.core.spatial import distance_m
    from apps.core.models import CoverageArea
    from django.core.management import call_command
    call_command("load_coverage_areas", verbosity=0)
    kicc = Point(KICC[1], KICC[0], srid=4326)
    sarit = Point(SARIT[1], SARIT[0], srid=4326)
    d = CoverageArea.objects.filter(slug="nairobi-cbd").annotate(
        d=distance_m("boundary", sarit)).get().d
    assert 2_000 < d < 4_000  # Sarit Centre is roughly 3 km from the CBD edge
    assert kicc.distance(sarit) > 0
