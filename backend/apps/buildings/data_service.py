"""
Collecting real accessibility data.

- Visitor contributions: answers are held for review; accepted answers become
  "Reported by a visitor" (unverified). They never replace a detail checked on site.
- On-site surveys (moderators/admins): details become "Checked on site" with the date, the
  surveyor as reviewer, and a re-check date one year later.
Every change is one transaction with an audit entry.
"""

import uuid
from datetime import timedelta

from django.db import transaction
from django.db.models import Count, IntegerField, Q, Value, When, Case
from django.utils import timezone

from apps.audit.models import record as audit
from apps.barriers.storage import get_storage
from apps.core.choices import DataSource, TriState, VerificationStatus
from apps.core.models import CoverageArea

from .models import (AccessibilityContribution, AccessibilityEvidence, AccessibilityFeature, Building,
                     BuildingCategory, BuildingEntrance, BuildingPhoto, ContributionAnswer, ContributionStatus,
                     EvidenceType)

REVERIFY_AFTER_DAYS = 365
PRIORITY_CATEGORIES = [BuildingCategory.HOSPITAL, BuildingCategory.GOVERNMENT, BuildingCategory.UNIVERSITY,
                       BuildingCategory.BANK, BuildingCategory.SHOPPING, BuildingCategory.TRANSPORT,
                       BuildingCategory.LIBRARY, BuildingCategory.SCHOOL]


class DataError(Exception):
    """Not allowed; message is safe to show."""


def _save_photos(building, images, user, *, entrance=None, contribution=None, is_public=False, stored=None):
    storage = get_storage()
    for img in images:
        key = f"buildings/{building.id}/{uuid.uuid4().hex}.{img.extension}"
        storage.save(key, img.data, img.mime_type)
        if stored is not None:
            stored.append(key)
        BuildingPhoto.objects.create(building=building, entrance=entrance, contribution=contribution,
                                     uploaded_by=user, storage_path=key, mime_type=img.mime_type,
                                     size_bytes=len(img.data), width=img.width, height=img.height,
                                     sha256=img.sha256, is_public=is_public)


def _atomic_with_photo_cleanup(fn):
    """Run fn(stored) in a transaction; delete stored photo files if anything fails."""
    stored: list[str] = []
    try:
        with transaction.atomic():
            return fn(stored)
    except Exception:
        storage = get_storage()
        for key in stored:
            storage.delete(key)
        raise


# --------------------------------------------------------------------------- visitor contributions
def create_contribution(user, building, entrance, answers: dict[str, str], note: str, visited_on, images,
                        request=None) -> AccessibilityContribution:
    if not answers:
        raise DataError("Answer at least one question.")
    open_one = AccessibilityContribution.objects.filter(contributor=user, building=building, entrance=entrance,
                                                        status=ContributionStatus.PENDING).exists()
    if open_one:
        raise DataError("You already have answers for this place waiting for review. Thank you — please wait "
                        "until they have been checked.")

    def work(stored):
        c = AccessibilityContribution.objects.create(building=building, entrance=entrance, contributor=user,
                                                     visited_on=visited_on, note=note)
        ContributionAnswer.objects.bulk_create(
            [ContributionAnswer(contribution=c, feature_type=t, value_state=v) for t, v in answers.items()])
        _save_photos(building, images, user, entrance=entrance, contribution=c, stored=stored)
        audit(user, "building.contribute", c, {"building": str(building.id), "answers": answers}, request)
        return c

    return _atomic_with_photo_cleanup(work)


def _protected(feature: AccessibilityFeature) -> bool:
    return feature.verification_status == VerificationStatus.VERIFIED


@transaction.atomic
def review_contribution(contribution_id, reviewer, action: str, comment: str = "", accept_types=None,
                        request=None) -> dict:
    c = AccessibilityContribution.objects.select_for_update().get(pk=contribution_id)
    if c.status != ContributionStatus.PENDING:
        raise DataError("This contribution has already been reviewed.")
    summary = {"applied": [], "kept_verified": [], "declined": []}

    if action == "reject":
        if not comment.strip():
            raise DataError("Please give the contributor a reason.")
        c.answers.update(accepted=False)
        c.status = ContributionStatus.REJECTED
    elif action == "accept":
        for a in c.answers.all():
            if accept_types is not None and a.feature_type not in accept_types:
                a.accepted = False
                summary["declined"].append(a.feature_type)
                a.save()
                continue
            feature, _ = AccessibilityFeature.objects.get_or_create(
                building=c.building, entrance=c.entrance, feature_type=a.feature_type,
                defaults={"source": DataSource.USER_REPORT, "verification_status": VerificationStatus.UNKNOWN})
            if _protected(feature):
                a.accepted = False
                summary["kept_verified"].append(a.feature_type)
                a.save()
                continue
            before = feature.value_state
            feature.value_state = a.value_state
            feature.verification_status = VerificationStatus.UNVERIFIED
            feature.source = DataSource.USER_REPORT
            feature.numeric_value, feature.unit = None, ""
            feature.save()
            AccessibilityEvidence.objects.create(
                feature=feature, evidence_type=EvidenceType.USER_REPORT, source=DataSource.USER_REPORT,
                source_reference=f"Visitor contribution {c.id} (visited {c.visited_on})", notes=c.note[:1000])
            a.accepted = True
            a.save()
            summary["applied"].append({"feature": a.feature_type, "from": before, "to": a.value_state})
        if not summary["applied"]:
            raise DataError("Nothing to accept: choose at least one answer that isn't already checked on site.")
        c.photos.update(is_public=True)
        c.status = ContributionStatus.ACCEPTED
    else:
        raise DataError("Unknown action.")

    c.reviewer, c.reviewed_at, c.review_comment = reviewer, timezone.now(), comment.strip()
    c.save()
    audit(reviewer, f"building.contribution_{action}", c, summary, request)
    return summary


