-- Isolated server-authentication rehearsal only. Never copy old session tokens.
CREATE TABLE sessions (
    token_hash TEXT PRIMARY KEY CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    user_id TEXT NOT NULL REFERENCES users(id),
    expires BIGINT NOT NULL CHECK (expires > 0)
);
CREATE INDEX sessions_expiry ON sessions(expires);
REVOKE ALL ON sessions FROM PUBLIC;
-- No tenant login grants. Sessions are accessible only to the trusted backend.
