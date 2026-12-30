"""Serve fixed synthetic captures through the production inference routes."""

import json

from fastapi.testclient import TestClient

from services.api import auth, db
from services.api.main import app, buckets


def test_shift_and_normal_batch(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(auth, "TRAINING", False)
    monkeypatch.setattr(auth, "SERVERLESS", False)
    monkeypatch.setenv("INSPECTRA_SECURE", "0")
    monkeypatch.setattr(db, "HOME", tmp_path)
    buckets.clear()
    with TestClient(app) as a:
        a.get("/api/state")
        for shifted in (False, True):
            assert a.post("/api/stream", json={"action": "restart", "shift": shifted}).is_success
            for _ in range(20):
                assert a.post("/api/stream", json={"action": "step"}).is_success
            state = a.get("/api/state").json()
            monitor = state["monitoring"]
            recent = state["inspections"][:20]
            counts = {
                decision: sum(r["decision"] == decision for r in recent)
                for decision in ("pass", "review", "fail")
            }
            print(
                json.dumps(
                    {
                        "shifted": shifted,
                        "decisions": counts,
                        "ks": monitor["drift"],
                        "means": monitor["shift"],
                    }
                )
            )
            assert len(recent) == 20
            if shifted:
                assert monitor["drift"]["status"] == "alert"
                assert monitor["shift"]["normal_n"] == 20
                assert counts["review"] >= 16
                assert state["investigation"]["hypotheses"][0]["procedure"] == "OPT-01"
            else:
                assert monitor["drift"]["status"] == "stable"
        assert a.post("/api/models", json={"model": "patch-v1", "action": "evaluate"}).json()["eligible"]
