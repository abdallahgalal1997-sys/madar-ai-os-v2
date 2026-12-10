# MADAR LUXE GLASS — Candidate 19

Base: Candidate 18. Approved raster references: 1000182823.png and 1000182824.png.

## Changes
- Reconstructed the LUXE optical SVG icon family (13 named glyphs), brand lockup and account chip using actual authenticated email, with no fabricated avatar/name.
- Action buttons use explicit icon/label structure without altering registered actions or permissions. Refined champagne materials, glass surfaces, numeric hierarchy, action feedback and mobile dock. Legacy action icon mapping is retained.
- Customer balance uses a separate numeric value and currency label, still derived from the existing API. No financial calculation changes.
- Customer tabs use cancellable 180 ms Web Animations; reduced-motion preference bypasses these animations. Existing motion rules remain. No font files bundled; fonts are system fallbacks.

## Verification
- `node --check web/app.js`: PASS.
- Candidate 18 browser regression: 14/14 scenario groups, exit 0. Includes actual order approval, data refresh, chart drill-down, customer/return navigation, planned visit persistence and four themes on both viewport sizes.
- Candidate 19 browser test: 5/5 groups, exit 0. Checks optical components, actual account identity, numeric balance rendering, 44px action height, active 180ms animation with motion enabled and absence with reduced motion, and legacy header preservation.
- Browser tests use local HTTP API with isolated SQLite and 1440/390 CSS-pixel viewports; direct device performance and physical GPS not tested. Tests are selective, not full regression coverage.

## Remaining
Reference-image visual parity is not complete. Exact typeface and highlights, dashboard information density, and full-screen visual audit of remaining interfaces need further work. No backend, schema, Android, PostgreSQL, deployment or GitHub changes. Not a production release.
