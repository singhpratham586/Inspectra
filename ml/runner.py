"""Reproducible fitting and held-out assessment of fixed-camera anomaly models."""

import json
import platform
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import numpy as np
import PIL

from .catalog import CATALOG, DATASET, HERE, PREPROCESS, digest
from .generate import reference_check, sample, truth
from .imaging import preprocess, project
from .metrics import calibrate, summarize
from .serving import METHODS, infer, load_model, model_path


def no_progress(*_):
    pass


def select(split, count):
    selected = [row for row in CATALOG if row["split"] == split][:count]
    if len(selected) != count or not count:
        raise ValueError("Insufficient samples for requested split")
    return selected


def checked_image(row):
    image = sample(row["id"])
    if digest(image.tobytes()) != row["sha256"]:
        raise ValueError("Image differs from versioned manifest")
    return image


def assess(method, state, config, split, threshold, progress=no_progress):
    if split not in ("validation", "test") or (split == "test" and threshold is None):
        raise ValueError("Locked test requires a frozen validation threshold")
    samples = select(split, config[f"{split}_count"])
    rows, fields = [], []
    for i, row in enumerate(samples):
        if not i % 8:
            progress(f"Scoring {split} {i}/{len(samples)}", 65 + int(32 * i / len(samples)))
        score, field = infer(checked_image(row), method, state)
        label = row["label"]
        y = int(label != "normal")
        rows.append({"id": row["id"], "split": split, "label": label, "y": y, "score": score})
        if y:
            fields.append((row["id"], field))
    if threshold is None:
        threshold = calibrate(rows, split=split)
    summary = summarize(rows, threshold, config["review_margin"])
    intersection = union = 0
    for sample_id, field in fields:
        target = truth(sample_id)
        mask = np.asarray(target, bool)
        localized = project(field, target.size) >= threshold
        intersection += int((mask & localized).sum())
        union += int((mask | localized).sum())
    summary["iou"] = intersection / union if union else None
    summary["threshold"] = threshold
    summary["split"] = split
    summary["split_hash"] = digest("".join(r["sha256"] for r in samples).encode())
    return summary


def validate(model_id, root=None):
    meta, state = load_model(model_id, root)
    return assess(meta["method"], state, meta["config"], "validation", meta["threshold"])


def runtime():
    info = {
        "device": "cpu",
        "processor": platform.processor(),
        "system": platform.system(),
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pillow": PIL.__version__,
    }
    try:
        import psutil

        info["rss_mb"] = round(psutil.Process().memory_info().rss / 1_048_576, 2)
    except ImportError:
        info["rss_mb"] = None
    return info


def fit(method, root, model_id, progress=None, references=None, *, profile="benchmark"):
    progress = progress or no_progress
    if method not in METHODS or profile not in ("benchmark", "smoke"):
        raise ValueError("Unknown model or profile")
    path = model_path(model_id, root)
    if path.exists():
        raise FileExistsError("Version already registered")
    started = perf_counter()
    config = json.loads((HERE / f"configs/{profile}.json").read_text(encoding="utf8"))
    progress("Validating dataset", 1)
    train = select("train", config["train_count"])
    if any(r["label"] != "normal" for r in train):
        raise ValueError("Non-normal training input")
    arrays, hashes, fingerprints = [], [], []
    for i, row in enumerate(train):
        if not i % 8:
            progress(f"Preparing normals {i}/{len(train)}", 2 + int(25 * i / len(train)))
        arrays.append(preprocess(checked_image(row)))
    for image in references or []:
        signature = reference_check(image)
        if any((other ^ signature).bit_count() < 11 for other in fingerprints):
            raise ValueError("Repeated or near-identical reference")
        fingerprints.append(signature)
        hashes.append(digest(image.convert("RGB").tobytes()))
        arrays.append(preprocess(image))
    state, losses = METHODS[method].fit(
        np.stack(arrays), config, lambda stage, n: progress(stage, 28 + int(35 * n))
    )
    fit_seconds = perf_counter() - started
    validation = assess(method, state, config, "validation", None, progress)
    progress("Freezing checkpoint", 98)
    Path(root).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=root) as staging:
        target = Path(staging) / model_id
        target.mkdir()
        artifact = target / "weights.npz"
        np.savez_compressed(artifact, **state)
        stamp = datetime.now(UTC).isoformat()
        metadata = {
            "id": model_id,
            "method": method,
            "profile": profile,
            "dataset": DATASET["id"],
            "preprocess": PREPROCESS,
            "created_at": stamp,
            "config": config,
            "references": hashes,
            "train_count": len(arrays),
            "train_split_hash": digest("".join(r["sha256"] for r in train).encode()),
            "threshold": validation["threshold"],
            "sha256": digest(artifact.read_bytes()),
            "bytes": artifact.stat().st_size,
            "validation": validation,
            "test": None,
            "losses": losses,
            "fit_seconds": round(fit_seconds, 4),
            "elapsed_seconds": round(perf_counter() - started, 4),
            "runtime": runtime(),
        }
        (target / "manifest.json").write_text(json.dumps(metadata, indent=2), encoding="utf8")
        load_model(model_id, staging)
        target.rename(path)
    return metadata
