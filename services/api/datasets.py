"""Workspace-scoped, immutable training datasets with normalized private images."""

import hashlib
import hmac
import io
import re
import time
from collections import Counter
from typing import Literal

from fastapi import APIRouter, Form, HTTPException, Request, Response, UploadFile
from PIL import Image
from pydantic import Field

from . import auth, db, images, objects

router = APIRouter(prefix="/api")
LIMITS = {"normal": 128, "validation": 32, "defect": 32}
MAX_REQUEST = 4 * 1024 * 1024
MAX_PNG = 32 * 1024  # A stripped 128 × 128 grayscale frame is below 17 KiB.


class DatasetName(auth.Body):
    name: str = Field(min_length=1, max_length=64)


class RemoveImage(auth.Body):
    id: str = Field(min_length=1, max_length=64)


def _key(image_id):
    if not re.fullmatch(r"img-[0-9a-f]{20}", image_id):
        raise HTTPException(404, "Dataset image not found.")
    return image_id + ".png"


def _record(conn, ws, dataset_id, *, draft=False):
    row = conn.execute(
        "SELECT id,name,sha256 FROM datasets WHERE ws=? AND id=?", (ws, dataset_id)
    ).fetchone()
    if not row:
        raise HTTPException(404, "Dataset not found in this workspace.")
    if draft and row["sha256"]:
        raise HTTPException(409, "This dataset is frozen. Create a new version to change it.")
    return dict(row)


def _items(conn, ws, dataset_id):
    return [
        dict(item)
        for item in conn.execute(
            "SELECT id,kind,sha256,split,label FROM dataset_images "
            "WHERE ws=? AND dataset_id=? ORDER BY sha256",
            (ws, dataset_id),
        )
    ]


def _digest(items):
    # Independent of file names, random object IDs, timestamps and upload order.
    canonical = "".join(
        f"{r['sha256']}:{r['split']}:{r['label']}\n"
        for r in sorted(items, key=lambda item: item["sha256"])
    )
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def list_for(conn, user):
    records = {}
    for row in conn.execute(
        "SELECT d.id AS dataset_id,d.name,d.sha256 AS digest,i.id,i.sha256,i.kind,i.split,i.label "
        "FROM datasets d LEFT JOIN dataset_images i ON i.ws=d.ws AND i.dataset_id=d.id "
        "WHERE d.ws=? ORDER BY d.created DESC,i.created,i.id",
        (user.ws,),
    ):
        key = row["dataset_id"]
        data = records.setdefault(
            key,
            {
                "id": key,
                "name": row["name"],
                "sha256": row["digest"],
                "frozen": bool(row["digest"]),
                "items": [],
            },
        )
        if row["id"]:
            item = {k: row[k] for k in ("id", "sha256", "kind", "split", "label")}
            item["image"] = user.media(f"/api/datasets/{key}/images/{row['id']}")
            data["items"].append(item)
    return list(records.values())


def snapshot(conn, ws, dataset_id):
    """Resolve the exact frozen split within the caller's training transaction."""
    row = _record(conn, ws, dataset_id)
    if not row["sha256"]:
        raise HTTPException(409, "Freeze the dataset before starting an experiment.")
    items = _items(conn, ws, dataset_id)
    if _digest(items) != row["sha256"]:
        raise HTTPException(409, "Dataset snapshot does not match the frozen manifest.")
    for item in items:
        item.pop("kind")
    return dict(row, items=items)


def _verified(payload, item):
    if payload and len(payload) <= MAX_PNG:
        try:
            with Image.open(io.BytesIO(payload), formats=("PNG",)) as image:
                if (
                    image.mode == "L"
                    and image.size == (128, 128)
                    and not image.is_animated
                    and hashlib.sha256(image.tobytes()).hexdigest() == item["sha256"]
                ):
                    return image.copy()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
            pass
    raise HTTPException(409, "Dataset image is missing or has changed.")


def load(ws, item):
    try:
        payload = objects.get(ws, _key(item["id"]))
    except FileNotFoundError as error:
        raise HTTPException(409, "Dataset image is unavailable.") from error
    return _verified(payload, item)


