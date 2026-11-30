"""
Barrier report lifecycle: Pending → Approved (active until resolved or expired) → Resolved.
Rejected reports are kept for audit. Every change writes a status-history row and an audit
entry in the same database transaction.
"""

import uuid
from datetime import timedelta

from django.contrib.gis.geos import GEOSGeometry
from django.db import transaction
from django.utils import timezone

from apps.audit.models import record as audit
from apps.core.models import CoverageArea
from apps.core.spatial import distance_m, dwithin_m

from .images import CleanImage
from .models import DEFAULT_AVOID_BUFFER_M, BarrierMedia, BarrierReport, BarrierStatus, BarrierStatusChange, Permanence
from .storage import StorageError, get_storage

DUPLICATE_RADIUS_M = 25
DUPLICATE_WINDOW_DAYS = 30
COVERAGE_MARGIN_M = 500
GEOMETRY_MAX_DISTANCE_M = 300


class LifecycleError(Exception):
    """A requested change is not allowed. The message is safe to show."""


class TransitionError(LifecycleError):
    """The report's current status doesn't allow this action (HTTP 409)."""


def inside_coverage(point) -> bool:
    return CoverageArea.objects.filter(is_active=True).filter(dwithin_m("boundary", point, COVERAGE_MARGIN_M)).exists()


def find_duplicate(category, point) -> BarrierReport | None:
    since = timezone.now() - timedelta(days=DUPLICATE_WINDOW_DAYS)
    return (BarrierReport.objects.filter(category=category, created_at__gte=since,
                                         status__in=[BarrierStatus.PENDING, BarrierStatus.APPROVED])
            .filter(dwithin_m("reported_location", point, DUPLICATE_RADIUS_M))
            .annotate(d=distance_m("reported_location", point)).order_by("d").first())


def create_report(user, data: dict, images: list[CleanImage], request=None) -> tuple[BarrierReport, bool]:
    """Returns (report, created). Re-sending the same client_submission_id returns the original."""
    existing = BarrierReport.objects.filter(reporter=user, client_submission_id=data["client_submission_id"]).first()
    if existing:
        return existing, False

    storage = get_storage()
    stored: list[str] = []
    try:
        with transaction.atomic():
            report = BarrierReport.objects.create(
                reporter=user, client_submission_id=data["client_submission_id"], category=data["category"],
                description=data["description"], reported_location=data["location"],
                permanence=data["permanence"], observed_on=data["observed_on"],
                possible_duplicate_of=find_duplicate(data["category"], data["location"]))
            for img in images:
                key = f"reports/{report.id}/{uuid.uuid4().hex}.{img.extension}"
                if BarrierMedia.objects.filter(report=report, sha256=img.sha256).exists():
                    continue  # the same photo attached twice
                storage.save(key, img.data, img.mime_type)
                stored.append(key)
                BarrierMedia.objects.create(report=report, storage_path=key, mime_type=img.mime_type,
                                            size_bytes=len(img.data), width=img.width, height=img.height,
                                            sha256=img.sha256)
            BarrierStatusChange.objects.create(report=report, to_status=BarrierStatus.PENDING, actor=user,
                                               comment="Report submitted")
            audit(user, "barrier.report", report, {"category": report.category, "photos": len(stored)}, request)
    except Exception:
        for key in stored:  # don't leave orphaned photos if the database part failed
            storage.delete(key)
        raise
    return report, True


def _parse_geometry(geojson: dict | None, report: BarrierReport):
    if geojson is None:
        return None
    try:
        import json
        geom = GEOSGeometry(json.dumps(geojson), srid=4326)
    except Exception as exc:  # noqa: BLE001 — any parse failure is a user error here
        raise LifecycleError("The drawn area is not valid GeoJSON.") from exc
    if geom.geom_type not in ("Point", "LineString", "Polygon"):
        raise LifecycleError("Draw a point, a line or an area.")
    if not geom.valid:
        raise LifecycleError(f"The drawn shape is invalid ({geom.valid_reason}).")
    near = BarrierReport.objects.filter(pk=report.pk).filter(
        dwithin_m("reported_location", geom, GEOMETRY_MAX_DISTANCE_M)).exists()
    if not near:
        raise LifecycleError(f"The drawn shape must be within {GEOMETRY_MAX_DISTANCE_M} m of the reported spot.")
    return geom


