import json
from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.barriers.tests.test_barrier_api import jpeg_with_gps
from apps.buildings.models import (AccessibilityContribution, AccessibilityEvidence, AccessibilityFeature,
                                   BuildingEntrance, BuildingPhoto)
from apps.core.choices import DataSource

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def private_media(tmp_path, settings):
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "pm"
    settings.SUPABASE_URL = ""
    settings.SUPABASE_SECRET_KEY = ""


@pytest.fixture
def hospital(make_building, coverage_areas):
    from apps.core.models import CoverageArea
    b = make_building(name="Test General Hospital", category="hospital", source=DataSource.OSM, osm_type="way",
                      osm_id=1, coverage_area=CoverageArea.objects.get(slug="nairobi-cbd"))
    for t in ["step_free_entrance", "elevator", "accessible_toilet"]:
        AccessibilityFeature.objects.create(building=b, feature_type=t, source=DataSource.OSM,
                                            verification_status="unknown")
    return b


def contribute(api, b, answers, **extra):
    data = {"visited_on": date.today().isoformat(), "answers": json.dumps(answers), "note": "Visited on Monday.", **extra}
    return api.post(f"/api/buildings/{b.id}/contributions/", data, format="multipart")


# ------------------------------------------------------------------ visitor contributions
def test_visitor_answers_wait_for_review_and_change_nothing_yet(api, user, hospital):
    api.force_authenticate(user)
    res = contribute(api, hospital, {"step_free_entrance": "yes", "elevator": "no"}, photos=[jpeg_with_gps()])
    assert res.status_code == 201, res.content
    assert res.json()["status"] == "pending" and len(res.json()["answers"]) == 2
    assert hospital.features.get(feature_type="elevator").value_state == "unknown"
    photo = BuildingPhoto.objects.get()
    assert not photo.is_public
    api.force_authenticate(None)
    assert api.get(f"/api/buildings/{hospital.id}/").json()["photos"] == []   # not public until accepted


def test_visitors_must_sign_in_and_answers_are_validated(api, user, hospital):
    assert contribute(api, hospital, {"elevator": "yes"}).status_code == 401
    api.force_authenticate(user)
    assert contribute(api, hospital, {"elevator": "maybe"}).status_code == 400
    assert contribute(api, hospital, {"entrance_width": "yes"}).status_code == 400       # not a visitor question
    assert contribute(api, hospital, {"elevator": "unknown"}).status_code == 400          # "don't know" isn't sent
    assert contribute(api, hospital, {}).status_code == 409
    future = (date.today() + timedelta(days=1)).isoformat()
    assert contribute(api, hospital, {"elevator": "yes"}, visited_on=future).status_code == 400


def test_one_open_contribution_per_place(api, user, hospital):
    api.force_authenticate(user)
    assert contribute(api, hospital, {"elevator": "yes"}).status_code == 201
    again = contribute(api, hospital, {"elevator": "no"})
    assert again.status_code == 409 and "waiting for review" in again.json()["error"]["message"]


def test_entrance_level_answers(api, user, hospital):
    e = BuildingEntrance.objects.create(building=hospital, name="Side gate", location=hospital.location, source="osm")
    api.force_authenticate(user)
    assert contribute(api, hospital, {"elevator": "yes"}, entrance=str(e.id)).status_code == 400  # building-only question
    assert contribute(api, hospital, {"step_free_entrance": "no"}, entrance=str(e.id)).status_code == 201