def reader(ws, snapshot):
    """Prefetch one bounded batch of private objects for a hosted worker."""
    if not db.hosted():
        return lambda item: load(ws, item)
    items = snapshot["items"]
    if not 1 <= len(items) <= sum(LIMITS.values()):
        raise HTTPException(409, "Invalid dataset size.")
    keys = [_key(item["id"]) for item in items]
    marks = ",".join("?" for _ in keys)
    with db.transaction() as conn:
        files = {
            r["name"]: bytes(r["payload"])
            for r in conn.execute(
                f"SELECT name,lo_get(object_id) AS payload FROM media WHERE ws=? AND size<=? AND name IN ({marks})",
                (ws, MAX_PNG, *keys),
            )
        }
    return lambda item: _verified(files.get(_key(item["id"])), item)


def _reclaim(conn, ws, ids):
    # Hosted deletes unlink large objects through the media trigger in this transaction.
    if db.hosted() and ids:
        marks = ",".join("?" for _ in ids)
        conn.execute(
            f"DELETE FROM media WHERE ws=? AND name IN ({marks})",
            (ws, *(_key(image_id) for image_id in ids)),
        )


def _unlink_local(ws, ids):
    # Local files are removed only after metadata deletion commits or insertion rolls back.
    if not db.hosted():
        for image_id in ids:
            (objects.directory(ws) / _key(image_id)).unlink(missing_ok=True)


@router.post("/datasets")
def create(change: DatasetName, request: Request):
    ws = auth.session(request, "owner", "engineer").ws
    key = db.uid("ds")
    with db.transaction(True) as conn:
        if conn.execute("SELECT COUNT(*) FROM datasets WHERE ws=?", (ws,)).fetchone()[0] >= 2:
            raise HTTPException(409, "This workspace already contains two datasets.")
        conn.execute(
            "INSERT INTO datasets(ws,id,name,created) VALUES (?,?,?,?)", (ws, key, change.name, db.utc())
        )
        db.event(conn, ws, "dataset", f"Created {key} · {change.name}")
    return {"id": key}


def _normalize(file):
    raw = file.file.read(MAX_REQUEST + 1)
    if len(raw) > MAX_REQUEST:
        raise HTTPException(413, "The upload exceeds 4 MiB.")
    source, _ = images.decode(raw, file.content_type)
    frame = source.convert("L").resize((128, 128), Image.Resampling.BILINEAR)
    frame.info.clear()
    digest = hashlib.sha256(frame.tobytes()).hexdigest()
    return digest, images.as_png(frame)


@router.post("/datasets/{dataset_id}/images")
def upload(
    dataset_id: str,
    request: Request,
    files: list[UploadFile],
    kind: Literal["normal", "validation", "defect"] = Form(...),
):
    ws = auth.session(request, "owner", "engineer").ws
    length = request.headers.get("content-length", "")
    if not length.isdigit() or len(length) > 10:
        raise HTTPException(411, "Content-Length is required.")
    if int(length) > MAX_REQUEST or sum(f.size or 0 for f in files) > MAX_REQUEST:
        raise HTTPException(413, "Keep the complete multipart request within 4 MiB.")
    if not 1 <= len(files) <= 16:
        raise HTTPException(422, "Choose one to sixteen images per request.")
    prepared = [_normalize(f) for f in files]
    digests = {pair[0] for pair in prepared}
    ids = []
    try:
        with db.transaction(True) as conn:
            _record(conn, ws, dataset_id, draft=True)
            existing = _items(conn, ws, dataset_id)
            if len(files) + sum(r["kind"] == kind for r in existing) > LIMITS[kind]:
                raise HTTPException(
                    409, f"This dataset supports up to {LIMITS[kind]} images of kind {kind}."
                )
            if len(digests) != len(files) or digests.intersection(r["sha256"] for r in existing):
                raise HTTPException(409, "Duplicate normalized image. The entire upload was skipped.")
            split = "train" if kind == "normal" else "validation"
            label = "defect" if kind == "defect" else "normal"
            rows = []
            for digest, payload in prepared:
                key = db.uid("img")
                ids.append(key)
                rows.extend((ws, dataset_id, key, db.utc(), kind, split, label, digest))
                objects.put(ws, _key(key), payload)
            marks = ",".join("(?,?,?,?,?,?,?,?)" for _ in files)
            conn.execute(
                "INSERT INTO dataset_images(ws,dataset_id,id,created,kind,split,label,sha256) VALUES "
                + marks,
                tuple(rows),
            )
            db.event(conn, ws, "dataset", f"{dataset_id} · added {len(ids)} {kind} images")
    except BaseException:
        _unlink_local(ws, ids)
        raise
    return {"ids": ids}


