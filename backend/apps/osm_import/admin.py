from django.contrib.gis import admin

from .models import OsmImportRun, PedestrianWay


@admin.register(OsmImportRun)
class OsmImportRunAdmin(admin.ModelAdmin):
    list_display = ("coverage_area", "started_at", "status", "created_count", "updated_count", "locked_count")
    list_filter = ("status", "coverage_area")

    def has_add_permission(self, request):
        return False


@admin.register(PedestrianWay)
class PedestrianWayAdmin(admin.GISModelAdmin):
    list_display = ("osm_type", "osm_id", "kind", "coverage_area")
    list_filter = ("kind", "coverage_area")
