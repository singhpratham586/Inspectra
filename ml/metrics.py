"""Binary image metrics with tie-aware ranking and explicit review accounting."""

import numpy as np


def rate(a, b):
    return float(a / b) if b else 0.0


def operating_point(y, scores, threshold, margin):
    flagged = scores >= threshold
    review = np.abs(scores - threshold) <= margin
    tn = int(np.sum(~y & ~flagged))
    fp = int(np.sum(~y & flagged))
    tp = int(np.sum(y & flagged))
    fn = int(np.sum(y & ~flagged))
    return {
        "n": len(y),
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "precision": rate(tp, tp + fp),
        "recall": rate(tp, tp + fn),
        "f1": rate(2 * tp, 2 * tp + fp + fn),
        "fpr": rate(fp, fp + tn),
        "fnr": rate(fn, fn + tp),
        "review_rate": float(np.mean(review)),
        "review_count": int(review.sum()),
        "misses_outside_review": int(np.sum(y & ~flagged & ~review)),
    }


def arrays(rows):
    return (np.array([r["y"] for r in rows], bool), np.array([r["score"] for r in rows], float))


def calibrate(rows, *, split):
    if split != "validation" or any(r["split"] != "validation" for r in rows):
        raise ValueError("Only validation scores may set thresholds")
    y, scores = arrays(rows)
    if len(np.unique(y)) != 2:
        raise ValueError("Labelled validation requires both classes")
    ordered = np.unique(scores)
    candidates = [float(ordered[0]), *((ordered[1:] + ordered[:-1]) / 2)]
    # Maximise F1, favour recall (lower threshold) on ties.
    return float(max(candidates, key=lambda t: operating_point(y, scores, t, 0)["f1"]))


def rank_metrics(y, scores):
    positives, negatives = int(y.sum()), int((~y).sum())
    if not positives or not negatives:
        return {"auroc": None, "ap": None}
    order = np.argsort(-scores, kind="stable")
    boundary = np.r_[scores[order][1:] != scores[order][:-1], True]
    tp = np.cumsum(y[order])[boundary]
    fp = np.cumsum(~y[order])[boundary]
    recall, fpr = tp / positives, fp / negatives
    ap = np.sum(np.diff(np.r_[0, recall]) * tp / (tp + fp))
    auroc = np.trapezoid(np.r_[0, recall], np.r_[0, fpr])
    return {"auroc": float(auroc), "ap": float(ap)}


def summarize(rows, threshold, margin):
    y, scores = arrays(rows)
    summary = operating_point(y, scores, threshold, margin) | rank_metrics(y, scores)
    types = {}
    for label in sorted({r["label"] for r in rows}):
        group = [r for r in rows if r["label"] == label]
        positives = sum(r["score"] >= threshold for r in group)
        types[label] = {"n": len(group), "flagged": positives, "flag_rate": positives / len(group)}
    return dict(**summary, by_type=types, rows=rows)
