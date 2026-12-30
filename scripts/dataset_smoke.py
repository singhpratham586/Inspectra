"""Check private normal-only training from a fresh demo, with no benchmark inputs."""

import argparse
import io
import time

import httpx
from PIL import Image, ImageDraw

from scripts.training_smoke import checked, require, state, wait_for_candidate


def capture(index):
    """Synthetic enclosure photographs for testing the upload path."""
    frame = Image.new("L", (200, 140), 27)
    draw = ImageDraw.Draw(frame)
    draw.rounded_rectangle((16, 20, 184, 120), 10, fill=134 + index)
    draw.rectangle((40, 36, 125, 104), fill=60 + index)
    draw.ellipse((140, 65, 160, 85), fill=226)
    if index == 9:
        draw.line((25, 50, 55, 96), fill=0, width=6)
    data = io.BytesIO()
    frame.save(data, format="PNG")
    return "enclosure.png", data.getvalue(), "image/png"


def exercise(client, other, initial):
    ws = initial["workspace"]["id"]
    require(not initial["datasets"], "Expected an empty demo")
    name = "Enclosure inspection"
    key = checked(client.post("/api/datasets", json={"name": name}))["id"]
    path = f"/api/datasets/{key}"
    recipe = {"method": "patch", "dataset_id": key, "request_id": "private-fit"}
    require(client.post("/api/train", json=recipe).status_code == 409, "Draft training accepted")
    checked(
        client.post(
            path + "/images", data={"kind": "normal"}, files=[("files", capture(i)) for i in range(8)]
        )
    )
    digest = checked(client.post(path + "/freeze", json={}))["sha256"]
    dataset = state(client, ws)["datasets"][0]
    held = [r for r in dataset["items"] if r["split"] == "validation"]
    require(len(held) == 2, "Unexpected validation count")
    require(client.get(held[0]["image"]).status_code == 200, "Private thumbnail not loaded")
    require(other.get(held[0]["image"]).status_code in (403, 404), "Private thumbnail exposed")
    require(other.post("/api/train", json=recipe).status_code == 404, "Foreign training allowed")
    started = time.monotonic()
    job = checked(client.post("/api/train", json=recipe), 202)["id"]
    require(
        checked(client.post("/api/train", json=recipe), 202)["id"] == job,
        "Duplicate request did not reuse its job",
    )
    del recipe["dataset_id"]
    require(client.post("/api/train", json=recipe).status_code == 409, "Changed dataset accepted")
    model = wait_for_candidate(client, ws, job, "patch", started, 145)
    require(
        model["dataset"] == key
        and model["dataset_hash"] == digest
        and model["custom"]
        and model["train_count"] == 6
        and model["config"]["bank_size"] == 6
        and model["calibration"] == "normal"
        and model["test"] is None
        and not model["references"],
        "Unexpected training source",
    )
    scores = model["validation"]
    require(
        scores["n"] == 2 and scores["f1"] is None and scores["recall"] is None,
        "Misleading metrics for normal-only validation",
    )
    version = model["id"]
    policy = checked(client.post("/api/models", json={"model": version, "action": "evaluate"}))
    require(
        not policy["eligible"] and policy["validation"]["rows"] == scores["rows"],
        "Frozen evaluation mismatch",
    )
    require(
        client.post("/api/models", json={"model": version, "action": "shadow"}).status_code == 409,
        "Private model incorrectly routed to the simulated line",
    )
    request = {"model": version, "sample": held[0]["id"]}
    record = checked(client.post("/api/inspect", json=request))
    require(
        record["digest"] == model["sha256"] and client.get(record["heatmap"]).is_success,
        "Stored validation image inspection failed",
    )
    require(other.post("/api/inspect", json=request).status_code == 404, "Private model exposed")
    result = checked(client.post("/api/upload", data={"model": version}, files={"file": capture(9)}))
    require(
        result["digest"] == model["sha256"] and result["model"] == version,
        "Uploaded frame did not use private checkpoint",
    )
    print("Private patch model served a new frame. Training 6, validation 2, no synthetic mix.")
    print("Verified idempotency, isolation, frozen re-evaluation and heatmap retrieval.")


def run(base):
    options = {"base_url": base.rstrip("/"), "timeout": 135}
    with httpx.Client(**options) as client, httpx.Client(**options) as other:
        initial = state(client)
        ws = initial["workspace"]["id"]
        require(initial["workspace"]["training"], "Training unavailable")
        require(ws != state(other)["workspace"]["id"], "Workspace collision")
        try:
            exercise(client, other, initial)
        finally:
            state(client, ws)
            checked(client.post("/api/reset", json={}))
            require(not state(client)["datasets"], "Reset failed")
    print("PASS · private training and scoped reset")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", nargs="?", default="http://127.0.0.1:8000")
    run(parser.parse_args().base)
