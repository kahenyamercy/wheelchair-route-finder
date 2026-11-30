import pytest
from django.contrib.gis.geos import Point
from django.contrib.postgres.search import SearchQuery, SearchRank
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.buildings.models import (AccessibilityEvidence, AccessibilityFeature, Building, BuildingEntrance,
                                   EvidenceType, FeatureType, SavedPlace)
from apps.core.spatial import distance_m, dwithin_m
from apps.core.choices import DataSource, TriState, VerificationStatus
from apps.core.models import CoverageArea

pytestmark = pytest.mark.django_db


def violates(fn):
    with pytest.raises(IntegrityError), transaction.atomic():
        fn()


# ------------------------------------------------------------------ Building
def test_osm_building_must_carry_osm_id(make_building):
    violates(lambda: make_building(source=DataSource.OSM))
    b = make_building(source=DataSource.OSM, osm_type="way", osm_id=123)
    assert b.pk


def test_osm_identity_is_unique(make_building):
    make_building(source=DataSource.OSM, osm_type="way", osm_id=7)
    violates(lambda: make_building(name="Dup", source=DataSource.OSM, osm_type="way", osm_id=7))
    make_building(name="Node", source=DataSource.OSM, osm_type="node", osm_id=7)  # different type is fine


def test_invalid_category_rejected_by_database(make_building):
    violates(lambda: make_building(category="castle"))


def test_full_text_search_ranks_name_over_address(make_building):
    make_building(name="Kenyatta International Convention Centre", address="Harambee Avenue")
    make_building(name="City Hall", address="Kenyatta Avenue")
    q = SearchQuery("kenyatta", config="simple")
    results = list(Building.objects.filter(search_vector=q)
                   .annotate(rank=SearchRank(F("search_vector"), q)).order_by("-rank"))
    assert [b.name for b in results] == ["Kenyatta International Convention Centre", "City Hall"]


def test_spatial_nearest_buildings_within_radius(make_building):
    make_building(name="Near", lat=-1.2884, lng=36.8233)
    make_building(name="Middle", lat=-1.2860, lng=36.8250)   # ~330 m away
    make_building(name="Far", lat=-1.2614, lng=36.8023)      # Westlands, ~3.8 km
    here = Point(36.8233, -1.2884, srid=4326)
    nearby = (Building.objects.filter(dwithin_m("location", here, 1000))
              .annotate(d=distance_m("location", here)).order_by("d"))
    assert [b.name for b in nearby] == ["Near", "Middle"]
    assert 250 < nearby[1].d < 450


def test_buildings_by_coverage_area(coverage_areas, make_building):
    make_building(name="In CBD", lat=-1.2884, lng=36.8233)
    make_building(name="In Westlands", lat=-1.2614, lng=36.8023)
    cbd = CoverageArea.objects.get(slug="nairobi-cbd")
    assert list(Building.objects.filter(location__within=cbd.boundary).values_list("name", flat=True)) == ["In CBD"]


# ------------------------------------------------------------------ Entrances
def test_only_one_main_entrance(make_building):
    b = make_building()
    BuildingEntrance.objects.create(building=b, name="Main", location=b.location, is_main=True, source="admin")
    BuildingEntrance.objects.create(building=b, name="Side", location=b.location, is_main=False, source="admin")
    violates(lambda: BuildingEntrance.objects.create(building=b, name="Other main", location=b.location,
                                                     is_main=True, source="admin"))


# ------------------------------------------------------------------ Features (tri-state + verification)
def test_feature_defaults_to_unknown_not_false(make_building):
    f = AccessibilityFeature.objects.create(building=make_building(), feature_type=FeatureType.ELEVATOR,
                                            source=DataSource.OSM)
    assert f.value_state == TriState.UNKNOWN
    assert f.verification_status == VerificationStatus.UNVERIFIED


def test_verified_requires_verification_date(make_building):
    b = make_building()
    violates(lambda: AccessibilityFeature.objects.create(
        building=b, feature_type=FeatureType.RAMP, value_state=TriState.YES,
        verification_status=VerificationStatus.VERIFIED, source=DataSource.ADMIN_SURVEY))
    AccessibilityFeature.objects.create(
        building=b, feature_type=FeatureType.RAMP, value_state=TriState.YES,
        verification_status=VerificationStatus.VERIFIED, source=DataSource.ADMIN_SURVEY,
        last_verified_at=timezone.now())


