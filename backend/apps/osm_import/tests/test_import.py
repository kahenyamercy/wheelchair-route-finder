"""
Importer tests against fixed Overpass-style responses (no network).

Coordinates sit inside the Nairobi CBD study area; names are made up for the tests.
"""

import copy
from decimal import Decimal
from unittest import mock

import pytest
import requests
from django.core.management import CommandError, call_command
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.buildings.models import AccessibilityFeature, Building, BuildingEntrance, FeatureType
from apps.core.choices import DataSource, TriState, VerificationStatus
from apps.core.models import CoverageArea
from apps.osm_import.models import OsmImportRun, PedestrianWay
from apps.osm_import.overpass import OverpassClient, OverpassError, OverpassResult, poly_filter
from apps.osm_import.service import run_import
from apps.osm_import.transform import categorise, parse_width_cm, transform_place

pytestmark = pytest.mark.django_db


def square(lng, lat, d=0.0002):
    pts = [(lng, lat), (lng + d, lat), (lng + d, lat + d), (lng, lat + d), (lng, lat)]
    return [{"lon": x, "lat": y} for x, y in pts]


PLACES = [
    {"type": "way", "id": 1001, "geometry": square(36.8230, -1.2880),
     "tags": {"building": "yes", "amenity": "hospital", "name": "Test General Hospital",
              "wheelchair": "yes", "toilets:wheelchair": "no", "addr:street": "Test Road",
              "addr:housenumber": "12", "website": "https://example.org", "phone": "+254 700 000000"}},
    # Same place mapped again as a point inside the outline → must not create a duplicate.
    {"type": "node", "id": 2001, "lat": -1.2879, "lon": 36.8231,
     "tags": {"amenity": "hospital", "name": "Test General Hospital"}},
    {"type": "node", "id": 2002, "lat": -1.2860, "lon": 36.8250,
     "tags": {"amenity": "bank", "name": "Test Savings Bank", "wheelchair": "limited"}},
    {"type": "node", "id": 2003, "lat": -1.2865, "lon": 36.8240, "tags": {"amenity": "bank"}},  # unnamed → skip
    {"type": "relation", "id": 3001, "bounds": {"minlat": -1.2850, "minlon": 36.8200,
                                                "maxlat": -1.2846, "maxlon": 36.8206},
     "tags": {"amenity": "university", "name": "Test Institute of Technology"}},
]
ENTRANCES = [
    # On the hospital outline's south edge.
    {"type": "node", "id": 4001, "lat": -1.2880, "lon": 36.8231,
     "tags": {"entrance": "main", "wheelchair": "yes", "width": "1.2", "door": "sliding", "automatic_door": "yes"}},
    {"type": "node", "id": 4002, "lat": -1.2700, "lon": 36.8000, "tags": {"entrance": "yes"}},  # nowhere near
]
PATHS = [
    {"type": "way", "id": 5001, "tags": {"highway": "footway", "surface": "paving_stones"},
     "geometry": [{"lon": 36.8220, "lat": -1.2885}, {"lon": 36.8240, "lat": -1.2885}]},
    {"type": "way", "id": 5002, "tags": {"highway": "steps"},
     "geometry": [{"lon": 36.8225, "lat": -1.2870}, {"lon": 36.8226, "lat": -1.2871}]},
    {"type": "node", "id": 5003, "lat": -1.2884, "lon": 36.8233, "tags": {"kerb": "raised"}},
]


class FakeClient:
    """Answers the three importer queries from fixtures; records calls."""

    def __init__(self, places=PLACES, entrances=ENTRANCES, paths=PATHS, fail_on=None):
        self.data = {"places": places, "entrances": entrances, "paths": paths}
        self.fail_on = fail_on
        self.calls = []

    def query(self, ql):
        kind = "entrances" if 'node["entrance"]' in ql else "paths" if "footway" in ql else "places"
        self.calls.append(kind)
        if kind == self.fail_on:
            raise OverpassError("Overpass did not respond after 3 attempts: HTTP 504.")
        return OverpassResult(copy.deepcopy(self.data[kind]), "2026-11-30T05:00:00Z")

    def _sleep(self, _):
        pass


@pytest.fixture
def cbd(coverage_areas):
    return CoverageArea.objects.get(slug="nairobi-cbd")


