"""Persisted line controls and event replay, with a local or request-driven scheduler."""

import asyncio
import json
import logging
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import field_validator

from . import auth, db, inference

router = APIRouter(prefix="/api")
# Start each line with a guided sequence before fresh, independent render seeds.
OPENING = ("normal", "scratch", "blur")
MAX_FRAMES = 120


class Control(auth.Body):
    action: Literal["play", "pause", "step", "restart", "configure"]
    speed: float | None = None
    shift: bool | None = None

    @field_validator("speed")
    @classmethod
    def check_speed(cls, value):
        if value is not None and value not in (0.5, 1, 2, 4):
            raise ValueError("Choose 0.5, 1, 2 or 4× speed.")
        return value


def capture(ws, state):
    try:
        index = state["index"]
        key = OPENING[index] if index < len(OPENING) else f"stream-{index - len(OPENING):06d}"
        return inference.run(ws, key, stream=state)
    except Exception as exc:
        with db.transaction(True) as conn:
            changed = conn.execute(
                "UPDATE streams SET status='paused' WHERE id=? AND revision=?",
                (state["id"], state["revision"]),
            ).rowcount
            if changed:
                db.event(conn, ws, "error", f"Stream paused · {type(exc).__name__}")
        raise


def snapshot(conn, ws):
    state = db.current_stream(conn, ws)
    row = conn.execute("SELECT revision FROM streams WHERE id=?", (state["id"],)).fetchone()
    return dict(state, revision=row["revision"])


@router.post("/stream")
def control(change: Control, request: Request):
    user = auth.session(request, "owner", "engineer", "reviewer")
    ws = user.ws
    with db.transaction(True) as conn:
        state = db.current_stream(conn, ws)
        speed = change.speed or state["speed"]
        shift = state["shift"] if change.shift is None else change.shift
        status = (
            state["status"]
            if change.action == "configure"
            else ("playing" if change.action == "play" else "paused")
        )
        if change.action == "restart":
            conn.execute(
                "UPDATE streams SET status='closed',revision=revision+1 WHERE id=?", (state["id"],)
            )
            conn.execute(
                "INSERT INTO streams(id,ws,status,speed,shift) VALUES (?,?,'paused',?,?)",
                (db.uid("line"), ws, speed, int(shift)),
            )
        else:
            if state["index"] >= MAX_FRAMES and change.action in ("step", "play"):
                raise HTTPException(409, "Run complete. Restart for a new simulated batch.")
            conn.execute(
                "UPDATE streams SET status=?,speed=?,shift=?,revision=revision+1,next_due=0 WHERE id=?",
                (status, speed, int(shift), state["id"]),
            )
        current = snapshot(conn, ws)
        db.event(
            conn,
            ws,
            "stream",
            f"{current['id']} · {change.action} · {speed:g}×" + (" · simulated shift" if shift else ""),
        )
    if change.action == "step":
        capture(ws, current)
    return {"ok": True}


def tick(ws=None):
    """Claim due work atomically. A stale in-flight revision cannot commit after pause."""
    now = time.time()
    params = (now, ws) if ws else (now,)
    query = (
        "SELECT * FROM streams WHERE status='playing' AND next_due<=? "
        + ("AND ws=? " if ws else "")
        + "ORDER BY next_due LIMIT 1"
    )
    with db.transaction() as conn:
        due = conn.execute(query, params).fetchone()
    if not due:
        return
    ws = due["ws"]
    with db.transaction(True) as conn:
        if due["cursor"] >= MAX_FRAMES:
            conn.execute("UPDATE streams SET status='paused' WHERE id=?", (due["id"],))
            db.event(conn, ws, "stream", "120-frame batch complete · restart for another batch")
            return
        claim = conn.execute(
            "UPDATE streams SET next_due=? WHERE id=? AND next_due<=? AND revision=? "
            "AND status='playing' AND cursor=?",
            (now + 2.0 / due["speed"], due["id"], now, due["revision"], due["cursor"]),
        )
        if not claim.rowcount:
            return
        state = snapshot(conn, ws)
    capture(ws, state)


def loop(stop):
    next_cleanup = 0
    while not stop.wait(0.15):
        try:
            if time.monotonic() >= next_cleanup:
                auth.clear_expired()
                next_cleanup = time.monotonic() + 600
            tick()
        except Exception:
            logging.getLogger(__name__).exception("Stream tick failed")
            stop.wait(1)


def batch(user, after):
    if not auth.lookup(user.key):
        return None
    if auth.SERVERLESS:
        tick(user.ws)
    with db.transaction() as conn:
        return db.history(conn, user.ws, after, True)


@router.get("/events")
async def events(request: Request, after: int = 0):
    user = await asyncio.to_thread(auth.session, request)
    try:
        after = max(0, int(request.headers.get("Last-Event-ID", after)))
    except ValueError as exc:
        raise HTTPException(400, "Invalid event cursor.") from exc

    async def generate(cursor):
        start = heartbeat = time.monotonic()
        yield "retry: 1600\n\n"
        while time.time() < user.expires:
            if auth.SERVERLESS and time.monotonic() - start >= 43:
                return
            if await request.is_disconnected():
                return
            entries = await asyncio.to_thread(batch, user, cursor)
            if entries is None:
                return
            for entry in entries:
                cursor = entry["id"]
                yield f"id: {cursor}\ndata: {json.dumps(entry)}\n\n"
                # Pace the latest recorded stage sequence for the UI only.
                # Older replay batches catch up immediately.
                if len(entries) <= 7 and entry["type"] in (
                    "acquire",
                    "preprocess",
                    "inference",
                    "localise",
                ):
                    await asyncio.sleep(0.06)
            if time.monotonic() - heartbeat > 12:
                yield ": heartbeat\n\n"
                heartbeat = time.monotonic()
            await asyncio.sleep(0.45 if auth.SERVERLESS else 0.23)

    return StreamingResponse(
        generate(after),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
