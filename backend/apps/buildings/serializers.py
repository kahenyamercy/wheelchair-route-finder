from rest_framework import serializers

from apps.core.choices import DataSource, TriState
from apps.core.serializers import KENYA_BBOX
from apps.osm_import.models import ODBL_ATTRIBUTION

from .models import AccessibilityFeature, Building, BuildingCategory, BuildingEntrance, FeatureType

FEATURE_ORDER = {t.value: i for i, t in enumerate(FeatureType)}

# Plain-language labels. "Unknown" is shown as "Not recorded yet", never as "No".
VALUE_LABELS = {TriState.YES: "Yes", TriState.NO: "No", TriState.LIMITED: "Partly", TriState.UNKNOWN: "Not recorded yet"}


def latlng(point) -> dict:
    return {"lat": round(point.y, 6), "lng": round(point.x, 6)}


class BuildingQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=100)
    category = serializers.ChoiceField(choices=BuildingCategory.choices, required=False)
    area = serializers.SlugField(required=False)
    lat = serializers.FloatField(required=False, min_value=KENYA_BBOX["min_lat"], max_value=KENYA_BBOX["max_lat"])
    lng = serializers.FloatField(required=False, min_value=KENYA_BBOX["min_lng"], max_value=KENYA_BBOX["max_lng"])
    radius = serializers.IntegerField(required=False, min_value=50, max_value=5000, default=1500)
    known = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        if ("lat" in attrs) != ("lng" in attrs):
            raise serializers.ValidationError("Send both lat and lng to search near a place.")
        return attrs


class BBoxSerializer(serializers.Serializer):
    bbox = serializers.CharField()
    category = serializers.ChoiceField(choices=BuildingCategory.choices, required=False)
    known = serializers.BooleanField(required=False, default=False,
                                     help_text="Only places whose step-free entrance is recorded (yes/partly/no).")

    MAX_SPAN_DEG = 0.25  # about 28 km; larger requests should zoom in

    def validate_bbox(self, value):
        try:
            min_lng, min_lat, max_lng, max_lat = (float(v) for v in value.split(","))
        except ValueError as exc:
            raise serializers.ValidationError("Use bbox=minLng,minLat,maxLng,maxLat.") from exc
        if not (min_lng < max_lng and min_lat < max_lat):
            raise serializers.ValidationError("Box corners are in the wrong order.")
        if max_lng - min_lng > self.MAX_SPAN_DEG or max_lat - min_lat > self.MAX_SPAN_DEG:
            raise serializers.ValidationError("Area too large. Zoom in to see buildings.")
        return (min_lng, min_lat, max_lng, max_lat)


class FeatureSerializer(serializers.ModelSerializer):
    label = serializers.CharField(source="get_feature_type_display")
    value_label = serializers.SerializerMethodField()
    source_label = serializers.CharField(source="get_source_display")
    evidence_count = serializers.SerializerMethodField()

    class Meta:
        model = AccessibilityFeature
        fields = ["id", "feature_type", "label", "value_state", "value_label", "numeric_value", "unit",
                  "text_value", "verification_status", "source", "source_label", "last_verified_at",
                  "reverify_by", "updated_at", "evidence_count"]

    def get_value_label(self, f) -> str:
        if f.numeric_value is not None and f.unit:
            return f"{f.numeric_value.normalize():f} {f.unit}"
        return VALUE_LABELS.get(f.value_state, f.value_state)

    def get_evidence_count(self, f) -> int:
        return len(f.evidence.all())  # prefetched


def sorted_features(features):
    return sorted(features, key=lambda f: FEATURE_ORDER.get(f.feature_type, 99))


class EntranceSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()
    features = serializers.SerializerMethodField()

    class Meta:
        model = BuildingEntrance
        fields = ["id", "name", "is_main", "location", "source", "features"]

    def get_location(self, e) -> dict:
        return latlng(e.location)

    def get_features(self, e) -> list:
        return FeatureSerializer(sorted_features(e.features.all()), many=True).data


