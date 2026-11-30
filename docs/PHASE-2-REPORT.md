# Phase 2 report — Data model

Date: 30 November 2026 · Status: **complete, all tests passing**

## Working functionality (verified)

All 12 entities required by the specification, plus three supporting tables, exist as
Django models with UUID keys, timestamps, foreign keys, indexes and database-level
constraints. Migrations were generated and applied on PostgreSQL 16 / PostGIS 3.4.

| App | Tables |
| --- | --- |
| accounts | User (Phase 1), **MobilityProfile** |
| buildings | **Building**, **BuildingEntrance**, **AccessibilityFeature**, **AccessibilityEvidence**, **SavedPlace** |
| barriers | **BarrierReport**, **BarrierMedia**, BarrierStatusChange |
| routing | **RouteRequest**, **RouteWarning** |
| audit | **AuditLog** + `record()` helper |
| osm_import | OsmImportRun, PedestrianWay |

Highlights:
- **Tri-state accessibility** (`yes` / `no` / `limited` / `unknown`), stored per feature and
  per entrance, each with its own verification status, source and dates. No overall
  "accessible" flag. Unknown is the default and is never converted to yes or no.
- **The database itself refuses** to mark OSM or demo data as verified, to verify an unknown
  value, or to verify without a date.
- **Full-text building search** via a generated, GIN-indexed `tsvector` (name weighted above
  address).
- **Barrier lifecycle states** with `BarrierReport.objects.active()`: approved and not
  expired. Category-specific default avoidance buffers (5–25 m), adjustable per report.
  Point, line and polygon affected geometries.
- **Offline idempotency:** one report per (reporter, device-generated submission ID).
- **Privacy:** route origins/destinations rounded to about 110 m with an automatic purge
  date; audit log stores salted IP hashes, never raw IPs.
- **Mobility preferences** limited to values the OpenRouteService documentation lists
  (incline 3/6/10/15/any %, sloped kerb 0.03/0.06/0.1/any m). Smoothness and width are
  optional and fall back to the provider default; they are checked against the live API
  in Phase 4.
- **Metric spatial helpers** (`dwithin_m`, `distance_m`) that work in true metres.
- **Admin screens** for every table. Barrier moderation fields and the audit log are
  read-only there, so moderation goes through the audited API (Phase 5).
- **`seed_demo`**: 3 buildings per coverage area, all named `[DEMO] … — not a real place`,
  `source=demo`, never verified, with a mix of yes/no/limited/unknown values and one pending
  demo barrier per area. `seed_demo --remove` deletes all of it.

## Tests

| Suite | Count | Result |
| --- | --- | --- |
| Backend (pytest, real PostGIS) | 80 (was 28) | ✅ pass |
| Frontend (Vitest) | 16 | ✅ pass (unchanged) |
| `makemigrations --check` | — | ✅ no missing migrations |

New tests cover every database constraint listed in `DATABASE.md`, full-text ranking,
nearest-building and buildings-in-area queries, the active-barrier filter across all six
states, barriers within 20 m of a route line (point and line geometries), media rules,
retention defaults, append-only audit entries and the demo seed.

## Files created or changed

```
backend/config/settings.py                         (+ new apps, django.contrib.postgres)
backend/conftest.py                                (+ fixtures)
backend/apps/core/choices.py, spatial.py           (new)
backend/apps/accounts/preferences.py               (new)
backend/apps/accounts/models.py, admin.py          (+ MobilityProfile)
backend/apps/{buildings,barriers,routing,audit,osm_import}/  (new apps: models, admin, migrations, tests)
backend/apps/buildings/management/commands/seed_demo.py
docs/DATABASE.md, docs/PHASES.md, docs/PHASE-2-REPORT.md, README.md
```

## Notes

- No APIs or UI for these tables yet: that is Phases 3–7. The frontend is unchanged.
- `observed_on` cannot be in the future. That rule depends on today's date, which a
  database CHECK cannot use, so it will be enforced in the report serializer (Phase 5).

## Missing credentials

None for Phase 2. Next phase (OSM import) needs internet access from your machine only.

## Next: Phase 3 — OpenStreetMap import, building search and profile pages
