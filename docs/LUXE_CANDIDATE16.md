# Candidate 16 — Premium Experience Foundation

Base: Candidate 15, core version dev.27, SQLite schema 56 unchanged. This candidate is a shared presentation layer over the existing LUXE UI, not a full rewrite or a stable release.

## Implementation
- Four theme-specific material tokens for layered panels, active navigation, form buttons and glass actions. Scoped to LUXE; legacy/default interface is retained. Screen controls, table hierarchy, focus indicators, numeric typography and mobile dock use shared styling. Fonts are local/system fallbacks (no embedded font assets).
- Graphite background/hero reflectance refined toward approved reference. Chart vertical guides, thin curves and tooltip materials retain the original chart data, keyboard/pointer selection and drill-down.
- Shared transitions (120ms controls, 220ms standard, 280ms dialog, 350ms chart); reduced-motion CSS explicitly disables animations/transitions. Browser tests run with reduced motion. No device smoothness/frame-rate measurement.
- No backend, Android, database, or API contract changes. All previous source archive members preserved except `web/style.css`, `web/app.js`.

## Verification
- JavaScript syntax check passed.
- 12 scenario groups: two six-screen/overview and drill-down groups, daily workspace, planned visit actual save/timer/resume, 8 theme/viewport/profile checks. Actual HTTP/SQLite fixture through browser fetch bridge. Rich fixture creates real transactions and changes historical dates in throwaway DB only. No production data.
- 3 existing notification browser scenarios and 4 existing action browser scenarios passed, including actual receipts and server permission denial, legacy UI preserved. See evidence log.
- An initial older C05 script passed four groups then failed on an ambiguous locator after later action-engine additions; the dedicated C16 matrix does not test the older manual GPS scenario. No assertion of full regression coverage.
- Tested at 1440 and 390 CSS pixels. Four themes captured. Reference is raster artwork, not an editable design source; visual parity not accepted, content/labels/fixtures differ. Remaining: per-screen layout review, full 68-view QA, motion performance, Android, PostgreSQL, and deployment. No GitHub changes.
