# P0-DB-007-E

- Extend the isolated 029 command rehearsal with assigned-customer representative collection, available-custody handover request, and office approval or rejection. Reuse the existing receipt, journal, audit, idempotency and SQLite amount validation.
- Accept via SQLite parity, custody and customer/cash deltas, pending expense reservations, concurrent overbooking protection, approval replay, failed event rollback, period lock, and two-company authorization.
- Rollback by restoring the original rehearsal archive to a fresh isolated database. The daily runtime remains SQLite 47.
