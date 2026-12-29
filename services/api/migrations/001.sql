CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    owner TEXT UNIQUE,
    expires REAL NOT NULL,
    station TEXT NOT NULL DEFAULT 'Station 01',
    active TEXT NOT NULL DEFAULT 'patch-v1',
    previous TEXT,
    shadow TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    digest TEXT PRIMARY KEY,
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('owner', 'engineer', 'reviewer', 'viewer')),
    expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS streams (
    id TEXT PRIMARY KEY,
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK(status IN ('paused','playing','closed')),
    speed REAL NOT NULL DEFAULT 1,
    shift INTEGER NOT NULL DEFAULT 0,
    cursor INTEGER NOT NULL DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 0,
    next_due REAL NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS current_stream ON streams(ws)
    WHERE status != 'closed';
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    model TEXT NOT NULL,
    sample TEXT NOT NULL,
    stream TEXT,
    result TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_ws ON runs(ws,ts DESC);
CREATE TABLE IF NOT EXISTS reviews (
    id TEXT PRIMARY KEY,
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    inspection TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    model TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    label TEXT NOT NULL,
    reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS models (
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    manifest TEXT NOT NULL,
    PRIMARY KEY (ws,id)
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    method TEXT NOT NULL,
    model TEXT NOT NULL,
    ts TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    attempts INTEGER NOT NULL DEFAULT 0,
    started REAL,
    progress INTEGER NOT NULL DEFAULT 0,
    logs TEXT NOT NULL DEFAULT '[]',
    error TEXT NOT NULL DEFAULT '',
    UNIQUE (ws,request_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_training_job ON jobs(ws)
    WHERE status IN ('queued','running');
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    ts TEXT NOT NULL,
    type TEXT NOT NULL,
    detail TEXT NOT NULL,
    model TEXT,
    inspection TEXT
);
CREATE INDEX IF NOT EXISTS events_ws ON events(ws,id);
PRAGMA user_version = 1;
