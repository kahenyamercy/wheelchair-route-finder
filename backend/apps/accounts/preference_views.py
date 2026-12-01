from decimal import Decimal

from rest_framework import serializers
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import MobilityProfile
from .preferences import PRESETS, MaxIncline, MaxSlopedKerb, Preset, SmoothnessType, WheelchairType


class MobilityProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = MobilityProfile
        fields = ["preset", "wheelchair_type", "maximum_incline", "maximum_sloped_kerb", "minimum_width_m",
                  "smoothness_type", "avoid_steps", "updated_at"]
        read_only_fields = ["updated_at"]
        extra_kwargs = {"minimum_width_m": {"min_value": Decimal("0.5"), "max_value": Decimal("3")}}


class PreferencesView(APIView):
    """GET/PUT the signed-in user's saved mobility preferences."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        profile, _ = MobilityProfile.objects.get_or_create(user=request.user)
        return Response(MobilityProfileSerializer(profile).data)

    def put(self, request):
        profile, _ = MobilityProfile.objects.get_or_create(user=request.user)
        s = MobilityProfileSerializer(profile, data=request.data)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)


def _choices(enum):
    return [{"value": c.value, "label": c.label} for c in enum]


class PreferenceOptionsView(APIView):
    """Public: presets and allowed values, so visitors can set temporary preferences."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({
            "presets": [{"value": k, "label": Preset(k).label, "values": v} for k, v in PRESETS.items()],
            "wheelchair_type": _choices(WheelchairType), "maximum_incline": _choices(MaxIncline),
            "maximum_sloped_kerb": _choices(MaxSlopedKerb), "smoothness_type": _choices(SmoothnessType),
            "defaults": {"preset": Preset.MANUAL_STANDARD, **PRESETS[Preset.MANUAL_STANDARD], "avoid_steps": True,
                         "minimum_width_m": None},
            "note": "Presets are starting points. Choose what is safe for you.",
        })
