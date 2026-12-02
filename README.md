# Wheelchair Accessibility and Route Finder — Nairobi

A mobile-first web app that helps wheelchair users check building accessibility and plan
wheelchair-compatible routes in Nairobi CBD, Westlands and Juja.

- **Frontend:** React + TypeScript + Vite + Tailwind + Leaflet (`frontend/`)
- **Backend:** Django + DRF + GeoDjango + JWT (`backend/`)
- **Database:** PostgreSQL + PostGIS (Supabase in production, Docker locally)

Docs: [Architecture](docs/ARCHITECTURE.md) · [Database design](docs/DATABASE.md) ·
[Phase plan](docs/PHASES.md) · [Phase 1 report](docs/PHASE-1-REPORT.md) · [Phase 2 report](docs/PHASE-2-REPORT.md) · [Phase 3 report](docs/PHASE-3-REPORT.md) · [Phase 4 report](docs/PHASE-4-REPORT.md) · [Navigation update](docs/NAVIGATION-REPORT.md) · [Phase 5 report](docs/PHASE-5-REPORT.md) · [Data collection](docs/DATA-COLLECTION-REPORT.md) · [Filling the gaps (Wheelmap)](docs/WHEELMAP-REPORT.md) · [Honest gaps and the help-fill design](docs/GAPS-DESIGN-REPORT.md)

**Current status: Phase 5 (barrier reporting, moderation, accounts) complete.** See the phase plan for what comes next.

---

## Run it locally (terminal)

### Prerequisites

| Tool | Version | Check |
| --- | --- | --- |
| Python | 3.12+ | `python3 --version` |
| Node.js | 20+ | `node --version` |
| Docker Desktop | any recent | `docker --version` (for the local PostGIS database) |
| GDAL + GEOS | 3.6+ | `gdal-config --version` |

Installing GDAL/GEOS (needed by GeoDjango):

- **macOS:** `brew install gdal geos proj`
- **Ubuntu / WSL:** `sudo apt install gdal-bin libgdal-dev libgeos-dev libproj-dev`
- **Windows:** use WSL2 (Ubuntu) — GeoDjango on native Windows is painful.

### macOS without admin rights (no Homebrew, no Docker)

If you can't use `sudo`, use Miniforge for Python, GDAL and the database instead:

```bash
# one-time
curl -L -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
bash Miniforge3-$(uname)-$(uname -m).sh -b -p ~/miniforge3
~/miniforge3/bin/conda init zsh            # then open a new terminal
conda create -n wrf -c conda-forge python=3.12 gdal geos proj postgresql postgis -y
conda activate wrf
initdb -D ~/wrf-pgdata
echo "port = 5433" >> ~/wrf-pgdata/postgresql.conf   # 5432 may be taken by another account
pg_ctl -D ~/wrf-pgdata -l ~/wrf-pgdata/server.log start
createuser -p 5433 -s wrf
psql -p 5433 -d postgres -c "ALTER USER wrf PASSWORD 'wrf_local_dev';"
createdb -p 5433 -O wrf wrf
```

In `backend/.env`, use port 5433 and point Django at conda's libraries:

```
DATABASE_URL=postgis://wrf:wrf_local_dev@localhost:5433/wrf
GDAL_LIBRARY_PATH=/Users/<you>/miniforge3/envs/wrf/lib/libgdal.dylib
GEOS_LIBRARY_PATH=/Users/<you>/miniforge3/envs/wrf/lib/libgeos_c.dylib
```

Each new session: `conda activate wrf`, then start the database with
`pg_ctl -D ~/wrf-pgdata -l ~/wrf-pgdata/server.log start`.

### 1. Start the database

```bash
docker compose up -d db
```

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows WSL: same
pip install -r requirements-dev.txt
cp .env.example .env
# Generate a secret key and paste it into .env as DJANGO_SECRET_KEY:
python -c "import secrets; print(secrets.token_urlsafe(50))"

python manage.py migrate
python manage.py load_coverage_areas
python manage.py create_initial_admin   # prompts for email + password
python manage.py import_osm --all       # real buildings from OpenStreetMap (needs internet, ~1–3 min)
python manage.py seed_demo              # optional: clearly-labelled [DEMO] records
                                        # remove later with: seed_demo --remove
