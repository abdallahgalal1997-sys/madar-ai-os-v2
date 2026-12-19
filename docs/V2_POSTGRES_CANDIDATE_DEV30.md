# Dev.30 — PostgreSQL V2 relational candidate (not runtime)

This additive slice ports the 17 same-name tables missing from the previous PostgreSQL DDL inventory, including `sessions` (empty at cutover), SQLite migrations 049–055, and `quotations.commercial_total`. PostgreSQL migration 031 uses BIGINT for SQLite integer quantities/amounts and TIMESTAMPTZ for audit timestamps. Wallet and territory names use ASCII-only case-folded unique indexes to match SQLite NOCASE uniqueness; query comparison parity is still pending. New tables enable RLS with no tenant policies and revoke PUBLIC/explicit default grants. Schema owner/privileged database administrators retain normal PostgreSQL authority. No operational role receives new privileges. No existing migration 001–030, SQLite migration, production connection, or 47/48 pilot compatibility guard is changed.

## Isolated rehearsal only

Create a fresh synthetic SQLite backup with the existing backup command and run:

```sh
python -m madar.operations backup test.sqlite3 backup.sqlite3
python -m madar.postgres_v2 preflight backup.sqlite3
```

The preflight requires a standalone schema-55 snapshot, validates exact ordered columns/PKs for 16 new business tables and quotations, validates canonical row types, timestamps and JSON, and emits counts and SHA-256 fingerprints, not row values. Sessions are intentionally excluded; no data is copied. It is not an exhaustive financial or inventory reconciliation.

On an isolated PostgreSQL 17 test server only, install `requirements-postgres.txt`, set `MADAR_POSTGRES_DSN` to its test connection string and `MADAR_POSTGRES_SCHEMA` to a dedicated `madar_pilot_v2_*` name. Never supply a production DSN. Run:

```sh
python -m madar.postgres_v2 initialize
python -m madar.postgres_v2 compare backup.sqlite3
```

The initializer uses the existing transactional migration runner, accepts only dedicated V2 pilot schema names, and stops on invalid history. The live comparison reports table/column names, primary keys, nullability and storage-type conversions. It is metadata-only, not proof of relational constraints, business rules, data parity or security. PostgreSQL 031 deliberately remains outside existing operational pilot guards. The CLI always reports `operational_postgres_supported: false`.

## V8 synthetic row transfer

After initializing an empty, disposable schema at migration 031, run:

```sh
python -m madar.postgres_v2 import-synthetic backup.sqlite3 --synthetic
```

The rehearsal first runs the existing SQLite finance, wallet, and inventory reconciliation. It then imports 87 mapped tables in one transaction and verifies a canonical row count and SHA-256 fingerprint for every table before committing. An identical retry checks the same fingerprints and succeeds without inserting duplicate rows. The command refuses reconciliation findings, populated tracking tables, unexpected source tables, and a target that contains different mapped data, sessions, tracking data, or tenant bindings. It omits login sessions and the Web Push credentials absent from the PostgreSQL history schema. PostgreSQL remains a candidate for this rehearsal. The application continues to use SQLite, and the 47/48 guards still apply to the legacy pilot.

### Tracking archive

For a fresh, disposable schema and a synthetic snapshot containing tracking history, add `--include-tracking`. This brings the transfer to 92 tables and keeps policies, site revisions, sessions and observations associated with their original company. Closed sessions retain their recorded end. Open sessions end just after the latest recorded observation so it remains visible with the exclusive end bound, capped at expiry. Empty sessions end at their start.

Device identifiers remain as historical references. The import replaces credential hashes with inert markers, preserves prior revocations, and records `revoked_at=0` for devices retired by the archive. Any later operational cutover requires representatives to enroll devices again through the authenticated enrollment flow and start new sessions. The import requires default-deny RLS on all five archive tables and rejects grants to non-owners. Use a fresh target if it already holds a rehearsal with different table coverage or data.

## Historical Dev.30 evidence

- Source/metadata tests: 5 passed; PostgreSQL test skipped locally. Targeted regression: 18 passed / 1 skipped (19 discovered). See `evidence/dev30-targeted.log`.
- New manual CI job `.github/workflows/postgres-v2-candidate.yml` provisions a disposable PostgreSQL 17 service and runs the candidate tests. It has not been triggered here. CI-only credentials are disposable placeholders, not deployed secrets.
- Live test verifies 30→31 upgrade, repeat initialization, catalog names and columns, RLS/ACL default-deny, cross-tenant FK, case-insensitive uniqueness, checks, empty sessions. No claim it passed yet.
- Remaining: verify live DDL, correct differences from real catalog, design full transactional source-data migration (including credential reset and reconciliation), implement read/write runtime parity, test tenant access, concurrency, backup/restore, and retain guards until acceptance. Never migrate production while these remain open.
