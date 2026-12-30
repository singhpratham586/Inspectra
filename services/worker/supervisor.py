"""Claim one database job, spawn a fixed recipe, and supervise memory and wall time."""

import logging
import os
import subprocess
import sys
import time

import psutil

from services.api import db

TIMEOUT = 180
RSS_MAX = 700 * 1024 * 1024
logger = logging.getLogger(__name__)


def claim():
    with db.transaction(True) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE status='queued' ORDER BY ts LIMIT 1").fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE jobs SET status='running',attempts=attempts+1,started=? WHERE id=?",
            (time.time(), row["id"]),
        )
        db.event(conn, row["ws"], "job", f"{row['id']} · started", row["model"])
        return dict(row)


def failed(key, message):
    with db.transaction(True) as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id=? AND status='running'", (key,)).fetchone()
        if row:
            conn.execute("UPDATE jobs SET status='failed',error=? WHERE id=?", (message, key))
            db.event(conn, row["ws"], "job", f"{key} · failed · {message}", row["model"])


def recover():
    # Run once per local host startup. This deployment supports one supervisor.
    with db.transaction() as conn:
        ids = [r["id"] for r in conn.execute("SELECT id FROM jobs WHERE status='running'")]
    for key in ids:
        failed(key, "Worker interrupted. Review the run before retrying.")


def execute(job, stop):
    key = job["id"]
    env = dict(
        os.environ,
        INSPECTRA_HOME=str(db.HOME),
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )
    started = time.monotonic()
    cmd = [sys.executable, "-m", "services.worker.fit", key, job["model"]]
    child = subprocess.Popen(
        cmd, env=env, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
    )
    try:
        while child.poll() is None:
            if stop.wait(0.2):
                failed(key, "Worker shut down before completion.")
                return
            with db.transaction() as conn:
                row = conn.execute("SELECT status FROM jobs WHERE id=?", (key,)).fetchone()
            if not row or row["status"] != "running":
                return
            if time.monotonic() - started > TIMEOUT:
                failed(key, "Training timed out. Retry with an idle CPU.")
                return
            try:
                if psutil.Process(child.pid).memory_info().rss > RSS_MAX:
                    failed(key, "Memory budget exceeded.")
                    return
            except psutil.NoSuchProcess:
                break
        failed(key, "Training process exited without a validated checkpoint.")
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)


def loop(stop):
    while not stop.wait(0.5):
        job = None
        try:
            job = claim()
            if job:
                execute(job, stop)
        except Exception:
            logger.exception("Worker supervision failed")
            if job:
                failed(job["id"], "Could not start or monitor fitting.")
            stop.wait(1)
