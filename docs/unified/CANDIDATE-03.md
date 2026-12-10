# Candidate 03 — typography, optical materials and interactions

Base: Candidate 02. Opt in at `/?ui=luxe`; no backend or schema changes and no GitHub push. Approved reference images are preserved in `design-reference/`. This is not a pixel-identical implementation and is not visually approved.

- Noto Sans Arabic UI system font with fallbacks and Latin-digit currency formatting in LUXE only. Serif display numerals, clearer typographic hierarchy, compact desktop title and period controls.
- Layered reflective gradients, real CSS backdrop filters, active states and a floating mobile dock; light/dark theme contracts preserved. No font assets bundled.
- Executive chart uses actual cumulative sales/collections over the selected period and labels them as cumulative. Detailed BI chart remains daily. Crosshair, tooltip, pointer/keyboard selection and click/Enter drill to original daily records. Smooth interpolants do not generate transactions.
- Comparison card shows the actual current and previous period; absent baseline is not invented.
- Directory master/detail preview with existing profile, collection and statement actions, compact desktop record list, mobile profile and tab refinements. Authorization remains on the server.
- CSS transitions and pressed states respect reduced motion. No claim of measured animation frame rate or native Android testing.

## Verification
`node --check web/app.js`; `python tests/browser_luxe_candidate03.py`. Rich visual fixture: `LUXE_RICH_FIXTURE=1 LUXE_SCREENSHOTS=... python tests/browser_luxe_candidate03.py`. The latter uses a throwaway SQLite DB, creates synthetic customers and transactions via the real HTTP API, shifts journal dates only inside that test DB, and configures a target to demonstrate populated visuals. No fixture data in application ZIP/database. Browser scripts use Chromium and real HTTP forwarding; screenshots are not generated mockups.

## Remaining gaps
Reference is an illustrative image, not editable Figma specifications or exact font/assets; this implementation is not a 100% match. Sidebar link inventory differs with currently available permissions and pages; regional BI dimension is not implemented, so actor breakdown is retained. Active Visit, native mobile navigation inside dialogs, universal 360, complete 68-interface migration, and all-theme/real-device visual revalidation remain pending. PostgreSQL release blockers from Candidate 02 remain. Do not deploy as stable.
