"""Fit and evaluate private 128 × 128 snapshots, with no benchmark images."""

import json
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

from .catalog import HERE, PREPROCESS, digest
from .metrics import calibrate, summarize
from .runner import no_progress, runtime
from .serving import METHODS, ROOT, load_model, model_path, score_map


def _split_hash(rows):
    return digest("".join(item["sha256"] for item in rows).encode("ascii"))


def _partitions(snapshot):
    items = snapshot["items"]
    if not (
        re.fullmatch(r"ds-[0-9a-f]{20}", snapshot["id"])
        and isinstance(snapshot["name"], str)
        and snapshot["name"].strip()
        and isinstance(items, list)
        and 8 <= len(items) <= 192
    ):
        raise ValueError("Invalid private snapshot")
    for item in items:
        if not (
            re.fullmatch(r"img-[0-9a-f]{20}", item["id"])
            and re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
            and item["split"] in ("train", "validation")
            and item["label"] in ("normal", "defect")
        ):
            raise ValueError("Invalid sample in private snapshot")
    for key in ("id", "sha256"):
        if len({r[key] for r in items}) != len(items):
            raise ValueError("Repeated specimen in private snapshot")
    ordered = sorted(items, key=lambda item: item["sha256"])
    canonical = "".join(f"{r['sha256']}:{r['split']}:{r['label']}\n" for r in ordered)
    if digest(canonical.encode("ascii")) != snapshot["sha256"]:
        raise ValueError("Snapshot digest mismatch")
    train = [r for r in ordered if r["split"] == "train"]
    validation = [r for r in ordered if r["split"] == "validation"]
    normals = sum(r["label"] == "normal" for r in validation)
    defects = len(validation) - normals
    if not (
        6 <= len(train) <= 128
        and all(r["label"] == "normal" for r in train)
        and 2 <= normals <= 32
        and defects <= 32
    ):
        raise ValueError(
            "Expected 6–128 training normals, 2–32 validation normals and at most 32 validation defects"
        )
    return train, validation, "labelled" if defects else "normal"


def _read(item, load):
    image = load(item)
    if not isinstance(image, Image.Image) or image.mode != "L" or image.size != (128, 128):
        raise ValueError("Expected a normalized 128 × 128 grayscale frame")
    if digest(image.tobytes()) != item["sha256"]:
        raise ValueError("Snapshot image digest mismatch")
    return np.asarray(image, dtype=np.float32) / 255


def _evaluate(
    method, state, validation, load, margin, calibration, threshold=None, progress=no_progress
):
    rows = []
    for i, item in enumerate(validation):
        if i % 4 == 0:
            progress(f"Scoring validation {i}/{len(validation)}", 67 + int(29 * i / len(validation)))
        score, _ = score_map(METHODS[method].distance(_read(item, load), state))
        rows.append(
            {
                "id": item["id"],
                "split": "validation",
                "label": item["label"],
                "score": score,
                "y": int(item["label"] == "defect"),
            }
        )
    if threshold is None:
        if calibration == "labelled":
            threshold = calibrate(rows, split="validation")
        else:
            # Upper observed quantile plus a fixed margin when recall is unknowable.
            threshold = float(np.quantile([r["score"] for r in rows], 0.95, method="higher")) + margin
        threshold = max(1e-9, min(1 - 1e-9, threshold))
    result = summarize(rows, threshold, margin)
    result.update(split="validation", split_hash=_split_hash(validation), iou=None, threshold=threshold)
    if calibration == "normal":
        for key in ("precision", "recall", "f1", "fnr", "auroc", "ap"):
            result[key] = None
    return result


def fit(method, root: Path, model_id, progress, snapshot, load):
    """Fit on the declared training normals, then calibrate on the separate validation set."""
    if method not in METHODS:
        raise ValueError("Unknown private model recipe")
    if root is None or Path(root).resolve() == ROOT.resolve():
        raise ValueError("Private candidates require workspace-scoped storage")
    target = model_path(model_id, root)
    if target.exists():
        raise FileExistsError("Version already registered")
    started = perf_counter()
    progress = progress or no_progress
    progress("Checking private dataset", 1)
    train, validation, calibration = _partitions(snapshot)
    config = json.loads((HERE / "configs/benchmark.json").read_text(encoding="utf8"))
    config.update(
        dataset=snapshot["id"],
        dataset_hash=snapshot["sha256"],
        train_count=len(train),
        validation_count=len(validation),
        test_count=0,
        bank_size=min(config["bank_size"], len(train)),
    )
    images = []
    for i, item in enumerate(train):
        if i % 8 == 0:
            progress(f"Preparing normals {i}/{len(train)}", 2 + int(24 * i / len(train)))
        images.append(_read(item, load))
    state, losses = METHODS[method].fit(
        np.stack(images), config, lambda stage, fraction: progress(stage, 27 + int(38 * fraction))
    )
    fit_seconds = perf_counter() - started
    metrics = _evaluate(
        method, state, validation, load, config["review_margin"], calibration, progress=progress
    )
    progress("Freezing private checkpoint", 98)
    Path(root).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=root) as temp:
        folder = Path(temp) / model_id
        folder.mkdir()
        artifact = folder / "weights.npz"
        np.savez_compressed(artifact, **state)
        meta = {
            "id": model_id,
            "method": method,
            "profile": "custom",
            "custom": True,
            "dataset": snapshot["id"],
            "dataset_name": snapshot["name"],
            "dataset_hash": snapshot["sha256"],
            "calibration": calibration,
            "preprocess": PREPROCESS,
            "config": config,
            "references": [],
            "train_count": len(train),
            "train_split_hash": _split_hash(train),
            "threshold": metrics["threshold"],
            "validation": metrics,
            "test": None,
            "sha256": digest(artifact.read_bytes()),
            "bytes": artifact.stat().st_size,
            "created_at": datetime.now(UTC).isoformat(),
            "losses": losses,
            "fit_seconds": round(fit_seconds, 4),
            "elapsed_seconds": round(perf_counter() - started, 4),
            "runtime": runtime(),
        }
        (folder / "manifest.json").write_text(
            json.dumps(meta, allow_nan=False, indent=2), encoding="utf8"
        )
        load_model(model_id, temp)
        folder.rename(target)
    return meta


def validate(model_id, root, snapshot, load):
    """Replay the registered validation set at its original threshold, without refitting."""
    meta, state = load_model(model_id, root)
    train, validation, calibration = _partitions(snapshot)
    if not (
        meta.get("custom") is True
        and meta["dataset"] == snapshot["id"]
        and meta["dataset_hash"] == snapshot["sha256"]
        and meta["train_split_hash"] == _split_hash(train)
        and meta["validation"]["split_hash"] == _split_hash(validation)
        and [r["id"] for r in meta["validation"]["rows"]] == [r["id"] for r in validation]
        and meta["calibration"] == calibration
    ):
        raise ValueError("Snapshot does not match the fitted private candidate")
    return _evaluate(
        meta["method"],
        state,
        validation,
        load,
        meta["config"]["review_margin"],
        calibration,
        threshold=meta["threshold"],
    )
