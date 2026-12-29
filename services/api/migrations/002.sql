CREATE TABLE IF NOT EXISTS reference_images (
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    id TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    width INTEGER NOT NULL,
    height INTEGER NOT NULL,
    ts TEXT NOT NULL,
    UNIQUE(ws,sha256)
);
ALTER TABLE jobs ADD COLUMN refs TEXT NOT NULL DEFAULT '[]';
PRAGMA user_version = 2;