# ------------------------------------------------------------------ transform
@pytest.mark.parametrize("tags,expected", [
    ({"amenity": "clinic"}, "hospital"), ({"amenity": "college"}, "university"),
    ({"office": "government"}, "government"), ({"shop": "mall"}, "shopping"),
    ({"public_transport": "station"}, "transport"), ({"tourism": "museum"}, "library"),
    ({"building": "commercial"}, "office"), ({"building": "yes"}, "other")])
def test_categorise(tags, expected):
    assert categorise(tags) == expected


@pytest.mark.parametrize("raw,cm", [("0.9", Decimal("90")), ("1,2", Decimal("120")), ("85 cm", Decimal("85")),
                                    ("wide", None), ("15", None), ("", None)])
def test_width_parsing(raw, cm):
    assert parse_width_cm(raw) == cm


def test_place_without_wheelchair_tags_gets_no_invented_features():
    rec = transform_place({"type": "node", "id": 1, "lat": -1.28, "lon": 36.82, "tags": {"name": "X", "amenity": "bank"}})
    assert rec.features == []


# ------------------------------------------------------------------ import
def test_import_creates_buildings_features_entrances_paths(cbd):
    run = run_import(cbd, client=FakeClient())
    assert run.status == "succeeded" and run.finished_at and run.osm_data_timestamp
    assert sorted(Building.objects.values_list("name", flat=True)) == [
        "Test General Hospital", "Test Institute of Technology", "Test Savings Bank"]
    assert run.created_count == 3
    assert run.skipped_count == 2  # unnamed bank + duplicate hospital node

    hospital = Building.objects.get(osm_id=1001)
    assert hospital.source == DataSource.OSM and hospital.footprint is not None
    assert hospital.address == "12 Test Road" and hospital.category == "hospital"
    assert hospital.coverage_area == cbd and hospital.last_import_run == run

    feats = {f.feature_type: f for f in hospital.features.filter(entrance=None)}
    assert len(feats) == len(FeatureType) - 1  # every type stored, 'other' excluded
    assert feats["step_free_entrance"].value_state == TriState.YES
    assert feats["accessible_toilet"].value_state == TriState.NO
    assert feats["elevator"].value_state == TriState.UNKNOWN          # OSM silent → unknown, not "no"
    assert feats["elevator"].verification_status == VerificationStatus.UNKNOWN
    # OSM never makes anything verified; tag recorded as evidence.
    assert not AccessibilityFeature.objects.filter(verification_status="verified").exists()
    assert feats["step_free_entrance"].evidence.get().source_reference == "wheelchair=yes on way/1001"

    entrance = BuildingEntrance.objects.get(osm_id=4001)
    assert entrance.building == hospital and entrance.is_main
    efeats = {f.feature_type: f for f in entrance.features.all()}
    assert efeats["entrance_width"].numeric_value == Decimal("120") and efeats["entrance_width"].unit == "cm"
    assert "sliding" in efeats["door_type"].text_value
    assert not BuildingEntrance.objects.filter(osm_id=4002).exists()   # unmatched entrance not forced on a building

    assert set(PedestrianWay.objects.values_list("kind", flat=True)) == {"footway", "steps", "kerb"}
    assert AuditLog.objects.filter(action="osm.import", target_id=run.id).exists()


def test_reimport_is_idempotent(cbd):
    run_import(cbd, client=FakeClient())
    counts = (Building.objects.count(), AccessibilityFeature.objects.count(), BuildingEntrance.objects.count(),
              PedestrianWay.objects.count())
    second = run_import(cbd, client=FakeClient())
    assert (Building.objects.count(), AccessibilityFeature.objects.count(), BuildingEntrance.objects.count(),
            PedestrianWay.objects.count()) == counts
    assert second.created_count == 0


def test_admin_corrections_and_verified_features_survive_refresh(cbd, moderator):
    run_import(cbd, client=FakeClient())
    hospital = Building.objects.get(osm_id=1001)
    hospital.name = "Test General Hospital (Main Block)"
    hospital.admin_locked_fields = ["name"]
    hospital.save()
    toilet = hospital.features.get(feature_type="accessible_toilet", entrance=None)
    toilet.value_state, toilet.verification_status = TriState.YES, VerificationStatus.VERIFIED
    toilet.source, toilet.last_verified_at = DataSource.ADMIN_SURVEY, timezone.now()
    toilet.save()

    changed = copy.deepcopy(PLACES)
    changed[0]["tags"]["name"] = "Renamed In OSM"
    changed[0]["tags"]["phone"] = "+254 711 111111"
    run = run_import(cbd, client=FakeClient(places=changed))

    hospital.refresh_from_db()
    toilet.refresh_from_db()
    assert hospital.name == "Test General Hospital (Main Block)"   # locked field kept
    assert hospital.phone == "+254 711 111111"                        # unlocked field refreshed
    assert toilet.value_state == TriState.YES and toilet.verification_status == "verified"
    assert run.locked_count >= 2


