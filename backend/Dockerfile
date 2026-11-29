# Production image for Render (Docker runtime).
# GeoDjango needs GDAL/GEOS/PROJ system libraries, which Render's native Python
# runtime does not provide — hence Docker. Debian trixie ships GDAL 3.10 (>= 3.9
# clears Django's gis.W001 security warning).
FROM python:3.12-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends gdal-bin libgeos-c1t64 libproj25 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN DJANGO_SECRET_KEY=build-only DATABASE_URL=postgis://x:x@localhost/x \
    python manage.py collectstatic --noinput

RUN useradd --create-home appuser
USER appuser

EXPOSE 8000
# Migrations run in Render's pre-deploy command (see render.yaml), not at boot.
CMD ["sh", "-c", "gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 3 --timeout 30"]
