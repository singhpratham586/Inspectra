import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.api import auth, db


@pytest.fixture
def clients(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    with tempfile.TemporaryDirectory() as tmp:
        monkeypatch.setattr(db, "HOME", Path(tmp))
        monkeypatch.setenv("INSPECTRA_SECURE", "0")
        db.initialize()
        app = FastAPI()
        app.include_router(auth.router)

        @app.get("/who")
        def who(request: auth.Request, response: auth.Response):
            return auth.open_session(request, response).ws

        with TestClient(app) as a, TestClient(app) as b:
            yield a, b


def test_reset_and_cookie_scoping(clients):
    a, b = clients
    result = a.get("/who")
    assert "httponly" in result.headers["set-cookie"].lower()
    first, second = result.json(), b.get("/who").json()
    assert first != second
    old = a.cookies[auth.COOKIE]
    assert a.post("/api/reset").json()["id"] != first
    assert b.get("/who").json() == second
    assert auth.lookup(auth.digest(old)) is None


def test_team_and_demo_access(clients):
    a, b = clients
    with patch.dict(os.environ, {"INSPECTRA_VIEWER_TOKEN": "x" * 30}):
        assert b.post("/api/signin", json={"token": "bad"}).status_code == 401
        assert b.post("/api/signin", json={"token": "x" * 30}).status_code == 200
    assert b.post("/api/settings", json={"role": "owner"}).status_code == 403
    assert b.post("/api/settings", json={"station": "Mine"}).status_code == 403
    assert b.post("/api/reset").status_code == 403
    assert a.post("/api/settings", json={"role": "owner"}).status_code == 401
    a.get("/who")
    assert a.post("/api/settings", json={"role": "viewer"}).status_code == 200
    assert a.post("/api/settings", json={"station": "Mine"}).status_code == 403
    assert a.post("/api/settings", json={"role": "owner"}).status_code == 200
