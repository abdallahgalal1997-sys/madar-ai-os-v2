# MADAR V2 Foundation 04 — Dev.11

Base: 0.120.0-dev.10-V2. No schema migration; SQLite 50. Existing write APIs and authorization are unchanged.

## Implemented
- Location balances for main stock and each representative's custody, using `stock_custody.positions` and `transit`. Four summary indicators: on-hand, available (on-hand minus reserved), reserved (already included in on-hand), and dispatched/not yet received (separate from on-hand). Main transit is outbound; rep transit is inbound. Do not add the same shipments across locations.
- Search by product name/identifier, filter by presence, reservations, transit or zero availability. Responsive balance rows with existing movement ledger and count actions. Main counts use the existing main count route. Count actions retain existing movement-revision/owner review protections.
- Transfer tab, compact transfer records and existing details (approval, receipt/recovery, scheduling and incident reporting); quantity input can convert current carton size into base pieces. Historical transfer quantities remain stored in pieces; carton display uses current packing and is not a historical packaging snapshot. Ambiguous duplicate product names fall back to pieces in transfer details.
- Pending custody count review tab for non-reps; opening a record switches to its stock location. Selected stock location and tab remain during refresh. Company-wide damaged value is cumulative unsellable received returns, not a standalone damaged warehouse balance.
- Catalog creation/settings collapsed; compact catalog presentation; existing cost valuation panel retained. A separate preparation/shipping queue uses grouped sales documents where applicable and the existing ready/ship endpoints. Only owner can perform ready/ship; accountant can read; delivery remains in sales. No new roles.

## Verification
- Targeted SQLite regressions (10): custody issue/sale/return, custody count scope, partial dispatch, main count review, damaged returns, commercial carton/bonus/discount/receipt/returns, fulfillment, custody count movement conflict, dispatch loss incident, inventory ledger.
- Chromium browser test via injected same-origin API transport to a temporary local SQLite HTTP test server; not real Android/browser deployment. Tests use synthetic data. Tested stock search and location visibility, transfer cards, matched main count, carton transfer, partial receipt, preparation and shipment, no document horizontal overflow. See `tests/browser_inventory_v2.py` (optional, requires Playwright and Chromium).

## Remaining gates
- No independent multi-warehouse hierarchy, multi-line stock transfer document, stock ageing/lot/expiry/reorder alerts, per-location damaged-stock ledger, whole-warehouse count session or expanded warehouse role. Existing single-product transfer and per-product count engines retained. Transfers are converted at the displayed current carton size; no server-side pack revision check was introduced. No PostgreSQL or native device validation; no full regression run. No changes to live Fares or production data. Catalog and valuation still use parts of existing panels. Not a release-ready system.
