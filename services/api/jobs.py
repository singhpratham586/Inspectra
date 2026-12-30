"""Bounded, idempotent training requests for immutable station candidates."""

import json
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import Field

from services.worker import hosted

from . import auth, datasets, db

router = APIRouter(prefix="/api")


class Recipe(auth.Body):
    method: Literal["recon", "patch", "baseline", "memory"]
    dataset_id: str | None = Field(default=None, pattern=r"^ds-[a-f0-9]{20}$")
    request_id: str = Field(min_length=4, max_length=80)


class Command(auth.Body):
    id: str = Field(min_length=4, max_length=64)
    action: Literal["retry", "cancel"]


def scope(request):
    user = auth.session(request, "owner", "engineer")
    if not auth.TRAINING:
        raise HTTPException(
            503, "This deployment has no training worker. Run the documented local recipe."
        )
    if auth.SERVERLESS:
        hosted.recover(user.ws)
    return user.ws


def ensure_idle(conn, ws):
    if conn.execute(
        "SELECT id FROM jobs WHERE ws=? AND status IN ('running','queued')", (ws,)
    ).fetchone():
        raise HTTPException(409, "Only one experiment at a time is allowed.")


@router.post("/train", status_code=202)
def train(recipe: Recipe, request: Request, tasks: BackgroundTasks):
    ws = scope(request)
    method = {"baseline": "recon", "memory": "patch"}.get(recipe.method, recipe.method)
    with db.transaction(True) as conn:
        previous = conn.execute(
            "SELECT id,method,dataset_id FROM jobs WHERE ws=? AND request_id=?", (ws, recipe.request_id)
        ).fetchone()
        if previous:
            if previous["method"] != method or previous["dataset_id"] != recipe.dataset_id:
                raise HTTPException(409, "Request id belongs to a different recipe.")
            return {"id": previous["id"]}
        ensure_idle(conn, ws)
        if conn.execute("SELECT COUNT(*) FROM jobs WHERE ws=?", (ws,)).fetchone()[0] >= 4:
            raise HTTPException(429, "Four experiment slots used in this workspace.")
        refs = []
        digest = None
        if recipe.dataset_id:
            snapshot = datasets.snapshot(conn, ws, recipe.dataset_id)
            digest = snapshot["sha256"]
            source = f"{snapshot['name']} · {digest[:12]}"
        else:
            refs = [
                dict(row)
                for row in conn.execute(
                    "SELECT id,sha256 FROM reference_images WHERE ws=? ORDER BY ts", (ws,)
                )
            ]
            source = f"flange-v1 · {len(refs)} approved references"
        key, model = db.uid("job"), db.uid(method)
        conn.execute(
            "INSERT INTO jobs(id,ws,request_id,method,model,ts,refs,dataset_id,dataset_hash) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                key,
                ws,
                recipe.request_id,
                method,
                model,
                db.utc(),
                json.dumps(refs),
                recipe.dataset_id,
                digest,
            ),
        )
        db.event(conn, ws, "job", f"{key} · {method} queued · {source}", model)
        if auth.SERVERLESS:
            hosted.start(conn, tasks, ws, key, model)
    return {"id": key}


@router.post("/jobs")
def change(command: Command, request: Request, tasks: BackgroundTasks):
    ws = scope(request)
    with db.transaction(True) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE ws=? AND id=?", (ws, command.id)).fetchone()
        if not row:
            raise HTTPException(404, "Experiment not found.")
        if command.action == "retry":
            if row["attempts"] >= 2 or row["status"] != "failed":
                raise HTTPException(409, "Only one retry after failure is allowed.")
            ensure_idle(conn, ws)
            model = db.uid(row["method"])
            conn.execute(
                "UPDATE jobs SET status='queued',model=?,started=NULL,error='',progress=0 WHERE id=?",
                (model, command.id),
            )
            if auth.SERVERLESS:
                hosted.start(conn, tasks, ws, command.id, model)
        else:
            if row["status"] not in ("queued", "running"):
                raise HTTPException(409, "Experiment has already ended.")
            model = row["model"]
            conn.execute("UPDATE jobs SET status='cancelled' WHERE id=?", (command.id,))
        db.event(conn, ws, "job", f"{command.id} · {command.action}", model)
    return {"id": command.id}
