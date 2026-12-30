"""Short SQLite transactions; no inference or fitting inside a database write."""

import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

HOME = Path(os.environ.get("INSPECTRA_HOME", ".inspectra")).resolve()


def hosted():
    return bool(os.environ.get("DATABASE_URL"))


def utc(stamp: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if stamp is None else stamp, UTC).isoformat()


def uid(prefix: str) -> str:
    return prefix + "-" + secrets.token_hex(10)


@contextmanager
def transaction(write: bool = False):
    if hosted():
        from . import postgres

        with postgres.transaction(write) as connection:
            yield connection
        return
    db = sqlite3.connect(HOME / "inspectra.sqlite", timeout=8, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def initialize():
    if hosted():
        from . import postgres

        return postgres.initialize()
    if os.environ.get("VERCEL") == "1":
        raise RuntimeError("Vercel requires persistent DATABASE_URL")
    HOME.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(HOME / "inspectra.sqlite", timeout=8)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        current = db.execute("PRAGMA user_version").fetchone()[0]
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if int(path.stem) > current:
                db.executescript("BEGIN IMMEDIATE;\n" + path.read_text() + "\nCOMMIT;")
    finally:
        db.close()


def event(db, ws, kind, detail, model=None, inspection=None):
    db.execute(
        "INSERT INTO events(ws,ts,type,detail,model,inspection) VALUES (?,?,?,?,?,?)",
        (ws, utc(), kind, detail, model, inspection),
    )


def history(db, ws: str, after: int = 0, oldest_first: bool = False):
    order = "ASC" if oldest_first else "DESC"
    return [
        dict(row)
        for row in db.execute(
            "SELECT id,ts,type,detail,model,inspection FROM events "
            f"WHERE ws=? AND id>? ORDER BY id {order} LIMIT 250",
            (ws, after),
        )
    ]


def records(db, ws: str):
    return [
        json.loads(row[0])
        for row in db.execute("SELECT result FROM runs WHERE ws=? ORDER BY rowid DESC LIMIT 500", (ws,))
    ]


def current_stream(db, ws: str):
    row = db.execute("SELECT * FROM streams WHERE ws=? AND status!='closed'", (ws,)).fetchone()
    return {
        "id": row["id"],
        "status": row["status"],
        "speed": row["speed"],
        "index": row["cursor"],
        "shift": bool(row["shift"]),
    }
