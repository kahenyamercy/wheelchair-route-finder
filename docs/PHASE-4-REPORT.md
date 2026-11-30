# Phase 4 report — Wheelchair routing

Date: 30 November 2026 · Status: **complete with a mocked provider; live OpenRouteService test pending the developer's API key**

## Working functionality (verified)

### Routing service (`POST /api/routes/`)
1. Validates coordinates (inside Kenya, start ≠ destination, at most 40 km apart).
2. Uses the signed-in user's saved preferences, or temporary preferences sent with the request
   (visitors), or the defaults (ORS defaults: 6% incline, 6 cm kerb).
3. Finds **approved, active** barriers (not pending, rejected, resolved or expired) in a corridor
   around the trip.
4. Builds avoid polygons per barrier: a circle for points, a corridor for lines, or the
   polygon plus 1 m, all sized by the barrier's `avoid_buffer_m`. Defaults are 5–25 m by
   category and moderators can adjust them. Buffers are computed in metres in EPSG:21037
   (Arc 1960 / UTM 37S), and the result is validated and checked against ORS limits
   (200 km² area, 20 km extent).
5. Calls OpenRouteService `wheelchair` with only documented options: `avoid_features`
   [steps, ferries], `maximum_incline` 3/6/10/15, `maximum_sloped_kerb` 0.03/0.06/0.1,
   `minimum_width` and `smoothness_type` only when set. "Any" limits are left out, not invented.
6. **If ORS rejects the avoid areas**, it retries without them and returns a
   `barrier_not_avoided` warning naming every barrier the route does not account for.
   A barrier sitting on the start or destination is also reported, not silently dropped.
7. **No route → explained, never replaced.** ORS errors 2009/2010 produce `status: no_route`
   with suggestions (raise the slope limit if that's safe for you, move the point to a path,
   OSM may be missing footways). No walking directions are given instead.
8. Checks the result for barriers within 15 m, route sections outside the mapped areas,
   unknown surface (ORS surface value 0) and sections steeper than the user's limit
   (ORS steepness classes from elevation data).
9. Returns route geometry, distance, time, climb/descent, turn instructions, the settings
   applied, barriers avoided/not avoided/near, warnings, a "not guaranteed safe" disclaimer
   and provider attribution.

- **Comparison (`compare: true`)**: also asks for an ordinary `foot-walking` route with no
  restrictions and no avoid areas. It's labelled "comparison only — not recommended for
  wheelchair use" and reports the distance/time difference. It is never requested when no
  wheelchair route exists.
- **Privacy:** only metadata is stored (start/end rounded to ~110 m, the settings, the status,
  distance and time, and warnings), and `purge_route_requests` deletes it after
  `ROUTE_RETENTION_DAYS` (30). `GET /api/routes/{id}/` lets signed-in users see only their own.
- **Security:** the ORS key is used only on the server (Authorization header); tests confirm
  it never appears in responses. Routing has its own throttle (20/min).
- **Preferences:** `GET/PUT /api/preferences/` (signed-in) and public
  `GET /api/preferences/options/` (presets and allowed values).

### Route planner page (`/route`)
- Start/destination by **building search**, **"My location"** or **"Choose on map"**; swap button.
- "Navigate here" on building profiles opens the planner with that building, or the
  selected entrance, as the destination.
- Wheelchair settings: presets (manual cautious / manual standard / powered standard) and
  custom slope, kerb, width and smoothness. Kept for the session only.
- Results: distance, time, climb, disclaimer, "Things to know" warnings, settings used,
  barriers avoided, step-by-step directions, optional comparison card with a dotted grey line.
- Map: route line, A/B pins, avoided (✕) and near/not-avoided (!) barriers with text tooltips.
- A clear "no suitable route" panel, error messages, and an offline notice (routing needs a connection).

## Tests

| Suite | Count | Result |
| --- | --- | --- |
| Backend (pytest, real PostGIS, ORS mocked) | 160 (was 129) | ✅ pass |
| Frontend (Vitest) | 36 (was 29) | ✅ pass |
| Type-check + production build | — | ✅ pass |
| Browser layout check (stand-in routing server, desktop + mobile) | — | ✅ no console errors |

Spec end-to-end scenarios covered by automated tests: 3 (visitor requests a route),
4 (restrictions applied), 5 (approved barrier avoided), 8 (newly approved barrier used),
10 (resolved barrier no longer avoided).

## Not verified yet
- **Real OpenRouteService responses.** Needs the developer's key. The smoothness values
  (excellent/good/intermediate/bad) are OSM values ORS documents as the default type but does
  not list exhaustively; confirm with one live request.
- Address geocoding (non-building destinations) is not included; use map selection. Can be
  added later with a provider whose usage rules allow it.

## Credentials needed
`ORS_API_KEY` in `backend/.env` only.
