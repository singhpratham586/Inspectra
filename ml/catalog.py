"""Immutable specification for original procedural inspection data."""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

HERE = Path(__file__).parent
DATASET = {
    "id": "flange-v1",
    "name": "Flange-256",
    "category": "Steel flange",
    "source": "Procedural ring-light rendering",
    "license": "Original synthetic data · Inspectra",
    "counts": {"train": 64, "validation": 80, "test": 120, "demo": 6},
    "acquisition": "Registered, coaxial 256 × 256 px view at station S1",
}
MANIFEST = HERE / "flange-v1.json"
DEMO = ("normal", "scratch", "dent", "stain", "blur", "shift")
PREPROCESS = "luma-bilinear-128-v1"


def inventory() -> Iterator[dict]:
    for group, (split, count) in enumerate(DATASET["counts"].items()):
        for i in range(count):
            if split == "demo":
                label = sample_id = DEMO[i]
            else:
                label = (
                    "normal"
                    if split == "train" or i % 2 == 0
                    else ("scratch", "dent", "stain")[(i // 2) % 3]
                )
                sample_id = f"{split}-{i:03}"
            yield {
                "id": sample_id,
                "split": split,
                "label": label,
                "seed": 17_000 + group * 10_000 + i,
                "batch": f"batch-{group}-{i // 8:02}",
                "width": 256,
                "height": 256,
            }


def verify(rows: list[dict]) -> None:
    if [{k: row[k] for k in expected} for row, expected in zip(rows, inventory(), strict=True)] != list(
        inventory()
    ):
        raise ValueError("Manifest does not match the declared split policy")
    for key in ("id", "seed", "sha256", "texture_hash"):
        if len({r[key] for r in rows}) != len(rows):
            raise ValueError(f"Repeated specimen {key}")
    if len({(r["batch"], r["split"]) for r in rows}) != len({r["batch"] for r in rows}):
        raise ValueError("Batch crossed split boundary")


def digest(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


CATALOG = json.loads(MANIFEST.read_text(encoding="utf8")) if MANIFEST.exists() else []
if CATALOG:
    verify(CATALOG)
SAMPLES = {r["id"]: r for r in inventory()}
