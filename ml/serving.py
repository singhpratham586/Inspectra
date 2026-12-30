"""Read-only, checksummed candidate serving. Only trusted registry paths."""

import io
import json
import re
from functools import lru_cache
from pathlib import Path
from time import perf_counter
from zipfile import ZipFile

import numpy as np
from PIL import ImageOps

from . import patch, recon
from .catalog import DATASET, HERE, PREPROCESS, digest
from .imaging import overlay, preprocess

ROOT = HERE / "registry"
METHODS = {"patch": patch, "recon": recon}


def model_path(model_id, root=None):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,95}", model_id):
        raise ValueError("Invalid model id")
    path = Path(root or ROOT) / model_id
    if path.is_symlink():
        raise ValueError("Registry symlinks not permitted")
    return path


@lru_cache(maxsize=8)
def _decode(blob, method, n):
    shapes = {
        "patch": {"bank": (n, 5, 64, 64), "indices": (n,)},
        "recon": {"center": (16,), "scale": (16,), "bias": (16384,), "weights": (16, 16384)},
    }[method]
    with ZipFile(io.BytesIO(blob)) as archive:
        if (
            len(archive.infolist()) != len(shapes)
            or sum(e.file_size for e in archive.infolist()) > 4_000_000
        ):
            raise ValueError("Invalid checkpoint layout")
    with np.load(io.BytesIO(blob), allow_pickle=False) as contents:
        if set(contents.files) != set(shapes):
            raise ValueError("Unknown checkpoint keys")
        state = dict(contents)
    for key, array in state.items():
        if array.shape != shapes[key] or array.dtype.kind not in "fi" or not np.isfinite(array).all():
            raise ValueError(f"Invalid array {key}")
        array.setflags(write=False)
    if "scale" in state and np.any(state["scale"] <= 0):
        raise ValueError("Invalid normalisation scale")
    return state


def load_model(model_id, root=None):
    path = model_path(model_id, root)
    meta = json.loads((path / "manifest.json").read_text(encoding="utf8"))
    config = meta["config"]
    if (
        meta.get("id") != model_id
        or meta.get("method") not in METHODS
        or meta.get("dataset") != DATASET["id"]
        or config.get("dataset") != DATASET["id"]
        or meta.get("preprocess") != PREPROCESS
        or config.get("preprocess") != PREPROCESS
        or not 0 < meta["threshold"] < 1
    ):
        raise ValueError("Invalid model or preprocessing metadata")
    weights = path / "weights.npz"
    if weights.stat().st_size != meta["bytes"] or meta["bytes"] > 4_000_000:
        raise ValueError("Unexpected checkpoint size")
    blob = weights.read_bytes()
    if digest(blob) != meta["sha256"]:
        raise ValueError("Model checksum mismatch")
    return meta, _decode(blob, meta["method"], config["bank_size"]).copy()


def models(root=None):
    return [
        load_model(p.parent.name, root)[0]
        for p in sorted(Path(root or ROOT).glob("*/manifest.json"))
        if not p.parent.name.startswith(".")
    ]


def score_map(raw):
    """Bounded distance, not a calibrated probability. Top six reduce noise."""
    peak = float(np.partition(raw.ravel(), -6)[-6:].mean())
    return peak / (peak + 0.1), raw / (raw + 0.1)


def infer(image, method, state):
    return score_map(METHODS[method].distance(preprocess(image), state))


def predict(image, model_id, root=None):
    started = perf_counter()
    meta, state = load_model(model_id, root)
    image = ImageOps.exif_transpose(image)
    score, field = infer(image, meta["method"], state)
    threshold = meta["threshold"]
    heatmap, bbox = overlay(field, image.size, threshold)
    return {
        "score": score,
        "threshold": threshold,
        "heatmap": heatmap,
        "bbox": bbox,
        "latency_ms": round((perf_counter() - started) * 1000, 3),
    }
