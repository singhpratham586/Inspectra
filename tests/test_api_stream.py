import pytest
from pydantic import ValidationError

from services.api import auth, db, stream


def test_stream_tick_and_replay(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    monkeypatch.setattr(db, "HOME", tmp_path)
    db.initialize()
    user = auth.issue(auth.Response())
    with db.transaction(True) as conn:
        conn.execute("UPDATE streams SET status='playing',speed=4 WHERE ws=?", (user.ws,))
        before = db.history(conn, user.ws)[0]["id"]
    stream.tick(user.ws)
    with db.transaction() as conn:
        state = db.current_stream(conn, user.ws)
        assert state["index"] == 1
        assert db.records(conn, user.ws)[0]["stream"] == state["id"]
    new = stream.batch(user, before)
    assert new[-1]["type"] == "inspection"
    assert stream.batch(user, new[-1]["id"]) == []
    with db.transaction(True) as conn:
        conn.execute("UPDATE streams SET status='paused',next_due=0")
    stream.tick()
    with db.transaction() as conn:
        assert db.current_stream(conn, user.ws)["index"] == 1
    with pytest.raises(ValidationError):
        stream.Control(action="play", speed=1000)
