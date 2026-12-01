from decimal import Decimal

from rest_framework import serializers

from apps.accounts.preferences import MaxIncline, MaxSlopedKerb, Preset, SmoothnessType, WheelchairType
from apps.core.serializers import KENYA_BBOX


class LatLngSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=KENYA_BBOX["min_lat"], max_value=KENYA_BBOX["max_lat"])
    lng = serializers.FloatField(min_value=KENYA_BBOX["min_lng"], max_value=KENYA_BBOX["max_lng"])


class PreferencesInputSerializer(serializers.Serializer):
    """Temporary preferences sent with a route request (visitors, or a one-off change)."""

    preset = serializers.ChoiceField(choices=Preset.choices, default=Preset.CUSTOM)
    wheelchair_type = serializers.ChoiceField(choices=WheelchairType.choices, default=WheelchairType.MANUAL)
    maximum_incline = serializers.ChoiceField(choices=MaxIncline.choices, default=MaxIncline.PCT_6)
    maximum_sloped_kerb = serializers.ChoiceField(choices=MaxSlopedKerb.choices, default=MaxSlopedKerb.CM_6)
    minimum_width_m = serializers.DecimalField(max_digits=3, decimal_places=2, min_value=Decimal("0.5"), max_value=Decimal("3"),
                                               required=False, allow_null=True)
    smoothness_type = serializers.ChoiceField(choices=SmoothnessType.choices, required=False, allow_null=True)
    avoid_steps = serializers.BooleanField(default=True)


class RouteRequestSerializer(serializers.Serializer):
    origin = LatLngSerializer()
    destination = LatLngSerializer()
    preferences = PreferencesInputSerializer(required=False)
    compare = serializers.BooleanField(default=False,
                                       help_text="Also fetch an ordinary walking route as a comparison baseline.")
