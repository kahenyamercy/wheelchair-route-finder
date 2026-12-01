# Filling the "Not recorded yet" gaps — what we borrowed from Wheelmap

## The problem
Most buildings imported from OpenStreetMap (OSM) have no accessibility information, so they show "Not recorded yet". An accessibility app that cannot say whether most places are accessible fails its purpose.

## What Wheelmap does, and what we can reuse
- **Wheelmap stores its ratings in OSM.** When someone rates a place on Wheelmap, the rating is saved as the OSM `wheelchair=yes/limited/no` tag (and `toilets:wheelchair` for toilets). Our importer reads OSM, so **every Nairobi place already rated on Wheelmap now comes into Route Finder automatically.** No separate Wheelmap key or agreement is needed.
- **Wheelmap has the same gap.** Unrated places show in grey on Wheelmap too. Their answer is to make rating very fast, which we have copied (below).
- **accessibility.cloud** (Wheelmap's data-sharing service) is free for non-commercial use but needs a token, and its data is mostly European. It is an optional later step, not needed now.

## What changed
### Import (backend)
- The importer now also fetches **every named place with a `wheelchair` or `toilets:wheelchair` tag**, even if it is not a building type we used to import. This is where Wheelmap's ratings live.
- New place types: **Restaurant or café**, **Shop**, **Public toilet**. Public toilets use `toilets:wheelchair` for the accessible-toilet answer.
- **Lifts** (`highway=elevator`) are matched to the building they sit in (within 5 m of its outline) and recorded as a lift. A lift is never allowed to overwrite a verified on-site survey answer.
- All imported values stay **"Not checked on site"**. The database still refuses to mark OSM data as verified.

### Map and search (frontend)
- **"Only show places with known access"** toggle on the Explore map, and **"Only known access"** in Search.
- The map status now reads e.g. "10 places in view · 8 with known access", so coverage is visible. Rated places are drawn first.
- **One-tap rating** on every building page: *Yes / Partly / No* for "Can a wheelchair user get in without steps?". Signed-out users are sent to sign in and returned to the rating. Ratings go to the moderation queue like any other contribution.
- Map popups for unrated places have a **"Know this place? Rate it"** link straight to the rating.

## Tests
- Backend: 211 passed (new: rated places, toilets, lifts, verified lift kept, query contents, known-access filter and count).
- Frontend: 70 passed (new: quick rating sent correctly, sign-in redirect, "confirm or correct" wording, map filter).
- Browser check at desktop and phone size: filter and counts correct, rating buttons fit on a 390 px screen, no page errors.

## After applying this update
Re-run the import so the new places, toilets and lifts come in:
```
python manage.py migrate
python manage.py import_osm --all
```

## Honest limits
- How much this fills depends on how much of Nairobi has been rated on Wheelmap/OSM. Coverage in Nairobi CBD is likely partial; Juja is likely sparse.
- The lasting fix is people rating places. Moderator-approved on-site survey answers could later be contributed back to OSM so Wheelmap users benefit too — this needs an OSM account and a check that no personal data is included.
