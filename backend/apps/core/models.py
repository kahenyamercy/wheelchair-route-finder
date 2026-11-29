import uuid

from django.contrib.gis.db import models


class TimeStampedModel(models.Model):
    """UUID primary key + created/updated timestamps for every domain table."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class CoverageArea(TimeStampedModel):
    """
    A geographical area the system officially supports (e.g. Nairobi CBD, Westlands, Juja).

    New neighbourhoods or towns are added as rows, not code. The OSM importer and the
    routing service both use these boundaries.
    """

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    city = models.CharField(max_length=120, default="Nairobi")
    country_code = models.CharField(max_length=2, default="KE")
    boundary = models.MultiPolygonField(srid=4326)
    is_active = models.BooleanField(default=True)
    boundary_source = models.CharField(
        max_length=255,
        help_text="Where the boundary came from and how precise it is.",
    )
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["display_order", "name"]
        indexes = [models.Index(fields=["is_active"])]
        # Django creates a GiST index on `boundary` automatically (spatial_index=True).

    def __str__(self) -> str:
        return self.name
