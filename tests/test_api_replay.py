"""Test actual SSE framing and replay through a private local TCP listener."""

import json
import socket
import threading
import time

import httpx
import uvicorn

from services.api import auth, db
from services.api.main import app, buckets


def test_socket_reconnect_and_live_decisions(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(auth, "TRAINING", False)
    monkeypatch.setattr(auth, "SERVERLESS", False)
    monkeypatch.setenv("INSPECTRA_SECURE", "0")
    monkeypatch.setattr(db, "HOME", tmp_path)
    buckets.clear()
    config = uvicorn.Config(app, log_level="warning", access_log=False, ws="none")
    server = uvicorn.Server(config)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        worker = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        worker.start()
        try:
            until = time.monotonic() + 12
            while not server.started and time.monotonic() < until:
                time.sleep(0.05)
            assert server.started
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", timeout=12, trust_env=False
            ) as client:
                checkpoint = client.get("/api/state").json()["events"][0]["id"]
                assert client.post("/api/stream", json={"action": "play", "speed": 4}).is_success
                for index in range(3):
                    with client.stream(
                        "GET", "/api/events", headers={"Last-Event-ID": str(checkpoint)}
                    ) as res:
                        assert res.headers["content-type"].startswith("text/event-stream")
                        for line in res.iter_lines():
                            if line.startswith("id: "):
                                assert int(line[4:]) > checkpoint
                                checkpoint = int(line[4:])
                            if line.startswith("data: "):
                                event = json.loads(line[6:])
                                assert event["id"] == checkpoint
                                if event["type"] == "inspection":
                                    break
                    assert client.get("/api/state").json()["stream"]["index"] >= index + 1
                client.post("/api/stream", json={"action": "pause"})
                state = client.get("/api/state").json()
                assert state["stream"]["status"] == "paused"
                assert [r["decision"] for r in state["inspections"][::-1][:3]] == [
                    "pass",
                    "fail",
                    "review",
                ]
        finally:
            server.should_exit = True
            worker.join(8)
