# Candidate 07 — Product & Supplier 360

Base: Candidate 06 (local archive). Visual reference and PRODUCT_BLUEPRINT remain unchanged. Enable with `/?ui=luxe`. Default UI remains available.

## Implemented
- Product 360: scoped catalog search and directory access, actual available/total/reserved stock, price/category/state/transit, inventory movement and date filters, stock count with server snapshot/revision, owner-only price/category/commercial settings. Same existing API handlers and revision rules. Inventory remains in base pieces; carton display uses existing formatting.
- Supplier 360: scoped search from already loaded procurement data, supplier directory, live balance from server statement, statement/payment/refund, purchase document creation, direct goods receipt and consolidated invoice selection for the selected supplier. Supplier context is automatically set; write actions hidden in new entity profiles for restricted write grants. Invoices and payments remain explicit confirmed form submissions. Existing backend is the source of authority.
- Shared entity workspace with glass surfaces, tab/action navigation, explicit close, responsive scroll containers and state restored after company refresh where possible. Existing legacy screens remain available; no schema, backend or native Android edits. Supplier linked purchase-order receipt/return and remaining stock workflow still use the existing operations panels, not a complete Supplier 360 migration. Existing legacy controls outside the new profiles have not received a full write-visibility audit.

## Verification (local isolated SQLite + browser via actual HTTP requests)
- `node --check web/app.js`: PASS.
- `LUXE_SCREENSHOTS=... python tests/browser_luxe_candidate07.py`: 4 PASS scenario groups (1440 and 390 each cover actual product count, price, supplier receipt, invoice, payment and purchase; restrictive accountant profile + cross-company denial; legacy route). Verify no document or active dialog horizontal overflow in tested views; no recorded JS errors. Supplier search tested after procurement data loaded, product search tested directly.
- `LUXE_RICH_FIXTURE=1 python tests/browser_luxe_candidate05.py`: 6 PASS groups covering prior reference screens, drill, order, day, visits, GPS radius check. An earlier run caught an ambiguous test selector caused by new close controls; fixed by a distinct class, then reran successfully.
- `python tests/browser_luxe_candidate06.py`: 3 PASS GPS observation scenarios (run before final supplier search/close selector change).
- `python -m unittest discover -s tests -p test_luxe_tracking_evidence.py`: 3 PASS; `PYTHONPATH=tests:. python -m unittest test_workflows.FlowTests.test_supplier_invoice_and_account_payment_post_once_and_respect_limits test_workflows.FlowTests.test_purchase_orders_support_partial_receipts_and_cancel_only_remaining_quantity`: 2 PASS.
- 18 targeted scenario groups/tests, not a full suite; no real device or production data. Browser direct loopback blocked; exact HTML/CSS/JS with preview boolean substituted, real HTTP fetch via test binding. Sample data is created by real API in throwaway fixture.

## Remaining gates
Visual parity with approved screenshots not achieved/certified. Remaining 360 entities, migration of all 68 surfaces, advanced workflow and permission coverage, verified duration persistence, Android device acceptance, and PostgreSQL migration compatibility are open. Supplier search becomes available after existing procurement load succeeds; no new index. Legacy UI forms outside the new profiles may still display controls the backend will deny. No GitHub change or production deployment. Do not replace a newer checkout blindly.
