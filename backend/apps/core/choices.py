"""Shared enumerations. Kept in one place so models, serializers and tests agree."""

from django.db import models


class DataSource(models.TextChoices):
    OSM = "osm", "OpenStreetMap"
    ADMIN = "admin", "Administrator"
    ADMIN_SURVEY = "admin_survey", "Administrator site survey"
    USER_REPORT = "user_report", "User report"
    BUILDING_OWNER = "building_owner", "Building owner"
    DEMO = "demo", "Demonstration data (not real)"


class VerificationStatus(models.TextChoices):
    VERIFIED = "verified", "Verified"
    UNVERIFIED = "unverified", "Unverified"
    UNKNOWN = "unknown", "Unknown"


class TriState(models.TextChoices):
    """A yes/no answer that keeps 'unknown' distinct. Never coerce unknown to yes or no."""

    YES = "yes", "Yes"
    NO = "no", "No"
    LIMITED = "limited", "Limited / partial"
    UNKNOWN = "unknown", "Unknown"


def check_in(field: str, choices: type[models.TextChoices], name: str) -> models.CheckConstraint:
    """Database-level CHECK that a column only holds one of the enum's values."""
    return models.CheckConstraint(condition=models.Q(**{f"{field}__in": choices.values}), name=name)