class AccessSummaryMixin(serializers.Serializer):
    access = serializers.SerializerMethodField()

    def get_access(self, b) -> dict:
        return {
            "step_free_entrance": {"value": b.step_free_value or TriState.UNKNOWN,
                                   "verification": b.step_free_verification or "unknown"},
            "counts": {"yes": b.n_yes, "no": b.n_no, "limited": b.n_limited, "unknown": b.n_unknown},
            "verified_count": b.n_verified,
        }


class BuildingListSerializer(AccessSummaryMixin, serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display")
    location = serializers.SerializerMethodField()
    coverage_area = serializers.SerializerMethodField()
    distance_m = serializers.SerializerMethodField()

    class Meta:
        model = Building
        fields = ["id", "name", "category", "category_label", "address", "location", "coverage_area",
                  "source", "distance_m", "access"]

    def get_location(self, b) -> dict:
        return latlng(b.location)

    def get_coverage_area(self, b) -> dict | None:
        return {"slug": b.coverage_area.slug, "name": b.coverage_area.name} if b.coverage_area else None

    def get_distance_m(self, b) -> float | None:
        d = getattr(b, "distance", None)
        return round(d, 1) if d is not None else None


class BuildingDetailSerializer(BuildingListSerializer):
    features = serializers.SerializerMethodField()
    entrances = serializers.SerializerMethodField()
    osm = serializers.SerializerMethodField()
    data_notice = serializers.SerializerMethodField()
    photos = serializers.SerializerMethodField()
    completeness = serializers.SerializerMethodField()

    class Meta(BuildingListSerializer.Meta):
        fields = BuildingListSerializer.Meta.fields + ["description", "website", "phone", "features", "entrances",
                                                       "osm", "data_notice", "photos", "completeness", "updated_at"]

    def get_photos(self, b) -> list:
        from apps.barriers.serializers import media_url
        req = self.context["request"]
        return [{"id": str(p.id), "url": media_url(p, req), "width": p.width, "height": p.height,
                 "entrance": str(p.entrance_id) if p.entrance_id else None, "taken": p.created_at}
                for p in b.photos.all() if p.is_public][:12]

    def get_completeness(self, b) -> dict:
        feats = [f for f in b.features.all() if f.entrance_id is None]
        last = max((f.last_verified_at for f in b.features.all() if f.last_verified_at), default=None)
        return {"recorded": sum(1 for f in feats if f.value_state != TriState.UNKNOWN), "total": len(feats),
                "checked": sum(1 for f in b.features.all() if f.verification_status == "verified"),
                "last_checked_at": last}

    def get_features(self, b) -> list:
        return FeatureSerializer(sorted_features(f for f in b.features.all() if f.entrance_id is None),
                                 many=True).data

    def get_entrances(self, b) -> list:
        return EntranceSerializer(b.entrances.all(), many=True).data

    def get_osm(self, b) -> dict | None:
        if not b.osm_id:
            return None
        return {"type": b.osm_type, "id": b.osm_id,
                "url": f"https://www.openstreetmap.org/{b.osm_type}/{b.osm_id}", "attribution": ODBL_ATTRIBUTION}

    def get_data_notice(self, b) -> str:
        if b.source == DataSource.DEMO:
            return "Demonstration record. This is not a real building."
        if not b.n_verified:
            return ("None of this building's accessibility details have been checked on site yet. "
                    "Confirm before you travel.")
        return "Some details have been checked on site. Each item shows its own status."


class MarkerSerializer(serializers.ModelSerializer):
    lat = serializers.SerializerMethodField()
    lng = serializers.SerializerMethodField()
    category_label = serializers.CharField(source="get_category_display")
    step_free = serializers.SerializerMethodField()

    class Meta:
        model = Building
        fields = ["id", "name", "category", "category_label", "lat", "lng", "step_free"]

    def get_lat(self, b) -> float:
        return round(b.location.y, 6)

    def get_lng(self, b) -> float:
        return round(b.location.x, 6)

    def get_step_free(self, b) -> str:
        return b.step_free_value or TriState.UNKNOWN
