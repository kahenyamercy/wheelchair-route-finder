"""
Import OpenStreetMap data for one coverage area.

Guarantees:
- Re-running is safe: records are matched on (osm_type, osm_id); nothing is duplicated.
- Admin corrections win: fields listed in Building.admin_locked_fields are never overwritten,
  and features that are verified or came from a non-OSM source are never touched.
- Nothing becomes 'verified' because of an OSM tag.
- Missing attributes are stored as 'unknown'.
- A failed fetch changes nothing and is recorded on the import run.
"""

import logging
from collections import Counter
from datetime import datetime

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit.models import record as audit
from apps.buildings.models import (AccessibilityEvidence, AccessibilityFeature, Building, BuildingEntrance,
                                   EvidenceType, FeatureType)
from apps.core.choices import DataSource, TriState, VerificationStatus
from apps.core.models import CoverageArea
from apps.core.spatial import distance_m, dwithin_m

from .models import OsmImportRun, PedestrianWay
from .overpass import OverpassClient, OverpassError, entrances_query, pedestrian_query, places_query, poly_filter
from .transform import (FeatureRecord, PlaceRecord, normalise_name, transform_elevator, transform_entrance,
                        transform_path, transform_place)

logger = logging.getLogger(__name__)

IMPORTED_FIELDS = ["name", "category", "location", "footprint", "address", "website", "phone"]
ALL_FEATURE_TYPES = [t for t in FeatureType if t != FeatureType.OTHER]
PAUSE_BETWEEN_QUERIES_S = 2  # be gentle with the shared public server
NODE_DUPLICATE_RADIUS_M = 60
ENTRANCE_MATCH_RADIUS_M = 5


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def run_import(area: CoverageArea, client: OverpassClient | None = None, started_by=None,
               pause=PAUSE_BETWEEN_QUERIES_S) -> OsmImportRun:
    client = client or OverpassClient()
    run = OsmImportRun.objects.create(coverage_area=area, started_by=started_by, started_at=timezone.now())
    poly = poly_filter(area.boundary)

    try:
        places = client.query(places_query(poly))
        client._sleep(pause)
        entrances = client.query(entrances_query(poly))
        client._sleep(pause)
        paths = client.query(pedestrian_query(poly))
    except OverpassError as exc:
        run.status, run.error_summary, run.finished_at = OsmImportRun.Status.FAILED, str(exc), timezone.now()
        run.save()
        audit(started_by, "osm.import_failed", run, {"area": area.slug, "error": str(exc)})
        raise

    counts: Counter = Counter()
    with transaction.atomic():
        _import_places(area, run, places.elements, counts)
        _import_entrances(area, run, entrances.elements, counts)
        _import_paths(area, run, paths.elements, counts)
        run.status = OsmImportRun.Status.SUCCEEDED
        run.finished_at = timezone.now()
        run.osm_data_timestamp = _parse_ts(places.osm_base_timestamp)
        run.created_count = counts["created"]
        run.updated_count = counts["updated"]
        run.skipped_count = counts["skipped"]
        run.locked_count = counts["locked"]
        run.save()
        audit(started_by, "osm.import", run, {"area": area.slug, **{k: v for k, v in counts.items()}})
    logger.info("OSM import %s: %s", area.slug, dict(counts))
    return run


# --------------------------------------------------------------------------- places
def _import_places(area, run, elements, counts):
    records = [r for r in (transform_place(el) for el in elements)]
    counts["skipped"] += sum(1 for r in records if r is None)
    records = [r for r in records if r is not None]
    # Ways/relations first, so a node for the same place (e.g. an amenity point inside the
    # building outline) is recognised as a duplicate rather than imported twice.
    records.sort(key=lambda r: r.osm_type == "node")
    kept: list[PlaceRecord] = []
    for rec in records:
        original = _duplicate_of(rec, kept) if rec.osm_type == "node" else None
        if original is not None:
            # Wheelmap often stores the rating on the point, not the outline: keep it.
            counts["merged_ratings"] += _merge_features(original, rec)
            counts["skipped"] += 1
            counts["duplicate_nodes"] += 1
            continue
        kept.append(rec)
    for rec in kept:
        _upsert_building(area, run, rec, counts)


