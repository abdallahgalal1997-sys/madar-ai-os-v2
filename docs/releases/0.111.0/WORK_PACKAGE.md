# P0-DB-005-AC

Archive mapped Push history after baseline verification. Preserve IDs, ownership, event watermark, delivery attempts, state/retry time, diagnostic result and the historical heartbeat. Keep session hashes, endpoints, browser keys and test tokens outside PostgreSQL. The archive cannot send Push or confer worker ownership.

Acceptance: exact projected fingerprints, reject invalid cross-company and watermark relations, no source mutation, atomic rollback, idempotent apply, verified recovery and no tenant access. Rehearse one fake sender on SQLite with historical state, then rehearse new subscription after sanitized restore with old history staying in the archive. Keep production cutover and pending replay pending approval.

Rollback: retain verified SQLite source and PostgreSQL 028 backup. Isolate the archive. For a future cutover, reconcile sends since the snapshot before restarting a previous single worker.
