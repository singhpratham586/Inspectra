import io

import pytest
from fastapi import HTTPException
from PIL import Image

from services.api.images import MAX_BYTES, as_png, decode


@pytest.mark.parametrize(
    "payload,mime,status",
    [
        (b"bad bytes", "image/png", 422),
        (b"not an archive", "application/zip", 415),
        (bytes(MAX_BYTES + 1), "image/png", 413),
        (as_png(Image.new("L", (32, 64))), "image/png", 422),
        (as_png(Image.new("L", (4096, 2000))), "image/png", 422),
        (as_png(Image.new("L", (64, 64))), "image/jpeg", 415),
    ],
)
def test_upload_limits(payload, mime, status):
    with pytest.raises(HTTPException) as error:
        decode(payload, mime)
    assert error.value.status_code == status


def test_orientation_coordinates_and_metadata():
    raw = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (120, 90)).save(raw, format="JPEG", exif=exif)
    image, meta = decode(raw.getvalue(), "image/jpeg")
    assert (meta["width"], meta["height"]) == image.size == (90, 120)
    assert not image.info
    assert len(meta["sha256"]) == 64
