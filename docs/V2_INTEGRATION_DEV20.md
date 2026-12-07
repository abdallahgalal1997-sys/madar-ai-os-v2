# Dev.20 — Integration and quality audit (09A, partial)

Base: 0.120.0-dev.19; SQLite schema 54 unchanged. No production deployment or data access. No new features beyond repairs. This is a development build, not a release candidate.

## Verified findings and repairs
- **P0 — access bypass:** a sales-only restrictive profile could post a receipt via a unified direct sale or either delivery path without the collections grant. Server now checks both groups before any transaction or replay. Sales without a receipt remain allowed. Sales composer and both delivery forms hide the companion receipt input when collections are forbidden. Other screens may still show forbidden actions; backend guard remains authoritative. This does not implement complete read isolation.
- **P0 — operational backup audit:** `operational_preflight` was rejected on schema 54 by the shared historical PostgreSQL snapshot guard. Read-only finance/inventory reconciliation now explicitly accepts the current schema in its own path. Output marks PostgreSQL snapshot schema as unsupported and labels coverage as legacy finance/inventory reconciliation, not full migration. PostgreSQL import/preflight still rejects schema 54. No changes to journal calculation or inventory accounting.

## Evidence
- Baseline on Dev.19 before fixes: Python unittest discover ran 407 tests in 202.991 seconds; 45 failures, 39 errors, 158 skipped. Failure/error entries include subtests, not necessarily unique test cases. 69 failure/error entries contain the legacy SQLite 47/48 guard, 11 are missing psycopg loader errors, 4 are operational preflight failures/errors. See V2_INTEGRATION_DEV20_BASELINE_RESULTS.txt. No assertion changes to hide PostgreSQL errors.
- After fixes: 24/24 selected Python tests passed (access, universal config, unified sales, commercial, finance, integration, operational preflight). This includes the four repaired preflight cases, two new end-to-end tests, legacy delivery, unified delivery and retry protection, schema verification and rejection of unsupported PostgreSQL snapshots. Full discovery was NOT rerun after the fixes.
- Node tests 6/6 on baseline, JS syntax check after changes. Chromium with local API proxy: 4/4 role/viewport scenarios checked companion receipt input for restricted/permitted sales on 390px and 1440px. Native Android, actual background GPS and real production browser/DB not tested.

## Gap register (review against previously provided Fares screenshots and V2 development scope; not an exhaustive manual screen acceptance)
| ID | Priority | Gap / acceptance requirement |
|---|---|---|
| INT-01 | P0 | Extend PostgreSQL migration and operational parity to schema 54 including V2 tables; repeat on isolated real PG with driver, tenant isolation, migration/recovery, reconciliation. Never just relax version guard. |
| INT-02 | P0 | Complete read/write access inventory per API and cross-module operation; prevent leakage in shared bootstrap response; independent roles and approval rules, hide all forbidden actions. |
| INT-03 | P0 | Production-like cross-role end-to-end: direct/deferred sale, quotation, prepare/ship/deliver, collection, return, handover, expenses, correction and reconciliation, backup/restore. Test migrated copy, never overwrite live DB. |
| INT-04 | P0 | Native Android APK build, background GPS and offline/sync real device acceptance. |
| INT-05 | P1 | Fares parity: named cashboxes/wallets/payment methods and transfers, opening balance import, administrative correction queue. Reconcile figures and define periods/scope. |
| INT-06 | P1 | Stock: independent warehouses, multi-product transfer, whole-warehouse counts, damaged inventory and reorder/expiry alerts. |
| INT-07 | P1 | Sales: bonus-only document accounting, return policy approval, price list flexibility, consistent unified documents across legacy reports. |
| INT-08 | P1 | CRM: inactive and reorder segments, customer visit actions, import and geographic allocation. |
| INT-09 | P1 | Field: map boundaries/route planning, quality measurement, incentives approval and closed-period payroll. |
| INT-10 | P1 | UI/UX: full manual review of role-specific flows, compact layout and shared components, empty/loading/error/offline states, four themes and Arabic/English; no dead controls. |
| INT-11 | P2 | Master: dynamic forms, complete document designer, module catalogue, live health, configuration preview. |
| INT-12 | P2 | Reports: exports, configured reports, growth/retention and trustworthy costing. |

## Run read-only audit locally
Use a fresh backup destination that does not exist (replace path with actual data file if different):
```
python -m madar.operations backup madar.sqlite3 madar-audit-copy.sqlite3
python -m madar.operational_preflight madar-audit-copy.sqlite3
```
Exit 0 means consistent within audited tables, 2 means review required, 1 means blocked. It is not a certification of migration or all V2 records. Do not publish to Fares/Masa until acceptance gates pass.
