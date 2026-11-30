import io
import uuid
from datetime import date, timedelta
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.audit.models import AuditLog
from apps.barriers.models import BarrierMedia, BarrierReport, BarrierStatusChange
from apps.barriers.storage import LocalPrivateStorage, StorageError, SupabaseStorage

pytestmark = pytest.mark.django_db
SPOT = {"lat": -1.28801, "lng": 36.8230}   # Nairobi CBD


@pytest.fixture(autouse=True)
def private_media(tmp_path, settings):
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private_media"
    settings.SUPABASE_URL = ""
    settings.SUPABASE_SECRET_KEY = ""
    return settings.PRIVATE_MEDIA_ROOT


def jpeg_with_gps(name="ramp.jpg", size=(64, 48), colour=(200, 80, 40)) -> SimpleUploadedFile:
    img = Image.new("RGB", size, colour)
    exif = Image.Exif()
    exif[0x8825] = {2: (1.0, 17.0, 22.0), 4: (36.0, 49.0, 22.0)}   # GPS IFD
    exif[0x010F] = "PhoneMaker"                                  # camera make
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def form(**extra):
    data = {"client_submission_id": str(uuid.uuid4()), "category": "broken_ramp",
            "description": "Ramp at the side entrance is cracked and has a 10 cm drop.",
            "lat": SPOT["lat"], "lng": SPOT["lng"], "permanence": "permanent",
            "observed_on": date.today().isoformat()}
    data.update(extra)
    return data


def submit(api, **extra):
    return api.post("/api/barriers/", form(**extra), format="multipart")


# ------------------------------------------------------------------ submitting
def test_signed_in_user_submits_report_with_photo(api, user, coverage_areas, private_media):
    api.force_authenticate(user)
    res = submit(api, photos=[jpeg_with_gps()])
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["reference"].startswith("BR-") and body["status"] == "pending"
    assert body["avoid_buffer_m"] == 6           # broken ramp default
    assert len(body["photos"]) == 1 and "?sig=" in body["photos"][0]["url"]
    r = BarrierReport.objects.get(reference=body["reference"])
    assert r.reporter == user
    assert BarrierStatusChange.objects.filter(report=r, to_status="pending").exists()
    assert AuditLog.objects.filter(action="barrier.report", target_id=r.id).exists()

    stored = (private_media / BarrierMedia.objects.get().storage_path).read_bytes()
    with Image.open(io.BytesIO(stored)) as img:
        assert img.getexif() == {}               # GPS + camera metadata stripped


def test_visitors_cannot_report(api, coverage_areas):
    assert submit(api).status_code == 401


def test_resubmitting_same_offline_report_returns_original(api, user, coverage_areas):
    api.force_authenticate(user)
    sid = str(uuid.uuid4())
    first = submit(api, client_submission_id=sid)
    again = submit(api, client_submission_id=sid)
    assert first.status_code == 201 and again.status_code == 200
    assert again.json()["duplicate_submission"] is True
    assert again.json()["reference"] == first.json()["reference"]
    assert BarrierReport.objects.count() == 1


def test_nearby_similar_report_is_flagged_not_blocked(api, user, moderator, coverage_areas):
    api.force_authenticate(user)
    first = submit(api).json()
    api.force_authenticate(moderator)
    second = submit(api, lat=SPOT["lat"] + 0.0001).json()  # ~11 m away, same category
    assert second["possible_duplicate"] == {"reference": first["reference"]}
    other = submit(api, lat=SPOT["lat"] + 0.0001, category="open_drainage").json()
    assert other["possible_duplicate"] is None


@pytest.mark.parametrize("extra,code", [
    ({"lat": -1.3197, "lng": 36.7073}, "outside_coverage"),                         # Karen
    ({"observed_on": (date.today() + timedelta(days=2)).isoformat()}, "validation_error"),
    ({"description": "bad"}, "validation_error"),
    ({"category": "pothole"}, "validation_error"),
])
def test_invalid_reports_rejected(api, user, coverage_areas, extra, code):
    api.force_authenticate(user)
    res = submit(api, **extra)
    assert res.status_code == 400 and res.json()["error"]["code"] == code
    assert BarrierReport.objects.count() == 0


def test_fake_image_is_rejected_by_content(api, user, coverage_areas):
    api.force_authenticate(user)
    fake = SimpleUploadedFile("photo.jpg", b"<?php echo 'hi'; ?>", content_type="image/jpeg")
    res = submit(api, photos=[fake])
    assert res.status_code == 400 and res.json()["error"]["code"] == "invalid_image"
    gif = io.BytesIO()
    Image.new("RGB", (4, 4)).save(gif, "GIF")
    res = submit(api, photos=[SimpleUploadedFile("a.png", gif.getvalue(), content_type="image/png")])
    assert res.status_code == 400 and "JPEG, PNG or WebP" in res.json()["error"]["message"]