# --------------------------------------------------------------------------- on-site survey
def record_survey(surveyor, building: Building, items: list[dict], new_entrances: list[dict], note: str, images,
                  request=None) -> dict:
    """items: {feature_type, entrance (id | "new:<index>" | None), value_state, numeric_value?, unit?, text_value?}"""
    if not items and not new_entrances:
        raise DataError("Record at least one detail.")
    now = timezone.now()
    reverify = (now + timedelta(days=REVERIFY_AFTER_DAYS)).date()

    def work(stored):
        created_entrances = []
        for e in new_entrances:
            is_main = bool(e.get("is_main")) and not building.entrances.filter(is_main=True).exists()
            created_entrances.append(BuildingEntrance.objects.create(
                building=building, name=e["name"], location=e["location"], is_main=is_main, source=DataSource.ADMIN))
        existing = {str(x.id): x for x in building.entrances.all()}
        changes = []
        for it in items:
            ref = it.get("entrance")
            if ref is None:
                entrance = None
            elif str(ref).startswith("new:"):
                idx = int(str(ref)[4:])
                if idx >= len(created_entrances):
                    raise DataError("An answer refers to an entrance that wasn't added.")
                entrance = created_entrances[idx]
            elif str(ref) in existing:
                entrance = existing[str(ref)]
            else:
                raise DataError("An answer refers to an entrance of another building.")
            feature, _ = AccessibilityFeature.objects.get_or_create(
                building=building, entrance=entrance, feature_type=it["feature_type"],
                defaults={"source": DataSource.ADMIN_SURVEY})
            before = (feature.value_state, feature.verification_status)
            feature.value_state = it["value_state"]
            feature.numeric_value = it.get("numeric_value")
            feature.unit = it.get("unit") or ""
            feature.text_value = it.get("text_value") or ""
            feature.verification_status = VerificationStatus.VERIFIED
            feature.source = DataSource.ADMIN_SURVEY
            feature.last_verified_at = now
            feature.reverify_by = reverify
            feature.save()
            AccessibilityEvidence.objects.create(
                feature=feature, evidence_type=EvidenceType.SITE_VISIT, source=DataSource.ADMIN_SURVEY,
                reviewer=surveyor, verified_at=now, expires_at=reverify, notes=note[:1000],
                source_reference=f"On-site survey by {surveyor.display_name or 'moderator'}")
            changes.append({"feature": it["feature_type"], "entrance": str(entrance.id) if entrance else None,
                            "from": list(before), "to": it["value_state"]})
        _save_photos(building, images, surveyor, is_public=True, stored=stored)
        summary = {"verified": len(changes), "entrances_added": len(created_entrances), "photos": len(images)}
        audit(surveyor, "building.survey", building, {**summary, "changes": changes}, request)
        return summary

    return _atomic_with_photo_cleanup(work)


# --------------------------------------------------------------------------- planning + evaluation
def survey_queue(area_slug=None, category=None, q=None):
    """Important public buildings with the least checked information first."""
    bl = Q(features__entrance__isnull=True)
    priority = Case(*[When(category=c, then=Value(i)) for i, c in enumerate(PRIORITY_CATEGORIES)],
                    default=Value(len(PRIORITY_CATEGORIES)), output_field=IntegerField())
    qs = Building.objects.filter(is_archived=False).exclude(source=DataSource.DEMO)
    if area_slug:
        qs = qs.filter(coverage_area__slug=area_slug)
    if category:
        qs = qs.filter(category=category)
    else:
        qs = qs.filter(category__in=PRIORITY_CATEGORIES)
    if q:
        qs = qs.filter(name__icontains=q)
    return (qs.select_related("coverage_area")
            .annotate(n_verified=Count("features", filter=Q(features__verification_status=VerificationStatus.VERIFIED)),
                      n_known=Count("features", filter=bl & ~Q(features__value_state=TriState.UNKNOWN)),
                      priority=priority)
            .order_by("n_verified", "priority", "n_known", "name"))


def data_quality() -> list[dict]:
    """Per-area completeness figures (for the evaluation: before/after surveys)."""
    rows = []
    for area in CoverageArea.objects.filter(is_active=True):
        b = Building.objects.filter(coverage_area=area, is_archived=False).exclude(source=DataSource.DEMO)
        total = b.count()
        feats = AccessibilityFeature.objects.filter(building__in=b, entrance__isnull=True)
        f_total = feats.count()
        rows.append({
            "area": {"slug": area.slug, "name": area.name},
            "buildings": total,
            # One filter() call so all conditions apply to the same feature row.
            "buildings_step_free_known": b.filter(
                features__entrance__isnull=True, features__feature_type="step_free_entrance",
                features__value_state__in=[TriState.YES, TriState.NO, TriState.LIMITED]).distinct().count(),
            "buildings_with_checked_details": b.filter(features__verification_status=VerificationStatus.VERIFIED)
                                               .distinct().count(),
            "details_total": f_total,
            "details_known": feats.exclude(value_state=TriState.UNKNOWN).count(),
            "details_checked": feats.filter(verification_status=VerificationStatus.VERIFIED).count(),
            "contributions_pending": AccessibilityContribution.objects.filter(
                building__in=b, status=ContributionStatus.PENDING).count(),
        })
    return rows
