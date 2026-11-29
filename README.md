# Wheelchair Accessibility and Route Finder — Nairobi

A mobile-first web app that helps wheelchair users check building accessibility and plan
wheelchair-compatible routes in Nairobi CBD, Westlands and Juja.

- **Frontend:** React + TypeScript + Vite + Tailwind + Leaflet (`frontend/`)
- **Backend:** Django + DRF + GeoDjango + JWT (`backend/`)
- **Database:** PostgreSQL + PostGIS (Supabase in production, Docker locally)

Docs: [Architecture](docs/ARCHITECTURE.md) · [Database design](docs/DATABASE.md) ·
[Phase plan](docs/PHASES.md) · [Phase 1 report](docs/PHASE-1-REPORT.md)

**Current status: Phase 1 (foundation) complete.** See the phase plan for what comes next.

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
cd backend && pytest            # 25 tests, needs the database running
cd frontend && npm test         # 15 tests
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

## Data and licensing

Map data © OpenStreetMap contributors, available under the ODbL. Map tiles come from the
OpenStreetMap Foundation tile servers, which are for light use; switch to a tile provider
with a plan before any public launch.
