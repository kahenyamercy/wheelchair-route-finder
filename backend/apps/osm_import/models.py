from django.contrib.gis.db import models

from apps.core.models import CoverageArea, TimeStampedModel

ODBL_ATTRIBUTION = "© OpenStreetMap contributors, available under the Open Database Licence (ODbL)."


class OsmImportRun(TimeStampedModel):
    class Status(models.TextChoices):
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        PARTIAL = "partial", "Partly succeeded"
        FAILED = "failed", "Failed"

    coverage_area = models.ForeignKey(CoverageArea, on_delete=models.PROTECT, related_name="import_runs")
    started_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    started_at = models.DateTimeField()
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    created_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    skipped_count = models.PositiveIntegerField(default=0)
    locked_count = models.PositiveIntegerField(default=0, help_text="Records left alone because an admin corrected them.")
    overpass_query_hash = models.CharField(max_length=64, blank=True)
    osm_data_timestamp = models.DateTimeField(null=True, blank=True, help_text="'timestamp_osm_base' from Overpass.")
    attribution = models.CharField(max_length=255, default=ODBL_ATTRIBUTION)
    error_summary = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(status__in=["running", "succeeded", "partial", "failed"]),
                                   name="import_status_valid"),
            models.CheckConstraint(
                condition=models.Q(status="running") | models.Q(finished_at__isnull=False),
                name="import_finished_when_not_running"),
        ]

    def __str__(self) -> str:
        return f"{self.coverage_area} import {self.started_at:%Y-%m-%d %H:%M} ({self.status})"


class PedestrianWay(TimeStampedModel):
    """Footways, steps, crossings and kerbs from OSM — map context and barrier snapping only."""

    class Kind(models.TextChoices):
        FOOTWAY = "footway", "Footway"
        PEDESTRIAN = "pedestrian", "Pedestrian street"
        STEPS = "steps", "Steps"
        CROSSING = "crossing", "Crossing"
        KERB = "kerb", "Kerb"

    osm_type = models.CharField(max_length=8)  # node / way
    osm_id = models.BigIntegerField()
    kind = models.CharField(max_length=10, choices=Kind.choices)
    geometry = models.GeometryField(srid=4326)
    tags = models.JSONField(default=dict, help_text="Raw OSM tags (external metadata).")
    coverage_area = models.ForeignKey(CoverageArea, on_delete=models.PROTECT, related_name="pedestrian_ways")
    last_import_run = models.ForeignKey(OsmImportRun, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["osm_type", "osm_id"], name="pedway_osm_unique"),
            models.CheckConstraint(condition=models.Q(kind__in=["footway", "pedestrian", "steps", "crossing", "kerb"]),
                                   name="pedway_kind_valid"),
        ]
        indexes = [models.Index(fields=["kind"])]
