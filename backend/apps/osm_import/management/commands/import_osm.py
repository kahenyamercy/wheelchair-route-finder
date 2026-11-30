"""
python manage.py import_osm --area nairobi-cbd
python manage.py import_osm --all

Fetches OpenStreetMap data for a coverage area from the Overpass API and stores it.
Safe to re-run: admin corrections and verified data are kept.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.core.models import CoverageArea
from apps.osm_import.models import ODBL_ATTRIBUTION
from apps.osm_import.overpass import OverpassError
from apps.osm_import.service import run_import


class Command(BaseCommand):
    help = "Import buildings, entrances and pedestrian ways from OpenStreetMap for coverage areas."

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--area", help="Coverage area slug, e.g. nairobi-cbd")
        group.add_argument("--all", action="store_true", help="Import every active coverage area, one at a time.")

    def handle(self, *args, **opts):
        if opts["all"]:
            areas = list(CoverageArea.objects.filter(is_active=True))
        else:
            areas = list(CoverageArea.objects.filter(slug=opts["area"]))
            if not areas:
                slugs = ", ".join(CoverageArea.objects.values_list("slug", flat=True))
                raise CommandError(f"No coverage area '{opts['area']}'. Available: {slugs}")

        failures = 0
        for area in areas:
            self.stdout.write(f"Importing {area.name} from OpenStreetMap (this can take a minute)…")
            try:
                run = run_import(area)
            except OverpassError as exc:
                failures += 1
                self.stderr.write(self.style.ERROR(f"  {area.name}: failed — {exc} Nothing was changed."))
                continue
            self.stdout.write(self.style.SUCCESS(
                f"  {area.name}: {run.created_count} new, {run.updated_count} updated, "
                f"{run.skipped_count} skipped, {run.locked_count} kept because an admin edited them."))
        self.stdout.write(ODBL_ATTRIBUTION)
        if failures:
            raise CommandError(f"{failures} area(s) failed. Try again later; Overpass may be busy.")
