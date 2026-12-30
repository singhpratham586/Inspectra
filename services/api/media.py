"""Public synthetic images and short-lived, session-bound private media links."""

import hashlib
import hmac
import json
import time
from functools import lru_cache
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from PIL import ImageEnhance

import ml

from . import db
from .auth import Session, session
from .images import MAX_BYTES, as_png, decode
from .registry import bundled, describe

router = APIRouter(prefix="/api")


def synthetic_frame(key: str):
    if key.startswith("stream-"):
        return ml.stream_sample(int(key[7:]))
    return ml.sample(valid_id(key))


def private_record(row, user: Session):
    base = f"/api/media/{row['id']}"
    return dict(row, image=user.media(base + "/image"), heatmap=user.media(base + "/heatmap"))


def references(conn, user):
    return [
        dict(row, image=user.media(f"/api/media/{row['id']}/image"))
        for row in conn.execute(
            "SELECT id,ts,width,height,sha256 FROM reference_images WHERE ws=? ORDER BY ts", (user.ws,)
        )
    ]


@router.get("/media/{key}/{layer}")
def media(key: str, layer: Literal["image", "heatmap"], request: Request, until: int, sig: str):
    user = session(request)
    path = f"/api/media/{key}/{layer}"
    signed = user.media(path, until).split("sig=")[-1]
    if until <= time.time() or not hmac.compare_digest(signed.encode(), sig.encode()):
        raise HTTPException(403, "Expired or invalid media link. Refresh this workspace.")
    # The server never signs user-selected filenames.
    from . import objects, registry

    with db.transaction() as conn:
        row = conn.execute("SELECT result FROM runs WHERE ws=? AND id=?", (user.ws, key)).fetchone()
        run = json.loads(row["result"]) if row else None
    if run and run["sample"] != "upload" and not run["sample"].startswith("img-"):
        frame = synthetic_frame(run["sample"])
        if run.get("gain") is not None:
            frame = ImageEnhance.Brightness(frame).enhance(run["gain"])
        if hashlib.sha256(frame.tobytes()).hexdigest() != run["sha256"]:
            raise HTTPException(409, "The synthetic generator no longer matches this inspection.")
        if layer == "heatmap":
            model_id = run["model"]
            root = registry.root_for(user.ws, model_id)
            meta, _ = ml.load_model(model_id, root=root)
            if meta["sha256"] != run["digest"] or meta["threshold"] != run["threshold"]:
                raise HTTPException(409, "Historical model no longer matches the recorded build.")
            frame = ml.predict(frame, model_id, root=root)["heatmap"]
        data = as_png(frame)
    else:
        try:
            data = objects.get(user.ws, f"{key}-{layer}.png")
        except FileNotFoundError as exc:
            raise HTTPException(404, "Media not found.") from exc
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@lru_cache(maxsize=1)
def samples():
    fields = ("id", "split", "label", "width", "height", "sha256", "batch")
    return [dict({k: r[k] for k in fields}, image=f"/api/samples/{r['id']}") for r in ml.CATALOG]


def valid_id(key: str, demo_only: bool = False):
    key = {"quality": "blur", "defect": "scratch"}.get(key, key)
    if not any(r["id"] == key and (not demo_only or r["split"] == "demo") for r in ml.CATALOG):
        raise HTTPException(404, "Unknown synthetic sample.")
    return key


@router.get("/public")
def public():
    pointers = {"active": "patch-v1", "previous": None, "shadow": None}
    return {
        "models": [describe(m, pointers) for m in bundled()],
        "dataset": ml.DATASET,
        "samples": [s for s in samples() if s["split"] == "demo"],
    }


@router.get("/samples/{key}")
def sample_png(key: str):
    png = as_png(ml.sample(valid_id(key)))
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


def read(file: UploadFile):
    return decode(file.file.read(MAX_BYTES + 1), file.content_type)


@router.post("/preview")
def preview(request: Request, file: UploadFile):
    session(request, "owner", "engineer", "reviewer")
    image, meta = read(file)
    return dict(meta, quality=ml.quality(image))


@router.post("/references")
def register(request: Request, file: UploadFile):
    user = session(request, "owner", "engineer")
    image, _ = read(file)
    quality = ml.quality(image)
    if quality["dark"] or quality["blur"]:
        raise HTTPException(422, "Normal references require adequate brightness and sharpness.")
    try:
        fingerprint = ml.reference_check(image)
    except ValueError as error:
        raise HTTPException(
            409, "Image matches the frozen dataset or an excluded near-duplicate."
        ) from error
    digest = hashlib.sha256(image.tobytes()).hexdigest()
    key = db.uid("ref")
    content = as_png(image)
    from . import objects

    with db.transaction(True) as conn:
        rows = conn.execute("SELECT fingerprint FROM reference_images WHERE ws=?", (user.ws,)).fetchall()
        if len(rows) >= 6:
            raise HTTPException(409, "This station supports up to six approved normal references.")
        if any((int(row["fingerprint"], 16) ^ fingerprint).bit_count() < 11 for row in rows):
            raise HTTPException(409, "Near-duplicate of a previously registered reference.")
        conn.execute(
            "INSERT INTO reference_images VALUES (?,?,?,?,?,?,?)",
            (user.ws, key, digest, format(fingerprint, "x"), *image.size, db.utc()),
        )
        objects.put(user.ws, f"{key}-image.png", content)
        db.event(conn, user.ws, "reference", f"{user.role} approved normal {key} · {digest[:12]}")
    return {"id": key, "sha256": digest}
