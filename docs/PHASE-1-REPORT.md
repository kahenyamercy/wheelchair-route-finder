# Phase 1 report — Foundation

Date: 29 November 2026 · Status: **complete, all tests passing**

## Working functionality (verified)

- Django 5.2 LTS + DRF + GeoDjango connected to PostgreSQL 16 / PostGIS 3.4.
- Custom `User` (UUID PK, email login, `role` with a CHECK constraint). It was created before
  the first migration, so it will not need replacing later.
- JWT auth: register (role can never be self-assigned), login, refresh with rotation,
  logout that blacklists the refresh token, `me`. Passwords hashed with PBKDF2; min length 10.
- RBAC permission classes `IsModeratorOrAdmin`, `IsAdmin` (used from Phase 5).
- `create_initial_admin`: env-var or interactive, validates strength, refuses if an admin exists.
- `CoverageArea` PostGIS table + `load_coverage_areas` (idempotent, validates geometry).
- `GET /api/health/`: checks DB + PostGIS, returns 503 without leaking error details.
- `GET /api/coverage-areas/` (GeoJSON) and `GET /api/coverage-areas/check/?lat&lng`:
  point-in-polygon, or geodesic distance to the nearest area (PostGIS `ST_Distance` on
  geography, KNN `<->` ordering). Coordinates validated, including a Kenya bounding box.
- Uniform error envelope `{"error": {code, message, details}}`; DB errors become 503.
- Throttle scopes defined (anon, user, auth, routing, reports). CORS allow-list, HSTS, secure
  cookies, SSL redirect in production. OpenAPI schema at `/api/schema/`, Swagger at `/api/docs/`.
- React 19 + TS (strict) + Vite + Tailwind v4 + React Router + TanStack Query + Leaflet.
  - Design tokens from the selected design system: purple brand, orange for actions and the
    focus ring, eastern blue for location/info, Georgia regular headings, DM Sans body.
  - App shell: skip link, labelled nav, desktop top nav, mobile bottom tab bar (64 px targets).
  - Explore page: live map with coverage areas from the API, "Use my location" →
    backend coverage check → inside/outside message with distance; GPS denied / unavailable /
    timeout messages; service status (icon + text, not colour alone).
  - Route / Report / Account pages honestly marked "Planned · phase N", with no dead controls.
    Building search is visibly disabled with an explanation until the import exists.
- Verified in a real browser against the running backend at 1440×900 and 390×844.

## Tests

| Suite | Count | Result |
| --- | --- | --- |
| Backend (pytest, real PostGIS) | 25 | ✅ pass |
| Frontend (Vitest + Testing Library) | 15 | ✅ pass |
| `tsc -b` + `vite build` | — | ✅ pass |
| `manage.py check --deploy` | — | 1 advisory (HSTS preload, intentionally off) + GDAL 3.8 notice in this workspace only |

## Files created

```
README.md  .gitignore  docker-compose.yml  render.yaml
docs/ARCHITECTURE.md  docs/DATABASE.md  docs/PHASES.md  docs/PHASE-1-REPORT.md
backend/  manage.py  conftest.py  pytest.ini  requirements*.txt  .env.example  Dockerfile
  config/settings.py urls.py wsgi.py
  apps/core/       models.py views.py serializers.py exceptions.py urls.py admin.py
                   data/coverage_areas.geojson  management/commands/load_coverage_areas.py
                   migrations/0001_initial.py  tests/test_core.py
  apps/accounts/   models.py views.py serializers.py permissions.py urls.py admin.py
                   management/commands/create_initial_admin.py
                   migrations/0001_initial.py  tests/test_auth.py
frontend/  index.html  vite.config.ts  vercel.json  .env.example  public/favicon.svg
  src/main.tsx App.tsx index.css
  src/lib/api.ts queries.ts geolocation.ts  (+ api.test.ts)
  src/components/AppShell.tsx Brand.tsx ApiStatus.tsx map/NairobiMap.tsx
  src/pages/HomePage.tsx PlannedPage.tsx NotFoundPage.tsx  (+ HomePage.test.tsx)
  src/test/setup.ts utils.tsx
```

## Known gaps / notes

- Map tiles and Google Fonts could not load inside the build sandbox; they load normally on
  your machine. The map was verified using its vector overlays.
- The Render Dockerfile was written but not built here (no Docker daemon in the sandbox).
  It will be built and checked in Phase 9.
- The JS bundle is 519 kB (160 kB gzipped); route-level code-splitting is planned for Phase 8.
- Coverage boundaries are approximate study areas, labelled as such in the UI and API.

## Missing credentials

None needed for Phase 1. ORS key needed at Phase 4; Supabase at Phase 5.

## Next: Phase 2 — remaining models and migrations
