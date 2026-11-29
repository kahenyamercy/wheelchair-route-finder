# Architecture — Wheelchair Accessibility and Route Finder

Scope: Nairobi CBD, Westlands and Juja (Kiambu County). More areas are added as `CoverageArea` records, not code changes.

## 1. Three tiers

```
┌──────────────────────────── Presentation (Vercel) ────────────────────────────┐
│ React 18 + TypeScript + Vite PWA                                               │
│  React Router · TanStack Query · React Hook Form + Zod · Leaflet/React Leaflet │
│  Dexie (IndexedDB) offline report queue · Service worker (app-shell cache)     │
│  Holds NO secrets. Talks only to the Django API over HTTPS.                    │
└──────────────────────────────────────┬────────────────────────────────────────┘
                                       │ REST + JSON, JWT bearer
┌──────────────────────────── Application (Render) ─────────────────────────────┐
│ Django 5 + Django REST Framework + GeoDjango                                   │
│  apps/core        health, coverage areas, error envelope, throttling          │
│  apps/accounts    custom User (UUID, role), JWT auth, MobilityProfile         │
│  apps/buildings   Building, BuildingEntrance, AccessibilityFeature, Evidence  │
│  apps/osm_import  Overpass client + management command + import runs          │
│  apps/routing     OpenRouteService proxy, avoid-polygon builder, warnings     │
│  apps/barriers    BarrierReport lifecycle, media, moderation, status history  │
│  apps/audit       AuditLog writer used by every privileged action             │
│  apps/evaluation  metrics export for the academic objectives                  │
│ Secrets (ORS key, DB URL, Supabase service key) live only here.               │
└──────────────┬─────────────────────────┬──────────────────────┬───────────────┘
               │ SQL (TLS)               │ HTTPS                │ HTTPS
┌──────────────┴──────────┐  ┌───────────┴───────────┐  ┌───────┴──────────────┐
│ Supabase PostgreSQL 15+ │  │ Supabase Storage      │  │ External services    │
│ + PostGIS 3             │  │ (barrier/building     │  │ OpenRouteService     │
│ SRID 4326, GiST indexes │  │  photos, private      │  │ Overpass API         │
│                         │  │  bucket, signed URLs) │  │ Nominatim/geocoder   │
└─────────────────────────┘  └───────────────────────┘  └──────────────────────┘
```

Django is the single authoritative backend. There are no Supabase Edge Functions and no
direct browser-to-Supabase calls; Supabase is used purely as managed Postgres/PostGIS and
object storage.

## 2. Key decisions

| Decision | Choice | Why |
| --- | --- | --- |
| Coordinates | SRID 4326 (WGS 84) for storage; metric work via `ST_Transform` to 21037 (Arc 1960 / UTM 37S) or geography casts | GeoJSON and ORS expect 4326; buffers in metres need a projected CRS |
| Primary keys | UUID v4 | Non-guessable IDs in public URLs; safe for offline-created reports |
| Auth | `djangorestframework-simplejwt`, short access token (15 min), rotating refresh with blacklist | Spec requirement; logout revokes refresh tokens |
| Roles | `visitor` (anonymous), `user`, `moderator`, `admin` on the User model, enforced by DRF permission classes | Backend RBAC, not button hiding |
| Routing | ORS Directions v2 `wheelchair` profile, proxied via Django | Key never reaches the browser |
| Imports | `python manage.py import_osm --area <slug>` + admin endpoint; never on page load | Respect Overpass usage policy |
| Files | Content-sniffed (Pillow) JPEG/PNG/WebP, size-capped, EXIF stripped, stored in private bucket | Spec: validate actual content; strip GPS EXIF for privacy |
| Unknown data | Tri-state enums (`yes` / `no` / `unknown`) + separate verification status | Unknown is never coerced to true/false |
| Route retention | Store request metadata only; coordinates rounded and purged after 30 days (configurable) | Avoid retaining precise movement data |

## 3. Request flow — wheelchair route

1. React posts `{origin, destination, preferences?}` to `POST /api/routes/`.
2. Django validates coordinates (range + inside a coverage area, with a warning if not).
3. Loads the user's `MobilityProfile` (or the temporary preferences sent by a visitor).
4. Queries approved, active, non-expired barriers whose affected geometry intersects the
   origin–destination envelope (buffered).
5. Builds category-specific avoid polygons in metres, validates them, merges into a
   `MultiPolygon`, checks provider limits.
6. Calls ORS with `profile=wheelchair`, `avoid_features=["steps"]`, and only documented
   `profile_params.restrictions` values.
7. On rejection of avoid polygons it retries **without** them and returns explicit
   warnings for each hazard not accounted for — never silently.
8. Returns route GeoJSON, distance, duration, instructions, restrictions applied, barriers
   near the route, and data-coverage warnings. No fallback to pedestrian routing.

## 4. Security outline

- HTTPS only in production (`SECURE_SSL_REDIRECT`, HSTS, secure cookies).
- CORS allow-list from env (`CORS_ALLOWED_ORIGINS`).
- DRF throttling: anonymous, user, and stricter scopes for auth, routing, reports.
- Upload validation by content, not filename; max size from env.
- Initial admin is created by `create_initial_admin`, which reads credentials from the
  environment or an interactive prompt — never from source or seed files.
- Structured logging without secrets, tokens, or precise user coordinates.
- Public APIs never expose reporter identity; reports are shown as approved barriers only.
