"""Registry metadata is immutable. Only pointer transitions change active predictions."""

import json
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, StrictBool

import ml
from ml import custom

from . import artifacts, datasets, db
from .auth import Body, session

router = APIRouter(prefix="/api")
persist_candidate = artifacts.persist_candidate


@lru_cache(maxsize=1)
def bundled():
    return tuple(ml.models())


def root_for(ws, model):
    if any(m["id"] == model for m in bundled()):
        return None
    if db.hosted():
        return artifacts.restore(ws, model)
    return db.HOME / ws / "models"


def verify(ws, model):
    """Reopen only trusted artifacts, including after registration."""
    try:
        manifest, _ = ml.load_model(model["id"], root=root_for(ws, model["id"]))
        for key in (
            "id",
            "sha256",
            "config",
            "dataset",
            "dataset_hash",
            "custom",
            "threshold",
            "preprocess",
        ):
            if manifest.get(key) != model.get(key):
                raise ValueError(key)
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise HTTPException(409, "Model artifact or registered metadata failed verification.") from exc


def validation_summary(metric):
    if metric["f1"] is None:
        return f"Validation n={metric['n']} · {metric['fp']} false alarms on held-out normals"
    return f"Validation n={metric['n']} · F1 {metric['f1']:.4f}"


def gate(model):
    if model.get("custom"):
        return [
            "Use this model for private inspections. The simulated line requires flange-v1 validation."
        ]
    blocked = []
    if model["dataset"] != ml.DATASET["id"] or model["preprocess"] != ml.PREPROCESS:
        blocked.append("Incompatible dataset or preprocessor")
    metric = model.get("validation") or {}
    expected = {r["id"] for r in ml.CATALOG if r["split"] == "validation"}
    observed = [row["id"] for row in metric.get("rows", [])]
    if len(observed) != len(expected) or set(observed) != expected:
        blocked.append("Incomplete validation split")
    if (metric.get("f1") or 0) < 0.8:
        blocked.append("Validation F1 below 0.80")
    if (metric.get("recall") or 0) < 0.8:
        blocked.append("Validation recall below 0.80")
    return blocked


def describe(model, pointers):
    blocked = gate(model)
    stage = next(
        (k for k in ("active", "shadow", "previous") if pointers[k] == model["id"]), "candidate"
    )
    return dict(model, stage=stage, blocked=blocked, eligible=not blocked)


def registered(conn, ws):
    return [
        *bundled(),
        *[
            json.loads(r[0])
            for r in conn.execute("SELECT manifest FROM models WHERE ws=? ORDER BY rowid", (ws,))
        ],
    ]


def select(conn, ws, model_id):
    for model in registered(conn, ws):
        if model["id"] == model_id:
            return model
    raise HTTPException(404, "Model version is not registered in this workspace.")


class Change(Body):
    model: str = Field(min_length=1, max_length=64)
    action: Literal["shadow", "promote", "rollback", "evaluate"]
    approved: StrictBool = False


@router.post("/models")
def transition(change: Change, request: Request):
    user = session(request, "owner", "engineer")
    ws, key, action = user.ws, change.model, change.action
    if action in ("promote", "rollback"):
        user.require("owner")
    with db.transaction() as conn:
        model = select(conn, ws, key)
        if model.get("custom"):
            if action != "evaluate":
                raise HTTPException(409, gate(model)[0])
            snapshot = datasets.snapshot(conn, ws, model["dataset"])
    verify(ws, model)
    if action == "evaluate":
        if model.get("custom"):
            validation = custom.validate(key, root_for(ws, key), snapshot, datasets.reader(ws, snapshot))
        else:
            validation = ml.validate(key, root=root_for(ws, key))
        blocked = gate(dict(model, validation=validation))
        # Evaluation cannot overwrite the registered decision threshold or results.
        if any(validation[k] != model["validation"][k] for k in ("tn", "tp", "fn", "fp")):
            raise HTTPException(409, "Validation disagrees with the registered confusion matrix.")
        with db.transaction(True) as conn:
            db.event(
                conn,
                ws,
                "evaluated",
                validation_summary(validation)
                + " · "
                + (", ".join(blocked) if blocked else "gate passed"),
                key,
            )
        return {"eligible": not blocked, "blocked": blocked, "validation": validation}
    with db.transaction(True) as conn:
        row = conn.execute("SELECT * FROM workspaces WHERE id=?", (ws,)).fetchone()
        if not row:
            raise HTTPException(401, "Session expired.")
        if row["active"] == key:
            raise HTTPException(409, "That model is already active.")
        if action == "shadow":
            target = None if row["shadow"] == key else key
            conn.execute("UPDATE workspaces SET shadow=? WHERE id=?", (target, ws))
            db.event(conn, ws, "shadow", "Enabled" if target else "Disabled", key)
        else:
            if action == "promote" and not change.approved:
                raise HTTPException(409, "Explicit owner approval required.")
            if action == "rollback" and row["previous"] != key:
                raise HTTPException(409, "Only the previous version is eligible for rollback.")
            if blocked := gate(model):
                raise HTTPException(409, ", ".join(blocked))
            conn.execute(
                "UPDATE workspaces SET previous=active, active=?, shadow=NULL WHERE id=?", (key, ws)
            )
            db.event(conn, ws, action, f"Owner changed {row['active']} → {key}", key)
    return {"ok": True}


class Review(Body):
    inspection: str = Field(min_length=1, max_length=64)
    label: Literal["pass", "fail", "review"]
    reason: str = Field(min_length=1, max_length=400)


@router.post("/review")
def review(change: Review, request: Request):
    user = session(request, "owner", "engineer", "reviewer")
    ws, run = user.ws, change.inspection
    with db.transaction(True) as conn:
        row = conn.execute("SELECT model FROM runs WHERE ws=? AND id=?", (ws, run)).fetchone()
        if not row:
            raise HTTPException(404, "Inspection not found.")
        reviewer = f"{user.role} · {user.key[:8]}"
        key = db.uid("rev")
        conn.execute(
            "INSERT INTO reviews VALUES (?,?,?,?,?,?,?,?)",
            (key, ws, run, db.utc(), row["model"], reviewer, change.label, change.reason),
        )
        db.event(
            conn, ws, "feedback", f"{reviewer} → {change.label} · {change.reason}", row["model"], run
        )
    return {"id": key}
