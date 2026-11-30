"""
Private photo storage.

- Supabase Storage when SUPABASE_URL and SUPABASE_SECRET_KEY are set (production).
  New-format secret keys (sb_secret_…) are sent in the `apikey` header only; legacy JWT
  service_role keys are also sent as a Bearer token for backward compatibility.
- A private folder on disk otherwise (local development), never served directly.

Photos are always fetched through the API's media endpoint, which checks permission and then
streams the file or redirects to a short-lived Supabase signed URL.
"""

import logging
from pathlib import Path

import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class StorageError(Exception):
    pass


class LocalPrivateStorage:
    name = "local"

    def __init__(self, root: Path | None = None):
        self.root = Path(root or settings.PRIVATE_MEDIA_ROOT)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise StorageError("Invalid storage path.")
        return p

    def save(self, key: str, data: bytes, mime_type: str) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            raise StorageError("File already exists.")
        p.write_bytes(data)

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not delete %s", key)

    def open_path(self, key: str) -> Path:
        return self._path(key)

    def signed_url(self, key: str) -> str | None:
        return None  # served by streaming


class SupabaseStorage:
    name = "supabase"

    def __init__(self, url: str, key: str, bucket: str, session: requests.Session | None = None):
        self.base = url.rstrip("/") + "/storage/v1"
        self.bucket = bucket
        self.session = session or requests.Session()
        self.headers = {"apikey": key}
        if not key.startswith("sb_"):  # legacy JWT key
            self.headers["Authorization"] = f"Bearer {key}"

    def save(self, key: str, data: bytes, mime_type: str) -> None:
        try:
            r = self.session.post(f"{self.base}/object/{self.bucket}/{key}", data=data, timeout=30,
                                  headers={**self.headers, "Content-Type": mime_type, "x-upsert": "false",
                                           "cache-control": "3600"})
        except requests.RequestException as exc:
            raise StorageError("Photo storage is unreachable.") from exc
        if r.status_code not in (200, 201):
            logger.error("Supabase upload failed: %s %s", r.status_code, r.text[:200])
            raise StorageError("Photo could not be stored.")

    def delete(self, key: str) -> None:
        try:
            self.session.delete(f"{self.base}/object/{self.bucket}", json={"prefixes": [key]},
                                headers=self.headers, timeout=15)
        except requests.RequestException:
            logger.warning("Could not delete %s from Supabase", key)

    def signed_url(self, key: str) -> str | None:
        try:
            r = self.session.post(f"{self.base}/object/sign/{self.bucket}/{key}", json={"expiresIn": 300},
                                  headers=self.headers, timeout=15)
        except requests.RequestException as exc:
            raise StorageError("Photo storage is unreachable.") from exc
        if r.status_code != 200:
            raise StorageError("Photo link could not be created.")
        signed = r.json().get("signedURL") or r.json().get("signedUrl")
        if not signed:
            raise StorageError("Photo link could not be created.")
        return self.base + signed if signed.startswith("/") else signed


def get_storage():
    if settings.SUPABASE_URL and settings.SUPABASE_SECRET_KEY:
        return SupabaseStorage(settings.SUPABASE_URL, settings.SUPABASE_SECRET_KEY, settings.SUPABASE_STORAGE_BUCKET)
    return LocalPrivateStorage()
