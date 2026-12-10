# Candidate 25 — Universal Product Tree

Baseline: Candidate 24. Scope: LUXE frontend only; backend and legacy UI preserved. The shared `luxeProductTree` reads the actual caller-scoped product records and categories, with cross-category normalized search by name, identifier and optional code/SKU, category counts, breadcrumb, 30-item paging, and existing selection rules. Category schema is flat (category → product); pack size is a commercial unit, not a fabricated variant or nested category. Search is not a form submission. Sales displays current customer-tier unit and carton prices; discounts, bonuses, stock validation and save handlers are unchanged. `luxeProductField` adapts the existing native form control (including its change handlers and FormData) to the shared tree in purchases, supplier receipt, single and batch stock transfers, including return-to-warehouse. Stock balances add direct navigation to the existing count flow for writable inventory profiles. Sale/supplier returns tied to invoices/receipts remain bounded by the original lines; no generic unrestricted return picker was introduced. Full invoice summary and dynamic customer actions are later stages.

## Evidence
- C24 regression 13 groups passed (before final cosmetic folder wrap, keyboard guard, and count shortcut permission guard).
- C25 six groups passed with real isolated SQLite API: three roles' categorized searches, carton quantity, cart and actual quote writes; owner real purchase document; transfer selection/carton calculation; count navigation. Transfer and count posting not retested in C25. Tests use Chromium desktop/mobile viewport, not physical handset.
- Offline read-only replay: three role popup groups passed; snapshot 112 successful GET responses from synthetic categorized API fixture. Not all endpoints captured; offline preview cannot save.
- No schema migration, GitHub push, deployment, Android or PostgreSQL runtime validation.

Reproduce with `python tests/browser_luxe_candidate25.py`; preview capture `python tools/export_luxe_product_preview.py /tmp/snapshot.json` and `python tools/build_luxe_audit_preview.py /tmp/snapshot.json /tmp MADAR-LUXE-GLASS-INTERACTIVE-V25.html`.
