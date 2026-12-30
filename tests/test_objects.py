import pytest
from services.api import objects, db


def test_media_scope_and_cleanup(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(db, "HOME", tmp_path)
    objects.put("ws-one", "scan.png", b"a")
    objects.put("ws-two", "scan.png", b"bc")
    assert objects.used("ws-two") == 2
    assert objects.get("ws-one", "scan.png") == b"a"
    objects.delete_workspace("ws-one")
    with pytest.raises(FileNotFoundError):
        objects.get("ws-one", "scan.png")
    with pytest.raises(FileNotFoundError):
        objects.get("ws-two", "../db.sqlite")
    assert objects.get("ws-two", "scan.png") == b"bc"

