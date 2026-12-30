"""Registered-camera input transform and inversion to original pixel space."""

import numpy as np
from PIL import Image, ImageOps


def preprocess(image: Image.Image) -> np.ndarray:
    # Preserve the full field. Square resampling is inverted for every map.
    gray = ImageOps.exif_transpose(image).convert("L")
    return np.asarray(gray.resize((128, 128), Image.Resampling.BILINEAR), dtype=np.float32) / 255


def quality(image: Image.Image) -> dict:
    """Station-specific gates, not a general-purpose camera quality metric."""
    gray = image.convert("L").resize((256, 256), Image.Resampling.BILINEAR)
    a = np.asarray(gray, np.float32)
    lap = 4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]
    sharpness = float(lap.var())
    brightness = float(a.mean())
    return {
        "blur": sharpness < 24,
        "dark": brightness < 43,
        "contrast": float(a.std()),
        "brightness": brightness,
        "sharpness": sharpness,
    }


def project(field: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Pixel centres map via (x + 0.5) * target/source - 0.5 on each axis."""
    floating = Image.fromarray(field.astype("float32"))
    return np.asarray(floating.resize(size, Image.Resampling.BILINEAR))


def overlay(field: np.ndarray, size: tuple[int, int], threshold: float):
    """Use the same native-coordinate field for localisation and display."""
    intensity = project(field, size)
    mask = Image.fromarray((intensity >= threshold).astype("uint8"))
    level = np.clip((intensity / threshold - 0.79) / 0.68, 0, 1)
    rgba = np.stack(
        [
            np.full_like(level, 255),
            224 - 189 * level,
            46 + 8 * level,
            np.minimum(230, level * 550),
        ],
        axis=-1,
    )
    box = mask.getbbox()
    return Image.fromarray(rgba.astype("uint8")), list(box) if box else None
