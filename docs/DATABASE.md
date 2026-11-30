# Database design

PostgreSQL 15+ with PostGIS 3. Every domain table has a UUID primary key plus
`created_at` / `updated_at` (via `apps.core.models.TimeStampedModel`). Geometry is stored
in SRID 4326; Django creates GiST indexes on every geometry column. Metric calculations
use `::geography` or `ST_Transform(..., 21037)`.

Status: all tables below are built and migrated (Phase 1–2). Behaviour on top of them (APIs, import, routing) arrives in later phases.

## Entity relationships

```
User 1─1 MobilityProfile
User 1─* SavedPlace *─1 Building
User 1─* BarrierReport 1─* BarrierMedia
                       1─* BarrierStatusChange
Building 1─* BuildingEntrance 1─* AccessibilityFeature 1─* AccessibilityEvidence
Building 1─* AccessibilityFeature   (building-level features, entrance = NULL)
OsmImportRun 1─* Building / BuildingEntrance / PedestrianWay  (last_import_run)
RouteRequest 1─* RouteWarning *─0..1 BarrierReport
AuditLog *─1 User (actor), generic target (type + UUID)
CoverageArea — standalone, referenced by imports and routing
```

## Tables

### ✅ CoverageArea
`slug` (unique) · `name` · `city` · `country_code` · `boundary MultiPolygon(4326)` · `is_active` ·
`boundary_source` · `display_order`. Adding a neighbourhood or town = adding a row.

### ✅ User (`accounts.User`)
`email` (unique, login) · `display_name` · `role` ∈ {user, moderator, admin} (CHECK constraint) ·
Django password hash, `is_active`, `last_login`. Anonymous visitors have no row.

### ✅ MobilityProfile
`user` (1-1, nullable for visitors — visitors send preferences per request) · `preset` ∈
{manual_standard, manual_cautious, powered_standard, custom} · `wheelchair_type` ∈ {manual, powered} ·
`maximum_incline` ∈ {3, 6, 10, 15, any} · `maximum_sloped_kerb` ∈ {0.03, 0.06, 0.1, any} ·
`minimum_width_m` (decimal, nullable) · `surface_type`, `smoothness_type`, `track_type` (enums limited
to ORS-documented values) · `avoid_steps` (bool, default true).
Constraints: enum CHECKs; `minimum_width_m BETWEEN 0.5 AND 3`.

### ✅ Building
`name` · `category` (enum: government, hospital, university, shopping, transport, bank, worship,
hotel, office, other) · `location Point(4326)` · `footprint MultiPolygon(4326) NULL` · `address` ·
`description` · `website` · `phone` · `coverage_area` FK · `osm_type` + `osm_id` (nullable, unique
together) · `osm_tags JSONB` (raw external metadata only) · `source` ∈ {osm, admin, demo} ·
`is_archived` · `admin_locked_fields text[]` (fields corrected by an admin that imports must not
overwrite) · `last_import_run` FK · `search_vector tsvector` (GIN) for name/category search.
Indexes: GiST(location), GiST(footprint), GIN(search_vector), btree(category).

### ✅ BuildingEntrance
`building` FK · `name` (e.g. "Main entrance — Harambee Ave") · `location Point(4326)` ·
`is_main` · `osm_id NULL` · `source`. Constraint: at most one `is_main` per building
(partial unique index).

### ✅ AccessibilityFeature
`building` FK · `entrance` FK NULL (NULL = building-level) · `feature_type` enum
(step_free_entrance, alternative_entrance, ramp, ramp_condition, elevator, entrance_width,
door_type, internal_pathways, accessible_toilet, accessible_seating, accessible_parking, other) ·
`value_state` ∈ {yes, no, limited, unknown} · `numeric_value NULL` + `unit NULL` (e.g. width cm) ·
`text_value NULL` (e.g. "automatic sliding") · `verification_status` ∈ {verified, unverified, unknown} ·
`source` ∈ {osm, admin_survey, user_report, building_owner, demo} · `last_verified_at NULL` ·
`reverify_by NULL`. Constraints: unique(building, entrance, feature_type);
`verification_status = 'verified'` requires `last_verified_at` (CHECK). **Unknown is a stored
value, never coerced to yes/no.** OSM-derived rows are always created `unverified`.

### ✅ AccessibilityEvidence
`feature` FK · `evidence_type` ∈ {site_visit, photo, document, osm_tag, user_report} ·
`source_reference` (e.g. OSM tag `wheelchair=yes`, survey ID) · `reviewer` FK User NULL ·
`verified_at NULL` · `expires_at NULL` · `media_path NULL` (Supabase Storage key) · `notes`.
Verification history for a building = its features' evidence rows.