@pytest.mark.parametrize("source", [DataSource.OSM, DataSource.DEMO])
def test_osm_or_demo_data_can_never_be_verified(make_building, source):
    violates(lambda: AccessibilityFeature.objects.create(
        building=make_building(), feature_type=FeatureType.RAMP, value_state=TriState.YES,
        verification_status=VerificationStatus.VERIFIED, source=source, last_verified_at=timezone.now()))


def test_unknown_value_cannot_be_verified(make_building):
    violates(lambda: AccessibilityFeature.objects.create(
        building=make_building(), feature_type=FeatureType.RAMP, value_state=TriState.UNKNOWN,
        verification_status=VerificationStatus.VERIFIED, source=DataSource.ADMIN_SURVEY,
        last_verified_at=timezone.now()))


def test_features_are_independent_per_entrance(make_building):
    """A building can have a verified main entrance and an unknown elevator at the same time."""
    b = make_building()
    main = BuildingEntrance.objects.create(building=b, name="Main", location=b.location, is_main=True, source="admin")
    side = BuildingEntrance.objects.create(building=b, name="Side", location=b.location, source="admin")
    AccessibilityFeature.objects.create(building=b, entrance=main, feature_type=FeatureType.STEP_FREE_ENTRANCE,
                                        value_state=TriState.YES, verification_status=VerificationStatus.VERIFIED,
                                        source=DataSource.ADMIN_SURVEY, last_verified_at=timezone.now())
    AccessibilityFeature.objects.create(building=b, entrance=side, feature_type=FeatureType.STEP_FREE_ENTRANCE,
                                        value_state=TriState.NO, source=DataSource.USER_REPORT)
    AccessibilityFeature.objects.create(building=b, feature_type=FeatureType.ELEVATOR, source=DataSource.OSM)
    states = {(f.entrance.name if f.entrance else None, f.feature_type): f.verification_status
              for f in b.features.select_related("entrance")}
    assert states == {("Main", "step_free_entrance"): "verified",
                      ("Side", "step_free_entrance"): "unverified",
                      (None, "elevator"): "unverified"}
    # The same feature twice at building level is rejected.
    violates(lambda: AccessibilityFeature.objects.create(building=b, feature_type=FeatureType.ELEVATOR,
                                                         source=DataSource.OSM))


def test_evidence_with_verification_needs_reviewer(make_building, moderator):
    f = AccessibilityFeature.objects.create(building=make_building(), feature_type=FeatureType.RAMP,
                                            source=DataSource.OSM)
    violates(lambda: AccessibilityEvidence.objects.create(feature=f, evidence_type=EvidenceType.SITE_VISIT,
                                                          source=DataSource.ADMIN_SURVEY, verified_at=timezone.now()))
    AccessibilityEvidence.objects.create(feature=f, evidence_type=EvidenceType.SITE_VISIT,
                                         source=DataSource.ADMIN_SURVEY, verified_at=timezone.now(),
                                         reviewer=moderator)
    AccessibilityEvidence.objects.create(feature=f, evidence_type=EvidenceType.OSM_TAG, source=DataSource.OSM,
                                         source_reference="wheelchair=yes on way/123")
    assert f.evidence.count() == 2


def test_saved_place_unique_per_user(make_building, user):
    b = make_building()
    SavedPlace.objects.create(user=user, building=b)
    violates(lambda: SavedPlace.objects.create(user=user, building=b))


# ------------------------------------------------------------------ Demo seed
def test_seed_demo_is_labelled_idempotent_and_never_verified(coverage_areas):
    call_command("seed_demo", verbosity=0)
    call_command("seed_demo", verbosity=0)
    demo = Building.objects.filter(source=DataSource.DEMO)
    assert demo.count() == 9  # 3 per area, not duplicated
    assert all(b.name.startswith("[DEMO]") and "not a real place" in b.name for b in demo)
    assert all(b.coverage_area.boundary.contains(b.location) for b in demo.select_related("coverage_area"))
    assert not AccessibilityFeature.objects.filter(verification_status=VerificationStatus.VERIFIED).exists()
    assert AccessibilityFeature.objects.filter(value_state=TriState.UNKNOWN).exists()

    call_command("seed_demo", "--remove", verbosity=0)
    assert not Building.objects.filter(source=DataSource.DEMO).exists()
