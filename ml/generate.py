"""Render the Flange-256 corpus, including source-coordinate defect masks.

All optical effects are synthetic. No images are read from a factory or API.
"""

import json
from functools import lru_cache

import numpy as np
from PIL import Image, ImageFilter

from .catalog import CATALOG, MANIFEST, SAMPLES, digest, inventory, verify

Y, X = np.mgrid[-127.5:128.5, -127.5:128.5]
OFFSET = {"train": 0.0, "validation": 0.055, "test": -0.07, "demo": 0.03, "stream": 0.015}


def _paint(a, dist, width, colour):
    """Blend over a signed-distance boundary with a sub-pixel ramp."""
    a += (colour - a) * np.clip(0.5 - dist / width, 0, 1)


def _surface(row, rng):
    x = X + rng.uniform(-0.30, 0.30)
    y = Y + rng.uniform(-0.30, 0.30)
    r = np.hypot(x, y)
    theta = np.arctan2(y, x)
    light = -0.25 + OFFSET[row["split"]] + rng.normal(0, 0.085)
    a = theta - light
    gain = rng.uniform(0.87, 1.08)
    # Glancing ring lights, radial brushing and small-scale tool marks.
    grooves = rng.normal(0, 4, 600)
    turning = np.interp(r * 4, np.arange(len(grooves)), grooves)
    turning += 4 * np.sin(3.05 * r + rng.uniform(0, 2 * np.pi))
    glint = np.abs(np.cos(a + 0.5)) ** 9
    field = 128 + 29 * np.cos(a * 4.0) + 81 * glint + 15 * np.cos(a + r / 80)
    spec = gain * field + turning + rng.normal(0, 3.5, x.shape)
    edge = np.sin(a - 0.5)
    # Dark platen and cast shadow under the flange.
    frame = 20.0 - r * 0.045 + rng.normal(0, 1, x.shape)
    _paint(frame, np.hypot(x - 3, y - 6) - 113, 16, 5)
    _paint(frame, np.hypot(x, y - 2.0) - 111.8, 1, 30 + 17 * np.cos(5 * a))
    _paint(frame, r - 111.7, 1, 31 + 40 * edge)
    _paint(frame, r - 110.9, 1, 142 - 103 * edge)
    _paint(frame, r - 109.5, 1, 230 - 39 * edge)
    _paint(frame, r - 108.6, 1, spec)
    _paint(frame, np.abs(r - 105.7) - 0.45, 0.9, 77 + 34 * edge)
    _paint(frame, np.abs(r - 104.8) - 0.4, 0.9, 217 + 37 * edge)
    # Recessed central pilot and raised seating ring.
    for radius, colour in (
        (52.3, 42 + 23 * edge),
        (51.1, 88 - 75 * edge),
        (49.7, 195 - 67 * edge),
        (48.9, spec * 1.10),
        (46.1, spec * 0.89),
        (45.0, spec * 1.10),
        (38.7, 155 + 108 * edge),
        (36.8, 30 + 15 * edge),
        (35.9, 56 + 29 * edge + 24 * np.cos(a * 6)),
        (34.2, 23 + 13 * edge),
    ):
        _paint(frame, r - radius, 0.9, colour)
    _paint(frame, np.hypot(x, y + 4) - 33, 1.2, 10 + r * 0.08)
    # Eight chamfered counterbores with highlight and visible inner walls.
    phi = np.mod(theta + np.pi / 8, np.pi / 4) - np.pi / 8
    cx, cy = np.cos(theta - phi) * 82, np.sin(theta - phi) * 82
    dx, dy = x - cx, y - cy
    hole = np.hypot(dx, dy)
    wall = np.sin(np.arctan2(dy, dx) - light - 0.5)
    _paint(frame, hole - 11.5, 1, 59 + 27 * wall)
    _paint(frame, hole - 10.8, 1, 170 + 98 * wall)
    _paint(frame, hole - 9.3, 1, 27 + 11 * wall)
    _paint(frame, hole - 8.5, 1, 65 + 42 * wall + 16 * np.cos(hole * 7))
    _paint(frame, np.maximum(hole - 8.5, np.hypot(dx, dy + 3) - 8.4), 1, 9)
    return frame, x, y, (r > 53) & (r < 104) & (hole > 12)


