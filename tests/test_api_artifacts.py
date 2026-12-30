"""Exercise hosted registration and cold starts with isolated local metadata and bytes."""

import gc
import json
import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from pathlib import Path

import pytest
from fastapi import HTTPException

import ml
from services.api import artifacts, db, objects, registry

WS = "ws-" + "a" * 20
SECOND = "ws-" + "b" * 20
CANDIDATE = "patch-" + "1" * 20


@pytest.fixture
def hosted(monkeypatch, tmp_path):
    # No connection string or cloud access. Exercise the registry's actual scoped SQL.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "hosted", lambda: True)
    monkeypatch.setattr(db, "HOME", tmp_path)
    payloads = {}

    @contextmanager
    def transaction(write=False):
        with closing(sqlite3.connect(tmp_path / "metadata.sqlite")) as conn, conn:
            conn.row_factory = sqlite3.Row
            yield conn

    with transaction(True) as conn:
        conn.execute("CREATE TABLE models(ws TEXT,id TEXT,manifest TEXT,PRIMARY KEY(ws,id))")
        conn.execute(
            "CREATE TABLE media(ws TEXT,name TEXT,object_id INTEGER,size INTEGER,PRIMARY KEY(ws,name))"
        )

    def put(ws, key, payload):
        with transaction(True) as conn:
            conn.execute("INSERT INTO media VALUES(?,?,?,?)", (ws, key, len(payloads) + 1, len(payload)))
        payloads[(ws, key)] = payload

    monkeypatch.setattr(db, "transaction", transaction)
    monkeypatch.setattr(objects, "put", put)
    monkeypatch.setattr(objects, "get", lambda ws, key: payloads[(ws, key)])
    artifacts._download.cache_clear()
    yield payloads
    artifacts._download.cache_clear()


def register(root, ws=WS):
    # Use the real trusted checkpoint, with a new immutable ID like a worker candidate.
    original = ml.ROOT / "patch-v1"
    meta = json.loads((original / "manifest.json").read_text(encoding="utf8"))
    meta.update(id=CANDIDATE, test=None)
    target = root / CANDIDATE
    target.mkdir()
    (target / "manifest.json").write_text(json.dumps(meta), encoding="utf8")
    (target / "weights.npz").write_bytes((original / "weights.npz").read_bytes())
    registry.persist_candidate(ws, CANDIDATE, root)
    with db.transaction(True) as conn:
        conn.execute("INSERT INTO models VALUES(?,?,?)", (ws, CANDIDATE, json.dumps(meta)))
    # No fitting files remain when the next invocation arrives.
    (target / "weights.npz").unlink()
    (target / "manifest.json").unlink()
    target.rmdir()
    return meta


def test_verified_private_candidate_survives_cold_start_and_revocation(hosted, tmp_path):
    meta = register(tmp_path)
    assert (WS, CANDIDATE + "-weights.npz") in hosted
    assert registry.root_for(WS, "patch-v1") is None
    registry.verify(WS, meta)
    artifacts._download.cache_clear()
    restored = registry.root_for(WS, CANDIDATE)
    snapshot = Path(restored)
    prediction = ml.predict(ml.sample("scratch"), CANDIDATE, root=restored)
    assert prediction["score"] > meta["threshold"]
    assert prediction["bbox"]
    assert (
        ml.predict(ml.sample("normal"), CANDIDATE, root=registry.root_for(WS, CANDIDATE))["score"]
        < meta["threshold"]
    )
    with pytest.raises(HTTPException) as error:
        registry.root_for(SECOND, CANDIDATE)
    assert error.value.status_code == 404
    with db.transaction(True) as conn:
        conn.execute("DELETE FROM media WHERE ws=?", (WS,))
    with pytest.raises(HTTPException) as error:
        registry.root_for(WS, CANDIDATE)
    assert error.value.status_code == 404
    del restored
    gc.collect()
    assert not snapshot.exists()


def test_concurrent_leases_are_private_and_bounded(hosted, tmp_path, monkeypatch):
    register(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as pool:
        copies = list(pool.map(lambda _: registry.root_for(WS, CANDIDATE), range(4)))
    assert len(set(copies)) == 4
    assert artifacts._download.cache_info().misses == 1
    assert all((folder / CANDIDATE / "weights.npz").exists() for folder in copies)
    missing = Path(copies.pop())
    gc.collect()
    assert not missing.exists()
    assert ml.predict(ml.sample("normal"), CANDIDATE, root=copies[0])["bbox"] is None
    monkeypatch.setattr(artifacts, "_slots", threading.BoundedSemaphore(0))
    with pytest.raises(HTTPException) as error:
        registry.root_for(WS, CANDIDATE)
    assert error.value.status_code == 503


def test_damaged_checkpoint_or_metadata_never_served(hosted, tmp_path):
    meta = register(tmp_path)
    key = (WS, CANDIDATE + "-weights.npz")
    original = hosted[key]
    hosted[key] = b"!" * len(original)
    with pytest.raises(HTTPException) as error:
        registry.root_for(WS, CANDIDATE)
    assert error.value.status_code == 409
    hosted[key] = original
    meta["preprocess"] = "untrusted"
    with db.transaction(True) as conn:
        conn.execute("UPDATE models SET manifest=?", (json.dumps(meta),))
    with pytest.raises(HTTPException) as error:
        registry.root_for(WS, CANDIDATE)
    assert error.value.status_code == 409


def test_keys_cannot_address_unregistered_paths(hosted, tmp_path):
    for ws, model in ((WS, "../patch-v1"), ("../second", CANDIDATE), (WS, "patch-v1")):
        with pytest.raises(ValueError):
            registry.persist_candidate(ws, model, tmp_path)
    assert not hosted


def test_local_registry_is_unchanged(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "HOME", tmp_path)
    assert registry.root_for(WS, CANDIDATE) == tmp_path / WS / "models"
    registry.persist_candidate(WS, CANDIDATE, tmp_path)
    assert not list(tmp_path.iterdir())
