# Candidate 04 — reference-led reconstruction

Base: Candidate 03. Enable at `/?ui=luxe`. The two approved images remain the visual source of truth, not editable Figma specifications. No changes to backend, Android, schema, production data or GitHub. The existing routes remain available. Only `web/app.js` and `web/style.css` changed among the previous package files.

## Implementation
- Reconstructed KPI markup: distinct icon tile, financial numeral and currency typography, real previous-period comparison, chart axis and date intervals, optical glass materials. Quick reports use existing BI filters and drill-through.
- Customer directory: top-level search and balance filters, advanced filters, collapsible balances summary, new customer/import controls, master/detail list. All retain existing API operations.
- Customer 360: real account entries and visits rendered as a chronological activity feed, with contact data kept in a separate tab. Order, collection, return, statement, follow-up and quotation shortcuts are conditional on available actions and permissions. Return form uses invoiced orders, subtracts already committed quantities and posts to the existing order-return endpoint; the server remains authoritative. Mobile dialog includes a working floating dock. No fake action or state.
- Motion includes tab and KPI content entry, active states, hover, chart pointer/keyboard interactions and reduced-motion support. No native device performance claim.

## Verification
`node --check web/app.js` and rich fixture test `LUXE_RICH_FIXTURE=1 LUXE_SCREENSHOTS=... python tests/browser_luxe_candidate04.py`. Rich fixture is isolated SQLite through real HTTP; no synthetic transactions included in packaged data. Test verifies activity, return form availability (not submitting the return), mobile dock, chart drill, directory, profile, order and My Day. Screenshots are actual rendered browser output.

## Open design and release gates
Not a 100% pixel-perfect reconstruction, not final design approval. Different real data, font metrics, reflective material details and some navigation controls remain. Active Visit, full native Android interaction, all 68 interfaces, universal 360 and complete backend integration remain pending. PostgreSQL known release blockers remain. Do not treat as production-ready. Compare reference and implementation at the same viewport before approving a future release. Never silently insert missing data or bypass backend authorization to match a visual mockup.

Final regression: 24 role/theme/viewport combinations plus live receipt, legacy route, restricted write and tenant denial checks passed (27 PASS lines). Rich candidate checks: 3 PASS lines.
