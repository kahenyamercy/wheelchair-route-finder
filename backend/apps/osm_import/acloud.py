"""
Read-only check of what accessibility.cloud (the data platform behind Wheelmap) holds inside
our coverage areas, compared with what OpenStreetMap already gave us.

Nothing here writes to the database. It answers one question before we build anything:
does accessibility.cloud add wheelchair information for Nairobi that OpenStreetMap does not?

API: https://github.com/sozialhelden/accessibility-cloud/blob/main/app/docs/json-api.md
Free for non-commercial use; requires an app token (ACCESSIBILITY_CLOUD_TOKEN in backend/.env).
"""

import logging
import math
import re
from collections import Counter
from dataclasses import dataclass, field

import requests
from django.conf import settings
from django.contrib.gis.geos import Point
from django.db.models import Q

from apps.buildings.models import AccessibilityFeature, Building, FeatureType
from apps.core.choices import TriState
from apps.core.spatial import dwithin_m

logger = logging.getLogger(__name__)

BASE_URL = "https://accessibility-cloud-v2.freetls.fastly.net"
USER_AGENT = "WheelchairRouteFinder-Nairobi/0.4 (university project; accessibility.cloud check)"
MAX_RADIUS_M = 10_000  # API limit for `accuracy`
PAGE_SIZE = 1000  # API limit for `limit`
MAX_PAGES = 10
MATCH_RADIUS_M = 60
STOPWORDS = {"the", "nairobi", "ltd", "limited", "kenya", "and", "of", "&"}
OSM_ID = re.compile(r"(node|way|relation)\D{0,3}(\d+)", re.IGNORECASE)
KNOWN = [TriState.YES, TriState.NO, TriState.LIMITED]


class AccessibilityCloudError(Exception):
    """A message that is safe to show to an admin (never contains the token)."""


def _haversine_m(lat1, lng1, lat2, lng2):
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def search_circle(boundary):
    """Centre and radius (m) of a circle covering the area, and whether the API limit cut it short."""
    c = boundary.centroid
    radius = max(_haversine_m(c.y, c.x, y, x) for poly in boundary for ring in poly for x, y in ring.coords) + 100
    return c.y, c.x, min(radius, MAX_RADIUS_M), radius > MAX_RADIUS_M


