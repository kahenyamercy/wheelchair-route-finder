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
