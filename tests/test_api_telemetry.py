from services.api.telemetry import investigation, ks, monitoring, sensor_frame


def test_shift_requires_minimum_and_does_not_mix_models():
    model = {"id": "a", "validation": {"rows": [{"score": 0.1}] * 60}}
    row = {
        "stream": "x",
        "score": 0.95,
        "model": "a",
        "latency": 17,
        "shift": True,
        "ts": "2026-01-01T00:00:00+00:00",
        "quality": ["dark"],
    }
    rows = [row] * 11 + [dict(row, model="b")]
    assert monitoring(rows, model, 0)["drift"]["status"] == "insufficient"
    assert monitoring(rows + [row], model, 0)["drift"]["status"] == "alert"
    assert ks([1, 2, 2], [1, 2, 2])[0] == 0


def test_sensor_join_excludes_future_and_stale_and_preserves_references():
    ts = "2026-01-01T00:00:10+00:00"
    row = {"ts": ts, "sensor": sensor_frame(ts, 1, True), "id": "a", "decision": "review"}
    old = dict(row, ts="2026-01-01T00:00:11+00:00", id="b")
    future = dict(row, ts="2026-01-01T00:00:09+00:00", id="c")
    data = investigation([row, old, future])
    assert len(data["signals"]) == 1
    assert data["hypotheses"][0]["inspections"] == ["a"]
    keys = {p["id"] for p in data["procedures"]}
    assert all(h["procedure"] in keys for h in data["hypotheses"])
