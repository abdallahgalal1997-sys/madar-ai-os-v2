# MADAR V2 Foundation 02 — 0.120.0-dev.7
Base: 0.120.0-dev.6-V2. The shared workspace and existing business engines are retained. No schema change or data migration is required.

## Delivered
- Shared customer directory for owner/accountant/rep: server-side pagination (30), scoped search by name, phone (Arabic digits supported), address and ID, filter by balances, representative (management only) and missing contact data. Financial totals use the existing non-netted receivables calculations, constrained by the search/contact/rep filters but independent of balance filter.
- Compact responsive rows: name, rep, phone, address, missing phone/address, balance, last receipt/visit, next collection follow-up. Collapsible filters and owner-only create action moved from settings to directory.
- Customer workspace: native dialog, full-screen mobile; compact summary and separate overview, sales, account, follow-ups/visits and receipt tabs. Existing profile, contact revision, tracking sites (owner only), statement date filters and print, refund policy, account-based receipt and follow-up endpoints remain intact. Direct order/quotation links preselect the client in existing forms; telephone links only for valid stored numbers.
- Follow-up create/complete/reschedule uses existing scoped API and manual/automatic policy; recent history retains existing feed limit. Profile selection and tab restored after successful mutations. No role expansion or bypass.

## Validation
- Node syntax check; 3 tracking JS tests passed.
- SQLite HTTP workflow tests: 3 receivables (includes one new directory filter/scope test), 2 profile, 3 followup and 5 statement tests passed. The new test covers Arabic digit phone search, address, completeness and rep isolation.
- Four Chromium scenarios: owner desktop 1440, owner mobile 390, rep mobile 390 and accountant mobile 390; directory counts/role scope, Arabic phone search, profile, statement/sales/follow-up views, preselected quote route; owner mobile receipt saved via actual HTTP API and new balance verified. No horizontal page/profile overflow in tested viewports. Uses seeded synthetic SQLite data and a test-only fetch/sessionStorage/randomUUID bridge because browser environment cannot navigate to the local HTTP origin; not a real device/browser network acceptance test. No live customer data used.

## Remaining
- Real Android/Termux and complete regression, PostgreSQL, performance at production scale, and keyboard/screen-reader acceptance not verified. Existing APIs still perform full workspace refresh after writes.
- No direct visit registration from profile yet; visit history shown, existing fieldwork screen retained. No new region hierarchy, inactive/reorder segmentation, customer merge/import, custom customer fields, or multi-item order engine in this release. No deployment or migration of Fares live data. Keep previous version and DB backup. 
