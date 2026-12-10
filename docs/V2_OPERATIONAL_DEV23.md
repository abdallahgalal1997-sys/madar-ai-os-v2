# MADAR V2 Dev.23 — Operational Completeness (partial)

Base: 0.120.0-dev.22, SQLite schema 55 unchanged.

## Implemented
- Customer directory activity filter: all, recent purchases, inactive (has historical purchase before cutoff), never invoiced. Days 1–365 via API; UI presets 30/60/90/180. Last purchase is the last posted invoice journal timestamp, using rolling UTC days; returns do not erase historical purchase activity. Existing balance/search/contact/rep filters and scopes remain in force.
- Atomic owner-only new-customer batch import. Copy tab-separated rows from Excel (name, phone, address; no header); preview locally, then submit at most 20 rows, with a single optional rep assignment. Server validates required fields, normalized phones, normalized exact names, duplicates, membership and idempotency. No auto-merges or modification of existing customers. Existing HTTP 16 KiB request limit applies.
- Atomic stock transfer batch (up to 30 distinct products), with unit conversion in UI. Reuses existing transfer records and approval/receive lifecycle. Not a unified transfer document: each product has independent transfer ID and review/receive actions; pending approval does not reserve stock. All records are created together or none are created. Audit event lists the IDs; retry uses existing command idempotency. Rep may request return only for own custody.

## Evidence
- `PYTHONPATH=.:tests python -m unittest test_operational_v2 test_workflows.FlowTests.test_receivables_reconcile_customer_balances_without_netting test_workflows.FlowTests.test_receivables_enforces_rep_and_company_scope_and_filters test_workflows.FlowTests.test_receivables_directory_search_and_contact_filter_are_scoped test_financial_wallets.WalletTests -q` — 12 tests passed, including validation, replay, scope and finance regression.
- `node --check web/app.js` passed.
- `python tests/browser_operational_v2.py` — assertions passed at 1440 and 390 px, including purchase filter, batch transfer UI and mobile import. Chromium used local API proxy; UTF-8 request encoding fixed in test proxy. A Playwright TargetClosedError was logged during teardown after both PASS markers (pending async fetch); not a verified clean browser teardown.
- Screenshots use synthetic test data.

## Remaining
True multi-warehouse model, persistent unified transfer document and grouped receipt/approval, full warehouse counts and damaged inventory, independent zero-value bonus invoices, flexible reorder recommendations, reassignment of existing customers, bulk file upload/import with mapping/error report, and all previously recorded financial gaps. No production deployment, PostgreSQL validation, real Android testing or complete regression. Back up DB before use.
