"""Private object keys. Hosted media uses binary PostgreSQL large objects.

Metadata is scoped by workspace. Deleting the owner cascades to a trigger
which unlinks the associated large objects in the same transaction.
"""

import os
import re
import shutil
from pathlib import Path

from . import db


def directory(ws: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_-]+", ws):
        raise ValueError("Invalid workspace")
    return db.HOME / ws / "objects"


def put(ws: str, key: str, payload: bytes):
    root = directory(ws)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", key) or key in (".", ".."):
        raise ValueError("Invalid object key")
    if db.hosted():
        with db.transaction(True) as c:
            c.execute(
                "INSERT INTO media(ws,name,size,object_id) VALUES(?,?,?,lo_from_bytea(0,?))",
                (ws, key, len(payload), payload),
            )
    else:
        root.mkdir(parents=True, exist_ok=True)
        tmp = root / db.uid("tmp")
        tmp.write_bytes(payload)
        os.replace(tmp, root / key)


def get(ws: str, key: str) -> bytes:
    root = directory(ws)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", key) or key in (".", ".."):
        raise FileNotFoundError(key)
    if db.hosted():
        with db.transaction() as c:
            hit = c.execute(
                "SELECT lo_get(object_id) FROM media WHERE ws=? AND name=?", (ws, key)
            ).fetchone()
            if not hit:
                raise FileNotFoundError(key)
            return bytes(hit[0])
    return (root / key).read_bytes()


def used(ws: str) -> int:
    if db.hosted():
        with db.transaction() as c:
            return int(
                c.execute("SELECT COALESCE(SUM(size),0) FROM media WHERE ws=?", (ws,)).fetchone()[0]
            )
    return sum(p.stat().st_size for p in directory(ws).glob("*") if p.is_file())


def delete_workspace(ws: str):
    if db.hosted():
        with db.transaction(True) as c:
            c.execute("DELETE FROM media WHERE ws=?", (ws,))
    else:
        shutil.rmtree(directory(ws), ignore_errors=True)
