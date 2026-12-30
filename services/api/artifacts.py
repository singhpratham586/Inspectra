"""Private checkpoint publication and bounded read leases for hosted workspaces."""

import hashlib
import json
import re
import tempfile
import threading
import weakref
from functools import lru_cache
from pathlib import Path
from zipfile import BadZipFile

from fastapi import HTTPException

import ml

from . import db, objects

# Eight simultaneous readers use at most 36 MB of checkpoint files. The small
# in-memory cache avoids transferring the same immutable object on each frame.
_slots = threading.BoundedSemaphore(8)
_download_lock = threading.Lock()
MAX_WEIGHTS = 4_000_000
MAX_METADATA = 500_000


def _key(ws: str, model_id: str) -> str:
    if not re.fullmatch(r"ws-[a-f0-9]{20}", ws) or not re.fullmatch(
        r"(?:patch|recon)-[a-f0-9]{20}", model_id
    ):
        raise ValueError("Invalid workspace or candidate identifier.")
    return model_id + "-weights.npz"


def _verify_bytes(payload: bytes, size: int, digest: str):
    if (
        not 0 < size <= MAX_WEIGHTS
        or len(payload) != size
        or hashlib.sha256(payload).hexdigest() != digest
    ):
        raise ValueError("Private checkpoint does not match its registered digest.")


def persist_candidate(ws: str, model_id: str, root: Path) -> None:
    """Publish inside the worker's registration transaction. The file comes from the worker only."""
    if not db.hosted():
        return
    key = _key(ws, model_id)
    folder = root / model_id
    weights = folder / "weights.npz"
    manifest = folder / "manifest.json"
    if any(path.is_symlink() for path in (root, folder, weights, manifest)):
        raise ValueError("Checkpoint links are disallowed.")
    if manifest.stat().st_size > MAX_METADATA or weights.stat().st_size > MAX_WEIGHTS:
        raise ValueError("Checkpoint exceeds the registration budget.")
    meta, _ = ml.load_model(model_id, root=root)
    payload = weights.read_bytes()
    _verify_bytes(payload, meta["bytes"], meta["sha256"])
    objects.put(ws, key, payload)


@lru_cache(maxsize=4)
def _download(ws: str, key: str, object_id: int, size: int, digest: str) -> bytes:
    # The object ID invalidates cached bytes if the backing object is ever replaced.
    payload = objects.get(ws, key)
    _verify_bytes(payload, size, digest)
    return payload


class _Lease(Path):
    """A weak-referenceable Path. A reader retains the root throughout load_model()."""


def _close(directory, slots):
    try:
        directory.cleanup()
    finally:
        slots.release()


def _materialize(model_id: str, manifest: str, payload: bytes) -> Path:
    slots = _slots
    if not slots.acquire(timeout=2):
        raise HTTPException(503, "All checkpoint readers are busy. Try again shortly.")
    try:
        directory = tempfile.TemporaryDirectory(prefix="inspectra-")
    except BaseException:
        slots.release()
        raise
    root = _Lease(directory.name)
    # Each caller owns a unique directory. Eviction or another request ending
    # can never remove files a different reader is using.
    finish = weakref.finalize(root, _close, directory, slots)
    try:
        target = root / model_id
        target.mkdir(mode=0o700)
        (target / "manifest.json").write_text(manifest, encoding="utf8")
        (target / "weights.npz").write_bytes(payload)
        ml.load_model(model_id, root=root)
    except BaseException:
        finish()
        raise
    return root


def restore(ws: str, model_id: str) -> Path:
    """Authorize every read using the scoped model and object before checking the byte cache."""
    try:
        key = _key(ws, model_id)
        with db.transaction() as conn:
            row = conn.execute(
                "SELECT m.manifest,a.object_id,a.size FROM models m "
                "JOIN media a ON a.ws=m.ws AND a.name=? WHERE m.ws=? AND m.id=?",
                (key, ws, model_id),
            ).fetchone()
        if not row:
            raise HTTPException(404, "Private candidate is unavailable in this workspace.")
        manifest = row["manifest"]
        size = row["size"]
        if len(manifest.encode("utf8")) > MAX_METADATA or not 0 < size <= MAX_WEIGHTS:
            raise ValueError("Invalid checkpoint dimensions.")
        meta = json.loads(manifest)
        if meta["id"] != model_id or meta["bytes"] != size:
            raise ValueError("Mismatched candidate metadata.")
        with _download_lock:
            payload = _download(ws, key, row["object_id"], size, meta["sha256"])
        return _materialize(model_id, manifest, payload)
    except (BadZipFile, OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(409, "Private candidate failed artifact verification.") from exc