def test_photo_limits(api, user, coverage_areas, settings):
    api.force_authenticate(user)
    res = submit(api, photos=[jpeg_with_gps(f"{i}.jpg", colour=(i, i, i)) for i in range(4)])
    assert res.json()["error"]["code"] == "too_many_photos"
    settings.MAX_UPLOAD_MB = 0
    res = submit(api, photos=[jpeg_with_gps()])
    assert res.status_code == 400 and "larger than" in res.json()["error"]["message"]


def test_storage_failure_saves_nothing(api, user, coverage_areas):
    api.force_authenticate(user)
    with mock.patch.object(LocalPrivateStorage, "save", side_effect=StorageError("Photo could not be stored.")):
        res = submit(api, photos=[jpeg_with_gps()])
    assert res.status_code == 503
    assert BarrierReport.objects.count() == 0 and BarrierMedia.objects.count() == 0


# ------------------------------------------------------------------ privacy of photos and reports
def test_photo_links_are_signed_and_expire(api, user, coverage_areas, settings):
    api.force_authenticate(user)
    url = submit(api, photos=[jpeg_with_gps()]).json()["photos"][0]["url"]
    api.force_authenticate(None)
    path = url.split("testserver")[1]
    ok = api.get(path)
    assert ok.status_code == 200 and ok["Content-Type"] == "image/jpeg"
    assert api.get(path.split("?")[0]).status_code == 404
    assert api.get(path[:-3] + "xyz").status_code == 404
    settings.MEDIA_LINK_SECONDS = -1
    assert api.get(path).status_code == 404


def test_pending_reports_hidden_from_public_but_visible_to_owner(api, user, coverage_areas):
    api.force_authenticate(user)
    rid = submit(api).json()["id"]
    assert api.get(f"/api/barriers/{rid}/").json()["status"] == "pending"
    assert len(api.get("/api/my-reports/").json()["results"]) == 1
    api.force_authenticate(None)
    assert api.get(f"/api/barriers/{rid}/").status_code == 404
    assert api.get("/api/barriers/").json() == []


def test_public_barrier_never_reveals_reporter(api, user, moderator, coverage_areas):
    api.force_authenticate(user)
    rid = submit(api).json()["id"]
    api.force_authenticate(moderator)
    api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "approve"}, format="json")
    api.force_authenticate(None)
    body = api.get(f"/api/barriers/{rid}/").json()
    assert "reporter" not in body and user.email not in str(body) and "status" not in body


# ------------------------------------------------------------------ moderation
def test_only_moderators_can_moderate(api, user, coverage_areas):
    api.force_authenticate(user)
    rid = submit(api).json()["id"]
    assert api.get("/api/admin/reports/").status_code == 403
    assert api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "approve"}, format="json").status_code == 403
    assert api.patch(f"/api/admin/barriers/{rid}/resolve/", {}, format="json").status_code == 403


def test_moderation_queue_counts_and_oldest_first(api, user, moderator, coverage_areas):
    api.force_authenticate(user)
    a = submit(api).json()["reference"]
    b = submit(api, category="stairs", lat=SPOT["lat"] + 0.0005).json()["reference"]
    api.force_authenticate(moderator)
    body = api.get("/api/admin/reports/", {"status": "pending"}).json()
    assert [r["reference"] for r in body["results"]] == [a, b]
    assert body["status_counts"]["pending"] == 2
    assert body["results"][0]["reporter"].startswith("User ")      # no email exposed
    assert user.email not in str(body)


def test_reject_needs_reason_and_is_kept_for_audit(api, user, moderator, coverage_areas):
    api.force_authenticate(user)
    rid = submit(api).json()["id"]
    api.force_authenticate(moderator)
    res = api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "reject"}, format="json")
    assert res.status_code == 400 and "reason" in res.json()["error"]["message"]
    res = api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "reject", "comment": "Photo shows a different street."},
                    format="json")
    assert res.json()["status"] == "rejected"
    assert BarrierReport.objects.filter(pk=rid).exists()
    assert AuditLog.objects.filter(action="barrier.reject", target_id=rid).exists()
    api.force_authenticate(user)
    mine = api.get("/api/my-reports/").json()["results"][0]
    assert mine["moderator_comment"] == "Photo shows a different street."
    assert [h["to_status"] for h in mine["history"]] == ["pending", "rejected"]


def test_invalid_transitions_refused(api, user, moderator, coverage_areas):
    api.force_authenticate(user)
    rid = submit(api).json()["id"]
    api.force_authenticate(moderator)
    assert api.patch(f"/api/admin/barriers/{rid}/resolve/", {}, format="json").status_code == 409
    api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "approve"}, format="json")
    assert api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "approve"}, format="json").status_code == 409


