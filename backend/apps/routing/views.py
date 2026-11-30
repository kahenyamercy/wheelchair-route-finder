from django.contrib.gis.geos import Point
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import MobilityProfile

from .models import RouteRequest
from .ors import ORSError, ORSNotConfigured
from .serializers import RouteRequestSerializer
from .service import Prefs, RouteInputError, plan_route


class RouteCreateView(APIView):
    """Plan a wheelchair route. Proxies OpenRouteService; the API key stays on the server."""

    permission_classes = [AllowAny]
    throttle_scope = "routing"

    @extend_schema(request=RouteRequestSerializer)
    def post(self, request):
        data = RouteRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        origin = Point(v["origin"]["lng"], v["origin"]["lat"], srid=4326)
        destination = Point(v["destination"]["lng"], v["destination"]["lat"], srid=4326)

        if "preferences" in v:
            p = v["preferences"]
            prefs = Prefs(p["preset"], p["wheelchair_type"], p["maximum_incline"], p["maximum_sloped_kerb"],
                          float(p["minimum_width_m"]) if p.get("minimum_width_m") is not None else None,
                          p.get("smoothness_type"), p["avoid_steps"])
        elif request.user.is_authenticated:
            profile, _ = MobilityProfile.objects.get_or_create(user=request.user)
            prefs = Prefs.from_profile(profile)
        else:
            prefs = Prefs()

        try:
            outcome = plan_route(origin, destination, prefs, user=request.user, compare=v["compare"])
        except RouteInputError as exc:
            return Response({"error": {"code": "invalid_route_request", "message": str(exc)}},
                            status=status.HTTP_400_BAD_REQUEST)
        except ORSNotConfigured as exc:
            return Response({"error": {"code": "routing_not_configured", "message": exc.user_message}},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except ORSError as exc:
            return Response({"error": {"code": f"routing_{exc.kind}", "message": exc.user_message}},
                            status=status.HTTP_502_BAD_GATEWAY)
        return Response(outcome.body, status=outcome.http_status)


class RouteDetailView(APIView):
    """Stored metadata for a route request (no geometry is kept). Owners only for signed-in users."""

    permission_classes = [AllowAny]

    def get(self, request, pk):
        r = get_object_or_404(RouteRequest.objects.prefetch_related("warnings"), pk=pk)
        if r.user_id and (not request.user.is_authenticated or request.user.pk != r.user_id):
            raise NotFound()
        return Response({
            "id": str(r.id), "created_at": r.created_at, "profile": r.profile, "status": r.status,
            "distance_m": r.distance_m, "duration_s": r.duration_s,
            "restrictions_applied": r.restrictions_applied, "barriers_considered": r.barriers_considered,
            "barriers_not_avoided": r.barriers_not_avoided,
            "warnings": [{"kind": w.kind, "message": w.message} for w in r.warnings.all()],
            "purge_after": r.purge_after,
        })
