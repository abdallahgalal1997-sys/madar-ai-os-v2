CREATE TABLE web_push_worker (
    id INTEGER PRIMARY KEY CHECK(id=1),
    key_hash TEXT NOT NULL,
    checked_at INTEGER NOT NULL
);
