# MADAR V2 Dev.27 — commercial acceptance (BLOCKED)
Base Dev.26, SQLite schema 55 unchanged. This is a partial quality release, not Stable.

## Actual changes
- Extend read-only operational preflight to cover wallet/financial allocation tables when present, including typed amounts, unknown (including other-tenant) wallet endpoints, receipt allocation amount/source and corresponding CASH/AR journal posting, and negative wallet buckets when allocation is in use. Flag discrepancies for review without modifying records. Older snapshots remain supported. This does not reconstruct historical balances or certify the general ledger.
- New `python -m madar.release_acceptance BACKUP.sqlite3` reads a standalone snapshot and returns a JSON checklist with integrity, reconciliation, external gates and local executable availability. Exit 2 intentionally blocks commercial cutover even when the snapshot is consistent. It is not a production approval system; no operator claim can flip a gate to approved.
- Align server and Android source version to dev.27 / Android versionCode 12027; update CI artifact label. No changes to Android tracking implementation or PostgreSQL runtime.

## Evidence collected on the delivered changes
- `PYTHONPATH=.:tests python -m unittest test_operational_preflight test_deployment_check test_migration_readiness`: 16 cases, 15 passed, one real PostgreSQL test skipped. New tests check two-tenant wallet reconciliation, malformed allocations and negative main bucket, fail-closed acceptance and backup immutability.
- `PYTHONPATH=.:tests python -m unittest test_integration_v2 test_financial_wallets test_restricted_views`: 13 passed. Includes collection permissions, atomic sales, cash transfers and restricted read profiles.
- `node --test tests/test_field_progress.cjs tests/test_tracking_dashboard.cjs`: 6 passed.
- Broader non-PostgreSQL regression completed across 199 cases (190 passed, 1 failed, 8 skipped) while source changes were in progress. The failure was a report-equality assertion between the in-process and CLI preflight; concurrent source changes are a plausible cause, not conclusively established. The same test passed on the final source in the targeted 16-case run. This is NOT a clean full regression of Dev.27; rerun on an immutable release. No browser/real device run in this release.
- `bash android/build-apk.sh`: blocked because Gradle is unavailable; Android SDK/device not verified. No APK generated. No psycopg, psql, postgres or Docker available. No live PostgreSQL, deployment, or production data changes.

## Run on a private test snapshot
```
python -m madar.operations backup madar.sqlite3 acceptance-backup.sqlite3
python -m madar.release_acceptance acceptance-backup.sqlite3
```
Use an unused filename and retain the original. The expected exit code 2 means production is blocked, not necessarily a corrupt backup. Use `python -m madar.operational_preflight acceptance-backup.sqlite3` for detailed findings. Keep reports private. Never patch the original database based only on these findings.

## Release gates (pending)
1. Build a debug APK in prepared Android SDK/Gradle environment (or run the supplied GitHub Actions workflow); complete physical device acceptance from Dev.26, including screen locked, offline sync, permission revocation, restart, and work-hours cutoff. Native business push still pending.
2. Native relational PostgreSQL runtime parity (not archival staging), migrations from schema 55, tenant isolation, concurrent writes and actual per-tenant balance/stock reconciliation. Keep legacy compatibility guard.
3. Complete all regression suites on the final release, verify deployment HTTPS, backup/restore and performance on a real host, with synthetic or approved test data.
4. Close remaining feature gaps: full read/write role matrix, stock warehouses/damage/full count, unified transfers, bonus-only invoices, financial adjustments/opening balances and payment-method policies. See Dev.20–26 reports. Do not infer completion from passing subset tests.
5. Browser and physical-device business acceptance with owner, accountant, warehouse, sales and delivery roles, plus design review. No production tenant updated.
