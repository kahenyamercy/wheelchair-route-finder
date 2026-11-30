# Phase 3 report — OpenStreetMap import, search and building profiles

Date: 30 November 2026 · Status: **complete; real import to be run on the developer machine**

## Working functionality (verified)

### OpenStreetMap import (`python manage.py import_osm --area <slug>` or `--all`)
- Overpass client: project-specific User-Agent, POST, one query at a time with a 2-second
  pause between the three queries per area, retries with back-off on 429/502/503/504
  (respecting `Retry-After`), timeouts, and validation of the response (JSON, `elements`,
  Overpass runtime errors reported inside a 200).
- Imports named public-facing places (hospitals, clinics, universities, schools, banks,
  government offices, malls, markets, stations, hotels, museums, places of worship and
  named buildings), entrance nodes, footways, pedestrian streets, steps, crossings and kerbs.
- Keeps OSM identifiers, raw tags, the OSM data timestamp and ODbL attribution on each run.
- Building outlines are stored as footprints. Entrances are attached to a building only when
  they lie within 5 m of its outline.
- Duplicate handling: re-runs match on OSM id (no duplicates); a point mapped inside a
  building outline with the same name is skipped; an admin-created building with the same
  name within 60 m is linked rather than duplicated.
- **Admin corrections and verified data are never overwritten.** Fields listed in
  `admin_locked_fields` stay as the admin set them. Features that are verified or came from
  a site survey, user report or building owner are left alone.
- OSM tags become **unverified** features with the tag quoted as evidence
  (e.g. `wheelchair=yes on way/1001`). Everything OSM does not say is stored as **unknown**.
  If a tag later disappears from OSM, that feature goes back to unknown.
- A failed fetch writes nothing and records the error on the import run. Every run is audited.

### Building APIs (public, read-only)
| Endpoint | Purpose |
| --- | --- |
| `GET /api/buildings/?q=&category=&area=&lat=&lng=&radius=&page=` | Server-side search: prefix full-text on name and address (name ranked higher), category, coverage area, distance from a point. Paginated, 20 per page. |
| `GET /api/buildings/{id}/` | Profile: details, every accessibility feature with value, verification, source and dates, entrances with their own features, OSM link and attribution, data notice. |
| `GET /api/buildings/{id}/accessibility/`, `/entrances/` | Sub-resources from the API spec. |
| `GET /api/buildings/map/?bbox=` | Up to 400 markers for the visible map area; refuses areas larger than about 28 km across. |
| `GET /api/buildings/categories/` | Categories with counts, for filters. |

### Frontend
- **Explore:** working search box, category filters (only categories that have buildings),
  "See these as a list" link, building markers loaded for the visible area from zoom 15,
  marker symbols ✓ ~ ✕ ? with a text map key, marker titles and popups (never colour
  alone), and a live "N buildings in view / Zoom in" status.
- **Search results:** name/street search, type filter, "Near me" (location kept in memory,
  not in the URL), result cards with step-free state, verification and how many details are
  recorded, "Show more" pagination, empty, error and retry states.
- **Building profile:** details, website and phone links, data notice, mini map, every
  feature shown with an icon and words, verification, source and date. "Not recorded yet" is
  explained as *not* meaning "no". There's an entrance chooser when a building has several
  entrances, plus OSM attribution.

## Tests

| Suite | Count | Result |
| --- | --- | --- |
| Backend (pytest, real PostGIS, Overpass mocked) | 129 (was 80) | ✅ pass |
| Frontend (Vitest + Testing Library) | 29 (was 16) | ✅ pass |
| Type-check + production build | — | ✅ pass |
| Browser check (desktop + mobile, demo data) | — | ✅ no console errors |

## Bugs found and fixed during verification
- Search ranking ignored the "name over address" weighting (Django re-processed the stored
  search column). Fixed by ranking on the stored column directly; covered by a test.
- On desktop the map grew taller than the screen once the side panel got longer, pushing the
  map key out of view. Fixed.

## Not done yet / honest notes
- **The real Overpass import has not run yet**: the development sandbox cannot reach
  Overpass. It needs to be run once from the developer's machine (instructions in the README).
  Expect thin accessibility tagging in Nairobi and Juja: most features will show "Not recorded yet".
- "Navigate here" is not on the profile yet; it arrives with routing in Phase 4.
- Photos: none exist until barrier reports and admin uploads (Phases 5 and 7).
- `POST /api/admin/import-osm/` (import from the admin dashboard) is scheduled for Phase 7.

## Missing credentials
None. Phase 4 needs an **OpenRouteService API key**.