def test_accepting_applies_answers_as_unverified_visitor_reports(api, user, moderator, hospital):
    api.force_authenticate(user)
    cid = contribute(api, hospital, {"step_free_entrance": "yes", "elevator": "no", "accessible_toilet": "limited"},
                     photos=[jpeg_with_gps()]).json()["id"]
    api.force_authenticate(moderator)
    queue = api.get("/api/admin/contributions/").json()
    item = queue["results"][0]
    assert queue["status_counts"]["pending"] == 1 and item["contributor"].startswith("User ")
    assert item["answers"][0]["current"]["value_state"] == "unknown"

    res = api.patch(f"/api/admin/contributions/{cid}/review/",
                    {"action": "accept", "accept": ["step_free_entrance", "elevator"]}, format="json")
    assert res.status_code == 200, res.content
    s = res.json()["summary"]
    assert {a["feature"] for a in s["applied"]} == {"step_free_entrance", "elevator"}
    assert s["declined"] == ["accessible_toilet"]

    sf = hospital.features.get(feature_type="step_free_entrance")
    assert (sf.value_state, sf.verification_status, sf.source) == ("yes", "unverified", "user_report")
    assert hospital.features.get(feature_type="accessible_toilet").value_state == "unknown"
    assert AccessibilityEvidence.objects.filter(feature=sf, evidence_type="user_report").exists()
    assert BuildingPhoto.objects.get().is_public
    assert AuditLog.objects.filter(action="building.contribution_accept", target_id=cid).exists()

    api.force_authenticate(None)
    body = api.get(f"/api/buildings/{hospital.id}/").json()
    feats = {f["feature_type"]: f for f in body["features"]}
    assert feats["step_free_entrance"]["source_label"] == "User report"
    assert len(body["photos"]) == 1 and "?sig=" in body["photos"][0]["url"]
    assert body["completeness"] == {"recorded": 2, "total": 3, "checked": 0, "last_checked_at": None}


def test_visitor_answer_never_overrides_checked_detail(api, user, moderator, hospital):
    sf = hospital.features.get(feature_type="step_free_entrance")
    sf.value_state, sf.verification_status, sf.source, sf.last_verified_at = "no", "verified", "admin_survey", timezone.now()
    sf.save()
    api.force_authenticate(user)
    cid = contribute(api, hospital, {"step_free_entrance": "yes", "elevator": "yes"}).json()["id"]
    api.force_authenticate(moderator)
    s = api.patch(f"/api/admin/contributions/{cid}/review/", {"action": "accept"}, format="json").json()["summary"]
    assert s["kept_verified"] == ["step_free_entrance"]
    sf.refresh_from_db()
    assert (sf.value_state, sf.verification_status) == ("no", "verified")


def test_reject_needs_reason_and_contributor_sees_it(api, user, moderator, hospital):
    api.force_authenticate(user)
    cid = contribute(api, hospital, {"elevator": "yes"}).json()["id"]
    api.force_authenticate(moderator)
    assert api.patch(f"/api/admin/contributions/{cid}/review/", {"action": "reject"}, format="json").status_code == 409
    api.patch(f"/api/admin/contributions/{cid}/review/", {"action": "reject", "comment": "This looks like a different building."},
              format="json")
    assert api.patch(f"/api/admin/contributions/{cid}/review/", {"action": "accept"}, format="json").status_code == 409
    api.force_authenticate(user)
    mine = api.get("/api/my-contributions/").json()[0]
    assert mine["status"] == "rejected" and mine["review_comment"] == "This looks like a different building."
    assert hospital.features.get(feature_type="elevator").value_state == "unknown"


def test_only_moderators_review(api, user, hospital):
    api.force_authenticate(user)
    cid = contribute(api, hospital, {"elevator": "yes"}).json()["id"]
    assert api.get("/api/admin/contributions/").status_code == 403
    assert api.patch(f"/api/admin/contributions/{cid}/review/", {"action": "accept"}, format="json").status_code == 403


# ------------------------------------------------------------------ on-site survey
def survey(api, b, payload, photos=None):
    data = {"payload": json.dumps(payload)}
    if photos:
        data["photos"] = photos
    return api.post(f"/api/buildings/{b.id}/survey/", data, format="multipart")


def test_survey_marks_details_checked_on_site(api, moderator, hospital):
    api.force_authenticate(moderator)
    res = survey(api, hospital, {
        "note": "Visited 30 Nov with tape measure.",
        "new_entrances": [{"name": "Main entrance — Hospital Road", "lat": -1.28841, "lng": 36.82331, "is_main": True}],
        "items": [
            {"feature_type": "step_free_entrance", "value_state": "yes", "entrance": "new:0"},
            {"feature_type": "entrance_width", "value_state": "yes", "entrance": "new:0", "numeric_value": "110"},
            {"feature_type": "elevator", "value_state": "limited", "text_value": "Lift works weekdays only"},
            {"feature_type": "accessible_toilet", "value_state": "no"},
        ]}, photos=[jpeg_with_gps()])
    assert res.status_code == 201, res.content
    assert res.json() == {"verified": 4, "entrances_added": 1, "photos": 1}

    e = BuildingEntrance.objects.get(building=hospital)
    assert e.is_main and e.source == "admin"
    width = e.features.get(feature_type="entrance_width")
    assert (width.numeric_value, width.unit, width.verification_status) == (110, "cm", "verified")
    lift = hospital.features.get(feature_type="elevator", entrance=None)
    assert lift.verification_status == "verified" and lift.source == "admin_survey" and lift.last_verified_at
    assert lift.reverify_by == (timezone.now() + timedelta(days=365)).date()
    ev = lift.evidence.get(evidence_type="site_visit")
    assert ev.reviewer == moderator and ev.verified_at
    assert BuildingPhoto.objects.get().is_public
    assert AuditLog.objects.get(action="building.survey").changes["verified"] == 4

    body = api.get(f"/api/buildings/{hospital.id}/").json()
    assert body["completeness"]["checked"] == 4 and body["completeness"]["last_checked_at"]
    assert "checked on site" in body["data_notice"]


