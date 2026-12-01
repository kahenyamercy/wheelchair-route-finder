import pytest
from django.utils import timezone

from apps.buildings.models import AccessibilityEvidence, AccessibilityFeature, BuildingEntrance, EvidenceType
from apps.core.choices import DataSource, TriState, VerificationStatus

pytestmark = pytest.mark.django_db

KICC = (-1.2884, 36.8233)


@pytest.fixture
def city(make_building, moderator):
    kicc = make_building(name="Kenyatta Conference Hall", lat=KICC[0], lng=KICC[1], category="government",
                         address="Harambee Avenue")
    make_building(name="City Clinic", lat=-1.2860, lng=36.8250, category="hospital", address="Kenyatta Avenue")
    make_building(name="Archived Annex", lat=-1.2870, lng=36.8240, is_archived=True)
    make_building(name="Westlands Mall", lat=-1.2614, lng=36.8023, category="shopping")
    main = BuildingEntrance.objects.create(building=kicc, name="Main entrance", location=kicc.location,
                                           is_main=True, source=DataSource.ADMIN)
    side = BuildingEntrance.objects.create(building=kicc, name="Side gate", location=kicc.location,
                                           source=DataSource.ADMIN)
    sf = AccessibilityFeature.objects.create(
        building=kicc, feature_type="step_free_entrance", value_state=TriState.YES,
        verification_status=VerificationStatus.VERIFIED, source=DataSource.ADMIN_SURVEY,
        last_verified_at=timezone.now())
    AccessibilityEvidence.objects.create(feature=sf, evidence_type=EvidenceType.SITE_VISIT,
                                         source=DataSource.ADMIN_SURVEY, reviewer=moderator,
                                         verified_at=timezone.now())
    AccessibilityFeature.objects.create(building=kicc, feature_type="elevator", source=DataSource.OSM)  # unknown
    AccessibilityFeature.objects.create(building=kicc, feature_type="accessible_toilet", value_state=TriState.NO,
                                        source=DataSource.USER_REPORT)
    AccessibilityFeature.objects.create(building=kicc, entrance=main, feature_type="entrance_width",
                                        value_state=TriState.YES, numeric_value=120, unit="cm", source="osm")
    AccessibilityFeature.objects.create(building=kicc, entrance=side, feature_type="step_free_entrance",
                                        value_state=TriState.NO, source="user_report")
    return kicc


def names(res):
    return [b["name"] for b in res.json()["results"]]


def test_search_by_name_prefix_and_ranking(api, city):
    res = api.get("/api/buildings/", {"q": "kenyat"})
    assert res.status_code == 200
    # Name match ranks above address match; archived never listed.
    assert names(res) == ["Kenyatta Conference Hall", "City Clinic"]


def test_search_tolerates_punctuation(api, city):
    assert names(api.get("/api/buildings/", {"q": "  conference!! "})) == ["Kenyatta Conference Hall"]
    assert names(api.get("/api/buildings/", {"q": "%%%"})) == []


def test_filter_by_category_and_area(api, city, coverage_areas):
    from apps.buildings.models import Building
    from apps.core.models import CoverageArea
    for b in Building.objects.all():
        b.coverage_area = CoverageArea.objects.filter(boundary__intersects=b.location).first()
        b.save()
    assert names(api.get("/api/buildings/", {"category": "hospital"})) == ["City Clinic"]
    assert names(api.get("/api/buildings/", {"area": "westlands"})) == ["Westlands Mall"]
    assert api.get("/api/buildings/", {"category": "castle"}).status_code == 400


def test_near_me_orders_by_distance_within_radius(api, city):
    res = api.get("/api/buildings/", {"lat": KICC[0], "lng": KICC[1], "radius": 1000})
    assert names(res) == ["Kenyatta Conference Hall", "City Clinic"]
    d = [b["distance_m"] for b in res.json()["results"]]
    assert d[0] < 1 and 250 < d[1] < 450


@pytest.mark.parametrize("params", [{"lat": -1.28}, {"lat": 51.5, "lng": -0.1}, {"lat": -1.28, "lng": 36.8,
                                                                                 "radius": 99999}])
def test_bad_location_params_rejected(api, params):
    assert api.get("/api/buildings/", params).status_code == 400


def test_list_access_summary_keeps_unknown_separate(api, city):
    b = api.get("/api/buildings/", {"q": "conference"}).json()["results"][0]
    assert b["access"]["step_free_entrance"] == {"value": "yes", "verification": "verified"}
    assert b["access"]["counts"] == {"yes": 1, "no": 1, "limited": 0, "unknown": 1}
    clinic = api.get("/api/buildings/", {"q": "clinic"}).json()["results"][0]
    assert clinic["access"]["step_free_entrance"]["value"] == "unknown"   # no record ≠ "no"


