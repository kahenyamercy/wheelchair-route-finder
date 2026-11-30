"""
Route request metadata. Full route geometries and exact coordinates are not stored:
origin/destination are rounded (~110 m) and rows are purged after ROUTE_RETENTION_DAYS.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.gis.db import models
from django.contrib.gis.geos import Point
from django.db.models import Q
from django.utils import timezone

from apps.core.choices import check_in
from apps.core.models import TimeStampedModel

ROUND_DECIMALS = 3  # 0.001° ≈ 110 m at the equator


def rounded_point(lat: float, lng: float) -> Point:
    return Point(round(lng, ROUND_DECIMALS), round(lat, ROUND_DECIMALS), srid=4326)


def default_purge_after():
    return timezone.now() + timedelta(days=settings.ROUTE_RETENTION_DAYS)


class RouteProfile(models.TextChoices):
    WHEELCHAIR = "wheelchair", "Wheelchair"
    FOOT_COMPARISON = "foot-walking", "Walking (comparison baseline only)"


class RouteStatus(models.TextChoices):
    OK = "ok", "Route found"
    NO_ROUTE = "no_route", "No suitable route"
    PROVIDER_ERROR = "provider_error", "Routing service error"
    INVALID = "invalid", "Invalid request"


class RouteRequest(TimeStampedModel):
    user = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                             related_name="+")
    origin_rounded = models.PointField(srid=4326)
    destination_rounded = models.PointField(srid=4326)
    profile = models.CharField(max_length=14, choices=RouteProfile.choices, default=RouteProfile.WHEELCHAIR)
    restrictions_applied = models.JSONField(default=dict, help_text="The exact options sent to the provider.")
    status = models.CharField(max_length=16, choices=RouteStatus.choices)
    distance_m = models.FloatField(null=True, blank=True)
    duration_s = models.FloatField(null=True, blank=True)
    barriers_considered = models.PositiveIntegerField(default=0)
    barriers_not_avoided = models.PositiveIntegerField(default=0)
    provider_latency_ms = models.PositiveIntegerField(null=True, blank=True)
    purge_after = models.DateTimeField(default=default_purge_after)

    class Meta:
        indexes = [models.Index(fields=["purge_after"]), models.Index(fields=["status", "created_at"])]
        constraints = [
            check_in("profile", RouteProfile, "route_profile_valid"),
            check_in("status", RouteStatus, "route_status_valid"),
            models.CheckConstraint(
                condition=~Q(status=RouteStatus.OK) | Q(distance_m__isnull=False, duration_s__isnull=False),
                name="route_ok_has_metrics"),
        ]


class RouteWarning(TimeStampedModel):
    class Kind(models.TextChoices):
        BARRIER_NEAR_ROUTE = "barrier_near_route", "Known barrier near the route"
        BARRIER_NOT_AVOIDED = "barrier_not_avoided", "Barrier could not be avoided"
        MISSING_DATA = "missing_data", "Accessibility data missing"
        OUTSIDE_COVERAGE = "outside_coverage", "Outside the mapped area"
        PROVIDER_LIMIT = "provider_limit", "Routing service limit"

    route_request = models.ForeignKey(RouteRequest, on_delete=models.CASCADE, related_name="warnings")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    barrier = models.ForeignKey("barriers.BarrierReport", null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    message = models.CharField(max_length=300)

    class Meta:
        constraints = [models.CheckConstraint(
            condition=Q(kind__in=["barrier_near_route", "barrier_not_avoided", "missing_data",
                                  "outside_coverage", "provider_limit"]),
            name="route_warning_kind_valid")]
