"""Single-station Postgres adapter for the serverless demo."""
import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


class Row(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def rows(cur):
    make = dict_row(cur)
    return lambda values: Row(make(values))


@lru_cache(maxsize=1)
def pool():
    return ConnectionPool(os.environ["DATABASE_URL"], min_size=0, max_size=5, max_idle=30,
                          timeout=12, kwargs={"row_factory": rows, "connect_timeout": 8,
                                             "prepare_threshold": None},
                          check=ConnectionPool.check_connection)


class Queries:
    def __init__(self, connection):
        self.conn = connection

    def execute(self, sql, params=()):
        # Only constant query templates from the service use this adapter.
        sql = sql.replace("?", "%s")
        if "rowid" in sql.lower():
            order = "id" if "FROM models" in sql else "ts"
            sql = re.sub(r"\browid\b", order, sql, flags=re.I)
        return self.conn.execute(sql, params)


_active = ContextVar('active_transaction', default=None)


@contextmanager
def transaction(write=False):
    if (active := _active.get()) is not None:
        yield active
        return
    with pool().connection() as conn:
        if write:
            # Match SQLite's single-writer behaviour for lifecycle transitions.
            conn.execute("SELECT pg_advisory_xact_lock(720531)")
        current = Queries(conn)
        token = _active.set(current)
        try:
            yield current
        finally:
            _active.reset(token)


def initialize():
    with transaction(True) as c:
        c.execute("CREATE TABLE IF NOT EXISTS migrations (version int PRIMARY KEY)")
        version = c.execute("SELECT COALESCE(MAX(version),0) FROM migrations").fetchone()[0]
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            n = int(path.stem)
            if n <= version:
                continue
            sql = path.read_text().replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
            sql = sql.replace(" REAL", " DOUBLE PRECISION")
            for stmt in sql.split(";"):
                if stmt.strip() and not stmt.strip().startswith("PRAGMA"):
                    c.execute(stmt)
            c.execute("INSERT INTO migrations VALUES(?)", (n,))
        c.execute("""CREATE TABLE IF NOT EXISTS media (
            ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
            name TEXT NOT NULL, size INTEGER NOT NULL, object_id OID NOT NULL,
            PRIMARY KEY(ws, name))""")
        c.execute("""CREATE OR REPLACE FUNCTION release_object() RETURNS TRIGGER LANGUAGE plpgsql
            AS $$ BEGIN PERFORM lo_unlink(OLD.object_id); RETURN OLD; END; $$""")
        c.execute("""CREATE OR REPLACE TRIGGER release_media AFTER DELETE ON media
            FOR EACH ROW EXECUTE FUNCTION release_object()""")


