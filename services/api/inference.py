"""Registered inference for independent previews, explicit runs and the stream."""

import hashlib
import json
import threading
from contextlib import contextmanager

from fastapi import APIRouter, Form, HTTPException, Request, Response, UploadFile
from PIL import ImageEnhance
from pydantic import Field

import ml

from . import datasets, db, media, registry
from .auth import Body, session
from .images import as_png
from .telemetry import sensor_frame

router = APIRouter(prefix="/api")
slots = threading.BoundedSemaphore(2)
public_overlays: dict[str, bytes] = {}


@contextmanager
def capacity():
    if not slots.acquire(timeout=2):
        raise HTTPException(503, "Inspection service is busy. Try again shortly.")
    try:
        yield
    finally:
        slots.release()


def infer(image, model, quality, ws=None):
    result = ml.predict(image, model["id"], root=registry.root_for(ws, model["id"]))
    score, threshold = result["score"], result["threshold"]
    decision = "fail" if score >= threshold else "pass"
    if quality or abs(score - threshold) <= model["config"].get("review_margin", 0.03):
        decision = "review"
    return {
        "model": model["id"],
        "preprocess": model["preprocess"],
        "digest": model["sha256"],
        "score": score,
        "threshold": threshold,
        "decision": decision,
        "latency": result["latency_ms"],
        "regions": [result["bbox"]] if result["bbox"] else [],
    }, result["heatmap"]


def flags(image):
    values = ml.quality(image)
    quality = [key for key in ("blur", "dark") if values[key]]
    if values["brightness"] > 235:
        quality.append("overexposed")
    if not 0.9 <= image.width / image.height <= 1.1:
        quality.append("aspect")
    return quality


@router.get("/preview/{sample}")
def preview(sample: str):
    key = media.valid_id(sample, demo_only=True)
    with capacity():
        model = next(m for m in registry.bundled() if m["id"] == "patch-v1")
        frame = ml.sample(key)
        quality = flags(frame)
        result, overlay = infer(frame, model, quality)
        public_overlays[key] = as_png(overlay)
        return dict(
            result,
            id=db.uid("preview"),
            ts=db.utc(),
            sample=key,
            image=f"/api/samples/{key}",
            heatmap=f"/api/overlay/{key}",
            width=frame.width,
            height=frame.height,
            quality=quality,
            shadow=None,
            stream=None,
            shift=key == "shift",
        )


@router.get("/overlay/{sample}")
def public_heatmap(sample: str):
    key = media.valid_id(sample, demo_only=True)
    if key not in public_overlays:
        preview(key)
    return Response(public_overlays[key], media_type="image/png")


def run(ws, key, model_id=None, uploaded=None, stream=None):
    """Capture a version snapshot. If the line was paused mid-run, discard its pending frame."""
    run_id, ts = db.uid("ins"), db.utc()
    with db.transaction() as conn:
        station = conn.execute("SELECT * FROM workspaces WHERE id=?", (ws,)).fetchone()
        if not station:
            raise HTTPException(401, "Session expired.")
        model = registry.select(conn, ws, model_id or station["active"])
        validation_item = None
        if model.get("custom") and uploaded is None:
            snapshot = datasets.snapshot(conn, ws, model["dataset"])
            validation_item = next(
                (i for i in snapshot["items"] if i["split"] == "validation" and i["id"] == key),
                None,
            )
            if not validation_item or snapshot["sha256"] != model["dataset_hash"]:
                raise HTTPException(
                    422, "Use an uploaded image or a validation image from this dataset."
                )
        other = station["shadow"] if model["id"] == station["active"] else None
        shadow = registry.select(conn, ws, other) if other else None

    stages = []

    def stage(name, description):
        # Capture actual stage times. Publish the run atomically and avoid one
        # network transaction per stage on request-driven hosts.
        stages.append((ws, db.utc(), name, description, model["id"], run_id))

    with capacity():
        stage("acquire", key)
        if validation_item:
            uploaded = datasets.load(ws, validation_item)
        frame = media.synthetic_frame(key) if uploaded is None else uploaded
        shift = stream["shift"] if stream else key == "shift"
        gain = None
        if stream:
            # Matched camera gains across reference and shifted batches.
            variation = 1 + ((stream["index"] * 7) % 19 - 9) * 0.002
            gain = (0.34 * variation) if shift else variation
            frame = ImageEnhance.Brightness(frame).enhance(gain)
        stage("preprocess", model["preprocess"])
        if model.get("custom"):
            # The flange station's aspect, lighting and sharpness cutoffs do not
            # transfer to other products. Flag only nearly blank custom frames.
            quality = ["low contrast"] if ml.quality(frame)["contrast"] < 2 else []
        else:
            quality = flags(frame)
        registry.verify(ws, model)
        stage("inference", f"Threshold {model['threshold']:.4f}")
        result, overlay = infer(frame, model, quality, ws)
        stage("localise", f"{len(result['regions'])} marked region(s)")
        second = None
        if shadow:
            registry.verify(ws, shadow)
            second, _ = infer(frame, shadow, quality, ws)
        record = dict(
            result,
            id=run_id,
            ts=ts,
            sample=key,
            width=frame.width,
            height=frame.height,
            sha256=hashlib.sha256(frame.tobytes()).hexdigest(),
            quality=quality,
            station=station["station"],
            shadow=second,
            shift=shift,
            stream=stream["id"] if stream else None,
            sensor=sensor_frame(ts, stream["index"], shift) if stream else None,
        )
        record["gain"] = gain
        if uploaded is not None:
            from . import objects

            png, map_png = as_png(frame), as_png(overlay)
        with db.transaction(True) as conn:
            if stream:
                cursor = conn.execute(
                    "UPDATE streams SET cursor=cursor+1 WHERE id=? AND revision=? AND cursor=?",
                    (stream["id"], stream["revision"], stream["index"]),
                )
                if cursor.rowcount != 1:
                    return None
            if uploaded is not None and station["owner"] is None:
                used = objects.used(ws)
                if used + len(png) + len(map_png) > 128 * 1024 * 1024:
                    raise HTTPException(409, "Demo media quota reached. Reset to start again.")
            conn.execute(
                "INSERT INTO runs VALUES (?,?,?,?,?,?,?)",
                (run_id, ws, ts, model["id"], key, record["stream"], json.dumps(record)),
            )
            if uploaded is not None:
                objects.put(ws, f"{run_id}-image.png", png)
                objects.put(ws, f"{run_id}-heatmap.png", map_png)
            values = ",".join(["(?,?,?,?,?,?)"] * len(stages))
            conn.execute(
                "INSERT INTO events(ws,ts,type,detail,model,inspection) VALUES " + values,
                tuple(value for entry in stages for value in entry),
            )
            db.event(
                conn,
                ws,
                "inspection",
                f"{key} · {record['decision']} · {record['score']:.4f}",
                model["id"],
                run_id,
            )
        return record


class Inspect(Body):
    sample: str = Field(min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=64)


@router.post("/inspect")
def inspect(value: Inspect, request: Request):
    user = session(request, "owner", "engineer", "reviewer")
    key = value.sample if value.sample.startswith("img-") else media.valid_id(value.sample)
    record = run(user.ws, key, value.model)
    return media.private_record(record, user)


@router.post("/upload")
def upload(request: Request, file: UploadFile, model: str | None = Form(default=None, max_length=64)):
    user = session(request, "owner", "engineer", "reviewer")
    image, _ = media.read(file)
    record = run(user.ws, "upload", model, image)
    return media.private_record(record, user)
