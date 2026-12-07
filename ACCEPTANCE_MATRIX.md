# V6 acceptance gates — Dev.31

| Phase | Gate | State | Evidence / outstanding |
|---|---|---|---|
| 01 | Foundation | PARTIAL | ZIP integrity, immutable Git baseline, synthetic SQLite HTTP smoke and targeted tests; Dev.29 full discovery: 201 passed, 80 PostgreSQL failures/errors, 159 skipped; detailed gap inventory remains open. |
| 02 | Architecture/security | PARTIAL | Source-reviewed current role/route matrix; composite permission and background-push regressions pass. New roles, exhaustive negative tests, shared engine and isolation audits pending. |
| 03 | Premium UX | PARTIAL | New master action browser-tested through API bridge; direct browser, all screens/themes, accessibility and owner approval pending. |
| 04 | Business engines | PARTIAL | Sales/receipts, ageing/wallet, selected-wallet refunds and bounded XLSX import targeted integration and browser bridge tests; commercial/financial/inventory complete acceptance pending. |
| 05 | Field/mobile | BLOCKED | No physical device or APK. |
| 06 | Universal master | PARTIAL | Safe access rollback tested; full builders, configuration and cross-company acceptance pending. |
| 07 | PostgreSQL/infra | BLOCKED | No live database; PG migration 031 candidate adds 17 missing table names; five local preflight tests passed, live test skipped; real data migration, runtime parity and self-hosting acceptance pending. |
| 08 | Commercial certification | NOT ACCEPTED | Mandatory test gates and business approval remain open. |

Production approval: **FALSE**. Neither Stable nor RC. No waiver of any mandatory gate.
