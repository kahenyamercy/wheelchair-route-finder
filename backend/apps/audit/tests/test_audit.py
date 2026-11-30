import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from apps.audit.models import AuditLog, record

pytestmark = pytest.mark.django_db


def test_record_captures_actor_target_and_hashed_ip(moderator, make_report):
    report = make_report()
    req = RequestFactory().post("/", REMOTE_ADDR="196.201.214.10")
    entry = record(moderator, "barrier.approve", report, {"status": ["pending", "approved"]}, request=req)
    entry.refresh_from_db()
    assert entry.actor == moderator
    assert entry.target_type == "barriers.barrierreport" and entry.target_id == report.id
    assert entry.changes == {"status": ["pending", "approved"]}
    assert len(entry.ip_hash) == 64 and "196.201" not in entry.ip_hash


def test_anonymous_actor_stored_as_null():
    entry = record(AnonymousUser(), "auth.failed_login")
    assert entry.actor is None and entry.target_id is None


def test_audit_entries_are_append_only(moderator):
    entry = record(moderator, "building.update")
    entry.action = "tampered"
    with pytest.raises(PermissionError):
        entry.save()
    with pytest.raises(PermissionError):
        entry.delete()
    assert AuditLog.objects.get(pk=entry.pk).action == "building.update"
