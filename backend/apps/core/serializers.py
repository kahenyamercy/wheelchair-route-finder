import json

from rest_framework import serializers

from .models import CoverageArea

# Nairobi County sits well inside these limits; anything outside is a typo or spoofing.
KENYA_BBOX = {"min_lat": -4.9, "max_lat": 5.1, "min_lng": 33.8, "max_lng": 42.0}


class CoverageAreaSerializer(serializers.ModelSerializer):
    boundary = serializers.SerializerMethodField()

    class Meta:
        model = CoverageArea
        fields = ["id", "slug", "name", "city", "country_code", "boundary_source", "boundary"]

    def get_boundary(self, obj) -> dict:
        return json.loads(obj.boundary.geojson)


class PointQuerySerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, attrs):
        if not (KENYA_BBOX["min_lat"] <= attrs["lat"] <= KENYA_BBOX["max_lat"]
                and KENYA_BBOX["min_lng"] <= attrs["lng"] <= KENYA_BBOX["max_lng"]):
            raise serializers.ValidationError("Coordinates are outside Kenya.")
        return attrs
