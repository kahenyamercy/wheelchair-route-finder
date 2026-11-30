from django.contrib.gis import admin

from .models import BarrierMedia, BarrierReport, BarrierStatusChange


class MediaInline(admin.TabularInline):
    model = BarrierMedia
    extra = 0
    readonly_fields = ("storage_path", "mime_type", "size_bytes", "width", "height", "sha256")
    can_delete = False


class HistoryInline(admin.TabularInline):
    model = BarrierStatusChange
    extra = 0
    readonly_fields = ("from_status", "to_status", "actor", "comment", "created_at")
    can_delete = False


@admin.register(BarrierReport)
class BarrierReportAdmin(admin.GISModelAdmin):
    """Read-mostly: moderation goes through the audited moderation API (Phase 5)."""

    list_display = ("reference", "category", "status", "permanence", "observed_on", "created_at")
    list_filter = ("status", "category", "permanence")
    search_fields = ("reference", "description")
    readonly_fields = ("reference", "reporter", "client_submission_id", "status", "moderated_by",
                       "moderated_at", "resolved_at", "created_at", "updated_at")
    inlines = [MediaInline, HistoryInline]
