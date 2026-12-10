# V2 Foundation 03 — partial delivery, 0.120.0-dev.8
Base: 0.120.0-dev.7-V2. Existing single-product sales contracts, permissions, quote conversion, order workflow, accounting, stock and returns are retained. No schema change.

## Delivered
- Shared responsive order/quotation composer: customer search, category filter, product name/ID search, multiple selected products (1–30), integer quantities, existing unit prices, stock source/availability (not disclosed for rep main stock), optional delivery/expiry date, live total and explicit confirmation dialog.
- Two authenticated idempotent batch endpoints use existing SQLite command transaction. Each product generates a separate document. The transaction is atomic, rejects duplicate products and changed prices, and preserves customer/tenant scope; existing approval/fulfillment policy applies per order. No artificial consolidated invoice or accounting record.
- Compact responsive sales/quotation records with expandable details and existing operational actions, product search on order history, quotation search/status filters. Existing direct order/quote endpoints and customer profile routes retained.

## Validation
- Two new HTTP tests: atomic stock/account rollback when second line fails; successful two-line stock and balance reconciliation, retry idempotency; quote price conflict, duplicate lines, representative scope, quote conversion. Four existing HTTP regression tests (workflow, invoice date/scope, return, quotation conversion). All six pass. Node syntax check and existing three tracking JS tests pass.
- Two Chromium owner order composer scenarios at 1440 and 390 CSS pixels: selection, quantity, review; mobile saves two documents against SQLite via actual HTTP API and verifies document count; no page horizontal overflow at tested widths. Browser uses an isolated test-only fetch/sessionStorage/UUID bridge because local URL navigation was blocked. Synthetic data only. No real Android test, full regression, PostgreSQL batch parity or live deployment.

## Remaining / critical distinction
- True multi-line invoice/quotation (one number, header and lines, atomic lifecycle, consolidated print, stock reservations, return allocations, migration and reporting) is NOT implemented. Batch is an intermediate compatibility feature, and UI explicitly displays that separate documents will be created. Do not use it as a substitute where a single invoice is required.
- Cartons/pieces and conversion factors, bonuses, discounts, price lists, direct-sale accompanying payment, account balance preview, and persistent offline drafts are not implemented by this change. Existing independent account receipt preserved. No new product SKU field; search uses name and internal identifier. Product search list displays first 60 matches. Old data unaffected, not deployed.
