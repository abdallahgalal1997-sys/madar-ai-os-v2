# Dev.25 — Infrastructure & migration readiness (partial)

Base Dev.24; SQLite 55 unchanged. No production deployment. The legacy PostgreSQL operational pilot still accepts only SQLite 47/48; never relax that guard to claim V2 parity. The new archive is an isolated, lossless staging representation, not a relational runtime schema, not tenant-level RLS, and not an operational migration.

## Safe backup and restore rehearsal (local or independent host)
Use a standalone backup, never point the rehearsal at the live file. Choose unused destinations and retain the original separately. On a host with Docker, commands can be run inside the app container with persistent paths under `/var/lib/madar/`.

```sh
umask 077
python -m madar.operations backup madar.sqlite3 madar-dev25-backup.sqlite3
python -m madar.migration_readiness inspect madar-dev25-backup.sqlite3 > madar-dev25-manifest.json
python -m madar.migration_readiness restore-rehearsal madar-dev25-backup.sqlite3 madar-dev25-restored.sqlite3
python -m madar.operational_preflight madar-dev25-restored.sqlite3
```

The new inventory uses SHA-256 per table over ordered source rowids and losslessly typed row values, plus a hash of SQLite schema objects. It covers all 93 tables on a stock schema 55, including V2 commercial documents, growth, master configurations and financial allocations. The report includes counts and hashes only; treat even the report as private. Restore compares 91 tables and checks the intentional removal of sessions and Web Push subscriptions. On a comparison failure, do not activate the restored file. Reconciliation remains the existing financial/inventory subset, not a complete accounting certification. Neither command overwrites the source or existing destinations.

## PostgreSQL archival staging (optional, experimental)
Only use a dedicated disposable, private PostgreSQL database with a trusted operator account, secure connection and restricted backups. Never use the production database, a public schema, or a tenant-accessible role. The raw archive contains sensitive customer and employee data, password hashes, session records and other secrets. Prefer a synthetic fixture or a restored copy with invalidated session tokens. Archive access is operator-only; no application access, no tenant queries. The tool revokes PUBLIC schema/table permissions, but cannot certify database administrator or role grants. Set the DSN securely via your environment/secret manager (do not paste it into chat or commit it). The existing Docker runtime remains SQLite; optional staging driver may be installed in a separate operator environment.

```sh
python -m pip install -r requirements-postgres.txt
# MADAR_ARCHIVE_POSTGRES_DSN must be provided securely before running.
python -m madar.migration_readiness stage madar-dev25-restored.sqlite3 --schema madar_archive_rehearsal01
```

Stage creates a new `madar_archive_*` schema only; an existing name is rejected. Copies exact source row IDs and losslessly encoded data plus SQLite schema definitions. It compares every table count/hash and schema metadata before committing a single transaction. A mismatch rolls back. No runtime application is connected to that archive. No PostgreSQL driver/server available in the development environment, so actual staging is unverified. Optional real-server test requires `MADAR_TEST_POSTGRES_DSN` and a disposable database.

## Remaining production gates
- Map V2 tables and constraints into a native PostgreSQL schema, including composite FKs, uniqueness/collation, sequences, transactions, tenant RLS, operational CRUD and report parity. Preserve financial and inventory values, reconcile per company, and test concurrency, restore and cutover using synthetic data and an approved copy.
- Independently deploy a SQLite pilot on the user's host using existing `compose.yaml` and `docs/SELF_HOSTING.md`; verify HTTPS, backup retention, off-host backup and recovery. Docker, TLS on a public host and PostgreSQL were not tested here.
- Complete all regression failures and skipped tests before production. Android and real GPS remain pending.

## Backup integrity check on a host
`--healthcheck` remains a cheap recency check. The new `--verify-latest` checks the recent backup's database integrity and foreign keys without deleting or modifying it. Schedule this separate check after the backup rather than at every short healthcheck interval:

```sh
docker compose exec backup python -m madar.backup_worker --verify-latest
```

The targeted run covered 24 test cases (23 passed, one real PostgreSQL test skipped), plus the new backup integrity case passed in a separate run of all four backup-worker tests. The new test detects a deliberately corrupted latest backup and leaves it unchanged for investigation.
