# Candidate 18 — full-page Order 360 and glass refinement

Base: Candidate 17. Approved references: 1000182823.png and 1000182824.png. This is a candidate, not a 100% visual sign-off.

## Implementation
- Order 360 is an inline workspace under the existing sales navigation, not a modal. Other sales panels are temporarily hidden, not removed. Closing restores the original action DOM, filter state, scroll and focus; section navigation closes the detail. Opening a selected order uses the exact ID rather than the first search match.
- The original authorization-bound controls, forms, order history API, and document links are reused. The original API still authorizes every write. Order history is displayed separately and loaded on open. The page includes actual customer, order/invoice date, expected delivery, status, line totals and recorded workflow. Direct invoices do not invent shipping steps.
- When a write succeeds and the order remains open, refresh restores that order by ID. The receipt link intentionally exits detail, selects the customer and focuses the existing collection form. No new financial rules or database changes.
- Refined graphite glass panel gradients, nav surfaces and order title/layout. Other themes retain their original palettes. Mobile stacks detail panes and retains app navigation. Motion respects reduced-motion.
- Previous order browser scripts updated for the intentional change from modal to inline page; assertions still require opening and closing the order. Candidate 18 expands regression coverage.

## Verification
`node --check web/app.js`: PASS.
`LUXE_RICH_FIXTURE=1 LUXE_SCREENSHOTS=... python tests/browser_luxe_candidate18.py`: exit 0, 14 scenario groups passed (see compact evidence). Real local HTTP API via browser fetch bridge and isolated SQLite. Includes desktop/mobile order approval persisted to server, exact ID restored after refresh, event history loaded, receipt navigation, return and switching sections, overview/chart drill-down, customer directory/profile/return dialog, planned visit persistence, and eight theme/viewport groups. Older browser scripts updated but not independently rerun. Test browser used reduced-motion; native motion/frame rate and real Android/GPS are unverified. No production data.

## Remaining visual gaps
The approved images are raster mockups, not editable component specs. Current typeface, optical highlights, line item columns, action composition and density still differ from the reference. Existing data is displayed truthfully; do not invent per-unit price, regional figures, or workflow stages. The six-screen review is not a full 68-interface audit. PostgreSQL compatibility, native Android, production deployment and full visual acceptance remain outstanding. No backend, schema, Android or GitHub changes.
