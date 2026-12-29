from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from services.api import registry


def test_gate_requires_complete_validation_and_approved_lineage(monkeypatch):
    monkeypatch.setattr(
        registry,
        "ml",
        SimpleNamespace(
            CATALOG=[{"id": "a", "split": "validation"}], DATASET={"id": "flange-v1"}, PREPROCESS="fixed"
        ),
    )
    metrics = {"f1": 0.89, "recall": 1.0, "rows": [{"id": "a"}]}
    model = {"dataset": "flange-v1", "preprocess": "fixed", "validation": metrics}
    assert not registry.gate(model)
    assert registry.gate(dict(model, dataset="unregistered"))
    assert registry.gate(dict(model, preprocess="different"))
    assert registry.gate(dict(model, validation=dict(metrics, rows=[])))
    assert registry.gate(dict(model, validation=dict(metrics, recall=0.79)))


def test_digest_mismatch_stops_routing(monkeypatch):
    expected = {"id": "patch-v1", "sha256": "expected"}
    changed = dict(expected, sha256="changed")
    monkeypatch.setattr(registry, "ml", SimpleNamespace(load_model=lambda *a, **k: (changed, {})))
    monkeypatch.setattr(registry, "bundled", lambda: (expected,))
    with pytest.raises(HTTPException) as error:
        registry.verify("x", expected)
    assert error.value.status_code == 409
