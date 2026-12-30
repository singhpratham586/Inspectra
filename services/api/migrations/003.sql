CREATE TABLE IF NOT EXISTS training_slots (
    model TEXT PRIMARY KEY,
    started REAL NOT NULL,
    cpu REAL
);
PRAGMA user_version = 3;
