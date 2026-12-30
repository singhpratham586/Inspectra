"""Separate, offline benchmark for rights-cleared local data. Never registers models."""

import argparse
import json
from pathlib import Path
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from services.api.images import MAX_BYTES, decode

from .catalog import HERE, digest
from .generate import texture
from .imaging import preprocess, project
from .metrics import calibrate, summarize
from .runner import runtime
from .serving import METHODS, score_map


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    path: str
    label: str
    group: str
    split: Literal["train", "validation", "test"]
    mask: str | None = None


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_min_length=1)
    id: str
    source: str
    license: str
    category: str
    records: list[Record] = Field(min_length=12, max_length=512)


def read(base, name):
    relative = Path(name)
    file = (base / relative).resolve(strict=True)
    if relative.is_absolute() or not file.is_relative_to(base) or not file.is_file():
        raise ValueError("Media must stay inside the manifest directory")
    types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    if file.stat().st_size > MAX_BYTES or file.suffix.lower() not in types:
        raise ValueError("Unsupported local input")
    return decode(file.read_bytes(), types[file.suffix.lower()])


def prepare(source, base):
    arrays, meta, groups, prints = [], [], {}, []
    for i, rec in enumerate(source.records):
        if groups.setdefault(rec.group, rec.split) != rec.split:
            raise ValueError("Acquisition group overlaps splits")
        if rec.split == "train" and rec.label != "normal":
            raise ValueError("Training requires normal images only")
        image, attrs = read(base, rec.path)
        fingerprint = int.from_bytes(texture(image), "big")
        if any((fingerprint ^ other).bit_count() < 11 for other in prints):
            raise ValueError("Near-duplicate or identical image")
        prints.append(fingerprint)
        arrays.append(preprocess(image))
        if rec.mask:
            mask, mask_meta = read(base, rec.mask)
            if mask.size != image.size:
                raise ValueError("Mask and image sizes must match after EXIF orientation")
            attrs["mask_sha256"] = mask_meta["sha256"]
        meta.append(
            {**attrs, "id": f"part-{i:04}", "group": rec.group, "split": rec.split, "label": rec.label}
        )
    return arrays, meta


def assess(records, base, arrays, meta, method, state, margin, split, threshold=None):
    rows, fields = [], []
    if split == "test" and threshold is None:
        raise ValueError("Freeze the threshold before scoring test")
    for row, image, rec in zip(meta, arrays, records, strict=True):
        if rec.split != split:
            continue
        score, field = score_map(METHODS[method].distance(image, state))
        rows.append(
            {
                "id": row["id"],
                "label": row["label"],
                "split": split,
                "score": score,
                "y": int(rec.label != "normal"),
            }
        )
        if rec.label != "normal":
            fields.append((field, rec.mask, row.get("mask_sha256")))
    if {r["y"] for r in rows} != {0, 1}:
        raise ValueError("Both validation and test require normal and anomalous parts")
    if threshold is None:
        threshold = calibrate(rows, split=split)
    summary = summarize(rows, threshold, margin)
    summary.update(threshold=threshold, iou=None)
    if all(mask for _, mask, _ in fields):
        overlap = union = 0
        for field, filename, expected in fields:
            mask, attrs = read(base, filename)
            if attrs["sha256"] != expected:
                raise ValueError("Mask changed during evaluation")
            y = np.asarray(mask.convert("L")) >= 128
            prediction = project(field, mask.size) >= threshold
            overlap += int((y & prediction).sum())
            union += int((y | prediction).sum())
        summary["iou"] = overlap / union if union else None
    return summary


def run(manifest, output, accepted):
    if not accepted:
        raise ValueError("Verify the dataset rights and terms before using --accept-terms")
    manifest = manifest.resolve(strict=True)
    if manifest.stat().st_size > 1024 * 1024:
        raise ValueError("Manifest exceeds 1 MiB")
    source = Source.model_validate_json(manifest.read_bytes())
    arrays, meta = prepare(source, manifest.parent)
    train = [a for a, r in zip(arrays, meta, strict=True) if r["split"] == "train"]
    if len(train) < 8:
        raise ValueError("Provide at least eight independent training normals")
    config = json.loads((HERE / "configs/benchmark.json").read_text())
    config.update(dataset=source.id, bank_size=min(len(train), config["bank_size"]))
    for split in ("train", "validation", "test"):
        config[f"{split}_count"] = sum(r["split"] == split for r in meta)
    output.mkdir(exist_ok=False, parents=True)
    states, results = {}, {}
    for name, model in METHODS.items():
        state, losses = model.fit(np.stack(train), config, lambda *_: None)
        file = output / f"{name}.npz"
        np.savez_compressed(file, **state)
        states[name] = state
        validation = assess(
            source.records,
            manifest.parent,
            arrays,
            meta,
            name,
            state,
            config["review_margin"],
            "validation",
        )
        results[name] = {"sha256": digest(file.read_bytes()), "losses": losses, "validation": validation}
    for name, state in states.items():
        metrics = results[name]
        metrics["test"] = assess(
            source.records,
            manifest.parent,
            arrays,
            meta,
            name,
            state,
            config["review_margin"],
            "test",
            metrics["validation"]["threshold"],
        )
    report = {
        "dataset": source.model_dump(exclude={"records"}),
        "samples": meta,
        "config": config,
        "runtime": runtime(),
        "results": results,
    }
    (output / "private-report.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--output", type=Path, default=Path("runs/private"))
    parser.add_argument("--accept-terms", action="store_true")
    args = parser.parse_args()
    run(args.manifest, args.output, args.accept_terms)