def test_survey_validation_and_permissions(api, user, moderator, hospital, make_building):
    api.force_authenticate(user)
    assert survey(api, hospital, {"items": [{"feature_type": "elevator", "value_state": "yes"}]}).status_code == 403
    api.force_authenticate(moderator)
    assert survey(api, hospital, {"items": [{"feature_type": "elevator", "value_state": "unknown"}]}).status_code == 400
    assert survey(api, hospital, {"items": [{"feature_type": "entrance_width", "value_state": "yes",
                                             "numeric_value": "5"}]}).status_code == 400
    assert survey(api, hospital, {"new_entrances": [{"name": "Far", "lat": -1.26, "lng": 36.80}]}).status_code == 400
    other = make_building(name="Other")
    foreign = BuildingEntrance.objects.create(building=other, name="x", location=other.location, source="admin")
    res = survey(api, hospital, {"items": [{"feature_type": "ramp", "value_state": "yes", "entrance": str(foreign.id)}]})
    assert res.status_code == 400
    assert not AccessibilityFeature.objects.filter(verification_status="verified").exists()   # nothing half-saved


def test_osm_refresh_keeps_survey_results(api, moderator, hospital):
    from apps.osm_import.service import _sync_features
    from apps.osm_import.transform import FeatureRecord
    from collections import Counter
    api.force_authenticate(moderator)
    survey(api, hospital, {"items": [{"feature_type": "step_free_entrance", "value_state": "no"}]})
    _sync_features(hospital, None, [FeatureRecord("step_free_entrance", "yes", "wheelchair=yes on way/1")], Counter(),
                   fill_unknown=True)
    f = hospital.features.get(feature_type="step_free_entrance", entrance=None)
    assert (f.value_state, f.verification_status) == ("no", "verified")


# ------------------------------------------------------------------ planning + evaluation figures
def test_survey_queue_puts_important_unchecked_buildings_first(api, moderator, hospital, make_building):
    from apps.core.models import CoverageArea
    cbd = CoverageArea.objects.get(slug="nairobi-cbd")
    make_building(name="Corner Cafe", category="other", coverage_area=cbd)
    make_building(name="City Bank", category="bank", coverage_area=cbd)
    make_building(name="[DEMO] X", category="hospital", source="demo", coverage_area=cbd)
    api.force_authenticate(moderator)
    survey(api, hospital, {"items": [{"feature_type": "elevator", "value_state": "yes"}]})
    names = [b["name"] for b in api.get("/api/admin/survey-queue/", {"area": "nairobi-cbd"}).json()["results"]]
    assert names == ["City Bank", "Test General Hospital"]   # unchecked first; cafe and demo excluded


def test_data_quality_figures(api, moderator, user, hospital):
    api.force_authenticate(moderator)
    before = {r["area"]["slug"]: r for r in api.get("/api/admin/data-quality/").json()["areas"]}["nairobi-cbd"]
    assert before["buildings"] == 1 and before["details_known"] == 0 and before["buildings_with_checked_details"] == 0
    survey(api, hospital, {"items": [{"feature_type": "step_free_entrance", "value_state": "yes"}]})
    after = {r["area"]["slug"]: r for r in api.get("/api/admin/data-quality/").json()["areas"]}["nairobi-cbd"]
    assert after["details_known"] == 1 and after["details_checked"] == 1
    assert after["buildings_step_free_known"] == 1 and after["buildings_with_checked_details"] == 1
    api.force_authenticate(user)
    assert api.get("/api/admin/data-quality/").status_code == 403
