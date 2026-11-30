from django.contrib.gis import admin

from .models import RouteRequest


@admin.register(RouteRequest)
class RouteRequestAdmin(admin.GISModelAdmin):
    list_display = ("created_at", "profile", "status", "distance_m", "duration_s", "barriers_considered")
    list_filter = ("profile", "status")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
