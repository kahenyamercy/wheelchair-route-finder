from django.core.management.base import BaseCommand, CommandError

from apps.core.models import CoverageArea
from apps.osm_import.acloud import (
    AccessibilityCloudClient,
    AccessibilityCloudError,
    analyse_area,
)


class Command(BaseCommand):
    help = ("Read-only: count wheelchair information accessibility.cloud (Wheelmap's data platform) has inside "
            "each coverage area, and how much of it is new compared with our OpenStreetMap import.")

    def add_arguments(self, parser):
        parser.add_argument("--area", help="Slug of one coverage area (default: all active areas)")

    def handle(self, *args, area=None, **options):
        areas = CoverageArea.objects.filter(is_active=True).order_by("name")
        if area:
            areas = areas.filter(slug=area)
            if not areas.exists():
                raise CommandError(f"No active area with slug '{area}'.")
        try:
            client = AccessibilityCloudClient()
        except AccessibilityCloudError as exc:
            raise CommandError(str(exc)) from None
        totals = {"rated": 0, "new": 0}
        sources = set()
        for a in areas:
            self.stdout.write(f"\nChecking {a.name} on accessibility.cloud…")
            try:
                r = analyse_area(a, client)
            except AccessibilityCloudError as exc:
                self.stdout.write(self.style.ERROR(f"  {a.name}: {exc}"))
                continue
            if r.radius_capped:
                self.stdout.write(self.style.WARNING("  Area is wider than the API's 10 km search limit; edges were not checked."))
            self.stdout.write(f"  Places inside the area: {r.in_area}, with a wheelchair rating: {r.rated}")
            self.stdout.write(f"    already known from OpenStreetMap: {r.already_known}")
            self.stdout.write(f"    would fill a gap on a place we have: {r.fills_gap}")
            self.stdout.write(f"    places we don't have at all: {r.new_place}")
            if r.duplicates:
                self.stdout.write(f"    duplicates skipped: {r.duplicates}")
            sources.update(r.by_source)
            for source, n in r.by_source.most_common():
                self.stdout.write(f"    source: {source} ({n})")
            if r.licences:
                self.stdout.write(f"    licences: {', '.join(sorted(r.licences))}")
            for e in r.examples:
                self.stdout.write(f"    e.g. {e}")
            totals["rated"] += r.rated
            totals["new"] += r.fills_gap + r.new_place
        self.stdout.write("")
        osm_only = bool(sources) and all("osm" in s.lower() or "openstreetmap" in s.lower() for s in sources)
        if totals["new"] and osm_only:
            self.stdout.write(self.style.WARNING(
                f"{totals['new']} rating(s) we don't have yet, but all come from Wheelmap's copy of OpenStreetMap. "
                "Run `python manage.py import_osm --all` (or --area ...) first, then check again. "
                "An importer is only needed for ratings that are still missing after that."))
        elif totals["new"]:
            self.stdout.write(self.style.SUCCESS(
                f"accessibility.cloud has {totals['new']} rating(s) we don't have yet. An importer would add value."))
        else:
            self.stdout.write(self.style.WARNING(
                f"accessibility.cloud adds nothing new here ({totals['rated']} rating(s), all already known). "
                "OpenStreetMap already covers it."))
        self.stdout.write("Nothing was changed in the database.")