def test_removed_osm_tag_returns_feature_to_unknown(cbd):
    run_import(cbd, client=FakeClient())
    changed = copy.deepcopy(PLACES)
    del changed[0]["tags"]["wheelchair"]
    run_import(cbd, client=FakeClient(places=changed))
    f = Building.objects.get(osm_id=1001).features.get(feature_type="step_free_entrance", entrance=None)
    assert f.value_state == TriState.UNKNOWN


def test_admin_created_building_is_linked_not_duplicated(cbd, make_building):
    make_building(name="Test Savings  Bank", lat=-1.28603, lng=36.82502)  # ~5 m away, spacing differs
    run_import(cbd, client=FakeClient())
    banks = Building.objects.filter(name__icontains="savings")
    assert banks.count() == 1 and banks.get().osm_id == 2002 and banks.get().source == DataSource.ADMIN


def test_archived_buildings_stay_archived(cbd):
    run_import(cbd, client=FakeClient())
    Building.objects.filter(osm_id=2002).update(is_archived=True)
    run_import(cbd, client=FakeClient())
    assert Building.objects.get(osm_id=2002).is_archived


def test_stale_pedestrian_ways_are_removed(cbd):
    run_import(cbd, client=FakeClient())
    run_import(cbd, client=FakeClient(paths=PATHS[:1]))
    assert list(PedestrianWay.objects.values_list("osm_id", flat=True)) == [5001]


def test_failed_fetch_changes_nothing_and_is_recorded(cbd):
    with pytest.raises(OverpassError):
        run_import(cbd, client=FakeClient(fail_on="paths"))
    assert Building.objects.count() == 0
    run = OsmImportRun.objects.get()
    assert run.status == "failed" and "504" in run.error_summary and run.finished_at


def test_command_reports_failure_clearly(cbd):
    with mock.patch("apps.osm_import.management.commands.import_osm.run_import",
                    side_effect=OverpassError("Overpass did not respond after 3 attempts: HTTP 429.")):
        with pytest.raises(CommandError):
            call_command("import_osm", "--area", "nairobi-cbd")


def test_command_unknown_area():
    with pytest.raises(CommandError, match="No coverage area"):
        call_command("import_osm", "--area", "mombasa")


def test_poly_filter_is_lat_lon_order(cbd):
    first = poly_filter(cbd.boundary).split()[:2]
    assert float(first[0]) < 0 and float(first[1]) > 36  # lat (negative) then lon


# ------------------------------------------------------------------ Overpass client
def _resp(status, body=None, headers=None):
    r = mock.Mock(status_code=status, headers=headers or {})
    r.json.return_value = body if body is not None else {}
    if body is None:
        r.json.side_effect = ValueError("no json")
    return r


def make_client(responses):
    session = mock.Mock(headers={})
    session.post.side_effect = responses
    sleeps = []
    return OverpassClient(url="https://overpass.test/api", session=session, sleep=sleeps.append,
                          backoff_seconds=1), session, sleeps


def test_client_sends_project_user_agent_and_parses():
    client, session, _ = make_client([_resp(200, {"elements": [{"id": 1}], "osm3s": {"timestamp_osm_base": "t"}})])
    result = client.query("[out:json];node(1);out;")
    assert result.elements == [{"id": 1}] and result.osm_base_timestamp == "t"
    assert "WheelchairRouteFinder" in session.headers["User-Agent"]


def test_client_backs_off_on_429_then_succeeds():
    client, _, sleeps = make_client([_resp(429, headers={"Retry-After": "7"}), _resp(200, {"elements": []})])
    assert client.query("q").elements == []
    assert sleeps == [7]


def test_client_gives_up_after_retries():
    client, session, sleeps = make_client([_resp(504), _resp(504), _resp(504)])
    with pytest.raises(OverpassError, match="HTTP 504"):
        client.query("q")
    assert session.post.call_count == 3 and len(sleeps) == 2


