# MADAR V2 Dev.24 — Shared design refinement

## Scope
Based on Dev.23. This is a frontend refinement, not an operational feature-completeness release. SQLite schema 55 and backend permission and financial rules are unchanged.

- Shared spacing, radii, focus indicators, metric hierarchy, tab density, table spacing, and responsive navigation rules in web/style.css. Existing theme and tenant accent variables remain active.
- CRM search and filters precede metrics, and the owner-only create/import controls share a compact grid. Expanded forms span the grid. Existing actions and permission checks are preserved.
- Dark metric cards use raised theme surfaces; the first daily action is visually emphasized. Mobile controls and text inputs have larger targets; checkboxes remain independently sized.
- No new external fonts or dependencies. No changes to print-specific views.

## Evidence
- `node --check web/app.js` passed.
- `PYTHONPATH=.:tests python -m unittest test_operational_v2 test_financial_wallets test_master_workspace test_universal_config test_integration_v2 test_workflows.FlowTests.test_appearance_remembers_both_themes_per_account test_workflows.FlowTests.test_appearance_rejects_invalid_or_stale_updates`: 20 tests passed.
- `tests/test_field_progress.cjs` and `tests/test_tracking_dashboard.cjs` passed.
- `tests/browser_design_v2.py`: 12 role/viewport/theme combinations passed. Owner: 1440, 390 and 320 px; rep and accountant: 390 px. Four theme variants tested on owner mobile. Main workspaces opened with no page-level horizontal overflow or uncaught JS errors in these combinations. The browser test uses the existing local HTTP bridge, test data and directly sets theme attributes for coverage; persistence is tested separately by Python tests.
- `tests/browser_operational_v2.py`: two functional scenarios passed at 1440 and 390 px, including CRM filtering and multi-product transfer; mobile paste import verified. The bridge reported asynchronous teardown warnings after the assertions. This test was run before final minor visual adjustments.

## Remaining
Design refinements are not a full screen-by-screen acceptance review. Desktop/mobile master and every secondary dialog, report and form need visual acceptance; no real Android or PostgreSQL testing, full regression or production deployment was performed. Dev.23 operational gaps and Dev.20 integration findings remain open. In particular, PostgreSQL migration compatibility must be solved and verified before production deployment. Do not deploy to the live Fares instance without backup and staging acceptance.
