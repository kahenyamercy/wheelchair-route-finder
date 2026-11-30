import json
from datetime import timedelta

from django.conf import settings
from django.contrib.gis.geos import Point
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, serializers, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsModeratorOrAdmin
from apps.barriers.images import InvalidImage, clean_image
from apps.barriers.serializers import media_url
from apps.barriers.storage import StorageError
from apps.core.choices import TriState
from apps.core.serializers import KENYA_BBOX

from .data_service import DataError, create_contribution, data_quality, record_survey, review_contribution, survey_queue
from .models import (ANSWER_STATES, AccessibilityContribution, AccessibilityFeature, Building, BuildingCategory,
                     ContributionStatus, FeatureType)

VISITOR_BUILDING_FEATURES = ["step_free_entrance", "alternative_entrance", "ramp", "elevator", "internal_pathways",
                             "accessible_toilet", "accessible_seating", "accessible_parking"]
VISITOR_ENTRANCE_FEATURES = ["step_free_entrance", "ramp"]
SURVEY_FEATURES = [t.value for t in FeatureType if t != FeatureType.OTHER]
LABELS = dict(FeatureType.choices)


def _images(request):
    files = request.FILES.getlist("photos")
    if len(files) > settings.MAX_PHOTOS_PER_REPORT:
        raise serializers.ValidationError({"photos": [f"Add at most {settings.MAX_PHOTOS_PER_REPORT} photos."]})
    try:
        return [clean_image(f) for f in files]
    except InvalidImage as exc:
        raise serializers.ValidationError({"photos": [str(exc)]}) from exc


def _json_field(value, name):
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value or "null")
    except json.JSONDecodeError as exc:
        raise serializers.ValidationError({name: ["Not valid JSON."]}) from exc


def _photos(photos, request):
    return [{"id": str(p.id), "url": media_url(p, request), "width": p.width, "height": p.height,
             "entrance": str(p.entrance_id) if p.entrance_id else None} for p in photos]


# --------------------------------------------------------------------------- visitor contributions
class ContributionInput(serializers.Serializer):
    entrance = serializers.UUIDField(required=False, allow_null=True)
    visited_on = serializers.DateField()
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    answers = serializers.JSONField()

    def validate_visited_on(self, v):
        today = timezone.localdate()
        if v > today:
            raise serializers.ValidationError("The visit date cannot be in the future.")
        if v < today - timedelta(days=730):
            raise serializers.ValidationError("Please share visits from the last two years.")
        return v


class ContributionCreateView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reports"

    def post(self, request, pk):
        building = get_object_or_404(Building, pk=pk, is_archived=False)
        s = ContributionInput(data=request.data)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        entrance = None
        if v.get("entrance"):
            entrance = building.entrances.filter(pk=v["entrance"]).first()
            if not entrance:
                raise serializers.ValidationError({"entrance": ["That entrance is not part of this building."]})
        allowed = VISITOR_ENTRANCE_FEATURES if entrance else VISITOR_BUILDING_FEATURES
        answers = _json_field(v["answers"], "answers")
        if not isinstance(answers, dict):
            raise serializers.ValidationError({"answers": ["Send answers as {feature: yes|no|limited}."]})
        bad = [k for k, val in answers.items() if k not in allowed or val not in [s.value for s in ANSWER_STATES]]
        if bad:
            raise serializers.ValidationError({"answers": [f"Not accepted: {', '.join(bad)}."]})
        images = _images(request)
        try:
            c = create_contribution(request.user, building, entrance, answers, v["note"].strip(), v["visited_on"],
                                    images, request)
        except DataError as exc:
            return Response({"error": {"code": "not_allowed", "message": str(exc)}}, status=status.HTTP_409_CONFLICT)
        except StorageError as exc:
            return Response({"error": {"code": "storage_unavailable", "message": str(exc)}},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(contribution_dict(c, request), status=status.HTTP_201_CREATED)


def contribution_dict(c, request, detail=False):
    d = {
        "id": str(c.id), "status": c.status, "status_label": c.get_status_display(),
        "building": {"id": str(c.building_id), "name": c.building.name},
        "entrance": {"id": str(c.entrance_id), "name": c.entrance.name} if c.entrance_id else None,
        "visited_on": c.visited_on, "note": c.note, "created_at": c.created_at,
        "review_comment": c.review_comment, "reviewed_at": c.reviewed_at,
        "answers": [{"feature_type": a.feature_type, "label": LABELS.get(a.feature_type, a.feature_type),
                     "value_state": a.value_state, "accepted": a.accepted} for a in c.answers.all()],
        "photos": _photos(c.photos.all(), request),
    }
    if detail:
        current = {(f.feature_type): f for f in AccessibilityFeature.objects.filter(
            building_id=c.building_id, entrance_id=c.entrance_id)}
        for a in d["answers"]:
            f = current.get(a["feature_type"])
            a["current"] = {"value_state": f.value_state if f else TriState.UNKNOWN,
                            "verification_status": f.verification_status if f else "unknown",
                            "source": f.source if f else None}
        d["contributor"] = c.contributor.display_name or f"User {str(c.contributor_id)[:8]}"
    return d


class MyContributionsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = (AccessibilityContribution.objects.filter(contributor=request.user)
              .select_related("building", "entrance").prefetch_related("answers", "photos")[:100])
        return Response([contribution_dict(c, request) for c in qs])


class ContributionQueueView(APIView):
    permission_classes = [IsModeratorOrAdmin]

    def get(self, request):
        st = request.query_params.get("status", ContributionStatus.PENDING)
        qs = (AccessibilityContribution.objects.filter(status=st).select_related("building", "entrance", "contributor")
              .prefetch_related("answers", "photos").order_by("created_at" if st == "pending" else "-created_at")[:200])
        counts = dict(AccessibilityContribution.objects.values_list("status").annotate(n=Count("id")))
        return Response({"results": [contribution_dict(c, request, detail=True) for c in qs],
                         "status_counts": {s.value: counts.get(s.value, 0) for s in ContributionStatus}})


class ReviewInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=["accept", "reject"])
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    accept = serializers.ListField(child=serializers.ChoiceField(choices=SURVEY_FEATURES), required=False)


