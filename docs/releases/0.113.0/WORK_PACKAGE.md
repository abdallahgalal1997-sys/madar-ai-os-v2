# P0-DB-007-C

- Rehearse approval and invoicing of an existing, unreserved main-warehouse order pinned to an approval-only flow. Use the PostgreSQL ledger, movements and command/outbox transaction on a synthetic restored schema. Require an isolated, unpublished PostgreSQL 029 target and a captured recovery bundle.
- Use the recorded order total, current main stock and role, and enforce the posting-period guard. Keep receivable independent from receipts.
- Accept: financial and stock deltas match existing SQLite logic, transactional rollback after real journal/outbox failure, safe idempotent retry and concurrent attempts, cross-company refusal and sealed target, clean restore from the original bundle.
- Rollback: use an untouched destination restored from the original bundle, with source SQLite and PostgreSQL capture verified. Never recreate business data on the modified schema.
