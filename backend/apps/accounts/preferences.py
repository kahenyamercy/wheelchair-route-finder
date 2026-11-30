"""
Mobility preferences mapped onto OpenRouteService wheelchair restrictions.

Values for maximum_incline and maximum_sloped_kerb are the ones the ORS documentation
lists (incline 3/6/10/15/any, kerb 0.03/0.06/0.1/any). The documentation does not list
allowed surface/smoothness/track values, so those stay optional (None = provider
default) and are validated against the live API in Phase 4 before being sent.
"""

from django.db import models


class WheelchairType(models.TextChoices):
    MANUAL = "manual", "Manual"
    POWERED = "powered", "Powered"


class MaxIncline(models.TextChoices):
    PCT_3 = "3", "Up to 3%"
    PCT_6 = "6", "Up to 6%"
    PCT_10 = "10", "Up to 10%"
    PCT_15 = "15", "Up to 15%"
    ANY = "any", "No limit"


class MaxSlopedKerb(models.TextChoices):
    CM_3 = "0.03", "Up to 3 cm"
    CM_6 = "0.06", "Up to 6 cm"
    CM_10 = "0.1", "Up to 10 cm"
    ANY = "any", "No limit"


class SmoothnessType(models.TextChoices):
    """OSM smoothness values (wiki.openstreetmap.org/wiki/Key:smoothness)."""

    EXCELLENT = "excellent", "Excellent"
    GOOD = "good", "Good"
    INTERMEDIATE = "intermediate", "Intermediate"
    BAD = "bad", "Bad"


class Preset(models.TextChoices):
    MANUAL_CAUTIOUS = "manual_cautious", "Manual — cautious"
    MANUAL_STANDARD = "manual_standard", "Manual — standard"
    POWERED_STANDARD = "powered_standard", "Powered — standard"
    CUSTOM = "custom", "Custom"


# Presets are starting points the user can adjust, not assumptions about anyone's ability.
PRESETS: dict[str, dict] = {
    Preset.MANUAL_CAUTIOUS: {"wheelchair_type": WheelchairType.MANUAL, "maximum_incline": MaxIncline.PCT_3,
                             "maximum_sloped_kerb": MaxSlopedKerb.CM_3, "smoothness_type": SmoothnessType.GOOD},
    Preset.MANUAL_STANDARD: {"wheelchair_type": WheelchairType.MANUAL, "maximum_incline": MaxIncline.PCT_6,
                             "maximum_sloped_kerb": MaxSlopedKerb.CM_6, "smoothness_type": None},
    Preset.POWERED_STANDARD: {"wheelchair_type": WheelchairType.POWERED, "maximum_incline": MaxIncline.PCT_10,
                              "maximum_sloped_kerb": MaxSlopedKerb.CM_6, "smoothness_type": None},
}
