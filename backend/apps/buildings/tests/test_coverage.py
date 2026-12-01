import pytest
from django.utils import timezone

from apps.buildings.models import AccessibilityFeature
from apps.core.choices import DataSource, TriState, VerificationStatus
from apps.core.models import CoverageArea

pytestmark = pytest.mark.django_db


@pytest.fixture
def places(make_building, coverage_areas):
    cbd = CoverageArea.objects.get(slug="nairobi-cbd")
    rated = make_building(name="Rated Bank", category="bank", coverage_area=cbd)
    AccessibilityFeature.objects.create(building=rated, feature_type="step_free_entrance",
                                        value_state=TriState.YES, source=DataSource.OSM)
    checked = make_building(name="Checked Office", category="government", coverage_area=cbd)
    AccessibilityFeature.objects.create(building=checked, feature_type="step_free_entrance",
                                        value_state=TriState.NO, verification_status=VerificationStatus.VERIFIED,
                                        source=DataSource.ADMIN_SURVEY, last_verified_at=timezone.now())
    make_building(name="Zed Clinic", category="hospital", coverage_area=cbd)
    clinic = make_building(name="Alpha Clinic", category="hospital", coverage_area=cbd)
    AccessibilityFeature.objects.create(building=clinic, feature_type="step_free_entrance", source=DataSource.OSM)
    make_building(name="Unknown Ministry", category="government", coverage_area=cbd)
    make_building(name="Corner Café", category="food", coverage_area=cbd)
    make_building(name="Demo Hospital", category="hospital", coverage_area=cbd, source=DataSource.DEMO)
    make_building(name="Old Hospital", category="hospital", coverage_area=cbd, is_archived=True)
    return cbd


def test_coverage_counts_only_real_answers_and_excludes_demo(api, places):
    res = api.get("/api/buildings/coverage/")
    assert res.status_code == 200
    cbd = next(a for a in res.json() if a["slug"] == "nairobi-cbd")
    assert cbd == {"slug": "nairobi-cbd", "name": cbd["name"], "places": 6, "known": 2, "checked": 1}
    assert all(a["places"] == 0 for a in res.json() if a["slug"] != "nairobi-cbd")


def test_most_wanted_lists_unknown_priority_places_in_order(api, places):
    res = api.get("/api/buildings/most-wanted/?area=nairobi-cbd")
    assert res.status_code == 200
    body = res.json()
    assert [r["name"] for r in body["results"]] == ["Alpha Clinic", "Zed Clinic", "Unknown Ministry"]
    assert body["count"] == 3
    assert body["results"][0]["reason"] == "People need to reach health care"


def test_most_wanted_validates_limit(api, places):
    assert api.get("/api/buildings/most-wanted/?limit=500").status_code == 400
    assert len(api.get("/api/buildings/most-wanted/?limit=1").json()["results"]) == 1