def _defect(row, rng, frame, x, y, face):
    kind = row["label"]
    if kind not in ("scratch", "stain", "dent"):
        return np.zeros_like(face)
    direction = (rng.integers(0, 8) + 0.5) * np.pi / 4
    power = rng.uniform(0.22, 1.0)
    radius = rng.uniform(64, 92)
    if row["split"] == "demo":
        power, direction, radius = 1.0, -np.pi / 8, 78
    x = x - np.cos(direction) * radius
    y = y - np.sin(direction) * radius
    if kind == "scratch":
        angle = rng.uniform(-np.pi, np.pi) if row["split"] != "demo" else 0.93
        u = x * np.cos(angle) + y * np.sin(angle)
        v = y * np.cos(angle) - x * np.sin(angle)
        v += 0.28 * np.sin(u * 0.55) + 0.6 * np.sin(u * 0.16)
        length = rng.uniform(10, 27) if row["split"] != "demo" else 24
        width = 0.9 + 1.4 * power
        weight = np.clip(1 - np.abs(u / length) ** 4, 0, 1)
        weight *= np.exp(-np.square(v / width))
        change = np.where(v > -width * 0.6, -165, 177)
    elif kind == "dent":
        d = np.hypot(x, y * 1.19) / (4.5 + power * 6)
        weight = np.clip((1 - d) * 5, 0, 1)
        change = 125 * np.tanh((y - x) / 3) - 31
    else:
        d = np.hypot(x * 1.3, y) / (4.0 + power * 8)
        weight = np.clip((1 - d) * 4 + np.sin(x) * np.cos(y) * 0.8, 0, 1)
        change = -frame * 0.72
    weight *= face
    frame += weight * change * power
    return weight > 0.23


@lru_cache(maxsize=96)
def _render(sample_id):
    if sample_id.startswith("stream-"):
        index = int(sample_id.removeprefix("stream-"))
        if not 0 <= index < 10_000 or sample_id != f"stream-{index:06}":
            raise KeyError(sample_id)
        label = "normal" if index % 2 == 0 else ("scratch", "dent", "stain")[(index // 2) % 3]
        row = {"seed": 70_000 + index, "split": "stream", "label": label}
    else:
        row = SAMPLES[sample_id]
    rng = np.random.default_rng(row["seed"])
    frame, x, y, face = _surface(row, rng)
    mask = _defect(row, rng, frame, x, y, face)
    if row["label"] == "shift":
        frame *= np.clip(0.34 + x / 430, 0.12, 0.6)
    # Slightly cool gray metal. Store quantized sensor values only.
    rgb = np.stack([frame * 0.975, frame, frame * 1.035], axis=-1)
    photo = Image.fromarray(np.rint(np.clip(rgb, 0, 255)).astype("uint8"))
    if row["label"] == "blur":
        photo = photo.filter(ImageFilter.GaussianBlur(6))
    return photo, Image.fromarray(mask.astype("uint8") * 255)


def sample(sample_id: str) -> Image.Image:
    return _render(sample_id)[0].copy()


def stream_sample(index: int) -> Image.Image:
    """A deterministic, separate acquisition sequence outside all frozen splits."""
    return sample(f"stream-{index:06}")


def truth(sample_id: str) -> Image.Image:
    return _render(sample_id)[1].copy()


def texture(image):
    # A coarse high-pass fingerprint catches geometry-preserving copies
    # even if raw RGB metadata or sub-quantisation details differ.
    gray = image.convert("L").resize((256, 256), Image.Resampling.BILINEAR)
    high = np.asarray(gray, float) - np.asarray(gray.filter(ImageFilter.GaussianBlur(2)))
    thumbnail = high.reshape(32, 8, 32, 8).mean(axis=(1, 3))
    return np.packbits(thumbnail > 0).tobytes()


def reference_check(image):
    fingerprint = int.from_bytes(texture(image), "big")
    if any((fingerprint ^ int(row["fingerprint"], 16)).bit_count() < 11 for row in CATALOG):
        raise ValueError("Reference resembles a reserved specimen")
    return fingerprint


def build_manifest():
    rows = list(inventory())
    for row in rows:
        image, mask = _render(row["id"])
        fingerprint = texture(image)
        row.update(
            sha256=digest(image.tobytes()),
            mask_sha256=digest(mask.tobytes()),
            texture_hash=digest(fingerprint),
            fingerprint=fingerprint.hex(),
        )
    # Guard against near repeats: a <1% bit difference is suspect for these
    # registered parts where most edges are expected to match.
    values = [int(r["fingerprint"], 16) for r in rows]
    for i, left in enumerate(values):
        for j in range(i):
            if rows[i]["split"] != rows[j]["split"] and (left ^ values[j]).bit_count() < 11:
                raise ValueError("Near-duplicate across splits")
    verify(rows)
    return rows


if __name__ == "__main__":
    rows = build_manifest()
    body = json.dumps(rows, separators=(",", ":"))
    if MANIFEST.exists() and json.loads(MANIFEST.read_text()) != rows:
        raise SystemExit(
            "Rendered pixels differ from flange-v1. Check dependencies or version the new dataset."
        )
    MANIFEST.write_text(body, encoding="utf8")
    print(f"Verified {len(rows)} specimens at {MANIFEST}")
