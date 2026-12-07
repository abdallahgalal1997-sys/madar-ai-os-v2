# P0-DB-007-D

Add an isolated PostgreSQL treasury receipt for the owner and accountant. Use the customer account, integer minor units, the existing command fingerprint, the Cairo period guard and authenticated role semantics of the rehearsal. Persist the receipt, CASH/AR posting, audit, outbox and command in one transaction.

Accept: SQLite parity on partial payment and a credit balance, cash/customer reconciliation in both companies, concurrent replay once, invalid amounts and invoice fields rejected, rollback after inserted receipt, a closed period or outbox failure, and safe retry. Preserve the established invoice CLI, schema and daily HTTP SQLite workflow. The synthetic archive and source remain available for recovery.
