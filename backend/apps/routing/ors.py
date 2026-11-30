"""
OpenRouteService Directions v2 client (server-side only; the API key never reaches the browser).

Error codes from the ORS documentation: 2003 invalid parameter value, 2004 value exceeds a
limit, 2009 route could not be found, 2010 point was not found.
"""

import logging
import time
from dataclasses import dataclass

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class ORSError(Exception):
    """Base class. `user_message` is safe to show to end users."""

    kind = "provider_error"
    user_message = "The routing service is not available right now. Please try again shortly."

    def __init__(self, detail: str = "", code: int | None = None, status: int | None = None):
        super().__init__(detail or self.user_message)
        self.detail, self.code, self.status = detail, code, status


class ORSNotConfigured(ORSError):
    kind = "not_configured"
    user_message = "Routing is not set up on this server yet (missing OpenRouteService key)."


class ORSNoRoute(ORSError):
    kind = "no_route"
    user_message = "No wheelchair route was found between these points with your settings."


class ORSPointNotFound(ORSError):
    kind = "point_not_found"
    user_message = ("One of the points is too far from a mapped path. "
                    "Try moving it closer to a road or footway.")


class ORSRejected(ORSError):
    """The provider refused part of the request (e.g. an avoid area or a parameter)."""

    kind = "rejected"


class ORSQuota(ORSError):
    kind = "quota"
    user_message = "The routing service's daily limit has been reached. Please try again later."


class ORSTimeout(ORSError):
    kind = "timeout"
    user_message = "The routing service took too long to answer. Please try again."


@dataclass
class ORSResponse:
    feature: dict
    latency_ms: int
    engine_version: str | None


class ORSClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None, timeout: float | None = None,
                 session: requests.Session | None = None):
        self.api_key = api_key if api_key is not None else settings.ORS_API_KEY
        self.base_url = (base_url or settings.ORS_BASE_URL).rstrip("/")
        self.timeout = timeout or settings.EXTERNAL_HTTP_TIMEOUT
        self.session = session or requests.Session()

    def directions(self, profile: str, body: dict) -> ORSResponse:
        if not self.api_key:
            raise ORSNotConfigured("ORS_API_KEY is empty")
        url = f"{self.base_url}/v2/directions/{profile}/geojson"
        headers = {"Authorization": self.api_key, "Accept": "application/geo+json, application/json",
                   "Content-Type": "application/json"}
        started = time.monotonic()
        resp = None
        for attempt in (1, 2):  # one retry, only for transient failures
            try:
                resp = self.session.post(url, json=body, headers=headers, timeout=self.timeout)
            except requests.Timeout as exc:
                if attempt == 2:
                    raise ORSTimeout("timeout") from exc
                continue
            except requests.RequestException as exc:
                if attempt == 2:
                    raise ORSError(f"network error: {exc.__class__.__name__}") from exc
                continue
            if resp.status_code in (502, 503, 504) and attempt == 1:
                time.sleep(1)
                continue
            break
        latency = int((time.monotonic() - started) * 1000)
        return self._handle(resp, latency)

    @staticmethod
    def _handle(resp, latency) -> ORSResponse:
        try:
            body = resp.json()
        except ValueError:
            body = {}
        if resp.status_code == 200:
            features = body.get("features") if isinstance(body, dict) else None
            if not features or features[0].get("geometry", {}).get("type") != "LineString":
                raise ORSError("unexpected response shape")
            return ORSResponse(features[0], latency, (body.get("metadata", {}).get("engine") or {}).get("version"))

        err = body.get("error") if isinstance(body, dict) else None
        code = err.get("code") if isinstance(err, dict) else None
        message = (err.get("message") if isinstance(err, dict) else str(err or "")) or f"HTTP {resp.status_code}"
        logger.warning("ORS error %s (code %s): %s", resp.status_code, code, message[:300])

        if resp.status_code in (401, 403):
            raise ORSNotConfigured("API key rejected", code, resp.status_code)
        if resp.status_code == 429:
            raise ORSQuota(message, code, resp.status_code)
        if code == 2009:
            raise ORSNoRoute(message, code, resp.status_code)
        if code == 2010:
            raise ORSPointNotFound(message, code, resp.status_code)
        if code in (2002, 2003, 2004, 2011, 2012):
            raise ORSRejected(message, code, resp.status_code)
        raise ORSError(message, code, resp.status_code)
