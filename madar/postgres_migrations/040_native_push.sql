-- Native push pilot: encrypted token registry and durable delivery history.
-- No provider configuration, historical tokens, public grants or production enablement.
DO $guard$
BEGIN
    IF EXISTS (SELECT 1 FROM tenant_bindings) THEN
        RAISE EXCEPTION 'Migration 040 requires fresh staging staff bindings';
    END IF;
END;
$guard$;
CREATE TABLE native_push_devices (
    company TEXT NOT NULL, id TEXT NOT NULL, user_id TEXT NOT NULL,
    installation TEXT NOT NULL, revision BIGINT NOT NULL DEFAULT 1 CHECK(revision>0),
    starts_after BIGINT NOT NULL CHECK(starts_after>=0),
    created TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP, revoked_at TIMESTAMPTZ,
    PRIMARY KEY(company,id), UNIQUE(company,user_id,installation),
    FOREIGN KEY(company,user_id) REFERENCES members(company,user_id)
);
-- Credentials are separate so backups can preserve all delivery history
-- without carrying usable device credentials to a restored cluster.
CREATE TABLE native_push_tokens (
    company TEXT NOT NULL, device TEXT NOT NULL,
    session_hash TEXT NOT NULL CHECK(session_hash ~ '^[0-9a-f]{64}$'),
    token_hash TEXT NOT NULL CHECK(token_hash ~ '^[0-9a-f]{64}$'),
    token_cipher BYTEA NOT NULL,
    PRIMARY KEY(company,device), FOREIGN KEY(company,device) REFERENCES native_push_devices(company,id)
);
CREATE INDEX native_push_token_hash ON native_push_tokens(token_hash);
CREATE TABLE native_push_deliveries (
    company TEXT NOT NULL, device TEXT NOT NULL, revision BIGINT NOT NULL,
    event_id BIGINT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','accepted','acknowledged','failed','cancelled')),
    attempts INT NOT NULL DEFAULT 0 CHECK(attempts>=0), retry_at BIGINT NOT NULL,
    provider_id TEXT, accepted_at TIMESTAMPTZ, acknowledged_at TIMESTAMPTZ,
    PRIMARY KEY(company,device,revision,event_id),
    FOREIGN KEY(company,device) REFERENCES native_push_devices(company,id),
    FOREIGN KEY(company,event_id) REFERENCES audit(company,id)
);
CREATE INDEX native_push_due ON native_push_deliveries(status,retry_at);
ALTER TABLE native_push_devices ENABLE ROW LEVEL SECURITY;
ALTER TABLE native_push_deliveries ENABLE ROW LEVEL SECURITY;
ALTER TABLE native_push_tokens ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON native_push_devices,native_push_tokens,native_push_deliveries FROM PUBLIC;
