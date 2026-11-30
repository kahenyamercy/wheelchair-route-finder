from django.contrib.gis.geos import Point, Polygon
from django.db.models import Count, Q
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.accounts.permissions import IsModeratorOrAdmin
from apps.buildings.serializers import BBoxSerializer

from .images import InvalidImage, clean_image
from .models import BarrierMedia, BarrierReport, BarrierStatus
from .serializers import (ModerateSerializer, ModerationDetailSerializer, ModerationListSerializer,
                          MyReportSerializer, PublicBarrierSerializer, ReportCreateSerializer, ResolveSerializer,
                          check_media_signature)
from .service import (LifecycleError, StorageError, TransitionError, create_report, inside_coverage, moderate,
                      resolve)
from .storage import LocalPrivateStorage, get_storage

PUBLIC_STATUSES = [BarrierStatus.APPROVED]


def _with_media(qs):
    return qs.prefetch_related("media")


class BarrierListCreateView(APIView):
    """GET: approved, active barriers (public). POST: submit a report (signed-in users)."""

    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        return [IsAuthenticated()] if self.request.method == "POST" else [AllowAny()]

    def get_throttles(self):
        if self.request.method == "POST":
            self.throttle_scope = "reports"
            return [ScopedRateThrottle()]
        return super().get_throttles()

    @extend_schema(parameters=[OpenApiParameter("bbox", str, description="minLng,minLat,maxLng,maxLat")],
                   responses=PublicBarrierSerializer(many=True))
    def get(self, request):
        qs = _with_media(BarrierReport.objects.active())
        if request.query_params.get("bbox"):
            box = BBoxSerializer(data={"bbox": request.query_params["bbox"]})
            box.is_valid(raise_exception=True)
            poly = Polygon.from_bbox(box.validated_data["bbox"])
            poly.srid = 4326
            qs = qs.filter(reported_location__within=poly)
        return Response(PublicBarrierSerializer(qs.order_by("-moderated_at")[:500], many=True,
                                                context={"request": request}).data)

    @extend_schema(request=ReportCreateSerializer, responses=MyReportSerializer)
    def post(self, request):
        data = ReportCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        point = Point(v["lng"], v["lat"], srid=4326)
        if not inside_coverage(point):
            return Response({"error": {"code": "outside_coverage", "message": (
                "This spot is outside the areas the app covers (Nairobi CBD, Westlands, Juja). "
                "Reports elsewhere can't be checked yet.")}}, status=status.HTTP_400_BAD_REQUEST)

        files = request.FILES.getlist("photos")
        from django.conf import settings
        if len(files) > settings.MAX_PHOTOS_PER_REPORT:
            return Response({"error": {"code": "too_many_photos",
                                       "message": f"Add at most {settings.MAX_PHOTOS_PER_REPORT} photos."}},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            images = [clean_image(f) for f in files]
        except InvalidImage as exc:
            return Response({"error": {"code": "invalid_image", "message": str(exc)}},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            report, created = create_report(request.user, {**v, "location": point}, images, request)
        except StorageError as exc:
            return Response({"error": {"code": "storage_unavailable", "message": str(exc)}},
                            status=status.HTTP_503_SERVICE_UNAVAILABLE)
        report = _with_media(BarrierReport.objects.filter(pk=report.pk)).get()
        body = MyReportSerializer(report, context={"request": request}).data
        body["duplicate_submission"] = not created
        body["possible_duplicate"] = (
            {"reference": report.possible_duplicate_of.reference} if report.possible_duplicate_of else None)
        return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class BarrierDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, pk):
        r = get_object_or_404(_with_media(BarrierReport.objects.prefetch_related("status_history")), pk=pk)
        user = request.user
        if user.is_authenticated and (r.reporter_id == user.pk or user.is_moderator_or_admin):
            return Response(MyReportSerializer(r, context={"request": request}).data)
        if not r.is_active:
            raise Http404
        return Response(PublicBarrierSerializer(r, context={"request": request}).data)


class MyReportsView(generics.ListAPIView):
    serializer_class = MyReportSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return _with_media(BarrierReport.objects.filter(reporter=self.request.user)
                           .prefetch_related("status_history")).order_by("-created_at")


class MediaView(APIView):
    """Serves a photo for a signed, short-lived link (works in <img> tags without login tokens)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request, pk):
        if not check_media_signature(pk, request.query_params.get("sig", "")):
            raise Http404
        from apps.buildings.models import BuildingPhoto
        media = BarrierMedia.objects.filter(pk=pk).first() or BuildingPhoto.objects.filter(pk=pk).first()
        if media is None:
            raise Http404
        storage = get_storage()
        if isinstance(storage, LocalPrivateStorage):
            path = storage.open_path(media.storage_path)
            if not path.exists():
                raise Http404
            resp = FileResponse(open(path, "rb"), content_type=media.mime_type)
        else:
            try:
                resp = HttpResponseRedirect(storage.signed_url(media.storage_path))
            except StorageError:
                return Response({"error": {"code": "storage_unavailable", "message": "Photo is unavailable."}},
                                status=status.HTTP_503_SERVICE_UNAVAILABLE)
        resp["Cache-Control"] = "private, max-age=300"
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


# ----------------------------------------------------------------------------- moderation
class ModerationListView(generics.ListAPIView):
    serializer_class = ModerationListSerializer
    permission_classes = [IsModeratorOrAdmin]

    def get_queryset(self):
        qs = BarrierReport.objects.select_related("reporter", "possible_duplicate_of").prefetch_related("media")
        p = self.request.query_params
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("category"):
            qs = qs.filter(category=p["category"])
        if p.get("q"):
            qs = qs.filter(Q(reference__icontains=p["q"]) | Q(description__icontains=p["q"]))
        order = "created_at" if p.get("status") == BarrierStatus.PENDING else "-created_at"  # oldest pending first
        return qs.order_by(order)

    def list(self, request, *args, **kwargs):
        resp = super().list(request, *args, **kwargs)
        counts = dict(BarrierReport.objects.values_list("status").annotate(n=Count("id")))
        resp.data["status_counts"] = {s.value: counts.get(s.value, 0) for s in BarrierStatus}
        return resp


class ModerationDetailView(APIView):
    permission_classes = [IsModeratorOrAdmin]

    def get(self, request, pk):
        r = get_object_or_404(BarrierReport.objects.select_related("reporter", "possible_duplicate_of")
                              .prefetch_related("media", "status_history"), pk=pk)
        return Response(ModerationDetailSerializer(r, context={"request": request}).data)


class ModerateView(APIView):
    permission_classes = [IsModeratorOrAdmin]

    @extend_schema(request=ModerateSerializer, responses=ModerationDetailSerializer)
    def patch(self, request, pk):
        get_object_or_404(BarrierReport, pk=pk)
        s = ModerateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        v = dict(s.validated_data)
        action, comment = v.pop("action"), v.pop("comment", "")
        try:
            moderate(pk, request.user, action, comment, edits=v, request=request)
        except LifecycleError as exc:
            return Response({"error": {"code": "invalid_transition", "message": str(exc)}},
                            status=status.HTTP_409_CONFLICT if isinstance(exc, TransitionError) else status.HTTP_400_BAD_REQUEST)
        return ModerationDetailView().get(request, pk)


class ResolveView(APIView):
    permission_classes = [IsModeratorOrAdmin]

    @extend_schema(request=ResolveSerializer, responses=ModerationDetailSerializer)
    def patch(self, request, pk):
        get_object_or_404(BarrierReport, pk=pk)
        s = ResolveSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            resolve(pk, request.user, s.validated_data["comment"], request=request)
        except LifecycleError as exc:
            return Response({"error": {"code": "invalid_transition", "message": str(exc)}},
                            status=status.HTTP_409_CONFLICT)
        return ModerationDetailView().get(request, pk)
