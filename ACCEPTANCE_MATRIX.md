# V6 acceptance gates — Dev.31

| Phase | Gate | State | Evidence / outstanding |
|---|---|---|---|
| 01 | Foundation | PARTIAL | ZIP integrity, immutable Git baseline, synthetic SQLite HTTP smoke and targeted tests; Dev.29 full discovery: 201 passed, 80 PostgreSQL failures/errors, 159 skipped; detailed gap inventory remains open. |
| 02 | Architecture/security | PARTIAL | Source-reviewed current role/route matrix; composite permission and background-push regressions pass. New roles, exhaustive negative tests, shared engine and isolation audits pending. |
| 03 | Premium UX | PARTIAL | New master action browser-tested through API bridge; direct browser, all screens/themes, accessibility and owner approval pending. |
| 04 | Business engines | PARTIAL | Sales/receipts, ageing/wallet, selected-wallet refunds and bounded XLSX import targeted integration and browser bridge tests; commercial/financial/inventory complete acceptance pending. |
| 05 | Field/mobile | PARTIAL | Signed debug APK built and tracking-core JVM checks passed. Physical-device, GPS, push and field workflow acceptance remain open. |
| 06 | Universal master | PARTIAL | Safe access rollback tested; full builders, configuration and cross-company acceptance pending. |
| 07 | PostgreSQL/infra | PARTIAL | PostgreSQL 031 rehearsal and cross-cluster restore matched 92 schema-55 tables including the opt-in tracking archive. Runtime parity, device re-enrollment at PostgreSQL cutover and public self-hosting acceptance remain open. See [V8 checklist](docs/FINAL_RELEASE_CHECKLIST.md). |
| 08 | Commercial certification | NOT ACCEPTED | Mandatory test gates and business approval remain open. |

Production approval: **FALSE**. Neither Stable nor RC. No waiver of any mandatory gate.
