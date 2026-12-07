# P0-DB-007-G

Rehearse a standalone cash refund to the customer account on an isolated unpublished PostgreSQL 029 recovery target. Share input validation with SQLite and check the customer credit and treasury cash in the same transaction that writes the voucher, balanced journal, audit, outbox and command.

Accept via SQLite parity, separate credit and cash limits, concurrent competing refunds including two customers against one treasury, safe replay, two-company authorization, period lock and transaction rollback after late failure. Confirm unchanged order, receipt, return and stock data. Rehearse from extracted ZIP.
