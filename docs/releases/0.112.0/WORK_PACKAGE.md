# P0-DB-007-B

- Reuse public admission, migration and recovery entry points for a single synthetic snapshot from two active companies. Add a standalone read-only recovery verification action.
- Compare projected table fingerprints and business balances from SQLite to restored PostgreSQL. Exercise restored application endpoints and representative/customer scope, and compare original/target browser-facing results.
- Acceptance: enforce coverage of populated cross-domain tables, no source changes, repeated import and restore, isolated target only, authorization gate, negative recovery verification after data drift with no side effects. Collect counts and field-level comparison evidence.
- Rollback: keep SQLite source/snapshot untouched, isolate the destination on mismatch, and confirm only the dedicated test roles bind to the restored data.
