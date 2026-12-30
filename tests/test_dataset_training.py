"""Exercise the same normal-only scenario used to verify a live deployment."""

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from scripts.dataset_smoke import exercise, state
from services.api import auth, db
from services.api.main import app, buckets


def test_private_model_end_to_end(monkeypatch):
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as temp:
        monkeypatch.setattr(db, "HOME", Path(temp))
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.delenv("VERCEL", raising=False)
        monkeypatch.setattr(auth, "TRAINING", True)
        monkeypatch.setattr(auth, "SERVERLESS", False)
        monkeypatch.setenv("INSPECTRA_SECURE", "0")
        buckets.clear()
        with TestClient(app) as owner:
            other = TestClient(app)
            try:
                state(other)
                exercise(owner, other, state(owner))
            finally:
                other.close()
