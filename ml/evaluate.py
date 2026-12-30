"""Compare frozen benchmark candidates on one locked split and export the record."""

import argparse
import csv
import json
from pathlib import Path

from .metrics import calibrate
from .runner import assess
from .serving import ROOT, load_model, model_path


def frozen_pair(root):
    # Complete both checks before the first test sample can be loaded.
    verified = {}
    for key in ("recon-v1", "patch-v1"):
        m, state = load_model(key, root)
        val = m["validation"]
        if m["profile"] != "benchmark" or m["references"]:
            raise ValueError("Test is reserved for the fixed, synthetic-only benchmark")
        chosen = calibrate(val["rows"], split="validation")
        if m["threshold"] != chosen or chosen != val["threshold"]:
            raise ValueError("Registered threshold differs from the validation optimum")
        verified[key] = (m, state)
    a, b = (m for m, _ in verified.values())
    if (
        a["config"] != b["config"]
        or a["train_split_hash"] != b["train_split_hash"]
        or a["validation"]["split_hash"] != b["validation"]["split_hash"]
    ):
        raise ValueError("Pair must use the identical split manifests and training profile")
    return verified


def examples(summary, threshold, margin):
    by_case = {k: [] for k in ("TP", "TN", "FP", "FN", "review")}
    for row in summary["rows"]:
        prediction = int(row["score"] >= threshold)
        outcome = ("T" if row["y"] == prediction else "F") + ("P" if prediction else "N")
        by_case[outcome].append(row["id"])
        if abs(row["score"] - threshold) <= margin:
            by_case["review"].append(row["id"])
    return " · ".join(f"{k} {', '.join(v[:2]) or 'none'}" for k, v in by_case.items())


def report(models):
    lines = [
        "# Locked evaluation · Flange-256",
        "",
        (
            "Synthetic, registered steel flanges. All 64 training objects were normal. The 80 validation "
            "objects select a threshold independently for each candidate. No test images enter fitting or selection."
        ),
        "",
        "| Model | Split | n | Threshold | AUROC | AP | Precision | Recall | F1 | IoU |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in models:
        for split in ["validation", "test"]:
            s = m[split]
            lines.append(
                f"| {m['id']} | {split} | {s['n']} | "
                + " | ".join(
                    f"{s[key]:.4f}"
                    for key in ["threshold", "auroc", "ap", "precision", "recall", "f1", "iou"]
                )
                + " |"
            )
    lines += [
        "",
        (
            "Image flags use score ≥ threshold. Every example counts in the binary metrics, including review "
            "cases. Review reflects the ±0.03 uncertainty band. IoU pools native pixels on anomalous images only, "
            "using the frozen cutoff on the interpolated score field. This is a localisation measure, not the "
            "accuracy of a factory segmentation system."
        ),
        "",
        "| Model | Split | TN | FP | FN | TP | FPR | FNR | Review | Misses outside review |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in models:
        for split in ["validation", "test"]:
            s = m[split]
            lines.append(
                f"| {m['id']} | {split} | {s['tn']} | {s['fp']} | {s['fn']} | {s['tp']} | "
                f"{s['fpr']:.1%} | {s['fnr']:.1%} | {s['review_count']}/{s['n']} ({s['review_rate']:.1%}) | "
                f"{s['misses_outside_review']} |"
            )
    for m in models:
        s = m["test"]
        lines += [
            "",
            f"## {m['id']} · test examples",
            "",
            examples(s, m["threshold"], m["config"]["review_margin"]),
            "",
            "Flagged by label, including false alarms on normal parts",
            "",
        ]
        for label, g in sorted(s["by_type"].items()):
            lines.append(f"- {label} {g['flagged']}/{g['n']} ({g['flag_rate']:.1%})")
        lines += ["", f"Artifact SHA-256 `{m['sha256']}`"]
    lines += [
        "",
        f"Shared test split SHA-256 `{models[0]['test']['split_hash']}`",
        "",
        (
            "The split is balanced and entirely synthetic. The 20 cases per defect family cannot establish "
            "industrial reliability. Use the [model cards](model-cards.md) for failure analysis and the "
            "[CPU benchmark](benchmark.md) for timing conditions."
        ),
        "",
    ]
    return "\n".join(lines)


def run(root, output):
    pair = frozen_pair(root)
    results = []
    for key, (m, state) in pair.items():
        metrics = assess(m["method"], state, m["config"], "test", m["threshold"])
        if m["test"] is not None:
            for field in ("tn", "tp", "fn", "fp", "split_hash"):
                if metrics[field] != m["test"][field]:
                    raise ValueError("Frozen test result changed under current runtime")
        else:
            m["test"] = metrics
            path = model_path(key, root)
            file = path / "evaluated.tmp"
            file.write_text(json.dumps(m, indent=2), encoding="utf8")
            file.replace(path / "manifest.json")
        results.append({**m, "test": metrics})
        print(key, "test F1", metrics["f1"], "IoU", metrics["iou"])
    output.mkdir(parents=True, exist_ok=True)
    (output / "benchmark-evaluation.md").write_text(report(results), encoding="utf8")
    (output / "benchmark-evaluation.json").write_text(json.dumps(results, indent=2), encoding="utf8")
    with (output / "benchmark-scores.csv").open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["model", "split", "id", "label", "y", "score", "threshold"]
        )
        writer.writeheader()
        for m in results:
            for split in ("validation", "test"):
                for row in m[split]["rows"]:
                    writer.writerow({"model": m["id"], "threshold": m["threshold"], **row})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=Path("runs/report"))
    args = parser.parse_args()
    run(args.root, args.output)