class AccessibilityCloudClient:
    def __init__(self, token: str | None = None, session: requests.Session | None = None, timeout: float | None = None):
        self.token = token if token is not None else settings.ACCESSIBILITY_CLOUD_TOKEN
        if not self.token:
            raise AccessibilityCloudError(
                "No accessibility.cloud token. Add ACCESSIBILITY_CLOUD_TOKEN=... to backend/.env and try again.")
        self.session = session or requests.Session()
        self.timeout = timeout or max(settings.EXTERNAL_HTTP_TIMEOUT, 60.0)

    def places_near(self, lat: float, lng: float, radius_m: float) -> tuple[list[dict], dict]:
        """All places with wheelchair information in the circle, plus the related sources/licences."""
        features, related = [], {"sources": {}, "licenses": {}}
        for page in range(MAX_PAGES):
            params = {"appToken": self.token, "latitude": f"{lat:.6f}", "longitude": f"{lng:.6f}",
                      "accuracy": f"{radius_m:.0f}", "limit": PAGE_SIZE, "skip": page * PAGE_SIZE,
                      "includeRelated": "source,source.license"}
            try:
                res = self.session.get(f"{BASE_URL}/place-infos.json", params=params, timeout=self.timeout,
                                       headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            except requests.RequestException as exc:
                raise AccessibilityCloudError(f"accessibility.cloud could not be reached ({type(exc).__name__}).") from None
            if res.status_code == 401:
                raise AccessibilityCloudError("accessibility.cloud rejected the token (401). Check ACCESSIBILITY_CLOUD_TOKEN.")
            if res.status_code != 200:
                raise AccessibilityCloudError(f"accessibility.cloud answered HTTP {res.status_code}.")
            body = res.json()
            batch = body.get("features") or []
            features.extend(batch)
            for key in ("sources", "licenses"):
                related[key].update((body.get("related") or {}).get(key) or {})
            if len(batch) < PAGE_SIZE:
                break
        return features, related


@dataclass
class AreaReport:
    name: str
    radius_m: float
    radius_capped: bool
    in_area: int = 0
    rated: int = 0
    already_known: int = 0  # we already have a step-free answer for this place
    fills_gap: int = 0  # matches a place we have, whose way in is still unknown
    new_place: int = 0  # no matching place in our database
    duplicates: int = 0
    by_source: Counter = field(default_factory=Counter)
    licences: set = field(default_factory=set)
    examples: list = field(default_factory=list)


def _wheelchair(props) -> bool | None:
    v = ((props.get("accessibility") or {}).get("accessibleWith") or {}).get("wheelchair")
    return v if isinstance(v, bool) else None


def _source_label(props, related) -> tuple[str, str | None]:
    src = related["sources"].get(props.get("sourceId") or "", {})
    name = src.get("name") or props.get("sourceId") or "unknown source"
    lic = related["licenses"].get(src.get("licenseId") or "", {})
    return name, lic.get("shortName") or lic.get("name")


def _tokens(name: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if t not in STOPWORDS}


def _same_name(a: str, b: str) -> bool:
    """Same place name, allowing one extra word ("Hilton Nairobi Hotel" ~ "Hilton Hotel"), but not a
    shop inside a mall ("CBA Loop Store, Sarit Centre" is not "Sarit Centre")."""
    ta, tb = _tokens(a), _tokens(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta) and abs(len(ta) - len(tb)) <= 1


def _place_name(props) -> str:
    name = props.get("name") or ""
    if isinstance(name, dict):
        name = name.get("en") or next(iter(name.values()), "")
    return str(name)


def _match(props, point) -> Building | None:
    """Same OSM object, or a nearby place with the same name. Never just "the nearest building":
    a rated mall says nothing about the bank inside it."""
    m = OSM_ID.search(str(props.get("originalId") or ""))
    if m:
        b = Building.objects.filter(osm_type=m.group(1).lower(), osm_id=int(m.group(2))).first()
        if b:
            return b
    name = _place_name(props)
    for b in Building.objects.filter(dwithin_m("location", point, MATCH_RADIUS_M), is_archived=False):
        if _same_name(name, b.name):
            return b
    return None


def _dedupe_key(props, point):
    m = OSM_ID.search(str(props.get("originalId") or ""))
    if m:
        return ("osm", m.group(1).lower(), m.group(2))
    return ("name", " ".join(sorted(_tokens(_place_name(props)))), round(point.y, 3), round(point.x, 3))


def _has_known_step_free(b: Building) -> bool:
    return AccessibilityFeature.objects.filter(
        Q(building=b) & Q(entrance__isnull=True) & Q(feature_type=FeatureType.STEP_FREE_ENTRANCE)
        & Q(value_state__in=KNOWN)).exists()


def analyse_area(area, client: AccessibilityCloudClient) -> AreaReport:
    lat, lng, radius, capped = search_circle(area.boundary)
    features, related = client.places_near(lat, lng, radius)
    report = AreaReport(name=area.name, radius_m=radius, radius_capped=capped)
    seen = set()
    for f in features:
        coords = (f.get("geometry") or {}).get("coordinates") or []
        if len(coords) != 2:
            continue
        point = Point(float(coords[0]), float(coords[1]), srid=4326)
        if not area.boundary.contains(point):
            continue
        props = f.get("properties") or {}
        key = _dedupe_key(props, point)
        if key in seen:  # the same place listed twice (e.g. as a point and as an outline)
            report.duplicates += 1
            continue
        seen.add(key)
        report.in_area += 1
        wheel = _wheelchair(props)
        if wheel is None:
            continue
        report.rated += 1
        source, licence = _source_label(props, related)
        report.by_source[source] += 1
        if licence:
            report.licences.add(licence)
        b = _match(props, point)
        if b is None:
            report.new_place += 1
            outcome = "new place"
        elif _has_known_step_free(b):
            report.already_known += 1
            outcome = "already known"
        else:
            report.fills_gap += 1
            outcome = f"fills a gap at {b.name}"
        if len(report.examples) < 8 and outcome != "already known":
            name = _place_name(props)
            report.examples.append(f"{name or '(no name)'} - {'accessible' if wheel else 'not accessible'} - {source} - {outcome}")
    return report
