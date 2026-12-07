CREATE TABLE web_push_subscriptions (
    id TEXT PRIMARY KEY, company TEXT NOT NULL, user_id TEXT NOT NULL,
    session_hash TEXT NOT NULL, endpoint TEXT NOT NULL UNIQUE, p256dh TEXT NOT NULL, auth TEXT NOT NULL,
    starts_after INTEGER NOT NULL,
    FOREIGN KEY(company,user_id) REFERENCES members(company,user_id)
);
CREATE INDEX web_push_sessions ON web_push_subscriptions(session_hash);
CREATE TABLE web_push_deliveries (
    subscription TEXT NOT NULL REFERENCES web_push_subscriptions(id) ON DELETE CASCADE,
    event_id INTEGER NOT NULL REFERENCES audit(id),
    attempts INTEGER NOT NULL, retry_at INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','sent','failed')),
    PRIMARY KEY(subscription,event_id)
);
