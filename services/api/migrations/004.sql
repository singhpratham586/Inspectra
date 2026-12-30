CREATE TABLE IF NOT EXISTS datasets (
    ws TEXT NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    name TEXT NOT NULL,
    created TEXT NOT NULL,
    sha256 TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (ws, id)
);
CREATE TABLE IF NOT EXISTS dataset_images (
    ws TEXT NOT NULL,
    dataset_id TEXT NOT NULL,
    id TEXT NOT NULL,
    created TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('normal', 'validation', 'defect')),
    split TEXT NOT NULL CHECK (split IN ('train', 'validation')),
    label TEXT NOT NULL CHECK (label IN ('normal', 'defect')),
    sha256 TEXT NOT NULL,
    PRIMARY KEY (ws, id),
    FOREIGN KEY (ws, dataset_id) REFERENCES datasets(ws, id) ON DELETE CASCADE,
    UNIQUE (ws, dataset_id, sha256),
    CHECK (kind='normal' OR split='validation'),
    CHECK ((kind='defect') = (label='defect'))
);
PRAGMA user_version = 4;