def _merge_features(target: PlaceRecord, extra: PlaceRecord) -> int:
    """Copy answers the duplicate point has and the outline lacks. Never overrides the outline."""
    have = {f.feature_type for f in target.features if f.value_state != TriState.UNKNOWN}
    added = 0
    for f in extra.features:
        if f.value_state != TriState.UNKNOWN and f.feature_type not in have:
            target.features = [x for x in target.features if x.feature_type != f.feature_type] + [f]
            have.add(f.feature_type)
            added += 1
    return added


def _duplicate_of(rec: PlaceRecord, earlier: list[PlaceRecord]) -> PlaceRecord | None:
    """The outline this point duplicates (same name, inside or within ~100 m), if any."""
    key = normalise_name(rec.name)
    for other in earlier:
        if other.osm_type == "node" or normalise_name(other.name) != key:
            continue
        if other.footprint is not None and other.footprint.intersects(rec.location):
            return other
        if other.location.distance(rec.location) < 0.001:  # degrees, roughly 100 m here
            return other
    return None


def _upsert_building(area, run, rec: PlaceRecord, counts):
    building = Building.objects.filter(osm_type=rec.osm_type, osm_id=rec.osm_id).first()
    if building is None:
        building = _match_admin_building(rec)
        if building is not None:
            building.osm_type, building.osm_id = rec.osm_type, rec.osm_id
            counts["matched_admin"] += 1

    values = {f: getattr(rec, f) for f in IMPORTED_FIELDS}
    if building is None:
        building = Building.objects.create(source=DataSource.OSM, osm_type=rec.osm_type, osm_id=rec.osm_id,
                                           osm_tags=rec.tags, coverage_area=area, last_import_run=run, **values)
        counts["created"] += 1
    else:
        locked = set(building.admin_locked_fields or [])
        changed = False
        for name, value in values.items():
            current = getattr(building, name)
            if _differs(current, value):
                if name in locked:
                    counts["locked"] += 1
                    continue
                setattr(building, name, value)
                changed = True
        building.osm_tags, building.last_import_run, building.coverage_area = rec.tags, run, area
        building.save()
        counts["updated" if changed else "unchanged"] += 1

    _sync_features(building, None, rec.features, counts, fill_unknown=True)


def _differs(a, b) -> bool:
    if hasattr(a, "equals_exact") and hasattr(b, "equals_exact"):
        return not a.equals_exact(b, tolerance=1e-7)
    return a != b


def _match_admin_building(rec: PlaceRecord) -> Building | None:
    key = normalise_name(rec.name)
    nearby = (Building.objects.filter(osm_id__isnull=True, source=DataSource.ADMIN)
              .filter(dwithin_m("location", rec.location, NODE_DUPLICATE_RADIUS_M)))
    return next((b for b in nearby if normalise_name(b.name) == key), None)


# --------------------------------------------------------------------------- features
def _sync_features(building, entrance, records: list[FeatureRecord], counts, fill_unknown: bool):
    existing = {f.feature_type: f for f in AccessibilityFeature.objects.filter(building=building, entrance=entrance)}
    from_osm = {r.feature_type: r for r in records}

    for ftype, rec in from_osm.items():
        feature = existing.get(ftype)
        if feature and _protected(feature):
            counts["locked"] += 1
            continue
        if feature is None:
            feature = AccessibilityFeature(building=building, entrance=entrance, feature_type=ftype,
                                           source=DataSource.OSM)
        feature.value_state = rec.value_state
        feature.numeric_value, feature.unit, feature.text_value = rec.numeric_value, rec.unit, rec.text_value
        feature.verification_status = VerificationStatus.UNVERIFIED
        feature.save()
        if not feature.evidence.filter(source_reference=rec.source_reference).exists():
            AccessibilityEvidence.objects.create(feature=feature, evidence_type=EvidenceType.OSM_TAG,
                                                 source=DataSource.OSM, source_reference=rec.source_reference)

    # A tag that disappeared from OSM no longer supports the value: back to unknown.
    for ftype, feature in existing.items():
        if ftype not in from_osm and feature.source == DataSource.OSM and not _protected(feature) \
                and feature.value_state != TriState.UNKNOWN:
            feature.value_state = TriState.UNKNOWN
            feature.verification_status = VerificationStatus.UNKNOWN
            feature.numeric_value, feature.unit, feature.text_value = None, "", ""
            feature.save()

    if fill_unknown:
        missing = [t for t in ALL_FEATURE_TYPES if t not in existing and t not in from_osm]
        AccessibilityFeature.objects.bulk_create([
            AccessibilityFeature(building=building, entrance=None, feature_type=t, value_state=TriState.UNKNOWN,
                                 verification_status=VerificationStatus.UNKNOWN, source=DataSource.OSM)
            for t in missing])


