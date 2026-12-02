"""
Minimal, polite Overpass API client.

Follows the public instance's usage guidance: a project-specific User-Agent, one query at
a time (no parallel requests), POST requests, and backing off when the server answers
429 (rate limited) or 503/504 (busy). Imports are run manually, never on page load.
"""

import logging
import time
from dataclasses import dataclass

import requests
from django.conf import settings

logger = logging.getLogger(__name__)

USER_AGENT = "WheelchairRouteFinder-Nairobi/0.3 (university project; OSM import tool)"
RETRY_STATUSES = {429, 502, 503, 504}
# Public instances listed on the OSM wiki (Overpass_API#Public_Overpass_API_instances). The main
# server is often overloaded (HTTP 502/504); the importer then tries the next one.
DEFAULT_SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]


class _ServerBusy(Exception):
    pass


class OverpassError(Exception):
    """Overpass could not answer usefully. The message is safe to show to an admin."""


@dataclass
class OverpassResult:
    elements: list[dict]
    osm_base_timestamp: str | None


class OverpassClient:
    def __init__(self, url: str | None = None, timeout: float | None = None, max_retries: int = 3,
                 backoff_seconds: float = 10.0, session: requests.Session | None = None, sleep=time.sleep):
        if url:
            self.urls = [url]
        else:
            configured = [u for u in getattr(settings, "OVERPASS_URLS", []) if u] or [settings.OVERPASS_URL]
            # Always keep the public backups after whatever is configured, without duplicates.
            self.urls = list(dict.fromkeys(configured + DEFAULT_SERVERS))
        self.url = self.urls[0]
        # Overpass queries declare [timeout:90]; give the HTTP call a little longer.
        self.timeout = timeout or max(settings.EXTERNAL_HTTP_TIMEOUT, 120.0)
        self.max_retries = max_retries
        self.backoff_seconds = backoff_seconds
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})
        self._sleep = sleep

    def query(self, ql: str) -> OverpassResult:
        """Ask each server in turn; move on only when one is busy or unreachable."""
        problems = []
        for url in self.urls:
            try:
                return self._query_server(url, ql)
            except _ServerBusy as exc:
                problems.append(f"{_host(url)}: {exc}")
                if url != self.urls[-1]:
                    logger.warning("Overpass server %s is not answering (%s); trying the next server", _host(url), exc)
        if len(self.urls) == 1:
            raise OverpassError(f"Overpass did not respond after {self.max_retries} attempts: {problems[0].split(': ', 1)[1]}.")
        raise OverpassError("No Overpass server responded (" + "; ".join(problems) + ").")

    def _query_server(self, url: str, ql: str) -> OverpassResult:
        last_problem = "unknown error"
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self.session.post(url, data={"data": ql}, timeout=self.timeout)
            except requests.Timeout:
                last_problem = "the request timed out"
            except requests.RequestException as exc:
                last_problem = f"network error ({exc.__class__.__name__})"
            else:
                if resp.status_code == 200:
                    return self._parse(resp)
                if resp.status_code not in RETRY_STATUSES:
                    raise OverpassError(f"Overpass rejected the query (HTTP {resp.status_code}).")
                last_problem = f"HTTP {resp.status_code}"
                retry_after = resp.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    wait = min(int(retry_after), 120)
                else:
                    wait = self.backoff_seconds * attempt
                if attempt < self.max_retries:
                    logger.warning("Overpass %s, retrying in %ss (attempt %s)", last_problem, wait, attempt)
                    self._sleep(wait)
                continue
            if attempt < self.max_retries:
                self._sleep(self.backoff_seconds * attempt)
        raise _ServerBusy(last_problem)

    @staticmethod
    def _parse(resp) -> OverpassResult:
        try:
            body = resp.json()
        except ValueError as exc:
            raise OverpassError("Overpass returned something that is not JSON.") from exc
        if not isinstance(body, dict) or not isinstance(body.get("elements"), list):
            raise OverpassError("Overpass response had no 'elements' list.")
        # Overpass reports query timeouts / memory errors inside a 200 response.
        remark = body.get("remark") or ""
        if "runtime error" in remark.lower():
            raise OverpassError(f"Overpass reported a runtime error: {remark[:200]}")
        return OverpassResult(elements=body["elements"], osm_base_timestamp=body.get("osm3s", {}).get(
            "timestamp_osm_base"))


def _host(url: str) -> str:
    return url.split("//", 1)[-1].split("/", 1)[0]


def poly_filter(multipolygon) -> str:
    """Overpass (poly:"lat lon lat lon ...") filter from the first ring of a coverage area."""
    ring = multipolygon[0].exterior_ring.coords
    return " ".join(f"{lat:.6f} {lng:.6f}" for lng, lat in ring)


def places_query(poly: str) -> str:
    """Named public-facing places, plus every place OSM already rates for wheelchair access (the data
    Wheelmap.org shows) and all public toilets. `out geom` gives building outlines."""
    p = f'(poly:"{poly}")'
    return f"""[out:json][timeout:90];
(
  nwr["amenity"~"^(hospital|clinic|doctors|university|college|school|bank|place_of_worship|library|townhall|courthouse|police|post_office|marketplace|bus_station|pharmacy|community_centre|arts_centre|theatre|cinema)$"]["name"]{p};
  nwr["shop"~"^(mall|department_store|supermarket)$"]["name"]{p};
  nwr["office"="government"]["name"]{p};
  nwr["government"]["name"]{p};
  nwr["tourism"~"^(hotel|museum)$"]["name"]{p};
  nwr["railway"="station"]["name"]{p};
  nwr["public_transport"="station"]["name"]{p};
  way["building"]["name"]{p};
  nwr["wheelchair"]["name"]{p};
  nwr["toilets:wheelchair"]["name"]{p};
  nwr["amenity"="toilets"]{p};
);
out geom;"""


def entrances_query(poly: str) -> str:
    """Entrances and lifts (highway=elevator) — both are matched to building outlines."""
    return f"""[out:json][timeout:60];
(
  node["entrance"](poly:"{poly}");
  node["highway"="elevator"](poly:"{poly}");
);
out;"""


def pedestrian_query(poly: str) -> str:
    p = f'(poly:"{poly}")'
    return f"""[out:json][timeout:90];
(
  way["highway"~"^(footway|pedestrian|steps)$"]{p};
  node["highway"="crossing"]{p};
  node["kerb"]{p};
);
out geom;"""
