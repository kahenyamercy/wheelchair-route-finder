import json
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.urls import reverse
from django.utils import timezone
from rest_framework import serializers

from apps.core.serializers import KENYA_BBOX

from .models import BarrierCategory, BarrierReport, Permanence

MEDIA_SALT = "barrier-media"


def media_url(media, request) -> str:
    """Short-lived signed link, so <img> tags work without exposing login tokens."""
    sig = signing.TimestampSigner(salt=MEDIA_SALT).sign(str(media.id)).split(":", 1)[1]
    return request.build_absolute_uri(reverse("barrier-media", args=[media.id]) + f"?sig={sig}")


def check_media_signature(media_id, sig: str) -> bool:
    try:
        signing.TimestampSigner(salt=MEDIA_SALT).unsign(f"{media_id}:{sig}", max_age=settings.MEDIA_LINK_SECONDS)
        return True
    except signing.BadSignature:
        return False


def latlng(p) -> dict:
    return {"lat": round(p.y, 6), "lng": round(p.x, 6)}


class ReportCreateSerializer(serializers.Serializer):
    client_submission_id = serializers.UUIDField(
        help_text="Generated once on the device. Re-sending the same id never creates a second report.")
    category = serializers.ChoiceField(choices=BarrierCategory.choices)
    description = serializers.CharField(min_length=10, max_length=2000, trim_whitespace=True)
    lat = serializers.FloatField(min_value=KENYA_BBOX["min_lat"], max_value=KENYA_BBOX["max_lat"])
    lng = serializers.FloatField(min_value=KENYA_BBOX["min_lng"], max_value=KENYA_BBOX["max_lng"])
    permanence = serializers.ChoiceField(choices=Permanence.choices)
    observed_on = serializers.DateField()

    def validate_observed_on(self, value):
        today = timezone.localdate()
        if value > today:
            raise serializers.ValidationError("The date seen cannot be in the future.")
        if value < today - timedelta(days=365):
            raise serializers.ValidationError("Please report barriers seen within the last year.")
        return value


class _MediaMixin(serializers.Serializer):
    photos = serializers.SerializerMethodField()

    def get_photos(self, r) -> list:
        req = self.context["request"]
        return [{"id": str(m.id), "url": media_url(m, req), "width": m.width, "height": m.height}
                for m in r.media.all()]


class PublicBarrierSerializer(_MediaMixin, serializers.ModelSerializer):
    """What anyone can see about an approved barrier. Never the reporter's identity."""

    category_label = serializers.CharField(source="get_category_display")
    location = serializers.SerializerMethodField()
    geometry = serializers.SerializerMethodField()

    class Meta:
        model = BarrierReport
        fields = ["id", "reference", "category", "category_label", "description", "permanence", "observed_on",
                  "expires_at", "location", "geometry", "avoid_buffer_m", "moderated_at", "photos"]

    def get_location(self, r) -> dict:
        return latlng(r.reported_location)

    def get_geometry(self, r) -> dict | None:
        return json.loads(r.affected_geometry.geojson) if r.affected_geometry else None


class HistorySerializer(serializers.Serializer):
    from_status = serializers.CharField()
    to_status = serializers.CharField()
    comment = serializers.CharField()
    at = serializers.DateTimeField(source="created_at")


class MyReportSerializer(PublicBarrierSerializer):
    status_label = serializers.CharField(source="get_status_display")
    is_active = serializers.BooleanField()
    history = HistorySerializer(source="status_history", many=True)

    class Meta(PublicBarrierSerializer.Meta):
        fields = PublicBarrierSerializer.Meta.fields + [
            "status", "status_label", "is_active", "moderator_comment", "resolved_at", "created_at", "history"]


class ModerationListSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display")
    status_label = serializers.CharField(source="get_status_display")
    reporter = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()
    photo_count = serializers.IntegerField(source="media.count")
    possible_duplicate = serializers.SerializerMethodField()
    is_active = serializers.BooleanField()

    class Meta:
        model = BarrierReport
        fields = ["id", "reference", "category", "category_label", "status", "status_label", "is_active",
                  "description", "permanence", "observed_on", "created_at", "location", "reporter", "photo_count",
                  "possible_duplicate"]

    def get_reporter(self, r) -> str:
        # Moderators need to tell reporters apart, not to know who they are.
        return r.reporter.display_name or f"User {str(r.reporter_id)[:8]}"

    def get_location(self, r) -> dict:
        return latlng(r.reported_location)

    def get_possible_duplicate(self, r) -> dict | None:
        d = r.possible_duplicate_of
        return {"id": str(d.id), "reference": d.reference, "status": d.status} if d else None


class ModerationDetailSerializer(_MediaMixin, ModerationListSerializer):
    geometry = serializers.SerializerMethodField()
    history = HistorySerializer(source="status_history", many=True)

    class Meta(ModerationListSerializer.Meta):
        fields = ModerationListSerializer.Meta.fields + [
            "geometry", "avoid_buffer_m", "expires_at", "moderator_comment", "moderated_at", "resolved_at",
            "history", "photos"]

    def get_geometry(self, r) -> dict | None:
        return json.loads(r.affected_geometry.geojson) if r.affected_geometry else None


class ModerateSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["approve", "reject", "update"])
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
    permanence = serializers.ChoiceField(choices=Permanence.choices, required=False)
    avoid_buffer_m = serializers.IntegerField(required=False, min_value=1, max_value=100)
    affected_geometry = serializers.JSONField(required=False, allow_null=True)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


class ResolveSerializer(serializers.Serializer):
    comment = serializers.CharField(required=False, allow_blank=True, max_length=1000, default="")