def test_moderator_edits_geometry_buffer_and_expiry(api, user, moderator, coverage_areas):
    api.force_authenticate(user)
    rid = submit(api, permanence="temporary", category="construction").json()["id"]
    api.force_authenticate(moderator)
    line = {"type": "LineString", "coordinates": [[36.8228, -1.28801], [36.8232, -1.28801]]}
    expires = (timezone.now() + timedelta(days=14)).isoformat()
    res = api.patch(f"/api/admin/barriers/{rid}/moderate/",
                    {"action": "approve", "affected_geometry": line, "avoid_buffer_m": 4, "expires_at": expires},
                    format="json")
    assert res.status_code == 200, res.content
    body = res.json()
    assert body["geometry"]["type"] == "LineString" and body["avoid_buffer_m"] == 4 and body["expires_at"]
    entry = AuditLog.objects.get(action="barrier.approve", target_id=rid)
    assert entry.changes["status"] == ["pending", "approved"] and entry.changes["avoid_buffer_m"] == [25, 4]

    far = {"type": "Point", "coordinates": [36.80, -1.26]}
    bad = api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "update", "affected_geometry": far}, format="json")
    assert bad.status_code == 400 and "within 300 m" in bad.json()["error"]["message"]
    nonsense = api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "update", "affected_geometry": {"type": "Nope"}},
                         format="json")
    assert nonsense.status_code == 400


def test_expiry_only_for_temporary(api, user, moderator, coverage_areas):
    api.force_authenticate(user)
    rid = submit(api).json()["id"]  # permanent
    api.force_authenticate(moderator)
    res = api.patch(f"/api/admin/barriers/{rid}/moderate/",
                    {"action": "approve", "expires_at": (timezone.now() + timedelta(days=1)).isoformat()}, format="json")
    assert res.status_code == 400 and "temporary" in res.json()["error"]["message"]


# ------------------------------------------------------------------ spec end-to-end 6 → 10
def test_report_approve_route_resolve_lifecycle(api, user, moderator, coverage_areas):
    from apps.routing.tests.test_routing import ORIGIN, DEST, FakeORS
    fake = FakeORS()

    def route():
        with mock.patch("apps.routing.service.ORSClient", return_value=fake):
            return api.post("/api/routes/", {"origin": ORIGIN, "destination": DEST}, format="json").json()

    api.force_authenticate(user)                                    # 6. user submits a report
    rid = submit(api, lat=-1.2884, lng=36.8230).json()["id"]
    assert "avoid_polygons" not in fake.calls and route()["barriers"]["considered"] == 0   # pending: ignored

    api.force_authenticate(moderator)                               # 7. moderator approves
    api.patch(f"/api/admin/barriers/{rid}/moderate/", {"action": "approve", "comment": "Checked photo"}, format="json")
    body = route()                                                  # 8. routing now avoids it
    assert "avoid_polygons" in fake.calls[-1][1]["options"]
    assert body["barriers"]["considered"] == 1
    api.force_authenticate(None)
    assert len(api.get("/api/barriers/").json()) == 1               # visible publicly once approved

    api.force_authenticate(moderator)                               # 9. moderator resolves
    res = api.patch(f"/api/admin/barriers/{rid}/resolve/", {"comment": "Ramp repaired"}, format="json")
    assert res.json()["status"] == "resolved"
    route()                                                         # 10. no longer avoided
    assert "avoid_polygons" not in fake.calls[-1][1]["options"]
    assert [h["to_status"] for h in res.json()["history"]] == ["pending", "approved", "resolved"]
    assert AuditLog.objects.filter(target_id=rid).count() == 3


# ------------------------------------------------------------------ Supabase adapter
def test_supabase_uses_secret_key_in_apikey_header_only():
    session = mock.Mock()
    session.post.return_value = mock.Mock(status_code=200, json=lambda: {"signedURL": "/object/sign/b/k?token=t"})
    s = SupabaseStorage("https://abc.supabase.co", "sb_secret_xyz", "barrier-media", session=session)
    s.save("reports/1/a.jpg", b"data", "image/jpeg")
    url, = session.post.call_args_list[0].args
    headers = session.post.call_args_list[0].kwargs["headers"]
    assert url == "https://abc.supabase.co/storage/v1/object/barrier-media/reports/1/a.jpg"
    assert headers["apikey"] == "sb_secret_xyz" and "Authorization" not in headers
    assert s.signed_url("reports/1/a.jpg") == "https://abc.supabase.co/storage/v1/object/sign/b/k?token=t"


def test_supabase_legacy_key_also_sent_as_bearer():
    s = SupabaseStorage("https://abc.supabase.co", "eyJlegacy", "b", session=mock.Mock())
    assert s.headers == {"apikey": "eyJlegacy", "Authorization": "Bearer eyJlegacy"}


def test_supabase_failure_raises_storage_error():
    session = mock.Mock()
    session.post.return_value = mock.Mock(status_code=403, text="denied")
    with pytest.raises(StorageError):
        SupabaseStorage("https://abc.supabase.co", "sb_secret_x", "b", session=session).save("k", b"d", "image/png")
