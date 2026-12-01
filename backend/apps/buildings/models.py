"""
Buildings and their accessibility records.

Accessibility is stored per feature (and optionally per entrance), each with its own value,
verification status and source. There is deliberately no single "building is accessible"
flag that could hide the differences between features.
"""

from django.contrib.gis.db import models
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.core.validators import URLValidator
from django.db.models import Q

from apps.core.choices import DataSource, TriState, VerificationStatus, check_in
from apps.core.models import CoverageArea, TimeStampedModel


class BuildingCategory(models.TextChoices):
    GOVERNMENT = "government", "Government office"
    HOSPITAL = "hospital", "Hospital or clinic"
    UNIVERSITY = "university", "University or college"
    SCHOOL = "school", "School"
    SHOPPING = "shopping", "Shopping centre or market"
    TRANSPORT = "transport", "Transport (station, stage)"
    BANK = "bank", "Bank"
    WORSHIP = "worship", "Place of worship"
    HOTEL = "hotel", "Hotel"
    OFFICE = "office", "Office building"
    LIBRARY = "library", "Library or museum"
    FOOD = "food", "Restaurant or café"
    SHOP = "shop", "Shop"
    TOILETS = "toilets", "Public toilet"
    OTHER = "other", "Other"


BUILDING_SOURCES = [DataSource.OSM, DataSource.ADMIN, DataSource.DEMO]


class Building(TimeStampedModel):
    name = models.CharField(max_length=200)
    category = models.CharField(max_length=16, choices=BuildingCategory.choices, default=BuildingCategory.OTHER)
    location = models.PointField(srid=4326)
    footprint = models.MultiPolygonField(srid=4326, null=True, blank=True)
    address = models.CharField(max_length=255, blank=True)
    description = models.TextField(blank=True)
    website = models.CharField(max_length=300, blank=True, validators=[URLValidator(schemes=["http", "https"])])
    phone = models.CharField(max_length=40, blank=True)
    coverage_area = models.ForeignKey(CoverageArea, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="buildings")

    source = models.CharField(max_length=16, choices=[(s.value, s.label) for s in BUILDING_SOURCES])
    osm_type = models.CharField(max_length=8, blank=True)  # node / way / relation
    osm_id = models.BigIntegerField(null=True, blank=True)
    osm_tags = models.JSONField(default=dict, blank=True, help_text="Raw OSM tags (external metadata only).")
    last_import_run = models.ForeignKey("osm_import.OsmImportRun", null=True, blank=True,
                                        on_delete=models.SET_NULL, related_name="buildings")
    admin_locked_fields = models.JSONField(
        default=list, blank=True,
        help_text="Field names an admin corrected; OSM refreshes must not overwrite them.")
    is_archived = models.BooleanField(default=False)

    search_vector = models.GeneratedField(
        expression=SearchVector("name", weight="A", config="simple")
        + SearchVector("address", weight="B", config="simple"),
        output_field=SearchVectorField(),
        db_persist=True,
    )

    class Meta:
        ordering = ["name"]
        indexes = [
            GinIndex(fields=["search_vector"], name="building_search_gin"),
            models.Index(fields=["category"]),
            models.Index(fields=["is_archived"]),
        ]
        constraints = [
            check_in("category", BuildingCategory, "building_category_valid"),
            models.CheckConstraint(condition=Q(source__in=[s.value for s in BUILDING_SOURCES]),
                                   name="building_source_valid"),
            models.UniqueConstraint(fields=["osm_type", "osm_id"], condition=Q(osm_id__isnull=False),
                                    name="building_osm_unique"),
            # An OSM-sourced building must carry its OSM identity.
            models.CheckConstraint(condition=~Q(source=DataSource.OSM) | Q(osm_id__isnull=False),
                                   name="building_osm_source_has_id"),
        ]

    def __str__(self) -> str:
        return self.name


class BuildingEntrance(TimeStampedModel):
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="entrances")
    name = models.CharField(max_length=120, help_text="e.g. 'Main entrance — Harambee Avenue'")
    location = models.PointField(srid=4326)
    is_main = models.BooleanField(default=False)
    source = models.CharField(max_length=16, choices=[(s.value, s.label) for s in BUILDING_SOURCES])
    osm_id = models.BigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["-is_main", "name"]
        constraints = [
            models.UniqueConstraint(fields=["building"], condition=Q(is_main=True), name="one_main_entrance"),
            models.CheckConstraint(condition=Q(source__in=[s.value for s in BUILDING_SOURCES]),
                                   name="entrance_source_valid"),
        ]

    def __str__(self) -> str:
        return f"{self.building}: {self.name}"


