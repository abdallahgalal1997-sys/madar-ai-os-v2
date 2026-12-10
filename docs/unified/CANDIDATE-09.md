# MADAR LUXE GLASS Candidate 09 — Finance & Purchasing / Universal 360

Base: supplied Candidate 08 archive, unmodified backend and database schema. Preview `/?ui=luxe`; original UI retained. Not merged or stable.

## Implemented
- Wallet 360: open an individual account from the finance directory; current balance and account kind; recent allocation movements scoped by source/destination; transfer out with source preselected and destination excluding self; customer receipt and pending cash handover with destination fixed to the open account. Existing server validation, idempotency and finance/collection permissions remain authoritative. Account creation remains owner-only. No independent bank balance, full wallet journal, or wallet-specific cash count is implied. Allocation list only includes the latest 100 company-wide allocation records supplied by the current API, and does not include every CASH posting.
- Purchase 360: open a grouped or legacy purchase document from existing schedule-filtered orders; supplier, status, expected date, notes, product-level received/requested progress and line quantities. Receipt (partial or complete), scheduling with revision, and cancellation of the remaining quantity of a selected line use original endpoints. Purchase document scope is retained across refresh when it is in the visible result or first all-orders page; otherwise the UI instructs the user to reopen from all orders. Supplier invoices and returns remain in existing procurement/Supplier 360 workflows. No new workflow transitions or accounting rules.
- Added two entity types to the existing LUXE 360 dialog system and scoped responsive finance/purchase styles. These are functional implementations, not pixel-perfect visual approval. Restricted users do not see new 360 write actions; legacy controls outside the new dialogs have not been comprehensively audited in this batch.

## Reused endpoints (company-scoped)
GET `/financial-wallets`, `/purchase-documents?page=&schedule=`. POST `/financial-wallets/transfers`, `/financial-wallets/receipts`, `/financial-wallets/handovers`, `/purchase-orders/{line}/receive`, `/purchase-orders/{line}/cancel`, `/purchase-documents/{id}/schedule`.

## Verification
- `node --check web/app.js`: pass.
- `python tests/browser_luxe_candidate09.py`: 4 scenario groups passed: owner at 1440px and 390px (actual receipt, transfer, handover, partial receipt, schedule change, cancel remainder; database values verified); restricted accountant at 390px (new actions absent); legacy owner view at 1440px. No captured JS page errors or document horizontal overflow. Uses actual local HTTP server with SQLite test fixture through Playwright fetch binding, not mocked API data.
- `PYTHONPATH=tests:. python -m unittest test_financial_wallets.WalletTests test_workflows.FlowTests.test_purchase_schedule_tracks_remaining_lines_through_invoice_and_payment test_workflows.FlowTests.test_purchase_document_groups_lines_and_keeps_receipt_and_cancellation_independent`: 7 passed.
- No physical Android device, PostgreSQL integration, full suite, production environment or full visual parity verification. Existing PostgreSQL migration acceptance blockers remain unresolved. Do not replace a newer GitHub baseline without reviewing differences.
