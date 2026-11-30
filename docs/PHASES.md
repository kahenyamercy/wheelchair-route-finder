# Phased execution plan

Each phase ends with: tests green, app still runs, a short report in `docs/` listing what
works, files changed, failures, and missing credentials. No phase starts on top of a failing
critical integration test.

| Phase | Spec steps | Delivers | Needs from you |
| --- | --- | --- | --- |
| **1 — Foundation** ✅ | 1–3 | Repo layout; Django + DRF + GeoDjango on PostGIS; custom User with roles; JWT register/login/refresh/logout/me; health check; coverage areas as PostGIS polygons with a point-in-area query; OpenAPI docs; React/Vite/TS/Tailwind shell styled with the design system; live map with coverage areas and "use my location"; tests both sides; Docker/Render/Vercel config | Nothing |
| **2 — Data model** ✅ | 4 | All remaining models and migrations from `DATABASE.md`; constraints; spatial query tests; admin registrations; demo seed command (clearly flagged `demo`) | Nothing |
| **3 — OSM import + discovery** ✅ | 5–6 | Overpass client (timeouts, retry/backoff on 429/504, response validation); `import_osm --area`; admin-lock preservation; duplicate detection; import runs; building search API (full-text + category + near-me, paginated); Search results, Building profile with per-attribute verification, entrances, photos | Internet access for the first real import (runs from your machine) |
| **4 — Wheelchair routing** ✅ | 7 | ORS proxy, preference presets, category-specific avoid polygons, provider-limit checks, rejection handling with explicit warnings, route planner page, optional pedestrian comparison (labelled baseline), retention purge | **ORS API key** |
| **5 — Barrier reporting + moderation** ✅ | 8 | Guided 4-step report form; content-sniffed photo upload to Supabase Storage with EXIF stripping; duplicate detection; lifecycle with transactions and status history; moderation table, detail map, geometry editing; audit log; routing uses approved active barriers only | **Supabase project** (URL + service-role key, storage bucket) |
| **6 — Accounts, preferences, PWA** | 9 | Sign-in/register screens, token refresh, mobility preferences page, saved places, My reports; manifest, service worker, offline indicator, IndexedDB report queue with idempotent sync and retry UI; privacy notice | Nothing |
| **7 — Admin + evaluation** | 8–9 | Dashboard stats, building management (CRUD, archive, entrances, features, import trigger, duplicates), user/moderator management, evaluation export (CSV) for the four objectives | Nothing |
| **8 — Hardening + E2E** | 10 | Playwright end-to-end scenarios 1–12 with mocked ORS/Overpass; security review (permissions matrix test, upload fuzzing, throttling); accessibility audit with axe; performance budget | Nothing |
| **9 — Deploy + docs** | 11–12 | Supabase DB + storage, Render API, Vercel web; verified on a real phone; backup plan; demonstration guide | Accounts on Supabase, Render, Vercel |

## Risks and limitations (known up front)

- **OSM accessibility coverage in Nairobi is thin.** Many buildings will have no `wheelchair=*`
  tag; footways often lack `incline`, `surface`, `width`, `kerb`. The app will show these as
  *unknown* and route warnings will say so. This is a finding to report in the evaluation,
  not something to hide.
- **ORS wheelchair routing depends on the same OSM data.** Where sidewalks aren't mapped, ORS
  may find no route or route along the road. The UI never labels a route as safe.
- **ORS free-tier limits** (daily quota, 300 km max for wheelchair with restrictions,
  avoid-polygon size limits) — handled with clear errors and caching where allowed.
- **Overpass usage policy** — imports are manual/admin-triggered, rate-limited, and cached.
- **Juja is outside Nairobi County** (Kiambu County, about 30 km up Thika Road). It shows the
  design extends beyond Nairobi. Expect thinner OSM data there than in the CBD, which is
  itself a useful comparison for the evaluation. Keep its area to the town centre and JKUAT
  main campus; the whole constituency (342 km²) would be too broad.
- **Coverage area outlines are approximate** project study boundaries until official ward
  boundaries are supplied.
- **GDAL version**: the workspace has GDAL 3.8 (Django warns `gis.W001`); the production
  Docker image uses GDAL 3.10, which clears it.
- **Data protection**: location and photos are personal data under Kenya's Data Protection
  Act 2019. Phase 6 adds a privacy notice; route coordinates are rounded and purged; photos
  have EXIF/GPS stripped. Check registration/consent needs with your supervisor or the
  university's data protection contact before collecting real user data.
