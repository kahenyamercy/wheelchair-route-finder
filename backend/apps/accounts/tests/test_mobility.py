import pytest
from django.db import IntegrityError, transaction

from apps.accounts.models import MobilityProfile
from apps.accounts.preferences import PRESETS, MaxIncline, MaxSlopedKerb, SmoothnessType, WheelchairType

pytestmark = pytest.mark.django_db


def test_defaults_match_ors_defaults(user):
    p = MobilityProfile.objects.create(user=user)
    # ORS wheelchair defaults: maximum_incline 6, maximum_sloped_kerb 0.06.
    assert (p.maximum_incline, p.maximum_sloped_kerb, p.avoid_steps) == ("6", "0.06", True)
    assert p.smoothness_type is None and p.minimum_width_m is None  # provider default


@pytest.mark.parametrize("field,value", [("maximum_incline", "8"), ("maximum_sloped_kerb", "0.2"),
                                         ("wheelchair_type", "scooter"), ("smoothness_type", "silky"),
                                         ("minimum_width_m", 0.2), ("minimum_width_m", 5)])
def test_values_outside_provider_options_are_rejected(user, field, value):
    with pytest.raises(IntegrityError), transaction.atomic():
        MobilityProfile.objects.create(user=user, **{field: value})


def test_presets_only_use_valid_values():
    for values in PRESETS.values():
        assert values["wheelchair_type"] in WheelchairType.values
        assert values["maximum_incline"] in MaxIncline.values
        assert values["maximum_sloped_kerb"] in MaxSlopedKerb.values
        assert values["smoothness_type"] is None or values["smoothness_type"] in SmoothnessType.values


def test_one_profile_per_user(user):
    MobilityProfile.objects.create(user=user)
    with pytest.raises(IntegrityError), transaction.atomic():
        MobilityProfile.objects.create(user=user)