class FeatureType(models.TextChoices):
    STEP_FREE_ENTRANCE = "step_free_entrance", "Step-free entrance"
    ALTERNATIVE_ENTRANCE = "alternative_entrance", "Alternative accessible entrance"
    RAMP = "ramp", "Ramp"
    RAMP_CONDITION = "ramp_condition", "Ramp condition"
    ELEVATOR = "elevator", "Lift / elevator"
    ENTRANCE_WIDTH = "entrance_width", "Entrance width"
    DOOR_TYPE = "door_type", "Door accessibility"
    INTERNAL_PATHWAYS = "internal_pathways", "Internal pathways"
    ACCESSIBLE_TOILET = "accessible_toilet", "Accessible washroom"
    ACCESSIBLE_SEATING = "accessible_seating", "Accessible seating"
    ACCESSIBLE_PARKING = "accessible_parking", "Accessible parking"
    OTHER = "other", "Other facility"


FEATURE_SOURCES = [DataSource.OSM, DataSource.ADMIN_SURVEY, DataSource.USER_REPORT,
                   DataSource.BUILDING_OWNER, DataSource.DEMO]


class AccessibilityFeature(TimeStampedModel):
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="features")
    entrance = models.ForeignKey(BuildingEntrance, null=True, blank=True, on_delete=models.CASCADE,
                                 related_name="features", help_text="Blank = applies to the whole building.")
    feature_type = models.CharField(max_length=24, choices=FeatureType.choices)
    value_state = models.CharField(max_length=8, choices=TriState.choices, default=TriState.UNKNOWN)
    numeric_value = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    unit = models.CharField(max_length=8, blank=True, help_text="e.g. cm, %")
    text_value = models.CharField(max_length=200, blank=True, help_text="e.g. 'automatic sliding door'")
    verification_status = models.CharField(max_length=10, choices=VerificationStatus.choices,
                                           default=VerificationStatus.UNVERIFIED)
    source = models.CharField(max_length=16, choices=[(s.value, s.label) for s in FEATURE_SOURCES])
    last_verified_at = models.DateTimeField(null=True, blank=True)
    reverify_by = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["feature_type"]
        constraints = [
            check_in("feature_type", FeatureType, "feature_type_valid"),
            check_in("value_state", TriState, "feature_value_state_valid"),
            check_in("verification_status", VerificationStatus, "feature_verification_valid"),
            models.CheckConstraint(condition=Q(source__in=[s.value for s in FEATURE_SOURCES]),
                                   name="feature_source_valid"),
            # Verified means someone verified it at a known time.
            models.CheckConstraint(
                condition=~Q(verification_status=VerificationStatus.VERIFIED) | Q(last_verified_at__isnull=False),
                name="feature_verified_has_date"),
            # Imported or demo data is never verified on its own.
            models.CheckConstraint(
                condition=~Q(verification_status=VerificationStatus.VERIFIED)
                | ~Q(source__in=[DataSource.OSM, DataSource.DEMO]),
                name="feature_osm_demo_not_verified"),
            # "unknown" value with "verified" status is contradictory.
            models.CheckConstraint(
                condition=~(Q(value_state=TriState.UNKNOWN) & Q(verification_status=VerificationStatus.VERIFIED)),
                name="feature_unknown_not_verified"),
            models.UniqueConstraint(fields=["building", "feature_type"], condition=Q(entrance__isnull=True),
                                    name="feature_unique_building_level"),
            models.UniqueConstraint(fields=["building", "entrance", "feature_type"],
                                    condition=Q(entrance__isnull=False), name="feature_unique_entrance_level"),
        ]

    def __str__(self) -> str:
        return f"{self.building} — {self.get_feature_type_display()}: {self.value_state}"


class EvidenceType(models.TextChoices):
    SITE_VISIT = "site_visit", "Site visit"
    PHOTO = "photo", "Photograph"
    DOCUMENT = "document", "Document"
    OSM_TAG = "osm_tag", "OpenStreetMap tag"
    USER_REPORT = "user_report", "User report"


