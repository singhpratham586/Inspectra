"""Single-invocation CPU training with shared admission control in Postgres."""

import logging
import tempfile
import time
from pathlib import Path

from fastapi import HTTPException

from services.api import db
from services.worker import fit

TIMEOUT = 90
STALE_AFTER = 130  # Allow the 120-second function deadline to pass before a retry.
MAX_CONCURRENT = 2
MAX_DAILY = 32
CPU_BUDGET = 9_000  # Estimated fitting thread seconds per rolling 31 days.
DAY = 86400
logger = logging.getLogger(__name__)


def start(conn, tasks, ws, key, model):
    """Claim inside the enqueue transaction so duplicates never schedule a second fit."""
    now = time.time()
    conn.execute("DELETE FROM training_slots WHERE started<?", (now - 31 * DAY,))
    stats = conn.execute(
        "SELECT COUNT(CASE WHEN started>? AND cpu IS NULL THEN 1 END) AS busy, "
        "COUNT(CASE WHEN started>? THEN 1 END) AS daily, "
        "COALESCE(SUM(COALESCE(cpu,?)),0) AS used FROM training_slots",
        (now - STALE_AFTER, now - DAY, TIMEOUT),
    ).fetchone()
    if stats["busy"] >= MAX_CONCURRENT:
        raise HTTPException(429, "Both hosted training slots are busy. Try again in a minute.")
    if stats["daily"] >= MAX_DAILY:
        raise HTTPException(429, "The shared 24-hour training limit has been reached. Try again later.")
    if stats["used"] + TIMEOUT > CPU_BUDGET:
        raise HTTPException(429, "The shared 31-day CPU allowance is full. Try later or train locally.")
    conn.execute("INSERT INTO training_slots(model,started) VALUES (?,?)", (model, now))
    conn.execute(
        "UPDATE jobs SET status='running',attempts=attempts+1,started=? WHERE id=? AND model=?",
        (now, key, model),
    )
    db.event(conn, ws, "job", f"{key} · started on hosted CPU", model)
    tasks.add_task(execute, ws, key, model, now)


def expired(row):
    return row["status"] == "running" and row["started"] < time.time() - STALE_AFTER


def fail(conn, ws, key, model, reason):
    changed = conn.execute(
        "UPDATE jobs SET status='failed',error=? WHERE ws=? AND id=? AND model=? AND status='running'",
        (reason, ws, key, model),
    ).rowcount
    if changed:
        db.event(conn, ws, "job", f"{key} · failed · {reason}", model)


def recover(ws):
    with db.transaction(True) as conn:
        stale = conn.execute(
            "SELECT id,model FROM jobs WHERE ws=? AND status='running' AND started<?",
            (ws, time.time() - STALE_AFTER),
        ).fetchall()
        for row in stale:
            fail(
                conn,
                ws,
                row["id"],
                row["model"],
                "Hosted run interrupted. Check the log before retrying.",
            )


def execute(ws, key, model, started):
    """FastAPI awaits this task in the request's ASGI lifecycle. No resident process."""
    cpu_start = time.thread_time()
    deadline = time.monotonic() + TIMEOUT - max(0, time.time() - started)

    def check_budget():
        if time.monotonic() >= deadline:
            raise TimeoutError

    reason = None
    try:
        with tempfile.TemporaryDirectory(prefix="fit-") as folder:
            fit.run(key, model, root=Path(folder), check_budget=check_budget)
    except fit.Cancelled:
        pass
    except TimeoutError:
        reason = "Hosted training timed out. Try again later or train locally."
    except Exception:
        logger.exception("Hosted training failed for %s", key)
        reason = "Hosted training failed. Check the reference images and retry once."
    finally:
        with db.transaction(True) as conn:
            if reason:
                fail(conn, ws, key, model, reason)
            conn.execute(
                "UPDATE training_slots SET cpu=? WHERE model=?", (time.thread_time() - cpu_start, model)
            )
