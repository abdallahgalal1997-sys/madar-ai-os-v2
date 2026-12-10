# Candidate 44 — Integrated Acceptance

**Status: local SQLite operational acceptance / production BLOCKED.** Base Candidate 43, SQLite schema 57, underlying application version 0.120.0-dev.27. This is an acceptance candidate, not a production release. No runtime business logic, migrations, Android source or CSS was changed. Existing Luxe preview remains opt-in via `/?ui=luxe`; original `/` layout retained. No default route change or redesign without visual approval.

## Changes
- Replace the invalid v54 downgrade fixture with a genuine v54 migration-built database, post a real receipt, upgrade to the current schema, check integrity, original receipt, journal and balances, then reopen idempotently.
- Correct stale backup inventory expectations for schema 57 (95 tables, 93 compared after excluding credentials). Check the two automation tables. Use Cairo's business date in the finance followup fixture rather than the host date.
- Scope V35/V36 browser selectors to the appropriate workspace: inventory reuses their styling classes. These were test selector collisions, not demonstrated production workflow defects.
- Add a cross-center API regression for prospect → customer → approved sale → idempotent receipt → cash handover → return → daily closing/BI, including cross-tenant denial and SQLite integrity.
- Add a four-theme, two-viewport, three-role browser matrix over authorized top-level workspace routes. The bridge loads the actual HTML/CSS/JS and forwards fetches to real local HTTP/SQLite; it substitutes the preview selector, not API responses. Notification count decoration is removed from search label matching.

## Evidence
- Candidate 33–43 archive manifest comparison: no file paths deleted across ten transitions. This verifies file retention, not full semantic feature parity.
- Full distinct-ID Python regression: 450 cases (209 passed, 45 assertion failures, 37 errors, 159 skipped). This includes 11 import-error pseudo-cases. Two non-PG assertion failures were fixed and passed on targeted rerun; new integration test passed separately. Combined post-retest disposition: 451 unique cases, 212 passed, 43 failed, 37 errors, 159 skipped. Not a clean full run. All remaining failures/errors are PostgreSQL-related. Skips are 158 PostgreSQL configuration and one optional Push dependency.
- Root blockers: 69 PostgreSQL schema-compatibility failures/errors (pilot only accepts SQLite schema 47/48); 11 import errors (`psycopg` absent). No live PostgreSQL DSNs configured. Do not weaken schema guards or claim schema 57 is safe for the old pilot.
- JavaScript: 6/6 Node tests; app.js and sw.js syntax passed. Python compilation passed.
- All 10 V34–V43 browser replay scripts completed successfully on the final runtime; V35/V36 rerun after test scoping fixes. 40 printed PASS lines (scenario/group counts, not separate unit tests).
- Matrix: 24/24 role × theme × viewport combinations; 248 successful authorized top-level workspace visits, no captured JS exceptions or page-level horizontal overflow on tested fixtures. Master covered by V43 replay. Nested pages and every action are not exhaustively covered. No certified accessibility or performance load audit.
- Integrated fixture: invoice 9,500 minor units, return 4,750, net sale 4,750, receipt 6,000, handover 4,000, rep cash 2,000, customer credit 1,250, remaining stock 29 of 30 units. Idempotent receipt verified; another tenant denied access.
- Evidence files in `docs/unified/evidence/v44/`. Screenshots generated externally from seeded test data.

## Run
`python -m unittest discover -s tests -v` (duplicates imported tests; full run remains blocked by PG).
`PYTHONPATH=.:tests python -m unittest test_integrated_acceptance_v44 -v`
`node --test tests/*.cjs`
`LUXE_SCREENSHOTS=/tmp/luxe44 python tests/browser_luxe_candidate44.py` (requires Playwright and Chromium; CHROMIUM can override executable).

## Release gates still open
- PostgreSQL runtime/migration parity for schema 57, dependencies and isolated real PG, no cutover.
- Native APK build, real Android device/GPS and background notifications, production HTTPS/restore and load/security/accessibility testing.
- Complete per-action and nested-screen verification, user visual signoff, missing road map/navigation, automated customer reassignment, formal daily close lock, pre-conversion quote engine, and exact cost-based profitability remain outside this candidate. No automatic forced cash/stock reset or new operational policies.
- No GitHub change, production deployment, or actual customer data migration. Do not label this build stable for commercial rollout.
