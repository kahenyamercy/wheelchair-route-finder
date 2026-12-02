# Honest gaps: designing for missing accessibility data

## Decision: never fabricate accessibility data
Most places in OpenStreetMap have no accessibility information, and where they do it is usually only the step-free entrance. We decided **not** to fill gaps with invented or guessed values:

- **Safety.** A wheelchair user who trusts a made-up "Ramp: yes" can travel across the city and be stranded. "Not recorded yet" lets them phone ahead or plan for help.
- **Trust.** The app's value is that every answer shows where it came from and whether it was checked on site.
- **Evaluation integrity.** Accuracy and coverage figures are only meaningful if the data is real.
- **Enforced in the database.** OSM and demo data can never be marked "checked on site", and demo places are excluded from coverage figures.

Demonstration buildings stay clearly labelled "Demonstration data (not real)".

## Can Wheelmap be copied?
- **Data:** yes. Wheelmap's ratings are OpenStreetMap `wheelchair` tags, which are open data under the ODbL (credit "© OpenStreetMap contributors"). The importer already reads them.
- **Code:** Wheelmap's apps are open source under several licences (GPL/AGPL for the website, others for apps). Copying GPL/AGPL code would require releasing this app under the same licence, and the stack differs, so we reuse **ideas**, not code.
- **Name, logo, visual design:** no. These belong to Sozialhelden e.V.

## Design changes (human-centred)
| Problem we saw | Change |
|---|---|
| A building page with 11 rows of "Not recorded yet" felt like failure | **What we know** shows only real answers first. Gaps fold into one line: "Not recorded yet (9): Ramp, Lift, …" which opens to the full list |
| Filling gaps needed a long form | **One question at a time**: Yes / Partly / No / Not sure, with progress ("Question 2 of 8"). Answers can be sent at any point. Everything still goes to a moderator |
| 351 grey "?" markers drowned out the 10 useful ones | Unknown places are now **small grey dots**; rated places are large and always drawn on top |
| Nobody knew where to start surveying | **Help fill the map** page (`/most-wanted`): clinics, government offices, toilets, transport, banks, universities, schools… with a reason for each, "I know this place" and "Go there" buttons, and "Survey on site" for moderators |
| Coverage was invisible | Each area on the home page shows "**X of Y places have known access · Z checked on site**" with a progress bar |
| A green tick appeared next to "Not checked on site yet" | Replaced with a neutral dashed circle; the green tick is kept for on-site checks only |

Accessibility details: answer buttons are at least 64 px tall; focus moves to each new question so screen-reader users hear it; symbols always come with text; nothing relies on colour alone.

## New API
- `GET /api/buildings/coverage/` — per area: `places`, `known` (real step-free answer), `checked` (any moderator-verified detail). Demo and archived places excluded.
- `GET /api/buildings/most-wanted/?area=<slug>&limit=<1-50>` — important places whose way in is unknown, in priority order.

## Also fixed
The "min_value should be an integer or Decimal instance" warning in the terminal (two decimal limits were written as floats).

## Tests
Backend 214 passed. Frontend 74 passed. Browser-checked on desktop and a 390 px phone screen with no page errors.

## Recommended data plan (real data only)
1. Survey the **Help fill the map** list first: 30–50 places across the three areas, using the Survey page on site.
2. Hold a mapathon with classmates or disability organisations; their quick answers go through moderation.
3. Re-run `python manage.py import_osm --all` every few weeks to pick up new OpenStreetMap / Wheelmap ratings.

## Checking accessibility.cloud (Wheelmap's data platform)
Wheelmap's ratings are stored in OpenStreetMap, so our OSM import already contains them. The old Wheelmap REST API is retired; its successor is **accessibility.cloud**, which merges Wheelmap/OSM data with partner datasets (mostly European). Free for non-commercial use, with an app token.

We kept OpenStreetMap as the base (building outlines, footpaths, unrated places and OpenRouteService routing all depend on it) and added a **read-only check** first:

```
python manage.py check_accessibility_cloud            # all areas
python manage.py check_accessibility_cloud --area juja
```
It needs `ACCESSIBILITY_CLOUD_TOKEN=` in `backend/.env` (server only, never committed). For each area it reports how many places accessibility.cloud rates, and splits them into: already known from OSM, would fill a gap on a place we have, or a place we don't have at all, with sources and licences. **It changes nothing in the database.** An importer is only worth building if the check finds new ratings.

### First real run (2 Dec 2026) and what we changed
The first run reported 10 "new" ratings in Nairobi CBD and Westlands. Looking closer:
- **All came from "Wheelmap OSM Mirror" (ODbL)**: Wheelmap's copy of OpenStreetMap, with no extra partner data for Nairobi. Juja had none.
- The CBD and Westlands OpenStreetMap imports had failed the day before (Overpass HTTP 502), so these ratings were simply not imported yet.
- The first checker matched a rating to the *nearest* building, which was wrong (a rated mall was matched to a bank inside it) and counted places listed twice. It now matches only by OpenStreetMap ID or a similar name within 60 m, skips duplicates, and says when everything comes from OpenStreetMap.

Conclusion so far: accessibility.cloud does not add data for these areas beyond OpenStreetMap. Re-run the OSM import, then the check; build an importer only if real non-OSM ratings remain.

### Second run, and an importer bug it exposed
After a successful CBD re-import, CBD went from 5 missing ratings to 2 (Khoja Mosque, Hilton). Khoja Mosque was in our database *without* its rating, which exposed a bug: when OSM has both an outline and a point for the same place, the importer kept the outline and dropped the point, **including the point's Wheelmap rating**. The importer now merges a duplicate point's answers into the outline (the outline's own answers always win). The checker also no longer matches a mall's rating to a shop inside it.

So accessibility.cloud was useful even though it adds no new source for Nairobi: comparing against it found a real data-loss bug.

### Reliability fixes from the same testing session
- **Overpass backup servers.** The main public Overpass server returned HTTP 502/504 for every import on 1–2 Dec 2026. The importer now tries `overpass.private.coffee` (listed on the OSM wiki's public-instances table) when the main server is busy, and reports every server's error if all fail. A bad query (HTTP 400) is never sent to other servers. `OVERPASS_URLS` in `.env` can set a custom order.
- **Why was there no route?** When OpenRouteService finds no wheelchair route and the user has limits (slope, kerb, width, surface) or barriers are being avoided, the app makes one extra wheelchair request with only steps avoided. It does **not** show that route; it only tells the user whether their limits blocked it ("A step-free route does exist, but not within your limits…") or the map itself has no step-free path (place reachable only by steps, a gate, or an unmapped path).
