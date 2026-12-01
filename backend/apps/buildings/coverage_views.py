"""Public views that make the data gaps visible and point people at the places that matter most.

Nothing here invents accessibility data: places are only counted as "known" when a real
step-free answer exists, and "checked on site" only counts moderator-verified answers.
"""

from django.db.models import (
    Case,
    Count,
    Exists,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Value,
    When,
)
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.choices import DataSource, TriState, VerificationStatus
from apps.core.models import CoverageArea

from .models import AccessibilityFeature, Building, BuildingCategory, FeatureType

KNOWN = [TriState.YES, TriState.NO, TriState.LIMITED]

# Places a wheelchair user is most likely to *have* to visit come first.
PRIORITY = [
    (BuildingCategory.HOSPITAL, "People need to reach health care"),
    (BuildingCategory.GOVERNMENT, "People need government services"),
    (BuildingCategory.TOILETS, "Accessible toilets are hard to find"),
    (BuildingCategory.TRANSPORT, "Getting around depends on it"),
    (BuildingCategory.BANK, "People need banking"),
    (BuildingCategory.UNIVERSITY, "Students and staff study and work here"),
    (BuildingCategory.SCHOOL, "Children and parents go here every day"),
    (BuildingCategory.SHOPPING, "People shop here"),
    (BuildingCategory.LIBRARY, "Open to the public"),
]
PRIORITY_RANK = {c.value: i for i, (c, _) in enumerate(PRIORITY)}
PRIORITY_REASON = {c.value: r for c, r in PRIORITY}


def _step_free_value():
    sf = AccessibilityFeature.objects.filter(building=OuterRef("pk"), entrance__isnull=True,
                                             feature_type=FeatureType.STEP_FREE_ENTRANCE)
    return Subquery(sf.values("value_state")[:1])


def _real_buildings():
    """Live, non-demo places: demo records must never inflate coverage figures."""
    return Building.objects.filter(is_archived=False).exclude(source=DataSource.DEMO)


class CoverageProgressView(APIView):
    """How much of each area is known, per area. Drives the progress bars on the home page."""

    permission_classes = [AllowAny]

    @extend_schema(responses=serializers.ListSerializer(child=serializers.DictField()))
    def get(self, request):
        verified = AccessibilityFeature.objects.filter(building=OuterRef("pk"),
                                                       verification_status=VerificationStatus.VERIFIED)
        rows = (_real_buildings().filter(coverage_area__is_active=True)
                .annotate(sf=_step_free_value(), checked=Exists(verified))
                .values("coverage_area")
                .annotate(places=Count("id"), known=Count("id", filter=Q(sf__in=KNOWN)),
                          checked_n=Count("id", filter=Q(checked=True))))
        by_area = {r["coverage_area"]: r for r in rows}
        result = []
        for area in CoverageArea.objects.filter(is_active=True).order_by("name"):
            r = by_area.get(area.id, {})
            result.append({"slug": area.slug, "name": area.name, "places": r.get("places", 0),
                           "known": r.get("known", 0), "checked": r.get("checked_n", 0)})
        return Response(result)


class MostWantedQuery(serializers.Serializer):
    area = serializers.SlugField(required=False)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=50, default=20)


class MostWantedView(APIView):
    """Important places whose way in is still unknown: the survey to-do list."""

    permission_classes = [AllowAny]

    @extend_schema(parameters=[OpenApiParameter("area", str), OpenApiParameter("limit", int)])
    def get(self, request):
        q = MostWantedQuery(data=request.query_params)
        q.is_valid(raise_exception=True)
        qs = (_real_buildings().filter(category__in=PRIORITY_RANK.keys())
              .annotate(sf=_step_free_value(),
                        recorded=Count("features", filter=Q(features__entrance__isnull=True)
                                       & Q(features__value_state__in=KNOWN)))
              .filter(Q(sf__isnull=True) | Q(sf=TriState.UNKNOWN))
              .select_related("coverage_area"))
        if q.validated_data.get("area"):
            qs = qs.filter(coverage_area__slug=q.validated_data["area"])
        rank = Case(*[When(category=c, then=Value(i)) for c, i in PRIORITY_RANK.items()],
                    output_field=IntegerField())
        total = qs.count()
        qs = qs.order_by(rank, "-recorded", "name")[: q.validated_data["limit"]]
        return Response({"count": total, "results": [{
            "id": str(b.id), "name": b.name, "category": b.category,
            "category_label": b.get_category_display(), "reason": PRIORITY_REASON[b.category],
            "area": b.coverage_area.name if b.coverage_area else None,
            "location": {"lat": b.location.y, "lng": b.location.x},
        } for b in qs]})