@router.get("/datasets/{dataset_id}/images/{image_id}")
def image(dataset_id: str, image_id: str, request: Request, until: int, sig: str):
    user = auth.session(request)
    path = f"/api/datasets/{dataset_id}/images/{image_id}"
    expected = user.media(path, until).split("sig=")[-1]
    if until <= time.time() or not hmac.compare_digest(expected.encode(), sig.encode()):
        raise HTTPException(403, "Expired or invalid preview link. Refresh the workspace.")
    with db.transaction() as conn:
        row = conn.execute(
            "SELECT id,sha256 FROM dataset_images WHERE ws=? AND dataset_id=? AND id=?",
            (user.ws, dataset_id, image_id),
        ).fetchone()
        if not row:
            raise HTTPException(404, "Dataset image not found.")
        frame = load(user.ws, row)
    return Response(
        images.as_png(frame), media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )


@router.post("/datasets/{dataset_id}/remove")
def remove(dataset_id: str, change: RemoveImage, request: Request):
    ws = auth.session(request, "owner", "engineer").ws
    with db.transaction(True) as conn:
        _record(conn, ws, dataset_id, draft=True)
        count = conn.execute(
            "DELETE FROM dataset_images WHERE ws=? AND dataset_id=? AND id=?",
            (ws, dataset_id, change.id),
        ).rowcount
        if not count:
            raise HTTPException(404, "Dataset image not found.")
        _reclaim(conn, ws, [change.id])
        db.event(conn, ws, "dataset", f"{dataset_id} · removed {change.id}")
    _unlink_local(ws, [change.id])
    return {"id": change.id}


@router.post("/datasets/{dataset_id}/freeze")
def freeze(dataset_id: str, request: Request):
    ws = auth.session(request, "owner", "engineer").ws
    with db.transaction(True) as conn:
        dataset = _record(conn, ws, dataset_id)
        if dataset["sha256"]:
            return {"id": dataset_id, "sha256": dataset["sha256"]}
        items = _items(conn, ws, dataset_id)
        counts = Counter(item["kind"] for item in items)
        if counts["normal"] < 8:
            raise HTTPException(409, "Add at least eight normal training images.")
        if counts["validation"] == 1:
            raise HTTPException(
                409, "Supply at least two validation normals or let Inspectra reserve a split."
            )
        if counts["validation"] == 0:
            # _items is ordered by pixel digest. Reserve ceil(n/5) without using defect labels.
            held_out = [r for r in items if r["kind"] == "normal"][: (counts["normal"] + 4) // 5]
            for item in held_out:
                item["split"] = "validation"
            marks = ",".join("?" for _ in held_out)
            conn.execute(
                f"UPDATE dataset_images SET split='validation' WHERE ws=? AND dataset_id=? AND id IN ({marks})",
                (ws, dataset_id, *(r["id"] for r in held_out)),
            )
        digest = _digest(items)
        conn.execute("UPDATE datasets SET sha256=? WHERE ws=? AND id=?", (digest, ws, dataset_id))
        db.event(conn, ws, "dataset", f"Froze {dataset_id} · {len(items)} images · {digest[:12]}")
    return {"id": dataset_id, "sha256": digest}


@router.post("/datasets/{dataset_id}/delete")
def delete(dataset_id: str, request: Request):
    ws = auth.session(request, "owner", "engineer").ws
    with db.transaction(True) as conn:
        _record(conn, ws, dataset_id)
        # Older schemas have no dataset_id. At most four jobs belong to one workspace.
        if any(
            dict(job).get("dataset_id") == dataset_id
            for job in conn.execute("SELECT * FROM jobs WHERE ws=?", (ws,))
        ):
            raise HTTPException(409, "A training job references this version. It must remain available.")
        ids = [r["id"] for r in _items(conn, ws, dataset_id)]
        conn.execute("DELETE FROM datasets WHERE ws=? AND id=?", (ws, dataset_id))
        _reclaim(conn, ws, ids)
        db.event(conn, ws, "dataset", f"Deleted {dataset_id}")
    _unlink_local(ws, ids)
    return {"id": dataset_id}
