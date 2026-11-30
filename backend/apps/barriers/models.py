"""
Barrier reports: Pending → Approved (active until resolved or expired) → Resolved.
Rejected reports are kept for audit. Only approved, non-expired barriers affect routing.
"""

import secrets

from django.contrib.gis.db import models
from django.contrib.postgres.indexes import GistIndex
from django.db.models import Q
from django.utils import timezone

from apps.core.choices import check_in
from apps.core.models import TimeStampedModel


class BarrierCategory(models.TextChoices):
    MISSING_CURB_CUT = "missing_curb_cut", "Missing kerb cut"
    BROKEN_RAMP = "broken_ramp", "Broken ramp"
    STAIRS = "stairs", "Stairs"
    BLOCKED_SIDEWALK = "blocked_sidewalk", "Blocked pavement"
    OPEN_DRAINAGE = "open_drainage", "Open drainage"
    CONSTRUCTION = "construction", "Construction"
    STEEP_SLOPE = "steep_slope", "Steep slope"
    UNEVEN_SURFACE = "uneven_surface", "Uneven surface"
    OTHER = "other", "Other"


# Default avoidance radius (metres) around a point barrier, by category. Moderators can
# change it per report or draw a line/polygon instead. Starting values, to be reviewed
# against real reports — not a claim about every obstacle's size.
DEFAULT_AVOID_BUFFER_M: dict[str, int] = {
    BarrierCategory.MISSING_CURB_CUT: 5,
    BarrierCategory.BROKEN_RAMP: 6,
    BarrierCategory.STAIRS: 8,
    BarrierCategory.BLOCKED_SIDEWALK: 10,
    BarrierCategory.OPEN_DRAINAGE: 6,
    BarrierCategory.CONSTRUCTION: 25,
    BarrierCategory.STEEP_SLOPE: 15,
    BarrierCategory.UNEVEN_SURFACE: 10,
    BarrierCategory.OTHER: 8,
}


class BarrierStatus(models.TextChoices):
    PENDING = "pending", "Pending review"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    RESOLVED = "resolved", "Resolved"


class Permanence(models.TextChoices):
    TEMPORARY = "temporary", "Temporary"
    PERMANENT = "permanent", "Permanent"


def new_reference() -> str:
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O/1/I/L confusion
    return "BR-" + "".join(secrets.choice(alphabet) for _ in range(6))


class BarrierQuerySet(models.QuerySet):
    def active(self, at=None):
        """Approved and not expired: the only barriers routing may use."""
        at = at or timezone.now()
        return self.filter(status=BarrierStatus.APPROVED).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=at))


class BarrierReport(TimeStampedModel):
    reference = models.CharField(max_length=12, unique=True, default=new_reference, editable=False)
    reporter = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="barrier_reports")
    client_submission_id = models.UUIDField(
        help_text="Generated on the device; makes offline re-submission idempotent.")

    category = models.CharField(max_length=20, choices=BarrierCategory.choices)
    description = models.TextField(max_length=2000)
    reported_location = models.PointField(srid=4326)
    affected_geometry = models.GeometryField(
        srid=4326, null=True, blank=True, spatial_index=False,
        help_text="Point, line or polygon set by a moderator. Blank = buffer around the reported point.")
    avoid_buffer_m = models.PositiveSmallIntegerField(default=8)
    permanence = models.CharField(max_length=10, choices=Permanence.choices)
    observed_on = models.DateField()
    expires_at = models.DateTimeField(null=True, blank=True)

    status = models.CharField(max_length=10, choices=BarrierStatus.choices, default=BarrierStatus.PENDING)
    moderator_comment = models.TextField(blank=True)
    moderated_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="moderated_reports")
    moderated_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    possible_duplicate_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="possible_duplicates",
        help_text="An earlier report of the same kind very close by, flagged for the moderator.")

    objects = BarrierQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "created_at"]),
            GistIndex(fields=["reported_location"], name="barrier_reported_loc_gist"),
            GistIndex(fields=["affected_geometry"], condition=Q(status="approved"),
                      name="barrier_active_geom_gist"),
        ]
        constraints = [
            check_in("category", BarrierCategory, "barrier_category_valid"),
            check_in("status", BarrierStatus, "barrier_status_valid"),
            check_in("permanence", Permanence, "barrier_permanence_valid"),
            models.UniqueConstraint(fields=["reporter", "client_submission_id"], name="barrier_idempotent_submit"),
            models.CheckConstraint(condition=Q(avoid_buffer_m__gte=1, avoid_buffer_m__lte=100),
                                   name="barrier_buffer_range"),
            models.CheckConstraint(condition=Q(expires_at__isnull=True) | Q(permanence=Permanence.TEMPORARY),
                                   name="barrier_expiry_only_temporary"),
            models.CheckConstraint(condition=Q(status=BarrierStatus.PENDING) | Q(moderated_at__isnull=False),
                                   name="barrier_moderated_has_time"),
            models.CheckConstraint(condition=~Q(status=BarrierStatus.RESOLVED) | Q(resolved_at__isnull=False),
                                   name="barrier_resolved_has_time"),
        ]

    def save(self, *args, **kwargs):
        if self._state.adding and self.avoid_buffer_m == 8 and self.category in DEFAULT_AVOID_BUFFER_M:
            self.avoid_buffer_m = DEFAULT_AVOID_BUFFER_M[self.category]
        super().save(*args, **kwargs)

    @property
    def is_active(self) -> bool:
        return self.status == BarrierStatus.APPROVED and (self.expires_at is None or self.expires_at > timezone.now())

    def __str__(self) -> str:
        return f"{self.reference} {self.get_category_display()} ({self.status})"


ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"]


class BarrierMedia(TimeStampedModel):
    report = models.ForeignKey(BarrierReport, on_delete=models.CASCADE, related_name="media")
    storage_path = models.CharField(max_length=300, unique=True)
    mime_type = models.CharField(max_length=16)
    size_bytes = models.PositiveIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(mime_type__in=ALLOWED_IMAGE_TYPES), name="media_mime_valid"),
            # Hard ceiling at the DB; the configurable limit (MAX_UPLOAD_MB) is enforced on upload.
            models.CheckConstraint(condition=Q(size_bytes__gt=0, size_bytes__lte=10 * 1024 * 1024),
                                   name="media_size_range"),
            models.UniqueConstraint(fields=["report", "sha256"], name="media_no_duplicate_in_report"),
        ]
        indexes = [models.Index(fields=["sha256"])]


class BarrierStatusChange(TimeStampedModel):
    report = models.ForeignKey(BarrierReport, on_delete=models.CASCADE, related_name="status_history")
    from_status = models.CharField(max_length=10, blank=True)  # blank = created
    to_status = models.CharField(max_length=10, choices=BarrierStatus.choices)
    actor = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    comment = models.TextField(blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [check_in("to_status", BarrierStatus, "status_change_to_valid")]