def test_pagination(api, make_building):
    for i in range(25):
        make_building(name=f"Block {i:02d}", lat=-1.2884 + i * 0.0001, lng=36.8233)
    first = api.get("/api/buildings/").json()
    assert first["count"] == 25 and len(first["results"]) == 20 and first["next"]
    assert len(api.get("/api/buildings/", {"page": 2}).json()["results"]) == 5


def test_detail_shows_each_feature_with_status_source_and_entrances(api, city):
    res = api.get(f"/api/buildings/{city.id}/")
    assert res.status_code == 200
    body = res.json()
    feats = {f["feature_type"]: f for f in body["features"]}
    assert feats["step_free_entrance"]["verification_status"] == "verified"
    assert feats["step_free_entrance"]["evidence_count"] == 1
    assert feats["elevator"]["value_state"] == "unknown" and feats["elevator"]["value_label"] == "Not recorded yet"
    assert feats["accessible_toilet"]["value_label"] == "No"
    assert feats["accessible_toilet"]["source_label"] == "User report"
    assert [e["name"] for e in body["entrances"]] == ["Main entrance", "Side gate"]
    main = body["entrances"][0]
    assert main["is_main"] and main["features"][0]["value_label"] == "120 cm"
    assert body["entrances"][1]["features"][0]["value_label"] == "No"
    assert "checked on site" in body["data_notice"]


def test_detail_demo_and_osm_notices(api, make_building):
    demo = make_building(name="[DEMO] X", source=DataSource.DEMO)
    assert "not a real building" in api.get(f"/api/buildings/{demo.id}/").json()["data_notice"]
    osm = make_building(name="Y", source=DataSource.OSM, osm_type="way", osm_id=42)
    body = api.get(f"/api/buildings/{osm.id}/").json()
    assert body["osm"]["url"] == "https://www.openstreetmap.org/way/42"
    assert "ODbL" in body["osm"]["attribution"]
    assert "Confirm before you travel" in body["data_notice"]


def test_archived_and_missing_buildings_404(api, make_building):
    archived = make_building(is_archived=True)
    assert api.get(f"/api/buildings/{archived.id}/").status_code == 404
    assert api.get("/api/buildings/00000000-0000-0000-0000-000000000000/").status_code == 404


def test_accessibility_and_entrances_subresources(api, city):
    acc = api.get(f"/api/buildings/{city.id}/accessibility/").json()
    assert len(acc["building_level"]) == 3 and len(acc["entrances"]) == 2
    ent = api.get(f"/api/buildings/{city.id}/entrances/").json()
    assert ent[0]["is_main"] is True


def test_map_markers_in_bbox(api, city):
    res = api.get("/api/buildings/map/", {"bbox": "36.81,-1.30,36.84,-1.27"})
    body = res.json()
    assert body["count"] == 2 and not body["truncated"]
    kicc = next(m for m in body["results"] if m["name"].startswith("Kenyatta"))
    assert kicc["step_free"] == "yes" and kicc["lat"] == KICC[0]


@pytest.mark.parametrize("bbox", ["36,-2,37,-1", "a,b,c,d", "36.84,-1.27,36.81,-1.30"])
def test_map_rejects_bad_or_huge_boxes(api, bbox):
    assert api.get("/api/buildings/map/", {"bbox": bbox}).status_code == 400


def test_categories_with_counts(api, city):
    cats = {c["value"]: c for c in api.get("/api/buildings/categories/").json()}
    assert cats["hospital"]["count"] == 1 and cats["government"]["label"] == "Government office"
    assert cats["hotel"]["count"] == 0


def test_building_api_is_read_only_for_now(api, city, user):
    api.force_authenticate(user)
    assert api.post("/api/buildings/", {"name": "x"}).status_code == 405
    assert api.patch(f"/api/buildings/{city.id}/", {"name": "x"}).status_code == 405


def test_known_access_filter_and_count(api, city):
    all_ = api.get("/api/buildings/map/", {"bbox": "36.81,-1.30,36.84,-1.27"}).json()
    assert all_["count"] == 2 and all_["known_count"] == 1
    assert all_["results"][0]["step_free"] == "yes"            # rated places come first
    only = api.get("/api/buildings/map/", {"bbox": "36.81,-1.30,36.84,-1.27", "known": "true"}).json()
    assert [m["name"] for m in only["results"]] == ["Kenyatta Conference Hall"]
    assert names(api.get("/api/buildings/", {"known": "true"})) == ["Kenyatta Conference Hall"]