class ContributionReviewView(APIView):
    permission_classes = [IsModeratorOrAdmin]

    def patch(self, request, pk):
        get_object_or_404(AccessibilityContribution, pk=pk)
        s = ReviewInput(data=request.data)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        try:
            summary = review_contribution(pk, request.user, v["action"], v["comment"], v.get("accept"), request)
        except DataError as exc:
            return Response({"error": {"code": "not_allowed", "message": str(exc)}}, status=status.HTTP_409_CONFLICT)
        c = AccessibilityContribution.objects.select_related("building", "entrance", "contributor").get(pk=pk)
        return Response({**contribution_dict(c, request, detail=True), "summary": summary})


# --------------------------------------------------------------------------- on-site survey
class SurveyItem(serializers.Serializer):
    feature_type = serializers.ChoiceField(choices=SURVEY_FEATURES)
    entrance = serializers.CharField(required=False, allow_null=True)
    value_state = serializers.ChoiceField(choices=[s.value for s in ANSWER_STATES])
    numeric_value = serializers.DecimalField(max_digits=7, decimal_places=2, required=False, allow_null=True,
                                             min_value=0, max_value=1000)
    unit = serializers.ChoiceField(choices=["", "cm", "%", "spaces"], required=False, default="")
    text_value = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")

    def validate(self, a):
        if a["feature_type"] == "entrance_width" and a.get("numeric_value") is not None:
            if not 30 <= a["numeric_value"] <= 400:
                raise serializers.ValidationError("Entrance width should be between 30 and 400 cm.")
            a["unit"] = "cm"
        return a


class NewEntrance(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    lat = serializers.FloatField(min_value=KENYA_BBOX["min_lat"], max_value=KENYA_BBOX["max_lat"])
    lng = serializers.FloatField(min_value=KENYA_BBOX["min_lng"], max_value=KENYA_BBOX["max_lng"])
    is_main = serializers.BooleanField(default=False)


class SurveyInput(serializers.Serializer):
    items = SurveyItem(many=True, required=False, default=list)
    new_entrances = NewEntrance(many=True, required=False, default=list)
    note = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")


class SurveyView(APIView):
    permission_classes = [IsModeratorOrAdmin]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        building = get_object_or_404(Building, pk=pk, is_archived=False)
        payload = _json_field(request.data.get("payload"), "payload") if "payload" in request.data else request.data
        s = SurveyInput(data=payload)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        from apps.core.spatial import dwithin_m
        entrances = []
        for e in v["new_entrances"]:
            p = Point(e["lng"], e["lat"], srid=4326)
            near = Building.objects.filter(pk=building.pk).filter(dwithin_m("location", p, 300)).exists()
            if not near:
                raise serializers.ValidationError({"new_entrances": ["An entrance must be within 300 m of the building."]})
            entrances.append({**e, "location": p})
        images = _images(request)
        try:
            summary = record_survey(request.user, building, v["items"], entrances, v["note"].strip(), images, request)
        except DataError as exc:
            return Response({"error": {"code": "not_allowed", "message": str(exc)}}, status=status.HTTP_400_BAD_REQUEST)
        except StorageError as exc:
            return Response({"error": {"code": "storage_unavailable", "message": str(exc)}},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(summary, status=status.HTTP_201_CREATED)


class SurveyQueueSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display")
    area = serializers.SerializerMethodField()
    n_verified = serializers.IntegerField()
    n_known = serializers.IntegerField()

    class Meta:
        model = Building
        fields = ["id", "name", "category", "category_label", "address", "area", "n_verified", "n_known"]

    def get_area(self, b) -> str | None:
        return b.coverage_area.name if b.coverage_area else None


class SurveyQueueView(generics.ListAPIView):
    permission_classes = [IsModeratorOrAdmin]
    serializer_class = SurveyQueueSerializer

    def get_queryset(self):
        p = self.request.query_params
        cat = p.get("category") if p.get("category") in BuildingCategory.values else None
        return survey_queue(p.get("area"), cat, p.get("q"))


class DataQualityView(APIView):
    permission_classes = [IsModeratorOrAdmin]

    def get(self, request):
        return Response({"areas": data_quality(), "generated_at": timezone.now()})
