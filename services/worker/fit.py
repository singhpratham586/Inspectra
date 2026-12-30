"""Worker entry point. No shell arguments can supply training code or artifact paths."""

import hashlib
import io
import json
import sys
from pathlib import Path

from PIL import Image

import ml
from ml import custom
from services.api import datasets, db, objects, registry
from services.worker.supervisor import failed


class Cancelled(Exception):
    """The attempt no longer owns this job."""


def run(key, model, *, root: Path | None = None, check_budget=lambda: None):
    with db.transaction() as conn:
        job = conn.execute(
            "SELECT * FROM jobs WHERE status='running' AND id=? AND model=?", (key, model)
        ).fetchone()
        if not job:
            return
        snapshot = None
        if job["dataset_id"]:
            snapshot = datasets.snapshot(conn, job["ws"], job["dataset_id"])
            if snapshot["sha256"] != job["dataset_hash"] or json.loads(job["refs"]):
                raise ValueError("Dataset lineage mismatch")
    ws = job["ws"]
    refs = json.loads(job["refs"])
    log = json.loads(job["logs"])

    def progress(stage, percent):
        check_budget()
        with db.transaction(True) as conn:
            log.append(f"{percent}% · {stage}")
            count = conn.execute(
                "UPDATE jobs SET progress=?,logs=? WHERE id=? AND model=? AND status='running'",
                (percent, json.dumps(log), key, model),
            ).rowcount
            if not count:
                raise Cancelled
            db.event(conn, ws, "job", f"{key} · {stage}", model)

    inputs = []
    for row in refs:
        check_budget()
        raw = objects.get(ws, f"{row['id']}-image.png")
        with Image.open(io.BytesIO(raw)) as image:
            rgb = image.convert("RGB")
            if hashlib.sha256(rgb.tobytes()).hexdigest() != row["sha256"]:
                raise ValueError("Reference digest mismatch")
            inputs.append(rgb)
    root = root or db.HOME / ws / "models"
    if snapshot:
        check_budget()
        load = datasets.reader(ws, snapshot)
        manifest = custom.fit(job["method"], root, model, progress, snapshot, load)
        if manifest["dataset"] != job["dataset_id"] or manifest["dataset_hash"] != job["dataset_hash"]:
            raise ValueError("Candidate used an unexpected dataset")
    else:
        manifest = ml.fit(job["method"], root, model, progress, references=inputs)
    verified, _ = ml.load_model(model, root=root)
    if verified != manifest or verified["references"] != [r["sha256"] for r in refs]:
        raise ValueError("Artifact lineage mismatch")
    check_budget()
    with db.transaction(True) as conn:
        log.append("100% · Candidate registered")
        count = conn.execute(
            "UPDATE jobs SET status='completed',progress=100,logs=? "
            "WHERE id=? AND model=? AND status='running'",
            (json.dumps(log), key, model),
        ).rowcount
        if not count:
            return
        registry.persist_candidate(ws, model, root)
        conn.execute("INSERT INTO models VALUES (?,?,?)", (ws, model, json.dumps(manifest)))
        db.event(conn, ws, "registered", f"{key} · candidate {manifest['sha256'][:12]}", model)
        db.event(
            conn,
            ws,
            "evaluated",
            f"{key} · {registry.validation_summary(manifest['validation'])}",
            model,
        )


if __name__ == "__main__":
    try:
        run(*sys.argv[1:])
    except Cancelled:
        pass
    except Exception as exc:
        failed(sys.argv[1], f"{type(exc).__name__} during fitting. Inspect the worker logs.")
        raise
