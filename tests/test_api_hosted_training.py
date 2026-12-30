"""Request-bound hosted fits with a temporary isolated database and no cloud credentials."""

import time

import pytest
from fastapi import BackgroundTasks, FastAPI
from fastapi.testclient import TestClient

import ml
from services.api import auth, db, jobs, registry
from services.api.images import as_png
from services.api.main import state
from services.api.media import router as media
from services.worker import hosted

RECIPE = {"request_id": "live-demo", "method": "recon"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(auth, "SERVERLESS", True)
    monkeypatch.setattr(auth, "TRAINING", True)
    monkeypatch.setenv("INSPECTRA_SECURE", "0")
    db.initialize()
    app = FastAPI()
    app.get("/api/state")(state)
    app.include_router(auth.router)
    app.include_router(jobs.router)
    app.include_router(media)
    with TestClient(app) as c:
        assert c.get("/api/state").json()["workspace"]["training_mode"] == "request"
        yield c


def test_real_fit_with_private_reference_and_single_publication(client, monkeypatch):
    publications = []

    def publish(ws, model, root):
        meta, _ = ml.load_model(model, root=root)
        publications.append((ws, meta, root))

    monkeypatch.setattr(registry, "persist_candidate", publish)
    fresh = {"file": ("reference.png", as_png(ml.stream_sample(200)), "image/png")}
    reference = client.post("/api/references", files=fresh).json()
    accepted = client.post("/api/train", json=RECIPE)
    assert accepted.status_code == 202
    assert client.post("/api/train", json=RECIPE).json() == accepted.json()
    result = client.get("/api/state").json()
    (job,) = result["jobs"]
    assert job["status"] == "completed" and job["progress"] == 100
    ((ws, meta, root),) = publications
    assert ws == result["workspace"]["id"] and not root.exists()
    assert result["workspace"]["active"] == "patch-v1"
    assert result["models"][-1]["id"] == job["model"] == meta["id"]
    assert meta["train_count"] == 65 and meta["references"] == [reference["sha256"]]
    assert len(meta["losses"]) == 18 and meta["validation"]["n"] == 80 and meta["test"] is None
    with db.transaction() as conn:
        (slot,) = conn.execute("SELECT model,cpu FROM training_slots").fetchall()
        assert slot["model"] == meta["id"] and slot["cpu"] > 0


@pytest.mark.parametrize(
    "count,age,cpu,message",
    [(2, 0, None, "busy"), (32, 100, 1, "24-hour"), (100, 86401, 90, "31-day")],
)
def test_shared_capacity_survives_reset_and_denial_is_atomic(client, count, age, cpu, message):
    with db.transaction(True) as conn:
        for i in range(count):
            conn.execute("INSERT INTO training_slots VALUES (?,?,?)", (str(i), time.time() - age, cpu))
    assert client.post("/api/reset", json={}).is_success
    rejected = client.post("/api/train", json=RECIPE)
    assert rejected.status_code == 429 and message in rejected.json()["detail"]
    assert client.get("/api/state").json()["jobs"] == []


def test_interruption_retry_timeout_and_late_cleanup(client, monkeypatch):
    tasks = []
    monkeypatch.setattr(BackgroundTasks, "add_task", lambda self, fn, *args: tasks.append((fn, args)))
    key = client.post("/api/train", json=RECIPE).json()["id"]
    with db.transaction(True) as conn:
        conn.execute("UPDATE jobs SET started=0 WHERE id=?", (key,))
    first = client.get("/api/state").json()["jobs"][0]
    assert first["status"] == "failed" and "interrupted" in first["error"]
    retry = {"id": key, "action": "retry"}
    assert client.post("/api/jobs", json=retry).is_success
    assert len(tasks) == 2
    fn, args = tasks[0]
    fn(*args)
    second = client.get("/api/state").json()["jobs"][0]
    assert second["status"] == "running" and second["model"] != first["model"]
    monkeypatch.setattr(hosted, "TIMEOUT", 0)
    fn, args = tasks[1]
    fn(*args)
    failed = client.get("/api/state").json()["jobs"][0]
    assert failed["attempts"] == 2 and "timed out" in failed["error"]
    assert client.post("/api/jobs", json=retry).status_code == 409


def test_cancellation_during_progress_discards_candidate(client, monkeypatch):
    def interrupted(method, root, model, progress, references):
        progress("Preparing normals", 2)
        with db.transaction(True) as conn:
            conn.execute("UPDATE jobs SET status='cancelled' WHERE model=?", (model,))
        progress("Scoring", 65)
        pytest.fail("Completed a cancelled attempt")

    monkeypatch.setattr(ml, "fit", interrupted)
    assert client.post("/api/train", json=RECIPE).status_code == 202
    result = client.get("/api/state").json()
    assert result["jobs"][0]["status"] == "cancelled" and len(result["models"]) == 2
    with db.transaction() as conn:
        assert conn.execute("SELECT cpu FROM training_slots").fetchone()[0] is not None
