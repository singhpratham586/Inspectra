import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from services.api import db


class StorageTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("DATABASE_URL", None)
        os.environ.pop("VERCEL", None)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        old = db.HOME
        self.addCleanup(setattr, db, "HOME", old)
        db.HOME = Path(self.tmp.name)
        db.initialize()
        db.initialize()

    def test_events_isolated_atomic_and_resumable(self):
        with db.transaction(True) as conn:
            for key in ("a", "b"):
                conn.execute("INSERT INTO workspaces(id,expires) VALUES (?,0)", (key,))
                db.event(conn, key, "started", key)
            db.event(conn, "a", "completed", "ok")
        with self.assertRaises(RuntimeError), db.transaction(True) as conn:
            db.event(conn, "a", "discard", "never commit")
            raise RuntimeError()
        with db.transaction() as conn:
            events = db.history(conn, "a")
            self.assertEqual([e["type"] for e in events], ["completed", "started"])
            self.assertEqual(db.history(conn, "a", events[1]["id"], True), events[:1])
