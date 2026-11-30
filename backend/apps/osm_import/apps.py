from django.apps import AppConfig


class OsmImportConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.osm_import"
    label = "osm_import"