class AccessibilityEvidence(TimeStampedModel):
    feature = models.ForeignKey(AccessibilityFeature, on_delete=models.CASCADE, related_name="evidence")
    evidence_type = models.CharField(max_length=12, choices=EvidenceType.choices)
    source = models.CharField(max_length=16, choices=[(s.value, s.label) for s in FEATURE_SOURCES])
    source_reference = models.CharField(max_length=255, blank=True, help_text="e.g. 'wheelchair=yes on way/123'")
    reviewer = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="reviewed_evidence")
    verified_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateField(null=True, blank=True)
    media_path = models.CharField(max_length=300, blank=True, help_text="Storage key, never a public URL.")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            check_in("evidence_type", EvidenceType, "evidence_type_valid"),
            models.CheckConstraint(condition=Q(source__in=[s.value for s in FEATURE_SOURCES]),
                                   name="evidence_source_valid"),
            models.CheckConstraint(condition=Q(verified_at__isnull=True) | Q(reviewer__isnull=False),
                                   name="evidence_verified_has_reviewer"),
        ]


class SavedPlace(TimeStampedModel):
    user = models.ForeignKey("accounts.User", on_delete=models.CASCADE, related_name="saved_places")
    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="+")
    label = models.CharField(max_length=60, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "building"], name="saved_place_unique")]


# --------------------------------------------------------------------------- photos
class BuildingPhoto(TimeStampedModel):
    """Photo of a building or entrance. Private file; shown publicly only when `is_public`."""

    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="photos")
    entrance = models.ForeignKey(BuildingEntrance, null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="photos")
    contribution = models.ForeignKey("AccessibilityContribution", null=True, blank=True, on_delete=models.CASCADE,
                                     related_name="photos")
    uploaded_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    storage_path = models.CharField(max_length=300, unique=True)
    mime_type = models.CharField(max_length=16)
    size_bytes = models.PositiveIntegerField()
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    caption = models.CharField(max_length=200, blank=True)
    is_public = models.BooleanField(default=False, help_text="Visitor photos become public only when accepted.")

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(mime_type__in=["image/jpeg", "image/png", "image/webp"]),
                                   name="building_photo_mime_valid"),
            models.CheckConstraint(condition=Q(size_bytes__gt=0, size_bytes__lte=10 * 1024 * 1024),
                                   name="building_photo_size_range"),
        ]


# --------------------------------------------------------------------------- visitor contributions
class ContributionStatus(models.TextChoices):
    PENDING = "pending", "Waiting for review"
    ACCEPTED = "accepted", "Accepted"
    REJECTED = "rejected", "Not accepted"


ANSWER_STATES = [TriState.YES, TriState.NO, TriState.LIMITED]


class AccessibilityContribution(TimeStampedModel):
    """A visitor's answers about a building (or one entrance), checked by a moderator before use."""

    building = models.ForeignKey(Building, on_delete=models.CASCADE, related_name="contributions")
    entrance = models.ForeignKey(BuildingEntrance, null=True, blank=True, on_delete=models.CASCADE,
                                 related_name="contributions")
    contributor = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="contributions")
    visited_on = models.DateField()
    note = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=10, choices=ContributionStatus.choices, default=ContributionStatus.PENDING)
    reviewer = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_comment = models.TextField(max_length=1000, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            check_in("status", ContributionStatus, "contribution_status_valid"),
            models.CheckConstraint(condition=Q(status="pending") | Q(reviewed_at__isnull=False),
                                   name="contribution_reviewed_has_time"),
            # One open contribution per person per building/entrance; edit by waiting for review.
            models.UniqueConstraint(fields=["contributor", "building"],
                                    condition=Q(status="pending", entrance__isnull=True),
                                    name="one_pending_contribution_building"),
            models.UniqueConstraint(fields=["contributor", "building", "entrance"],
                                    condition=Q(status="pending", entrance__isnull=False),
                                    name="one_pending_contribution_entrance"),
        ]


class ContributionAnswer(models.Model):
    contribution = models.ForeignKey(AccessibilityContribution, on_delete=models.CASCADE, related_name="answers")
    feature_type = models.CharField(max_length=24, choices=FeatureType.choices)
    value_state = models.CharField(max_length=8, choices=[(s.value, s.label) for s in ANSWER_STATES])
    accepted = models.BooleanField(null=True, help_text="Set by the reviewer; null while pending.")

    class Meta:
        ordering = ["feature_type"]
        constraints = [
            models.UniqueConstraint(fields=["contribution", "feature_type"], name="answer_unique_per_feature"),
            check_in("feature_type", FeatureType, "answer_feature_type_valid"),
            models.CheckConstraint(condition=Q(value_state__in=[s.value for s in ANSWER_STATES]),
                                   name="answer_value_known"),
        ]
