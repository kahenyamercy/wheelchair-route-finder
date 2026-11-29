import logging

from django.contrib.gis.geos import Point
from django.db import connection
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CoverageArea
from .serializers import CoverageAreaSerializer, PointQuerySerializer

logger = logging.getLogger(__name__)


class HealthView(APIView):
    """Liveness + readiness: confirms the API, database and PostGIS are reachable."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    @extend_schema(responses=inline_serializer("Health", {
        "status": serializers.CharField(), "database": serializers.CharField(),
        "postgis": serializers.CharField()}))
    def get(self, request):
        result = {"status": "ok", "database": "ok", "postgis": "ok"}
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.execute("SELECT PostGIS_Lib_Version()")
                cursor.fetchone()
        except Exception:  # noqa: BLE001 — any failure means "not ready"
            logger.exception("Health check failed")
            result.update(status="degraded", database="unavailable", postgis="unknown")
            return Response(result, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        return Response(result)


class CoverageAreaListView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(responses=CoverageAreaSerializer(many=True))
    def get(self, request):
        areas = CoverageArea.objects.filter(is_active=True)
        return Response(CoverageAreaSerializer(areas, many=True).data)


class CoverageCheckView(APIView):
    """Spatial query: is this point inside a supported area? Used by the GPS control."""

    permission_classes = [AllowAny]

    @extend_schema(
        parameters=[OpenApiParameter("lat", float, required=True),
                    OpenApiParameter("lng", float, required=True)],
        responses=inline_serializer("CoverageCheck", {
            "inside": serializers.BooleanField(),
            "area": serializers.DictField(allow_null=True),
            "nearest_area": serializers.DictField(allow_null=True),
            "distance_m": serializers.FloatField(allow_null=True)}),
    )
    def get(self, request):
        query = PointQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        point = Point(query.validated_data["lng"], query.validated_data["lat"], srid=4326)

        inside = CoverageArea.objects.filter(is_active=True, boundary__intersects=point).first()
        if inside:
            return Response({"inside": True, "area": {"slug": inside.slug, "name": inside.name},
                             "nearest_area": None, "distance_m": None})

        # Geodesic distance (metres) to the nearest supported area, computed in PostGIS.
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT slug, name,
                       ST_Distance(boundary::geography, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)
                FROM core_coveragearea WHERE is_active
                ORDER BY boundary <-> ST_SetSRID(ST_MakePoint(%s, %s), 4326) LIMIT 1
                """,
                [point.x, point.y, point.x, point.y],
            )
            row = cursor.fetchone()
        nearest = {"slug": row[0], "name": row[1]} if row else None
        return Response({"inside": False, "area": None, "nearest_area": nearest,
                         "distance_m": round(row[2], 1) if row else None})