python manage.py runserver
```

Check: <http://localhost:8000/api/health/> → `{"status":"ok","database":"ok","postgis":"ok"}`
API docs: <http://localhost:8000/api/docs/>

### 3. Frontend (new terminal)

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

Open <http://localhost:5173>. On your phone (same Wi-Fi), open `http://<your-computer-ip>:5173`
and add that origin to `CORS_ALLOWED_ORIGINS` in `backend/.env`. (Browsers only allow GPS on
`localhost` or HTTPS, so "Use my location" on a phone needs the deployed HTTPS site.)

### 4. Tests

```bash
cd backend && pytest            # 222 tests, needs the database running
cd frontend && npm test         # 74 tests
cd frontend && npm run build    # type-check + production build
```

---

## Using Supabase instead of local Docker

1. Create a Supabase project. In **Database → Extensions**, enable `postgis`.
2. **Project Settings → Database → Connection string → URI.** Change the scheme from
   `postgresql://` to `postgis://` and add `?sslmode=require`.
3. Put it in `backend/.env` as `DATABASE_URL`, then run `python manage.py migrate`.

## Credentials you will need (later phases)

| What | Where to get it | Where it goes | Phase |
| --- | --- | --- | --- |
| OpenRouteService API key | <https://openrouteservice.org/dev/#/signup> → Dashboard → Tokens | `backend/.env` `ORS_API_KEY` (server only) | 4 |
| Supabase URL + service-role key | Supabase → Project Settings → API | `backend/.env` (server only — never in the frontend) | 5 |

Nothing secret ever goes in `frontend/.env*`: every `VITE_*` value is visible in the browser.

## Deployment (Phase 9 — config already in the repo)

- **API → Render:** `render.yaml` blueprint, Docker runtime (`backend/Dockerfile`, includes GDAL).
- **Web → Vercel:** root directory `frontend`, set `VITE_API_BASE_URL=https://<your-api>/api`.
- **DB + photos → Supabase.**

## Turning on wheelchair routing

1. Sign up at <https://openrouteservice.org/dev/#/signup> and copy your API key from the dashboard.
2. Put it in `backend/.env` (never in `frontend/`, never in git):
   ```
   ORS_API_KEY=your-key-here
   ```
3. Make sure `backend/.env` uses the current service address (the old
   `api.openrouteservice.org` was shut down on 28 September 2026):
   ```
   ORS_BASE_URL=https://api.heigit.org/openrouteservice
   ```
4. Restart `python manage.py runserver`. Without a key the route planner says routing isn't set up.

Route records are deleted after 30 days. Run `python manage.py purge_route_requests` daily
(a cron job on Render in production).

## Photo storage (Supabase)

Without Supabase settings, report photos are kept privately in `backend/private_media/`
(ignored by git). That's fine for local testing. For production:

1. Create a project at <https://supabase.com> (choose a region near Kenya, e.g. Europe or Africa if offered).
2. **Storage → New bucket** → name `barrier-media`, leave **Public bucket OFF** (photos stay private).
3. **Project Settings → API Keys → Secret keys** → copy the secret key (`sb_secret_…`).
   Do not use the publishable key, and never put the secret key in `frontend/`.
4. **Project Settings → Data API** → copy the Project URL (`https://<ref>.supabase.co`).
5. In `backend/.env`:
   ```
   SUPABASE_URL=https://<ref>.supabase.co
   SUPABASE_SECRET_KEY=sb_secret_...
   SUPABASE_STORAGE_BUCKET=barrier-media
   ```
6. Restart the backend and submit a report with a photo; it should appear in the bucket under `reports/`.

## Making someone a moderator

In the Django admin (`/django-admin/` → Users), open the user and set **Role** to *Moderator*.

## Refreshing OpenStreetMap data

```bash
python manage.py import_osm --area nairobi-cbd   # or westlands, juja, or --all
```

Safe to re-run. Admin corrections and verified details are kept. Please don't run it more
than about once a day: it uses a free, shared public server.

## Data and licensing

Map data © OpenStreetMap contributors, available under the ODbL. Map tiles come from the
OpenStreetMap Foundation tile servers, which are for light use; switch to a tile provider
with a plan before any public launch.
