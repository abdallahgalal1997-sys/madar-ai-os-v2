# P0-DB-005-AA — Notification read markers
- Preserve (company, user_id, event_id, read_at), ordering after members and audit, and exact import and restore digests.
- Plan: PostgreSQL 027 + tenant binding/read check, SQLite read adapter at inbox/detail only, restore manifest and recovery. Extend tests on synthetic companies and docs.
- Risks: leaking another user's marker, stale authentication context, duplicate marks, divergent snapshots, notification delivery side effects.
- Accept: fresh/migrated real PostgreSQL 17, repeat import, compound relationships, failed import rollback, restore and HTTP parity (including >30 items, unread count, filters, users and companies). Writes through existing SQLite API; no notifications sent.
- Rollback: turn off paired reads and retain the SQLite snapshot. Capture PostgreSQL 026 separately for rollback; discard disposable 027 and restore verified backup as necessary.
