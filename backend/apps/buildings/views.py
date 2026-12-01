"""Public, read-only building discovery endpoints. Editing arrives with the admin pages (Phase 7)."""

import re

from django.contrib.gis.geos import Polygon
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db.models import Case, Count, F, IntegerField, OuterRef, Prefetch, Q, Subquery, When
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.choices import TriState, VerificationStatus
from apps.core.spatial import distance_m, dwithin_m

from .models import AccessibilityEvidence, AccessibilityFeature, Building, BuildingCategory, FeatureType
from .serializers import (BBoxSerializer, BuildingDetailSerializer, BuildingListSerializer, BuildingQuerySerializer,
                          EntranceSerializer, FeatureSerializer, MarkerSerializer, sorted_features)

MAX_MARKERS = 400


def with_access_summary(qs):
    """Annotate step-free entrance state and per-state feature counts (building-level features)."""
    step_free = AccessibilityFeature.objects.filter(building=OuterRef("pk"), entrance__isnull=True,
                                                    feature_type=FeatureType.STEP_FREE_ENTRANCE)
    bl = Q(features__entrance__isnull=True)
    return qs.annotate(
        step_free_value=Subquery(step_free.values("value_state")[:1]),
        step_free_verification=Subquery(step_free.values("verification_status")[:1]),
        n_yes=Count("features", filter=bl & Q(features__value_state=TriState.YES)),
        n_no=Count("features", filter=bl & Q(features__value_state=TriState.NO)),
        n_limited=Count("features", filter=bl & Q(features__value_state=TriState.LIMITED)),
        n_unknown=Count("features", filter=bl & Q(features__value_state=TriState.UNKNOWN)),
        n_verified=Count("features", filter=Q(features__verification_status=VerificationStatus.VERIFIED)),
    )


def prefix_tsquery(text: str) -> SearchQuery | None:
    """'kenyatta conv' → 'kenyatta:* & conv:*' so results appear while typing."""
    tokens = re.findall(r"[0-9a-zA-Z]+", text.lower())[:6]
    if not tokens:
        return None
    return SearchQuery(" & ".join(f"{t}:*" for t in tokens), search_type="raw", config="simple")


class BuildingListView(generics.ListAPIView):
    """Search buildings by name/address, category, area, or distance from a point."""

    serializer_class = BuildingListSerializer
    permission_classes = [AllowAny]

    @extend_schema(parameters=[BuildingQuerySerializer])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        params = BuildingQuerySerializer(data=self.request.query_params)
        params.is_valid(raise_exception=True)
        p = params.validated_data
        qs = Building.objects.filter(is_archived=False).select_related("coverage_area")

        if p.get("category"):
            qs = qs.filter(category=p["category"])
        if p.get("area"):
            qs = qs.filter(coverage_area__slug=p["area"])

        order = ["name"]
        here = None
        if "lat" in p:
            from django.contrib.gis.geos import Point
            here = Point(p["lng"], p["lat"], srid=4326)
            qs = qs.filter(dwithin_m("location", here, p["radius"])).annotate(distance=distance_m("location", here))
            order = ["distance", "name"]

        q = (p.get("q") or "").strip()
        if q:
            tsq = prefix_tsquery(q)
            match = Q(name__icontains=q) | Q(address__icontains=q)
            if tsq is not None:
                match |= Q(search_vector=tsq)
                qs = qs.filter(match).annotate(rank=SearchRank(F("search_vector"), tsq))
                order = ["-rank", *(["distance"] if here else []), "name"]
            else:
                qs = qs.filter(match)

        qs = with_access_summary(qs)
        if p.get("known"):
            qs = qs.filter(step_free_value__in=[TriState.YES, TriState.NO, TriState.LIMITED])
        return qs.order_by(*order, "id")


class BuildingDetailView(generics.RetrieveAPIView):
    serializer_class = BuildingDetailSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        evidence = Prefetch("evidence", queryset=AccessibilityEvidence.objects.only("id", "feature_id"))
        return with_access_summary(Building.objects.filter(is_archived=False)).select_related(
            "coverage_area").prefetch_related(
            Prefetch("features", queryset=AccessibilityFeature.objects.prefetch_related(evidence)),
            Prefetch("entrances__features", queryset=AccessibilityFeature.objects.prefetch_related(evidence)),
            "photos",
        )


class BuildingAccessibilityView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        building = get_object_or_404(Building, pk=pk, is_archived=False)
        features = AccessibilityFeature.objects.filter(building=building).prefetch_related("evidence")
        return Response({
            "building_level": FeatureSerializer(sorted_features(f for f in features if f.entrance_id is None),
                                                many=True).data,
            "entrances": EntranceSerializer(building.entrances.prefetch_related("features__evidence"), many=True).data,
        })


class BuildingEntrancesView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        building = get_object_or_404(Building, pk=pk, is_archived=False)
        return Response(EntranceSerializer(building.entrances.prefetch_related("features__evidence"), many=True).data)


class BuildingMarkersView(APIView):
    """Lightweight markers for the map's visible area."""

    permission_classes = [AllowAny]

    @extend_schema(parameters=[OpenApiParameter("bbox", str, required=True,
                                                description="minLng,minLat,maxLng,maxLat"),
                               OpenApiParameter("category", str)])
    def get(self, request):
        params = BBoxSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        box = Polygon.from_bbox(params.validated_data["bbox"])
        box.srid = 4326
        qs = Building.objects.filter(is_archived=False, location__within=box)
        if params.validated_data.get("category"):
            qs = qs.filter(category=params.validated_data["category"])
        step_free = AccessibilityFeature.objects.filter(building=OuterRef("pk"), entrance__isnull=True,
                                                        feature_type=FeatureType.STEP_FREE_ENTRANCE)
        qs = qs.annotate(step_free_value=Subquery(step_free.values("value_state")[:1]))
        known = Q(step_free_value__in=[TriState.YES, TriState.NO, TriState.LIMITED])
        known_count = qs.filter(known).count()
        if params.validated_data.get("known"):
            qs = qs.filter(known)
        # Rated places first, so they are never the ones cut off by the marker limit.
        qs = qs.order_by(Case(When(known, then=0), default=1, output_field=IntegerField()), "name")
        total = qs.count()
        markers = MarkerSerializer(qs[:MAX_MARKERS], many=True).data
        return Response({"count": total, "known_count": known_count, "truncated": total > MAX_MARKERS,
                         "results": markers})


class CategoryListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        counts = dict(Building.objects.filter(is_archived=False).values_list("category").annotate(n=Count("id")))
        return Response([{"value": c.value, "label": c.label, "count": counts.get(c.value, 0)}
                         for c in BuildingCategory])
