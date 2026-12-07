-- Historical state only. No endpoint, authentication, session or signing credentials.
CREATE TABLE web_push_subscriptions (
    id TEXT PRIMARY KEY,
    company TEXT NOT NULL,
    user_id TEXT NOT NULL,
    starts_after BIGINT NOT NULL,
    FOREIGN KEY(company,user_id) REFERENCES members(company,user_id)
);
CREATE TABLE web_push_deliveries (
    subscription TEXT NOT NULL REFERENCES web_push_subscriptions(id),
    event_id BIGINT NOT NULL REFERENCES audit(id),
    attempts BIGINT NOT NULL,
    retry_at BIGINT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending','sent','failed')),
    PRIMARY KEY(subscription,event_id)
);
CREATE TABLE web_push_tests (
    subscription TEXT PRIMARY KEY REFERENCES web_push_subscriptions(id),
    id TEXT NOT NULL UNIQUE,
    created BIGINT NOT NULL,
    retry_at BIGINT NOT NULL,
    attempts BIGINT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued','accepted','failed')),
    shown_at BIGINT
);
CREATE TABLE web_push_worker (
    id BIGINT PRIMARY KEY CHECK (id=1),
    checked_at BIGINT NOT NULL
);

ALTER TABLE web_push_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE web_push_deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE web_push_tests ENABLE ROW LEVEL SECURITY;
ALTER TABLE web_push_worker ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON web_push_subscriptions,web_push_deliveries,web_push_tests,web_push_worker FROM PUBLIC;
