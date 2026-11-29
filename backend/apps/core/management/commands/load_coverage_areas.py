"""Load or update coverage areas from a GeoJSON file (idempotent, keyed by slug)."""

import json
from pathlib import Path

from django.contrib.gis.geos import GEOSGeometry, MultiPolygon
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.models import CoverageArea

DEFAULT_FILE = Path(__file__).resolve().parents[2] / "data" / "coverage_areas.geojson"


class Command(BaseCommand):
    help = "Create or update CoverageArea rows from a GeoJSON FeatureCollection."

    def add_arguments(self, parser):
        parser.add_argument("--file", default=str(DEFAULT_FILE))

    @transaction.atomic
    def handle(self, *args, **opts):
        path = Path(opts["file"])
        if not path.exists():
            raise CommandError(f"File not found: {path}")
        data = json.loads(path.read_text())
        if data.get("type") != "FeatureCollection":
            raise CommandError("Expected a GeoJSON FeatureCollection.")

        for feature in data["features"]:
            props = feature["properties"]
            geom = GEOSGeometry(json.dumps(feature["geometry"]), srid=4326)
            if geom.geom_type == "Polygon":
                geom = MultiPolygon(geom, srid=4326)
            if geom.geom_type != "MultiPolygon":
                raise CommandError(f"{props.get('slug')}: geometry must be (Multi)Polygon.")
            if not geom.valid:
                raise CommandError(f"{props.get('slug')}: invalid geometry ({geom.valid_reason}).")

            area, created = CoverageArea.objects.update_or_create(
                slug=props["slug"],
                defaults={
                    "name": props["name"],
                    "city": props.get("city", "Nairobi"),
                    "boundary": geom,
                    "boundary_source": props["boundary_source"],
                    "display_order": props.get("display_order", 0),
                },
            )
            self.stdout.write(f"{'Created' if created else 'Updated'} {area.slug}")
        self.stdout.write(self.style.SUCCESS("Coverage areas loaded."))
