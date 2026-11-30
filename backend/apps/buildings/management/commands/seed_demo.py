"""
Demonstration data for presentations and UI development.

Everything created here is clearly fictional:
- names start with "[DEMO]" and say "not a real place";
- source = "demo", so the database refuses to mark any of it verified;
- positions are generated inside each coverage area, not copied from real buildings.

Remove it all with:  python manage.py seed_demo --remove
"""

import uuid
from datetime import date, timedelta

from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.barriers.models import BarrierCategory, BarrierReport, BarrierStatusChange, Permanence
from apps.buildings.models import (AccessibilityFeature, Building, BuildingCategory, BuildingEntrance, FeatureType)
from apps.core.choices import DataSource, TriState, VerificationStatus
from apps.core.models import CoverageArea

DEMO_REPORTER_EMAIL = "demo-reporter@example.invalid"

# (name suffix, category, offsets in degrees from the area's interior point, feature states)
TEMPLATES = [
    ("Sample Clinic", BuildingCategory.HOSPITAL, (0.0006, 0.0004), {
        FeatureType.STEP_FREE_ENTRANCE: TriState.YES, FeatureType.RAMP: TriState.YES,
        FeatureType.ELEVATOR: TriState.UNKNOWN, FeatureType.ACCESSIBLE_TOILET: TriState.LIMITED}),
    ("Sample Office Block", BuildingCategory.OFFICE, (-0.0005, 0.0007), {
        FeatureType.STEP_FREE_ENTRANCE: TriState.NO, FeatureType.ALTERNATIVE_ENTRANCE: TriState.YES,
        FeatureType.ELEVATOR: TriState.YES}),
    ("Sample Library", BuildingCategory.LIBRARY, (0.0003, -0.0008), {}),  # all unknown on purpose
]


def _interior_points(area: CoverageArea):
    base = area.boundary.point_on_surface
    for _name, _cat, (dy, dx), _features in TEMPLATES:
        p = Point(base.x + dx, base.y + dy, srid=4326)
        yield p if area.boundary.contains(p) else base


class Command(BaseCommand):
    help = "Create (or with --remove, delete) clearly-labelled demonstration data."

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true", help="Delete all demo data.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["remove"]:
            n_reports = BarrierReport.objects.filter(reporter__email=DEMO_REPORTER_EMAIL).delete()[0]
            n_buildings = Building.objects.filter(source=DataSource.DEMO).delete()[0]
            User.objects.filter(email=DEMO_REPORTER_EMAIL).delete()
            self.stdout.write(self.style.SUCCESS(f"Removed demo data ({n_buildings + n_reports} rows)."))
            return

        reporter, created = User.objects.get_or_create(
            email=DEMO_REPORTER_EMAIL, defaults={"display_name": "Demo reporter", "is_active": False})
        if created:
            reporter.set_unusable_password()  # cannot log in
            reporter.save()

        made = 0
        for area in CoverageArea.objects.filter(is_active=True):
            for (suffix, category, _off, features), point in zip(TEMPLATES, _interior_points(area)):
                name = f"[DEMO] {area.name} {suffix} — not a real place"
                building, was_created = Building.objects.get_or_create(
                    name=name, source=DataSource.DEMO,
                    defaults={"category": category, "location": point, "coverage_area": area,
                              "description": "Demonstration record. Not a real building."})
                if not was_created:
                    continue
                made += 1
                BuildingEntrance.objects.create(building=building, name="Main entrance (demo)", location=point,
                                                is_main=True, source=DataSource.DEMO)
                for feature_type in FeatureType:
                    if feature_type == FeatureType.OTHER:
                        continue
                    AccessibilityFeature.objects.create(
                        building=building, feature_type=feature_type,
                        value_state=features.get(feature_type, TriState.UNKNOWN),
                        verification_status=(VerificationStatus.UNVERIFIED if feature_type in features
                                             else VerificationStatus.UNKNOWN),
                        source=DataSource.DEMO)

            first = Building.objects.filter(source=DataSource.DEMO, coverage_area=area).first()
            if first and not BarrierReport.objects.filter(reporter=reporter, description__contains=area.name).exists():
                report = BarrierReport.objects.create(
                    reporter=reporter, client_submission_id=uuid.uuid4(),
                    category=BarrierCategory.BLOCKED_SIDEWALK, permanence=Permanence.TEMPORARY,
                    description=f"[DEMO] Pavement blocked near the sample clinic in {area.name}. Not a real report.",
                    reported_location=first.location, observed_on=date.today() - timedelta(days=1))
                BarrierStatusChange.objects.create(report=report, to_status=report.status, actor=reporter,
                                                   comment="Demo report created")

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {made} new demo buildings. All marked [DEMO], source=demo, none verified."))
