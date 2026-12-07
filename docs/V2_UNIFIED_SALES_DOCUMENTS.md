# V2 Foundation 03B — Dev.9 (partial)

## Implementation
- SQLite migration 049 adds commercial document headers and linked legacy order/quotation lines. Each new document has a company-scoped number per kind. Existing records stay unchanged.
- New atomic, idempotent POST endpoints `/sales-documents/orders` and `/sales-documents/quotations` within the company API. Legacy batch APIs retain their original contracts.
- Sales and quotation screens group new documents and show one commercial record. Conversion, approval, cancellation, rescheduling, shipment and delivery act on all linked lines in a single transaction through the existing child action routes. Returns remain line-specific. Printable unified document includes all lines and the posted balance before/after issue and optional accompanying account receipt.
- Fixed per-unit discounts in minor currency units restricted to owner/accountant. Quotes retain agreed net prices upon conversion. Immediate sale can include one account-level receipt; delivery flow may record one on delivery. No receipt is attributed to individual invoices as a debt allocation.

## Evidence
- 4 new unified-document HTTP tests plus 2 existing batch tests: passed.
- 6 targeted legacy workflow tests: passed (invoice customer, returns, quotation conversion/scope, print with receipts, fulfillment).
- SQLite 48 -> 49 migration with existing company row, quick check and foreign key check: passed.
- Chromium viewport 1440 and 390: passed using local HTTP test bridge; mobile viewport saved two lines under one document. JavaScript syntax check passed.

## Remaining / release gates
- Not a full replacement of the line-level accounting data model: journals and inventory moves still reference existing order lines. Older dashboards, reports, notification queues and customer timelines may count/display those lines individually; document-level counts must be reconciled before operational acceptance.
- No carton/pack configuration, bonus units, price lists, whole-document discounts or price override policy for reps. Do not approximate bonus by a discount: return and stock semantics differ.
- The PostgreSQL migration pilot explicitly supports SQLite 47/48 only. Schema 49 is intentionally not accepted by it until mapping and rehearsal are implemented. No PostgreSQL deployment, real-device test, full regression, or production data migration was performed.
- Keep original backup. Dev.8 cannot open schema 49; use an untouched schema 48 copy to roll back.
