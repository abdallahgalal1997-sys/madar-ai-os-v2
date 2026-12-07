CREATE TABLE web_push_tests (
    subscription TEXT PRIMARY KEY REFERENCES web_push_subscriptions(id) ON DELETE CASCADE,
    id TEXT NOT NULL UNIQUE,
    ack_token TEXT NOT NULL,
    created INTEGER NOT NULL,
    retry_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','accepted','failed')),
    shown_at INTEGER
);
