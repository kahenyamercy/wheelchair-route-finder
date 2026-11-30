"""
Photo checks for barrier reports.

- Judged by the file's actual content (Pillow decodes it), never by its name or the
  browser's claimed type.
- Only JPEG, PNG and WebP; size limit from MAX_UPLOAD_MB; refuses decompression bombs.
- Re-encoded on the server: this strips EXIF metadata (including GPS position, camera serial
  and owner name) and rotates the image upright. Large photos are scaled to 2048 px.
"""

import hashlib
import io
from dataclasses import dataclass

from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED = {"JPEG": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"), "WEBP": ("image/webp", "webp")}
MAX_SIDE = 2048
MAX_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class InvalidImage(ValueError):
    pass


@dataclass
class CleanImage:
    data: bytes
    mime_type: str
    extension: str
    width: int
    height: int
    sha256: str


def clean_image(uploaded) -> CleanImage:
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024
    if uploaded.size > limit:
        raise InvalidImage(f"Photo is larger than {settings.MAX_UPLOAD_MB} MB.")
    raw = uploaded.read()
    if not raw:
        raise InvalidImage("Photo is empty.")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = probe.format
            probe.verify()  # structural check
        img = Image.open(io.BytesIO(raw))  # verify() leaves the image unusable; reopen
        img.load()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise InvalidImage("This file is not a readable image.") from exc
    if fmt not in ALLOWED:
        raise InvalidImage("Use a JPEG, PNG or WebP photo.")

    img = ImageOps.exif_transpose(img)
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    if fmt == "JPEG":
        img.convert("RGB").save(out, "JPEG", quality=85, optimize=True)  # no exif= → metadata dropped
    elif fmt == "PNG":
        img.save(out, "PNG", optimize=True)
    else:
        img.save(out, "WEBP", quality=85)
    data = out.getvalue()
    mime, ext = ALLOWED[fmt]
    return CleanImage(data, mime, ext, img.width, img.height, hashlib.sha256(data).hexdigest())
