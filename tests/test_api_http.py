import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from services.api import auth, db
from services.api.main import app, buckets


@pytest.fixture
def station(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(db, "HOME", tmp_path)
    monkeypatch.setattr(auth, "SERVERLESS", False)
    monkeypatch.setenv("INSPECTRA_SECURE", "0")
    buckets.clear()
    with TestClient(app) as a:
        yield a, TestClient(app)


def test_persist_review_and_reject_foreign_access(station):
    a, b = station
    assert a.get("/api/ready").status_code == 200
    assert a.get("/api/public").json()["dataset"]["id"] == "flange-v1"
    assert a.get("/api/state").json()["inspections"] == []
    b.get("/api/state")
    record = a.post("/api/inspect", json={"sample": "scratch"}).json()
    assert record["decision"] == "fail" and record["regions"]
    for key in ("image", "heatmap"):
        assert Image.open(io.BytesIO(a.get(record[key]).content)).size == (256, 256)
        assert b.get(record[key]).status_code == 403
    label = {"inspection": record["id"], "reason": "Reviewed edge", "label": "pass"}
    assert b.post("/api/review", json=label).status_code == 404
    assert a.post("/api/review", json=label).status_code == 200
    assert a.post("/api/review", json=dict(label, label="fail")).status_code == 200
    state = a.get("/api/state").json()
    assert state["inspections"][0]["decision"] == "fail"
    assert len(state["reviews"]) == 2
    assert a.post("/api/reset", json={}).status_code == 200
    assert a.get(record["image"]).status_code == 403


def test_promotion_approval_shadow_and_role(station):
    a, _ = station
    a.get("/api/state")
    data = {"model": "recon-v1", "action": "promote"}
    assert a.post("/api/models", json=data).status_code == 409
    assert a.post("/api/models", json=dict(data, action="shadow")).is_success
    run = a.post("/api/inspect", json={"sample": "normal"}).json()
    assert run["model"] == "patch-v1" and run["shadow"]["model"] == "recon-v1"
    a.post("/api/settings", json={"role": "engineer"})
    assert a.post("/api/models", json=dict(data, approved=True)).status_code == 403
    a.post("/api/settings", json={"role": "owner"})
    assert a.post("/api/models", json=dict(data, approved=True)).is_success
    assert a.get("/api/state").json()["workspace"]["active"] == "recon-v1"
    assert a.post("/api/models", json={"model": "patch-v1", "action": "rollback"}).is_success
    assert a.get("/api/state").json()["workspace"]["active"] == "patch-v1"


def test_reject_csrf_and_corruption_and_retain_only_normalized_media(station):
    a, _ = station
    a.get("/api/state")
    assert a.post("/api/reset", headers={"origin": "https://another.example"}).status_code == 403
    bad = a.post("/api/upload", files={"file": ("x.png", b"bad", "image/png")})
    assert bad.status_code == 422 and bad.headers["x-request-id"]
    assert a.get("/api/state").json()["monitoring"]["errors"] == 1
    raw = a.get("/api/samples/normal").content
    record = a.post("/api/upload", files={"file": ("../bad.png", raw, "image/png")}).json()
    assert record["sample"] == "upload"
    assert a.get(record["image"]).is_success
    a.post("/api/settings", json={"role": "viewer"})
    assert a.post("/api/inspect", json={"sample": "normal"}).status_code == 403
    assert a.post("/api/stream", json={"action": "play"}).status_code == 403


def test_reference_consent_deduplication_and_isolation(station):
    from ml import stream_sample
    from services.api.images import as_png

    a, b = station
    a.get("/api/state")
    b.get("/api/state")
    reserved = {"file": ("reserved.png", a.get("/api/samples/normal").content, "image/png")}
    assert a.post("/api/references", files=reserved).status_code == 409
    fresh = {"file": ("reference.png", as_png(stream_sample(200)), "image/png")}
    assert a.post("/api/preview", files=fresh).is_success
    assert a.get("/api/state").json()["references"] == []
    assert a.post("/api/references", files=fresh).is_success
    assert a.post("/api/references", files=fresh).status_code == 409
    record = a.get("/api/state").json()["references"][0]
    assert a.get(record["image"]).status_code == 200
    assert b.get(record["image"]).status_code == 403
    assert b.get("/api/state").json()["references"] == []
