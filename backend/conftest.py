import pytest
from django.core.management import call_command
from rest_framework.test import APIClient


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def coverage_areas(db):
    call_command("load_coverage_areas", verbosity=0)


@pytest.fixture(autouse=True)
def _no_throttle(settings):
    # Throttling is exercised separately; disable it so tests are deterministic.
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}


@pytest.fixture
def user(db):
    from apps.accounts.models import User
    return User.objects.create_user(email="wanjiru@example.com", password="Kilimanjaro-ramp-42")


@pytest.fixture
def moderator(db):
    from apps.accounts.models import Role, User
    return User.objects.create_user(email="mod@example.com", password="Kilimanjaro-ramp-42", role=Role.MODERATOR)


@pytest.fixture
def make_building(db):
    from django.contrib.gis.geos import Point

    from apps.buildings.models import Building
    from apps.core.choices import DataSource

    def _make(name="Test Hall", lat=-1.2884, lng=36.8233, **extra):
        extra.setdefault("source", DataSource.ADMIN)
        return Building.objects.create(name=name, location=Point(lng, lat, srid=4326), **extra)

    return _make


@pytest.fixture
def make_report(db, user):
    import uuid
    from datetime import date

    from django.contrib.gis.geos import Point

    from apps.barriers.models import BarrierCategory, BarrierReport, Permanence

    def _make(lat=-1.2884, lng=36.8233, **extra):
        extra.setdefault("category", BarrierCategory.STAIRS)
        extra.setdefault("permanence", Permanence.PERMANENT)
        return BarrierReport.objects.create(
            reporter=extra.pop("reporter", user), client_submission_id=extra.pop("client_submission_id", uuid.uuid4()),
            description="Steps with no ramp", reported_location=Point(lng, lat, srid=4326),
            observed_on=date.today(), **extra)

    return _make
