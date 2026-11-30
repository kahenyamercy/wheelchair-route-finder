from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.routing.models import RouteRequest, RouteStatus, RouteWarning, rounded_point

pytestmark = pytest.mark.django_db


def test_coordinates_are_rounded_before_storage():
    p = rounded_point(-1.288412, 36.823317)
    assert (p.y, p.x) == (-1.288, 36.823)


def test_successful_route_must_record_distance_and_duration():
    base = dict(origin_rounded=rounded_point(-1.288, 36.823), destination_rounded=rounded_point(-1.261, 36.802))
    with pytest.raises(IntegrityError), transaction.atomic():
        RouteRequest.objects.create(status=RouteStatus.OK, **base)
    RouteRequest.objects.create(status=RouteStatus.OK, distance_m=4100, duration_s=3300, **base)
    RouteRequest.objects.create(status=RouteStatus.NO_ROUTE, **base)  # no metrics needed


def test_purge_after_follows_retention_setting(settings):
    settings.ROUTE_RETENTION_DAYS = 30
    r = RouteRequest.objects.create(status=RouteStatus.NO_ROUTE, origin_rounded=rounded_point(0, 0),
                                    destination_rounded=rounded_point(0, 0))
    assert timedelta(days=29, hours=23) < r.purge_after - timezone.now() <= timedelta(days=30)


def test_warning_kind_constrained():
    r = RouteRequest.objects.create(status=RouteStatus.NO_ROUTE, origin_rounded=rounded_point(0, 0),
                                    destination_rounded=rounded_point(0, 0))
    RouteWarning.objects.create(route_request=r, kind="missing_data", message="Kerb data missing")
    with pytest.raises(IntegrityError), transaction.atomic():
        RouteWarning.objects.create(route_request=r, kind="guaranteed_safe", message="nope")
