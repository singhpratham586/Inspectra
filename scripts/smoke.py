"""Exercise only newly issued sandbox sessions on an Inspectra deployment."""

import argparse
import io
import json
import time
from pathlib import Path

import httpx
from PIL import Image


def run(base):
    def check(r):
        if not r.is_success:
            raise RuntimeError(f"{r.request.url.path} returned {r.status_code}: {r.text[:120]}")
        return r.json()

    def state(c):
        return check(c.get("/api/state"))

    def action(path, **kwargs):
        return check(a.post("/api/" + path, json=kwargs, headers={"Origin": base}))

    start = time.monotonic()
    with httpx.Client(base_url=base, timeout=60) as a, httpx.Client(base_url=base, timeout=60) as b:
        ready = check(a.get("/api/ready"))
        print("Readiness", ready, round(time.monotonic() - start, 2), "seconds", flush=True)
        assert ready["status"] == "ready"
        for path in ("/", "/app/live", "/docs", "/openapi.json"):
            assert a.get(path).is_success, path
        first, second = state(a), state(b)
        assert first["workspace"]["id"] != second["workspace"]["id"]
        assert first["workspace"]["demo"] and second["workspace"]["demo"]
        assert len(first["models"]) == 2
        for sample, decision in (("normal", "pass"), ("scratch", "fail"), ("blur", "review")):
            r = action("inspect", sample=sample)
            print(sample, r["model"], round(r["score"], 5), r["decision"], flush=True)
            assert r["decision"] == decision
            if sample == "scratch":
                scratch = r
                for key in ("image", "heatmap"):
                    img = Image.open(io.BytesIO(a.get(r[key]).content))
                    assert img.size == (256, 256)
                    assert b.get(r[key]).status_code in (403, 404)
                x, y, right, bottom = scratch["regions"][0]
                assert img.getchannel("A").crop((x, y, right, bottom)).getextrema()[1] > 0
        action("review", inspection=scratch["id"], label="fail", reason="Synthetic scratch confirmed")
        assert state(a)["reviews"][0]["inspection"] == scratch["id"]
        assert not state(b)["inspections"] and not state(b)["reviews"]
        data = (Path(__file__).resolve().parents[1] / "docs/media/sample-input.png").read_bytes()
        r = check(a.post("/api/upload", files={"file": ("part.png", data, "image/png")}))
        assert r["decision"] == "fail" and a.get(r["heatmap"]).is_success
        print("Private upload, heatmap and review persistence verified", flush=True)
        action("models", action="shadow", model="recon-v1")
        assert action("inspect", sample="normal")["shadow"]["model"] == "recon-v1"
        action("models", action="promote", model="recon-v1", approved=True)
        assert action("inspect", sample="scratch")["model"] == "recon-v1"
        action("models", action="rollback", model="patch-v1")
        assert state(a)["workspace"]["active"] == "patch-v1"
        print("Shadow inference, promotion and rollback verified", flush=True)
        before = state(a)["events"][0]["id"]
        action("stream", action="play")
        try:
            with a.stream("GET", "/api/events", headers={"Last-Event-ID": str(before)}) as events:
                events.raise_for_status()
                for line in events.iter_lines():
                    if line.startswith("data: "):
                        event = json.loads(line[6:])
                        assert event["id"] > before
                        if event["type"] == "inspection":
                            print("Received inference over SSE", flush=True)
                            break
                    if time.monotonic() - start > 150:
                        raise TimeoutError("Missing inspection event")
                else:
                    raise RuntimeError("Stream ended early")
        finally:
            action("stream", action="pause")
        s = state(a)
        assert s["stream"]["status"] == "paused"
        assert any(i["stream"] == s["stream"]["id"] for i in s["inspections"])
        if not ready["training"]:
            assert (
                a.post(
                    "/api/train", json={"method": "patch", "request_id": "smoke-test-disabled"}
                ).status_code
                >= 400
            )
        action("reset")
        assert not state(a)["inspections"]
        assert state(b)["workspace"]["id"] == second["workspace"]["id"]
        print("PASS · separate sessions and scoped reset")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8000")
    run(parser.parse_args().base.rstrip("/"))