def test_client_handles_timeouts_and_bad_bodies():
    client, _, _ = make_client([requests.Timeout(), requests.Timeout(), requests.Timeout()])
    with pytest.raises(OverpassError, match="timed out"):
        client.query("q")
    client, _, _ = make_client([_resp(200, None)])
    with pytest.raises(OverpassError, match="not JSON"):
        client.query("q")
    client, _, _ = make_client([_resp(200, {"elements": [], "remark": "runtime error: Query timed out"})])
    with pytest.raises(OverpassError, match="runtime error"):
        client.query("q")
    client, _, _ = make_client([_resp(400, {"elements": []})])
    with pytest.raises(OverpassError, match="rejected"):
        client.query("q")


def test_client_moves_to_a_backup_server_when_the_main_one_is_busy(settings):
    settings.OVERPASS_URL = "https://main.test/api/interpreter"
    settings.OVERPASS_URLS = []
    session = mock.Mock(headers={})
    session.post.side_effect = [_resp(502), _resp(502), _resp(502), _resp(200, {"elements": [{"id": 9}]})]
    client = OverpassClient(session=session, sleep=lambda s: None, backoff_seconds=1)
    assert client.urls[0] == "https://main.test/api/interpreter"
    assert "https://overpass.private.coffee/api/interpreter" in client.urls
    assert client.query("q").elements == [{"id": 9}]
    assert session.post.call_args_list[-1].args[0] == client.urls[1]


def test_client_reports_every_server_when_all_fail(settings):
    settings.OVERPASS_URLS = ["https://a.test/api", "https://b.test/api"]
    session = mock.Mock(headers={})
    session.post.side_effect = [_resp(502)] * 3 + [_resp(504)] * 3 + [requests.Timeout()] * 3 + [_resp(502)] * 3
    client = OverpassClient(session=session, sleep=lambda s: None, backoff_seconds=1)
    with pytest.raises(OverpassError) as exc:
        client.query("q")
    assert "a.test: HTTP 502" in str(exc.value) and "b.test: HTTP 504" in str(exc.value)


def test_client_does_not_try_other_servers_for_a_bad_query(settings):
    settings.OVERPASS_URLS = ["https://a.test/api", "https://b.test/api"]
    session = mock.Mock(headers={})
    session.post.side_effect = [_resp(400)]
    with pytest.raises(OverpassError, match="rejected"):
        OverpassClient(session=session, sleep=lambda s: None).query("q")
    assert session.post.call_count == 1


# ------------------------------------------------------------------ places already rated on OSM / Wheelmap
RATED = [
    # A cafe rated on Wheelmap (stored in OSM as wheelchair=limited)
    {"type": "node", "id": 6001, "lat": -1.2858, "lon": 36.8245,
     "tags": {"amenity": "cafe", "name": "Test Corner Cafe", "wheelchair": "limited",
              "wheelchair:description": "One small step at the door"}},
    # An unnamed public toilet with an accessible cubicle
    {"type": "node", "id": 6002, "lat": -1.2862, "lon": 36.8241,
     "tags": {"amenity": "toilets", "wheelchair": "yes"}},
    # A shop rated "no"
    {"type": "node", "id": 6003, "lat": -1.2866, "lon": 36.8237,
     "tags": {"shop": "clothes", "name": "Test Outfitters", "wheelchair": "no"}},
]
LIFTS = [
    {"type": "node", "id": 7001, "lat": -1.2879, "lon": 36.8231, "tags": {"highway": "elevator"}},       # inside hospital
    {"type": "node", "id": 7002, "lat": -1.2700, "lon": 36.8000, "tags": {"highway": "elevator"}},       # no building
]


def test_places_already_rated_in_osm_are_imported(cbd):
    run_import(cbd, client=FakeClient(places=PLACES + RATED))
    cafe = Building.objects.get(osm_id=6001)
    assert cafe.category == "food"
    sf = cafe.features.get(feature_type="step_free_entrance", entrance=None)
    assert (sf.value_state, sf.verification_status) == ("limited", "unverified")
    assert sf.text_value == "One small step at the door"

    toilet = Building.objects.get(osm_id=6002)
    assert toilet.name == "Public toilet" and toilet.category == "toilets"
    assert toilet.features.get(feature_type="accessible_toilet", entrance=None).value_state == "yes"

    shop = Building.objects.get(osm_id=6003)
    assert shop.category == "shop"
    assert shop.features.get(feature_type="step_free_entrance", entrance=None).value_state == "no"


