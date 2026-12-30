import tempfile
import threading
import time
from pathlib import Path

import pytest
from fastapi import BackgroundTasks
from fastapi.testclient import TestClient

from services.api import auth, db, jobs, stream
from services.api.main import app, buckets
from services.worker import supervisor


@pytest.fixture
def station(request, monkeypatch):
    # Keep nested checkpoint staging under the Windows path limit even in a sandbox.
    workdir = tempfile.TemporaryDirectory(dir=Path.cwd())
    request.addfinalizer(workdir.cleanup)
    monkeypatch.setattr(db, "HOME", Path(workdir.name))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(auth, "TRAINING", True)
    monkeypatch.setattr(auth, "SERVERLESS", False)
    monkeypatch.setenv("INSPECTRA_SECURE", "0")
    buckets.clear()
    with TestClient(app) as client:
        client.get("/api/state")
        yield client


def test_worker_routing_permissions_and_idempotency(station):
    a = station
    post = {"method": "patch", "request_id": "same-request"}
    a.post("/api/settings", json={"role": "reviewer"})
    assert a.post("/api/train", json=post).status_code == 403
    a.post("/api/settings", json={"role": "owner"})
    queued = a.post("/api/train", json=post)
    assert queued.status_code == 202
    assert a.post("/api/train", json=post).json() == queued.json()
    assert a.post("/api/train", json=dict(post, method="recon")).status_code == 409
    assert a.post("/api/train", json=dict(post, request_id="another")).status_code == 409
    assert a.post("/api/jobs", json={"id": queued.json()["id"], "action": "cancel"}).is_success
    assert a.get("/api/state").json()["jobs"][0]["status"] == "cancelled"


def test_actual_candidate_fits_without_promoting(station):
    client = station
    assert (
        client.post("/api/train", json={"method": "patch", "request_id": "candidate"}).status_code == 202
    )
    until = time.monotonic() + 120
    while time.monotonic() < until:
        state = client.get("/api/state").json()
        if state["jobs"][0]["status"] not in ("running", "queued"):
            break
        time.sleep(0.5)
    job = state["jobs"][0]
    assert job["status"] == "completed", job
    assert job["progress"] == 100 and job["logs"]
    assert state["workspace"]["active"] == "patch-v1"
    assert any(m["id"] == job["model"] and m["test"] is None for m in state["models"])
    result = client.post("/api/inspect", json={"sample": "normal", "model": job["model"]}).json()
    assert result["model"] == job["model"] and result["decision"] == "pass"


def test_timeout_recovery_and_retry_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(auth, "TRAINING", True)
    db.initialize()
    user = auth.issue(auth.Response())
    monkeypatch.setattr(jobs, "scope", lambda _: user.ws)
    monkeypatch.setattr(supervisor, "TIMEOUT", 0)
    key = jobs.train(jobs.Recipe(request_id="timeout", method="recon"), None, BackgroundTasks())["id"]
    claimed = supervisor.claim()
    supervisor.execute(claimed, threading.Event())
    with db.transaction() as conn:
        assert "timed out" in conn.execute("SELECT error FROM jobs").fetchone()[0]
    cmd = jobs.Command(id=key, action="retry")
    jobs.change(cmd, None, BackgroundTasks())
    supervisor.claim()
    supervisor.recover()
    with pytest.raises(auth.HTTPException) as exc:
        jobs.change(cmd, None, BackgroundTasks())
    assert exc.value.status_code == 409


def test_request_driven_playback_no_training_or_background_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(auth, "SERVERLESS", True)
    monkeypatch.setattr(auth, "TRAINING", False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("INSPECTRA_SECURE", "0")
    # Only local DB. Exercise request-driven ticks and SSE session checks independently of hosting.
    db.initialize()
    from fastapi import FastAPI

    from services.api.main import state

    test = FastAPI()
    test.get("/api/state")(state)
    test.include_router(stream.router)
    test.include_router(jobs.router)
    with TestClient(test) as client:
        assert client.get("/api/state").json()["workspace"]["training"] is False
        assert client.post("/api/stream", json={"action": "play", "shift": True}).is_success
        assert client.get("/api/state").json()["inspections"][0]["shift"]
        assert (
            client.post("/api/train", json={"method": "patch", "request_id": "unavailable"}).status_code
            == 503
        )