### ✅ PedestrianWay (supporting OSM import)
`osm_id` · `kind` ∈ {footway, pedestrian, steps, crossing, kerb} · `geometry LineString/Point(4326)` ·
`tags JSONB` · `last_import_run` FK. Used for map context and barrier snapping, not for routing
(ORS owns the routing graph).

### ✅ OsmImportRun
`coverage_area` FK · `started_at`, `finished_at` · `status` ∈ {running, succeeded, failed, partial} ·
counts (created/updated/skipped/locked) · `overpass_query_hash` · `attribution` (ODbL notice) ·
`error_summary`.

### ✅ BarrierReport
`reporter` FK User · `reference` (human-friendly, unique, e.g. `BR-7K2QX`) · `category` enum
(missing_curb_cut, broken_ramp, stairs, blocked_sidewalk, open_drainage, construction,
steep_slope, uneven_surface, other) · `description` · `reported_location Point(4326)` ·
`affected_geometry Geometry(4326) NULL` (point/line/polygon, editable by moderators) ·
`avoid_buffer_m` (category default, moderator-adjustable) · `permanence` ∈ {temporary, permanent} ·
`observed_on` · `expires_at NULL` · `status` ∈ {pending, approved, rejected, resolved} ·
`moderator_comment` · `moderated_by`, `moderated_at`, `resolved_at` · `client_submission_id UUID`
(unique per reporter — offline idempotency key).
Constraints: CHECKs on enums; `expires_at` only when temporary; resolved requires `resolved_at`.
Index: GiST(affected_geometry) partial `WHERE status='approved'`.
"Active" = `status='approved' AND (expires_at IS NULL OR expires_at > now())`.

### ✅ BarrierMedia
`report` FK · `storage_path` · `mime_type` ∈ {image/jpeg, image/png, image/webp} · `size_bytes`
(CHECK ≤ MAX_UPLOAD_MB) · `width`, `height` · `sha256` (duplicate detection) · EXIF stripped on upload.

### ✅ BarrierStatusChange
`report` FK · `from_status` · `to_status` · `actor` FK · `comment` · `at`. Written in the same
transaction as the status change.

### ✅ SavedPlace
`user` FK · `building` FK · `label NULL`. Unique(user, building).

### ✅ RouteRequest
`user` FK NULL · `origin_rounded`, `destination_rounded` Point(4326) (rounded to ~100 m) ·
`profile` · `restrictions_applied JSONB` (exact ORS options sent) · `status` ∈ {ok, no_route,
provider_error, invalid} · `distance_m`, `duration_s` · `barriers_avoided_count` ·
`provider_latency_ms` · `purge_after` (created + ROUTE_RETENTION_DAYS). Full geometries are not
stored. A scheduled `purge_route_requests` command deletes expired rows.

### ✅ RouteWarning
`route_request` FK · `kind` ∈ {barrier_near_route, barrier_not_avoided, missing_data,
outside_coverage, provider_limit} · `barrier` FK NULL · `message`.

### ✅ AuditLog
`actor` FK User NULL · `action` (e.g. `barrier.approve`, `building.update`, `osm.import`) ·
`target_type` · `target_id UUID` · `changes JSONB` (before/after of changed fields) ·
`ip_hash` (salted hash, not raw IP) · `at`. Append-only: no update/delete through the API.

## Metric spatial queries

Geometry is stored in degrees (SRID 4326), so "within 20 metres" cannot be asked of it
directly. `apps/core/spatial.py` provides `dwithin_m()` and `distance_m()`, which cast to
`geography` and work in true metres. If these become slow with real data volumes, add
functional GiST indexes on `(location::geography)` in Phase 8.

## Constraints enforced by the database (not just the app)

- Enum columns can only hold their listed values.
- OSM- or demo-sourced accessibility features can never be `verified`.
- `verified` requires a verification date; `unknown` values cannot be `verified`.
- One main entrance per building; one feature of each type per building or entrance.
- Evidence with a verification date must name a reviewer.
- Barrier: expiry only for temporary barriers; moderated states need a timestamp;
  resolved needs `resolved_at`; buffer 1–100 m; one submission per device-generated ID.
- Media: JPEG/PNG/WebP only, 1 byte–10 MB, same photo not twice in one report.
- Route request marked `ok` must record distance and duration.
- Audit log rows cannot be edited or deleted through the application.
