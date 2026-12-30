"""Private-dataset contracts. Small procedural test fixtures do not use Flange-256."""

import json
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from ml import custom, load_model, predict
from ml.catalog import digest


def stamp(snapshot):
    ordered = sorted(snapshot["items"], key=lambda item: item["sha256"])
    canonical = "".join(f"{r['sha256']}:{r['split']}:{r['label']}\n" for r in ordered)
    snapshot["sha256"] = digest(canonical.encode("ascii"))
    return snapshot


def fixture(defects=True):
    rng = np.random.default_rng(1234)
    frames = {}
    items = []
    for i in range(10 if defects else 8):
        key = f"img-{i:020x}"
        pixels = rng.integers(96, 104, (128, 128), dtype=np.uint8)
        if i >= 8:
            pixels[40:70, 20:42] = 240
        frames[key] = Image.fromarray(pixels)
        items.append(
            {
                "id": key,
                "sha256": digest(pixels.tobytes()),
                "split": "train" if i < 6 else "validation",
                "label": "normal" if i < 8 else "defect",
            }
        )
    return stamp({"id": "ds-" + "5" * 20, "name": "Test station", "items": items}), frames


@pytest.mark.parametrize("method", ["patch", "recon"])
@pytest.mark.parametrize("labelled", [True, False])
def test_fitted_private_model(tmp_path, method, labelled):
    snapshot, images = fixture(labelled)
    stages = []
    visited = []

    def load(item):
        visited.append(item["split"])
        return images[item["id"]]

    def progress(stage, percent):
        stages.append(percent)

    with (
        patch("ml.runner.checked_image", side_effect=AssertionError("sampled benchmark")),
        patch("ml.generate._render", side_effect=AssertionError("rendered benchmark")),
    ):
        meta = custom.fit(method, tmp_path, "private", progress, snapshot, load)
    assert visited == ["train"] * 6 + ["validation"] * (4 if labelled else 2)
    assert stages == sorted(stages) and stages[0] == 1 and stages[-1] == 98
    assert meta["calibration"] == ("labelled" if labelled else "normal")
    assert meta["train_count"] == 6 and meta["references"] == []
    assert meta["dataset"] == snapshot["id"] and meta["dataset_hash"] == snapshot["sha256"]
    assert meta["test"] is None and meta["config"]["test_count"] == 0
    assert meta["config"]["bank_size"] == 6
    assert len(meta["losses"]) == (18 if method == "recon" else 0)
    v = meta["validation"]
    assert v["iou"] is None
    assert v["n"] == (4 if labelled else 2)
    if labelled:
        assert v["f1"] == v["auroc"] == v["ap"] == 1
    else:
        assert all(v[k] is None for k in ("f1", "auroc", "ap", "precision", "recall", "fnr"))
        assert v["tn"] == 2 and v["fpr"] == 0
        assert v["threshold"] == pytest.approx(max(r["score"] for r in v["rows"]) + 0.03)
    visited.clear()
    with patch("ml.custom.calibrate", side_effect=AssertionError("recalibrated on replay")):
        assert custom.validate("private", tmp_path, snapshot, load) == v
    assert visited == ["validation"] * v["n"]
    for row in v["rows"]:
        result = predict(images[row["id"]], "private", tmp_path)
        assert result["score"] == row["score"]
        assert result["threshold"] == meta["threshold"]
    with pytest.raises(FileExistsError):
        custom.fit(method, tmp_path, "private", progress, snapshot, load)


def test_training_excludes_validation_data(tmp_path):
    digests = []
    for defects in (False, True):
        snapshot, images = fixture(defects)
        meta = custom.fit(
            "patch",
            tmp_path,
            str(defects),
            None,
            snapshot,
            lambda item, frames=images: frames[item["id"]],
        )
        digests.append(meta["sha256"])
    assert digests[0] == digests[1]


@pytest.mark.parametrize(
    "case", ["digest", "train_defect", "overlap", "wrong_frame", "corrupt", "test", "small"]
)
def test_rejects_corrupt_snapshots(tmp_path, case):
    snapshot, images = fixture()
    items = snapshot["items"]
    if case == "digest":
        snapshot["sha256"] = "0" * 64
    elif case == "train_defect":
        items[0]["label"] = "defect"
        stamp(snapshot)
    elif case == "overlap":
        items[-1]["sha256"] = items[0]["sha256"]
        stamp(snapshot)
    elif case == "wrong_frame":
        images[items[0]["id"]] = Image.new("RGB", (128, 128))
    elif case == "corrupt":
        images[items[-1]["id"]] = Image.new("L", (128, 128))
    elif case == "test":
        items[-1]["split"] = "test"
        stamp(snapshot)
    elif case == "small":
        items[0]["split"] = "validation"
        stamp(snapshot)
    with pytest.raises(ValueError):
        custom.fit("patch", tmp_path, "private", None, snapshot, lambda item: images[item["id"]])
    assert not list(tmp_path.iterdir())


def test_revalidation_binds_snapshot_and_metadata(tmp_path):
    snapshot, images = fixture()

    def read(item):
        return images[item["id"]]

    meta = custom.fit("patch", tmp_path, "private", None, snapshot, read)
    snapshot["items"][-1]["label"] = "normal"
    with pytest.raises(ValueError, match="Snapshot does not match"):
        custom.validate("private", tmp_path, stamp(snapshot), read)
    file = tmp_path / "private" / "manifest.json"
    for changes in (
        {"custom": False},
        {"dataset": "flange-v1"},
        {"dataset_hash": "0" * 64},
        {"threshold": meta["threshold"] + 0.02},
        {"test": {}},
        {"preprocess": "mismatch"},
    ):
        file.write_text(json.dumps({**meta, **changes}))
        with pytest.raises(ValueError):
            load_model("private", tmp_path)


def test_cancellation_does_not_publish(tmp_path):
    snapshot, images = fixture()

    def cancel(stage, percent):
        if percent > 30:
            raise TimeoutError

    with pytest.raises(TimeoutError):
        custom.fit("recon", tmp_path, "private", cancel, snapshot, lambda item: images[item["id"]])
    assert not list(tmp_path.iterdir())
