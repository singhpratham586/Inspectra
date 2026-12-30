ALTER TABLE jobs ADD COLUMN dataset_id TEXT;
ALTER TABLE jobs ADD COLUMN dataset_hash TEXT;
PRAGMA user_version = 5;
