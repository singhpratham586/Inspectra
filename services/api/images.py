"""Decode a single bounded still. Never persist client file names or metadata."""

import hashlib
import io
import warnings

from fastapi import HTTPException
from PIL import Image, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MIME = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}


def decode(payload: bytes, mime: str):
    if len(payload) > MAX_BYTES:
        raise HTTPException(413, "Image exceeds 5 MiB.")
    if mime not in MIME:
        raise HTTPException(415, "Select a PNG, JPEG or WebP still image.")
    try:
        with warnings.catch_warnings(), io.BytesIO(payload) as src:
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(src, formats=tuple(MIME.values())) as raw:
                if raw.format != MIME[mime]:
                    raise HTTPException(415, "Decoded format does not match its content type.")
                if min(raw.size) < 64 or max(raw.size) > 4096 or raw.width * raw.height > 8_000_000:
                    raise HTTPException(422, "Use 64–4096 px per side and at most 8 MP.")
                if getattr(raw, "is_animated", False):
                    raise HTTPException(415, "Animated files are unsupported.")
                image = ImageOps.exif_transpose(raw).convert("RGB")
                image.info.clear()
                return image, {
                    "width": image.width,
                    "height": image.height,
                    "format": raw.format,
                    "sha256": hashlib.sha256(payload).hexdigest(),
                }
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        ValueError,
        SyntaxError,
        OverflowError,
        EOFError,
    ) as error:
        raise HTTPException(422, "Image is corrupt, unsupported or too large.") from error


def as_png(image: Image.Image) -> bytes:
    with io.BytesIO() as target:
        image.save(target, format="PNG")
        return target.getvalue()
