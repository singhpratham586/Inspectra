"""Read-only aggregates; no fabricated production counters or inferred causes."""

import math
from datetime import datetime, timedelta

import numpy as np

WINDOW, MINIMUM = 20, 12
PROCEDURES = [
    {
        "id": "OPT-01",
        "title": "Verify illumination",
        "text": "Compare a reference flange under the reference lamp. Check exposure and diffuser alignment.",
    },
    {
        "id": "FIX-02",
        "title": "Check seating and focus",
        "text": "Compare a still target with a timed capture. Ask a technician to verify fixture seating.",
    },
    {
        "id": "QA-03",
        "title": "Review surface indications",
        "text": "Compare the marked region with the raw frame and a second view. Request a human label.",
    },
]


def sensor_frame(ts: str, stream_index: int, shift: bool) -> dict:
    """Synthetic camera-triggered sample. This channel is never passed to inference."""
    phase = (stream_index * 13) % 17 - 8
    lux = (310 if shift else 800) + 3 * phase
    vibration = round((3.08 if shift else 2) + 0.02 * phase, 2)
    return {
        "ts": (datetime.fromisoformat(ts) - timedelta(milliseconds=120)).isoformat(),
        "lux": lux,
        "vibration": vibration,
        "shift": shift,
        "z": round(max(abs(lux - 800) / 35, abs(vibration - 2) / 0.25), 2),
    }


def investigation(runs: list[dict]):
    """Join only trigger-matched samples within 250 ms, never across streams."""
    signals = []
    for row in runs:
        signal = row.get("sensor")
        if signal:
            delta = datetime.fromisoformat(row["ts"]) - datetime.fromisoformat(signal["ts"])
            if 0 <= delta.total_seconds() <= 0.25:
                signals.append(dict(signal, inspection=row["id"], decision=row["decision"]))
    signals = signals[:50]
    dim = [s for s in signals if abs(s["lux"] - 800) > 105]
    moving = [s for s in signals if abs(s["vibration"] - 2) > 0.75]
    suspect = [s for s in signals if s["decision"] == "fail"]
    findings = []
    for matches, proc, title, evidence, missing in (
        (
            dim,
            PROCEDURES[0],
            "Lighting drift",
            "lux outside 800 ± 105",
            "Calibrated illumination and exposure logs",
        ),
        (
            moving,
            PROCEDURES[1],
            "Fixture instability",
            "vibration outside 2 ± 0.75 mm/s",
            "Physical mounting and focus measurements",
        ),
        (
            suspect,
            PROCEDURES[2],
            "Surface damage",
            "model flags on the stream",
            "Independent inspection of the part and tooling history",
        ),
    ):
        if not matches:
            continue
        attention = sum(s["decision"] != "pass" for s in matches)
        findings.append(
            {
                "title": title,
                "evidence": f"{len(matches)}/{len(signals)} frames with {evidence}. "
                f"{attention} also flagged for review or failure.",
                "missing": missing,
                "check": proc["text"],
                "procedure": proc["id"],
                "inspections": [s["inspection"] for s in matches],
            }
        )
    findings.sort(key=lambda row: -len(row["inspections"]))
    return {
        "mode": "deterministic",
        "signals": signals,
        "hypotheses": findings,
        "procedures": PROCEDURES,
    }


def ks(scores, reference):
    """Two-sample empirical CDF distance with a nominal 5% screening threshold."""
    n, m = len(scores), len(reference)
    if not n or not m:
        return 0.0, 1.0
    knots = np.unique([*scores, *reference])
    a = np.searchsorted(sorted(scores), knots, side="right") / n
    b = np.searchsorted(sorted(reference), knots, side="right") / m
    return float(np.abs(a - b).max()), 1.36 * math.sqrt(1 / n + 1 / m)


def monitoring(runs: list[dict], model: dict, errors: int):
    rows = [r for r in runs if r["model"] == model["id"]]
    streamed = [r for r in rows if r["stream"]]
    scores = [r["score"] for r in streamed[:WINDOW]]
    reference = [r["score"] for r in model["validation"]["rows"]]
    distance, threshold = ks(scores, reference)
    status = "alert" if distance > threshold else "stable"
    if min(len(scores), len(reference)) < MINIMUM:
        status = "insufficient"
    shifted = [r["score"] for r in streamed if r["shift"]]
    normal = [r["score"] for r in streamed if not r["shift"]]
    shadow = [r for r in rows if r.get("shadow")]
    p50, p95 = np.percentile([r["latency"] for r in rows] or [0], [50, 95])
    if len(rows) > 1:
        duration = datetime.fromisoformat(rows[0]["ts"]) - datetime.fromisoformat(rows[-1]["ts"])
        throughput = (len(rows) - 1) * 60 / max(duration.total_seconds(), 0.001)
    else:
        throughput = 0
    return {
        "model": model["id"],
        "n": len(rows),
        "errors": errors,
        "p50": float(p50),
        "p95": float(p95),
        "throughput": round(throughput, 2),
        "quality": sum(bool(r["quality"]) for r in rows),
        "scores": scores,
        "reference": reference,
        "drift": {
            "status": status,
            "distance": distance,
            "threshold": threshold,
            "minimum": MINIMUM,
            "window": WINDOW,
        },
        "shadow": {
            "n": len(shadow),
            "disagreements": sum(r["shadow"]["decision"] != r["decision"] for r in shadow),
        },
        "shift": {
            "n": len(shifted),
            "mean": sum(shifted) / max(len(shifted), 1),
            "normal_n": len(normal),
            "normal_mean": sum(normal) / max(len(normal), 1),
        },
    }
