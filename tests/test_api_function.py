"""Check hosted startup paths locally. No provider credentials are consumed."""

from fastapi.testclient import TestClient

from services.api import auth, db
from services.api.main import app


def test_no_storage_keeps_public_inference_and_refuses_ephemeral_state(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(auth, "SERVERLESS", True)
    monkeypatch.setattr(auth, "TRAINING", False)
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delitem(app.state._state, "storage_ready", raising=False)
    # Outside context manager, TestClient sends HTTP without lifespan events.
    client = TestClient(app)
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/ready").status_code == 503
    assert client.get("/api/state").status_code == 503
    assert client.get("/api/preview/scratch").json()["decision"] == "fail"
    assert not list(tmp_path.iterdir())
    client.close()
