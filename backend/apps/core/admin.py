from django.contrib.gis import admin

from .models import CoverageArea


@admin.register(CoverageArea)
class CoverageAreaAdmin(admin.GISModelAdmin):
    list_display = ("name", "slug", "city", "is_active", "display_order")
    list_filter = ("is_active", "city")
    search_fields = ("name", "slug")
