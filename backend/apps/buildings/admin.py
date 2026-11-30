from django.contrib.gis import admin

from .models import AccessibilityEvidence, AccessibilityFeature, Building, BuildingEntrance, SavedPlace


class EntranceInline(admin.TabularInline):
    model = BuildingEntrance
    extra = 0
    fields = ("name", "is_main", "source", "osm_id")


class FeatureInline(admin.TabularInline):
    model = AccessibilityFeature
    extra = 0
    fields = ("feature_type", "entrance", "value_state", "verification_status", "source", "last_verified_at")


@admin.register(Building)
class BuildingAdmin(admin.GISModelAdmin):
    list_display = ("name", "category", "coverage_area", "source", "is_archived", "updated_at")
    list_filter = ("category", "source", "coverage_area", "is_archived")
    search_fields = ("name", "address", "osm_id")
    readonly_fields = ("osm_type", "osm_id", "osm_tags", "last_import_run", "created_at", "updated_at")
    inlines = [EntranceInline, FeatureInline]


@admin.register(AccessibilityFeature)
class AccessibilityFeatureAdmin(admin.ModelAdmin):
    list_display = ("building", "feature_type", "value_state", "verification_status", "source")
    list_filter = ("feature_type", "value_state", "verification_status", "source")
    search_fields = ("building__name",)


@admin.register(AccessibilityEvidence)
class AccessibilityEvidenceAdmin(admin.ModelAdmin):
    list_display = ("feature", "evidence_type", "source", "reviewer", "verified_at", "expires_at")
    list_filter = ("evidence_type", "source")


admin.site.register(SavedPlace)
