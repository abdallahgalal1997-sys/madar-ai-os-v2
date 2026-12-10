# P0-DB-005-AB

- Preserve the global preference row per user, including all theme choices, font size and revision. Default preferences remain derived. Use PostgreSQL 028 with no tenant access.
- Exercise a synthetic opt-in for starting new sessions without copying credential hashes. Reject populated unsupported tables, including Push, even when the flag is present.
- Risks: cross-company disclosure of global preferences, accidental authentication continuity, undisclosed omission and rewriting the source.
- Accept: exact row digests, independent restore, repeat import, access refusal, cross-company user tests, source unchanged, rejection of populated Push state, refreshed sessions only on an isolated copy, existing regressions green.
- Rollback: retain the source SQLite snapshot and previous pilot backup, discard the isolated rehearsal target, restore the verified PostgreSQL 027 archive if needed.
