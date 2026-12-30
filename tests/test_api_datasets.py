"""Private dataset workflow, split stability and storage boundaries. No provider connections."""

import hashlib
import io
import sqlite3
from contextlib import contextmanager

import pytest
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.testclient import TestClient
from PIL import Image, ImageOps

from services.api import auth, datasets, db, images, objects


@pytest.fixture
def visitors(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setenv("INSPECTRA_SECURE", "0")
    monkeypatch.setattr(db, "HOME", tmp_path)
    db.initialize()
    app = FastAPI()
    app.include_router(auth.router)
    app.include_router(datasets.router)

    @app.get("/state")
    def state(request: Request, response: Response):
        user = auth.open_session(request, response)
        with db.transaction() as conn:
            return {"ws": user.ws, "datasets": datasets.list_for(conn, user)}

    with TestClient(app) as first, TestClient(app) as second:
        first.get("/state")
        second.get("/state")
        yield first, second


def make(client, name="Selector plate"):
    created = client.post("/api/datasets", json={"name": name})
    assert created.is_success, created.text
    return "/api/datasets/" + created.json()["id"]


def upload(client, url, values, kind="normal"):
    files = [
        ("files", ("ignored.png", images.as_png(Image.new("L", (160, 96), i)), "image/png"))
        for i in values
    ]
    return client.post(url + "/images", data={"kind": kind}, files=files)


def test_deterministic_holdout_content_hash_and_freeze(visitors):
    a, _ = visitors
    ws = a.get("/state").json()["ws"]
    digest = None
    for values in (list(range(11)), list(reversed(range(11)))):
        url = make(a)
        key = url.split("/")[-1]
        assert upload(a, url, values[:7]).is_success
        assert a.post(url + "/freeze", json={}).status_code == 409
        with db.transaction() as conn, pytest.raises(HTTPException):
            datasets.snapshot(conn, ws, key)
        assert upload(a, url, values[7:]).is_success
        assert upload(a, url, [100, 101], "defect").is_success
        frozen = a.post(url + "/freeze", json={}).json()
        assert a.post(url + "/freeze", json={}).json() == frozen
        with db.transaction() as conn:
            snap = datasets.snapshot(conn, ws, key)
        assert snap["sha256"] == frozen["sha256"]
        if digest:
            assert digest == snap["sha256"]
        digest = snap["sha256"]
        normal = [row for row in snap["items"] if row["label"] == "normal"]
        assert [row["split"] for row in normal] == ["validation"] * 3 + ["train"] * 8
        assert all(row["label"] == "normal" or row["split"] == "validation" for row in snap["items"])
        item = normal[0]
        image = datasets.reader(ws, snap)(item)
        assert image.mode == "L" and image.size == (128, 128)
        assert hashlib.sha256(image.tobytes()).hexdigest() == item["sha256"]
        assert upload(a, url, [200]).status_code == 409
        assert a.post(url + "/remove", json={"id": item["id"]}).status_code == 409
    assert a.post("/api/datasets", json={"name": "Third"}).status_code == 409


def test_authorization_oriented_previews_and_reclamation(visitors):
    a, b = visitors
    url = make(a)
    source = Image.new("RGB", (160, 80), "#424242")
    source.paste("#e0e0e0", (0, 0, 80, 80))
    encoded = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = "Do not retain"
    source.save(encoded, "JPEG", exif=exif)
    res = a.post(
        url + "/images",
        data={"kind": "normal"},
        files={"files": ("../../input.jpg", encoded.getvalue(), "image/jpeg")},
    )
    assert res.is_success
    state = a.get("/state").json()
    item = state["datasets"][0]["items"][0]
    img = Image.open(io.BytesIO(a.get(item["image"]).content))
    expected = (
        ImageOps.exif_transpose(Image.open(io.BytesIO(encoded.getvalue())))
        .convert("L")
        .resize((128, 128), Image.Resampling.BILINEAR)
    )
    assert img.tobytes() == expected.tobytes()
    assert not img.getexif() and img.info == {}
    assert b.get(item["image"]).status_code == 403
    assert a.get(item["image"] + "x").status_code == 403
    assert b.get("/state").json()["datasets"] == []
    assert upload(b, url, [201]).status_code == 404
    assert b.post(url + "/delete", json={}).status_code == 404
    assert b.post(url + "/freeze", json={}).status_code == 404
    assert b.post(url + "/remove", json={"id": item["id"]}).status_code == 404
    with pytest.raises(HTTPException):
        datasets.load(b.get("/state").json()["ws"], item)
    a.post("/api/settings", json={"role": "reviewer"})
    assert upload(a, url, [101]).status_code == 403
    assert a.get(item["image"]).is_success
    a.post("/api/settings", json={"role": "viewer"})
    assert a.post("/api/datasets", json={"name": "forbidden"}).status_code == 403
    assert a.post(url + "/remove", json={"id": item["id"]}).status_code == 403
    a.post("/api/settings", json={"role": "engineer"})
    assert objects.used(state["ws"]) > 0
    assert a.post(url + "/remove", json={"id": item["id"]}).is_success
    assert a.get(item["image"]).status_code == 404
    assert objects.used(state["ws"]) == 0


def test_explicit_split_and_job_protection(visitors):
    a, _ = visitors
    url = make(a)
    assert upload(a, url, range(8)).is_success
    assert upload(a, url, [8], "validation").is_success
    assert a.post(url + "/freeze", json={}).status_code == 409
    assert upload(a, url, [9], "validation").is_success
    assert upload(a, url, [10], "defect").is_success
    assert a.post(url + "/freeze", json={}).is_success
    state = a.get("/state").json()
    data = state["datasets"][0]
    assert data["frozen"] and len(data["sha256"]) == 64
    assert len([r for r in data["items"] if r["split"] == "train"]) == 8
    assert data["items"][-1]["label"] == "defect"
    with db.transaction(True) as conn:
        if "dataset_id" not in {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}:
            conn.execute("ALTER TABLE jobs ADD COLUMN dataset_id TEXT")
        conn.execute(
            "INSERT INTO jobs(id,ws,request_id,model,method,ts,dataset_id) VALUES (?,?,?,?,?,?,?)",
            ("job", state["ws"], "test", "model", "patch", db.utc(), data["id"]),
        )
    assert a.post(url + "/delete", json={}).status_code == 409
    target = data["items"][0]
    objects.put(state["ws"], target["id"] + ".png", b"corrupt")
    assert a.get(target["image"]).status_code == 409
    with db.transaction(True) as conn:
        conn.execute("DELETE FROM jobs")
    assert a.post(url + "/delete", json={}).is_success
    assert objects.used(state["ws"]) == 0
    assert a.get("/state").json()["datasets"] == []


def test_multipart_validation_and_atomic_rollback(visitors, monkeypatch):
    a, _ = visitors
    url = make(a)
    ws = a.get("/state").json()["ws"]
    assert upload(a, url, range(17)).status_code == 422
    assert upload(a, url, [1, 1]).status_code == 409
    assert upload(a, url, [2], "other").status_code == 422
    for raw, code in ((b"bad", 422), (bytes(4 * 1024 * 1024), 413)):
        res = a.post(
            url + "/images", data={"kind": "normal"}, files={"files": ("x.png", raw, "image/png")}
        )
        assert res.status_code == code
    original = objects.put

    def fail_after_write(ws, key, payload):
        original(ws, key, payload)
        raise OSError("Temporary storage unavailable")

    with monkeypatch.context() as p:
        p.setattr(objects, "put", fail_after_write)
        with pytest.raises(OSError):
            upload(a, url, [30, 31])
    assert objects.used(ws) == 0
    assert upload(a, url, range(16), "validation").is_success
    assert upload(a, url, range(16, 32), "validation").is_success
    assert upload(a, url, [32], "validation").status_code == 409
    assert upload(a, url, [33, 4], "defect").status_code == 409
    assert len(a.get("/state").json()["datasets"][0]["items"]) == 32


def test_hosted_prefetch_and_cleanup_are_scoped(monkeypatch):
    # Exercise the production query shapes locally with a stand-in for PostgreSQL lo_get.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "hosted", lambda: True)
    raw = Image.new("L", (128, 128), 42)
    blob = images.as_png(raw)
    item = {"id": db.uid("img"), "sha256": hashlib.sha256(raw.tobytes()).hexdigest()}
    key = item["id"] + ".png"
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.create_function("lo_get", 1, lambda n: blob if n == 1 else b"wrong")
    conn.execute("CREATE TABLE media(ws TEXT,name TEXT,size INTEGER,object_id INTEGER)")
    conn.executemany(
        "INSERT INTO media VALUES (?,?,?,?)", [("a", key, len(blob), 1), ("b", key, len(blob), 2)]
    )

    @contextmanager
    def transaction():
        yield conn

    monkeypatch.setattr(db, "transaction", transaction)
    try:
        read = datasets.reader("a", {"items": [item]})
        datasets._reclaim(conn, "a", [item["id"]])
        assert read(item).tobytes() == raw.tobytes()
        assert [row[0] for row in conn.execute("SELECT ws FROM media")] == ["b"]
        with pytest.raises(HTTPException):
            datasets.reader("b", {"items": [item]})(item)
    finally:
        conn.close()
