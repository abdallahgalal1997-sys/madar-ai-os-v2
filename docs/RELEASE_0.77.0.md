# MADAR AI OS 0.77.0 — Release evidence

Date: 2026-12-02. Status: verified in isolated local test environment; not deployed or approved for production.

## Scope and decision
- Source: uploaded MADAR-AI-OS-0.76.0.zip, its code and tests; master continuous-development instruction supersedes the greenfield instruction in MADAR_AI_OS_MASTER_PROMPT_V1.md. Central roadmap v2.0, P0 / MAD-004 (financial and stock reconciliation) confirms priority.
- Existing runtime: Python HTTP server, SQLite, plain JavaScript, 47 schema migrations, local/self-hosting package. PostgreSQL and RLS are not implemented or verified in this release. Existing operational journals use integer minor units and paired accounts; this is not a complete enterprise general ledger or actual-cost inventory valuation.
- Decision: read-only stock reconciliation before changing persistence. No new data tables, migration, workflow rules or accounting policies. No automatic corrections or production changes.
- API GET `/api/v1/companies/{company}/stock-reconciliation?page=1`, existing authentication and membership check, owner/accountant only. The HTTP read transaction gives a consistent SQLite snapshot. Fixed parameterized queries scoped by company. Location display names join company memberships.
- Rebuild expected stock from source documents (invoiced orders, received sales returns, supplier receipts/returns, approved counts and dispatch losses); reconstruct custody and main location from transfer/receipt/recovery records including pre-dispatch legacy transfers; compare open-order reservations; compare individual sale movements; flag negative dispatch remainder. Main warehouse is a derived view, not independent source storage. Missing historical openings are explicitly unverified, not inferred from current stock for reconciliation.
- Limits: detects discrepancies in these sources, not coordinated tampering across all records, physical inventory differences, actual valuation or damage balances. No browser automation or device test performed. No production data tested. A report with zero findings is not certification of full data integrity.

## Changed files
- `madar/stock_reconciliation.py` (new)
- `madar/server.py` (new GET route)
- `web/app.js` (Arabic reports panel)
- `tests/test_workflows.py` (two new HTTP tests, additional assertions in existing stock scenarios)
- `madar/__init__.py`, `README.md`, `docs/ROADMAP.md`, `CHANGELOG.md`, this release report.

## Actual verification
Environment: Python 3.13.5, Node 22.16.0, local temporary SQLite databases and HTTP servers. Production data not accessed.

| Check | Result |
|---|---|
| Original full suite `python -m unittest discover -s tests -v` | 102 discovered, 101 passed, 1 skipped (optional push dependencies absent), 0 failed |
| Updated full suite | 104 discovered and executed via six parallel unittest processes; 103 passed, 1 skipped, 0 failed |
| Shards 0–5 | 18/18, 18/18, 17/17, 16 passed + 1 skipped, 17/17, 17/17; all exit 0 |
| New report integration | clean partial dispatch + sale; deliberate quantity, reservation and missing sale movement corruption detected; missing opening flagged; permissions and other-tenant isolation; no writes; pagination and overdraw |
| Existing scenarios with new assertions | supplier returns, partial stock shipment and recovery, approved dispatch loss, open reservations and cancellation |
| `node --check web/app.js` | passed |
| `python -m compileall -q madar tests` | passed |
| Upgrade 0.76.0 → 0.77.0 with populated synthetic database | schema 47; logical SQLite dump hash identical before/after initialization, AR 200 minor units, stock 17, reserved 0, report zero findings |
| Restore isolated backup from previous release | passed; AR and stock unchanged |

One initial parallel-suite launcher attempt failed due to an incorrect Python import path; corrected launcher and ran all 104 discovered cases successfully (six isolated processes). Optional encrypted VAPID provider test skipped in both versions because optional push dependencies are absent. No PostgreSQL server, psql or psycopg was available in this environment; no PostgreSQL migration, RLS or PostgreSQL concurrency claim is made. No live browser/device, external provider, load or penetration testing performed.

## Upgrade and rollback
1. Extract archive to a new directory, keep old application and data. Do not start both servers/workers on the same live database.
2. Stop writes for a maintenance window, create verified backup using old code: `python -m madar.operations backup /path/madar.sqlite3 /path/pre-077.sqlite3` and `python -m madar.operations verify /path/pre-077.sqlite3`.
3. Test on a separate copy first: `python -m madar.server --database /path/test.sqlite3`. Verify `/healthz`, `/readyz`, role-scoped stock report and current reports; compare financial and inventory totals. For new empty local data only, run `python -m madar.server --create-master master@example.test --database /path/test.sqlite3` and choose a password.
4. Only with owner approval start the updated server against production data after the above checks. Re-run smoke and reconciliation on the intended company with authorized users. Do not correct differences directly.
5. Rollback: stop new runtime, retain current DB and restart 0.76.0 against it after backup/verification (same schema; report only, no new data format). Restore an older snapshot only with reconciliation of intervening operations and explicit approval; do not lose post-backup data.

## Next P0 cycle
Inventory SQLite-specific SQL, connection/write and migration contracts; implement a narrow storage boundary without changing domain semantics, then set up isolated PostgreSQL staging with actual driver/server. Prove tenant policy isolation, idempotency, financial/stock comparisons, concurrency and backup/restore against the real backend. Until these gates pass, retain SQLite locally and do not claim PostgreSQL readiness or production acceptance. Actual inventory valuation and accounting policy require finance review. Do not reimplement stock report.
