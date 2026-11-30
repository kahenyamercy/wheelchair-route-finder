import re
from datetime import timedelta

import pytest
from django.contrib.gis.geos import LineString, Point
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.barriers.models import (DEFAULT_AVOID_BUFFER_M, BarrierCategory, BarrierMedia, BarrierReport,
                                  BarrierStatus, Permanence)

pytestmark = pytest.mark.django_db


def violates(fn):
    with pytest.raises(IntegrityError), transaction.atomic():
        fn()


def approve(report, moderator, **extra):
    report.status = BarrierStatus.APPROVED
    report.moderated_by = moderator
    report.moderated_at = timezone.now()
    for k, v in extra.items():
        setattr(report, k, v)
    report.save()
    return report


def test_reference_is_readable_and_unique(make_report):
    refs = {make_report().reference for _ in range(20)}
    assert len(refs) == 20
    assert all(re.fullmatch(r"BR-[A-HJKMNP-Z2-9]{6}", r) for r in refs)


@pytest.mark.parametrize("category", list(BarrierCategory))
def test_default_buffer_depends_on_category(make_report, category):
    assert make_report(category=category).avoid_buffer_m == DEFAULT_AVOID_BUFFER_M[category]


def test_resubmitting_same_offline_report_is_rejected(make_report, user):
    import uuid
    sid = uuid.uuid4()
    make_report(client_submission_id=sid)
    violates(lambda: make_report(client_submission_id=sid))


def test_expiry_only_for_temporary_barriers(make_report):
    violates(lambda: make_report(permanence=Permanence.PERMANENT, expires_at=timezone.now() + timedelta(days=3)))
    make_report(permanence=Permanence.TEMPORARY, expires_at=timezone.now() + timedelta(days=3))


def test_moderated_status_needs_timestamp(make_report):
    r = make_report()
    r.status = BarrierStatus.APPROVED
    violates(r.save)


def test_resolved_needs_resolved_at(make_report, moderator):
    r = approve(make_report(), moderator)
    r.status = BarrierStatus.RESOLVED
    violates(r.save)


def test_only_approved_unexpired_barriers_are_active(make_report, moderator):
    now = timezone.now()
    pending = make_report()
    rejected = make_report()
    rejected.status, rejected.moderated_at = BarrierStatus.REJECTED, now
    rejected.save()
    active = approve(make_report(), moderator)
    active_temp = approve(make_report(permanence=Permanence.TEMPORARY), moderator,
                          expires_at=now + timedelta(days=2))
    expired = approve(make_report(permanence=Permanence.TEMPORARY), moderator, expires_at=now - timedelta(hours=1))
    resolved = approve(make_report(), moderator, status=BarrierStatus.RESOLVED, resolved_at=now)

    ids = set(BarrierReport.objects.active().values_list("id", flat=True))
    assert ids == {active.id, active_temp.id}
    assert {pending.id, rejected.id, expired.id, resolved.id}.isdisjoint(ids)
    assert active.is_active and not expired.is_active and not pending.is_active


def test_active_barriers_near_a_route_spatial_query(make_report, moderator):
    """The routing service will ask: which active barriers lie within N metres of this path?"""
    route = LineString((36.8200, -1.2880), (36.8260, -1.2880), srid=4326)   # ~670 m east-west
    on_route = approve(make_report(lat=-1.28803, lng=36.8230), moderator)      # ~3 m off the line
    near = approve(make_report(lat=-1.2884, lng=36.8230), moderator)           # ~45 m off
    far = approve(make_report(lat=-1.2950, lng=36.8230), moderator)            # ~780 m off
    line_barrier = approve(make_report(lat=-1.2900, lng=36.8240), moderator,  # geometry crosses route
                           affected_geometry=LineString((36.8240, -1.2890), (36.8240, -1.2870), srid=4326))
    make_report(lat=-1.2880, lng=36.8230)                                    # pending, on route

    from apps.core.spatial import dwithin_m
    hits = BarrierReport.objects.active().filter(
        Q(dwithin_m("affected_geometry", route, 20)) |
        Q(affected_geometry__isnull=True) & Q(dwithin_m("reported_location", route, 20)))
    assert set(hits) == {on_route, line_barrier}
    assert near not in hits and far not in hits


def test_media_constraints(make_report):
    r = make_report()
    ok = dict(report=r, storage_path="barriers/a.jpg", mime_type="image/jpeg", size_bytes=1000,
              width=10, height=10, sha256="a" * 64)
    BarrierMedia.objects.create(**ok)
    violates(lambda: BarrierMedia.objects.create(**{**ok, "storage_path": "b.gif", "mime_type": "image/gif",
                                                     "sha256": "b" * 64}))
    violates(lambda: BarrierMedia.objects.create(**{**ok, "storage_path": "c.jpg", "size_bytes": 20 * 1024 * 1024,
                                                     "sha256": "c" * 64}))
    violates(lambda: BarrierMedia.objects.create(**{**ok, "storage_path": "d.jpg"}))  # same photo twice


def test_reporter_cannot_be_deleted_while_reports_exist(make_report, user):
    make_report()
    from django.db.models import ProtectedError
    with pytest.raises(ProtectedError):
        user.delete()


def test_point_geometry_types_supported(make_report, moderator):
    from django.contrib.gis.geos import Polygon
    poly = Polygon(((36.82, -1.288), (36.821, -1.288), (36.821, -1.287), (36.82, -1.288)), srid=4326)
    r = approve(make_report(), moderator, affected_geometry=poly)
    r.refresh_from_db()
    assert r.affected_geometry.geom_type == "Polygon"
    r.affected_geometry = Point(36.82, -1.288, srid=4326)
    r.save()
    r.refresh_from_db()
    assert r.affected_geometry.geom_type == "Point"