def test_mapped_lifts_inside_buildings_are_recorded(cbd):
    run = run_import(cbd, client=FakeClient(entrances=ENTRANCES + LIFTS))
    lift = Building.objects.get(osm_id=1001).features.get(feature_type="elevator", entrance=None)
    assert (lift.value_state, lift.verification_status, lift.source) == ("yes", "unverified", "osm")
    assert lift.evidence.get().source_reference == "highway=elevator on node/7001"
    assert run.status == "succeeded"
    # Re-import keeps it, without duplicating evidence
    run_import(cbd, client=FakeClient(entrances=ENTRANCES + LIFTS))
    lift.refresh_from_db()
    assert lift.value_state == "yes" and lift.evidence.count() == 1


def test_lift_tagged_not_wheelchair_usable(cbd):
    unusable = [{**LIFTS[0], "tags": {"highway": "elevator", "wheelchair": "no"}}]
    run_import(cbd, client=FakeClient(entrances=unusable))
    assert Building.objects.get(osm_id=1001).features.get(feature_type="elevator", entrance=None).value_state == "no"


def test_checked_lift_is_not_overwritten_by_osm(cbd):
    run_import(cbd, client=FakeClient())
    lift = Building.objects.get(osm_id=1001).features.get(feature_type="elevator", entrance=None)
    lift.value_state, lift.verification_status, lift.source, lift.last_verified_at = "no", "verified", "admin_survey", timezone.now()
    lift.save()
    run_import(cbd, client=FakeClient(entrances=ENTRANCES + LIFTS))
    lift.refresh_from_db()
    assert (lift.value_state, lift.verification_status) == ("no", "verified")


def test_query_asks_for_all_rated_places_toilets_and_lifts():
    from apps.osm_import.overpass import entrances_query, places_query
    q = places_query("1 2 3 4 5 6")
    assert 'nwr["wheelchair"]["name"]' in q and 'nwr["amenity"="toilets"]' in q
    assert 'node["highway"="elevator"]' in entrances_query("1 2 3 4 5 6")


@pytest.mark.parametrize("tags,expected", [({"amenity": "fast_food"}, "food"), ({"shop": "hardware"}, "shop"),
                                           ({"amenity": "toilets"}, "toilets"), ({"shop": "mall"}, "shopping")])
def test_new_categories(tags, expected):
    assert categorise(tags) == expected


def _outline(osm_id, name, lon, lat, **tags):
    d = 0.0003
    ring = [{"lon": lon - d, "lat": lat - d}, {"lon": lon + d, "lat": lat - d}, {"lon": lon + d, "lat": lat + d},
            {"lon": lon - d, "lat": lat + d}, {"lon": lon - d, "lat": lat - d}]
    return {"type": "way", "id": osm_id, "geometry": ring,
            "bounds": {"minlat": lat - d, "minlon": lon - d, "maxlat": lat + d, "maxlon": lon + d},
            "tags": {"building": "yes", "amenity": "place_of_worship", "name": name, **tags}}


def test_rating_on_a_duplicate_point_is_kept(cbd):
    """Wheelmap often rates the point, while OSM also has an unrated outline with the same name."""
    places = [
        _outline(7001, "Khoja Mosque", 36.8240, -1.2840),
        {"type": "node", "id": 7002, "lat": -1.2840, "lon": 36.8240,
         "tags": {"amenity": "place_of_worship", "name": "Khoja Mosque", "wheelchair": "yes"}},
        # The outline's own answer always wins over the point.
        _outline(7003, "Hilltop Church", 36.8260, -1.2850, wheelchair="no"),
        {"type": "node", "id": 7004, "lat": -1.2850, "lon": 36.8260,
         "tags": {"amenity": "place_of_worship", "name": "Hilltop Church", "wheelchair": "yes"}},
    ]
    run = run_import(cbd, client=FakeClient(places=places))
    assert Building.objects.filter(name="Khoja Mosque").count() == 1
    mosque = Building.objects.get(osm_id=7001)
    sf = mosque.features.get(feature_type="step_free_entrance", entrance=None)
    assert (sf.value_state, sf.verification_status) == ("yes", "unverified")
    assert "node/7002" in sf.evidence.get().source_reference
    church = Building.objects.get(osm_id=7003)
    assert church.features.get(feature_type="step_free_entrance", entrance=None).value_state == "no"
    assert run.skipped_count == 2