def _protected(feature: AccessibilityFeature) -> bool:
    return feature.source != DataSource.OSM or feature.verification_status == VerificationStatus.VERIFIED


# --------------------------------------------------------------------------- entrances
def _building_at(area, point):
    return (Building.objects.filter(coverage_area=area, is_archived=False)
            .filter(Q(footprint__isnull=False) & Q(dwithin_m("footprint", point, ENTRANCE_MATCH_RADIUS_M)))
            .annotate(d=distance_m("footprint", point)).order_by("d").first())


def _apply_lift(building, rec: FeatureRecord, counts):
    feature = AccessibilityFeature.objects.filter(building=building, entrance=None, feature_type=rec.feature_type).first()
    if feature and _protected(feature):
        counts["locked"] += 1
        return
    if feature is None:
        feature = AccessibilityFeature(building=building, entrance=None, feature_type=rec.feature_type,
                                       source=DataSource.OSM)
    feature.value_state, feature.verification_status, feature.source = rec.value_state, VerificationStatus.UNVERIFIED, DataSource.OSM
    feature.save()
    if not feature.evidence.filter(source_reference=rec.source_reference).exists():
        AccessibilityEvidence.objects.create(feature=feature, evidence_type=EvidenceType.OSM_TAG, source=DataSource.OSM,
                                             source_reference=rec.source_reference)
    counts["lifts"] += 1


def _import_entrances(area, run, elements, counts):
    for el in elements:
        lift = transform_elevator(el)
        if lift:
            point, rec = lift
            building = _building_at(area, point)
            if building is None:
                counts["lifts_unmatched"] += 1
            else:
                _apply_lift(building, rec, counts)
            continue
        rec = transform_entrance(el)
        if rec is None:
            continue
        building = _building_at(area, rec.location)
        if building is None:
            counts["entrances_unmatched"] += 1
            continue
        entrance = BuildingEntrance.objects.filter(building=building, osm_id=rec.osm_id).first()
        is_main = rec.is_main and not building.entrances.filter(is_main=True).exclude(osm_id=rec.osm_id).exists()
        if entrance is None:
            entrance = BuildingEntrance.objects.create(building=building, osm_id=rec.osm_id, name=rec.name,
                                                       location=rec.location, is_main=is_main, source=DataSource.OSM)
            counts["entrances_created"] += 1
        elif entrance.source == DataSource.OSM:
            entrance.name, entrance.location, entrance.is_main = rec.name, rec.location, is_main
            entrance.save()
        _sync_features(building, entrance, rec.features, counts, fill_unknown=False)


# --------------------------------------------------------------------------- pedestrian network
def _import_paths(area, run, elements, counts):
    seen = set()
    for el in elements:
        rec = transform_path(el)
        if rec is None:
            continue
        seen.add((rec.osm_type, rec.osm_id))
        PedestrianWay.objects.update_or_create(
            osm_type=rec.osm_type, osm_id=rec.osm_id,
            defaults={"kind": rec.kind, "geometry": rec.geometry, "tags": rec.tags, "coverage_area": area,
                      "last_import_run": run})
        counts["paths"] += 1
    # Pedestrian ways are a pure mirror of OSM: drop ones that no longer exist there.
    stale = [pw.pk for pw in PedestrianWay.objects.filter(coverage_area=area).only("osm_type", "osm_id")
             if (pw.osm_type, pw.osm_id) not in seen]
    PedestrianWay.objects.filter(pk__in=stale).delete()
    counts["paths_removed"] += len(stale)