def _apply_edits(report: BarrierReport, edits: dict, changes: dict):
    if "permanence" in edits and edits["permanence"] != report.permanence:
        changes["permanence"] = [report.permanence, edits["permanence"]]
        report.permanence = edits["permanence"]
    if "avoid_buffer_m" in edits and edits["avoid_buffer_m"] != report.avoid_buffer_m:
        changes["avoid_buffer_m"] = [report.avoid_buffer_m, edits["avoid_buffer_m"]]
        report.avoid_buffer_m = edits["avoid_buffer_m"]
    if "affected_geometry" in edits:
        geom = _parse_geometry(edits["affected_geometry"], report)
        changes["affected_geometry"] = [report.affected_geometry.geom_type if report.affected_geometry else None,
                                        geom.geom_type if geom else None]
        report.affected_geometry = geom
    if "expires_at" in edits:
        exp = edits["expires_at"]
        if exp is not None and report.permanence != Permanence.TEMPORARY:
            raise LifecycleError("Only temporary barriers can have an expiry date.")
        if exp is not None and exp <= timezone.now():
            raise LifecycleError("The expiry date must be in the future.")
        changes["expires_at"] = [report.expires_at.isoformat() if report.expires_at else None,
                                 exp.isoformat() if exp else None]
        report.expires_at = exp
    if report.permanence == Permanence.PERMANENT and report.expires_at:
        report.expires_at = None


@transaction.atomic
def moderate(report_id, moderator, action: str, comment: str = "", edits: dict | None = None,
             request=None) -> BarrierReport:
    report = BarrierReport.objects.select_for_update().get(pk=report_id)
    edits = edits or {}
    old_status = report.status
    changes: dict = {}

    if action == "approve":
        if report.status != BarrierStatus.PENDING:
            raise TransitionError("Only pending reports can be approved.")
        _apply_edits(report, edits, changes)
        report.status = BarrierStatus.APPROVED
    elif action == "reject":
        if report.status != BarrierStatus.PENDING:
            raise TransitionError("Only pending reports can be rejected.")
        if not comment.strip():
            raise LifecycleError("Please give the reporter a reason for rejecting.")
        report.status = BarrierStatus.REJECTED
    elif action == "update":
        if report.status != BarrierStatus.APPROVED:
            raise TransitionError("Only approved reports can be edited.")
        _apply_edits(report, edits, changes)
        if not changes:
            raise LifecycleError("Nothing was changed.")
    else:
        raise LifecycleError("Unknown action.")

    report.moderator_comment = comment.strip() or report.moderator_comment
    report.moderated_by, report.moderated_at = moderator, timezone.now()
    report.save()
    if report.status != old_status or action == "update":
        BarrierStatusChange.objects.create(report=report, from_status=old_status, to_status=report.status,
                                           actor=moderator, comment=comment.strip() or (
                                               "Details edited" if action == "update" else ""))
    if old_status != report.status:
        changes["status"] = [old_status, report.status]
    audit(moderator, f"barrier.{action}", report, changes, request)
    return report


@transaction.atomic
def resolve(report_id, moderator, comment: str = "", request=None) -> BarrierReport:
    report = BarrierReport.objects.select_for_update().get(pk=report_id)
    if report.status != BarrierStatus.APPROVED:
        raise TransitionError("Only approved barriers can be marked resolved.")
    report.status, report.resolved_at = BarrierStatus.RESOLVED, timezone.now()
    report.moderated_by, report.moderated_at = moderator, timezone.now()
    if comment.strip():
        report.moderator_comment = comment.strip()
    report.save()
    BarrierStatusChange.objects.create(report=report, from_status=BarrierStatus.APPROVED,
                                       to_status=BarrierStatus.RESOLVED, actor=moderator,
                                       comment=comment.strip() or "Marked resolved")
    audit(moderator, "barrier.resolve", report, {"status": ["approved", "resolved"]}, request)
    return report


def default_buffer(category: str) -> int:
    return DEFAULT_AVOID_BUFFER_M.get(category, 8)


__all__ = ["create_report", "moderate", "resolve", "LifecycleError", "TransitionError", "StorageError", "inside_coverage"]
