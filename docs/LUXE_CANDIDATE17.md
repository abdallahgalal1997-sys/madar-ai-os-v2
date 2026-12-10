# Candidate 17 — visual quality control

Base: Candidate 16 (Dev.27, SQLite schema 56). Approved raster references: `1000182823.png` (overview) and `1000182824.png` (six-screen montage). This is an implementation refinement, not a pixel-perfect sign-off.

## Screen-by-screen review

| Screen | Implemented change | Remaining reference difference |
|---|---|---|
| Executive Overview | Rebalanced navigation/content width, KPI sizes and chart area; calmer glass background; actual collections/net-sales ratio by actor. | Reference uses regional rows and other alerts. Backend currently returns actor data in this view. Typography and optical highlights differ. Ratio is not a receivables settlement rate. |
| Customer Directory | Denser desktop rows, improved header and row action target sizes, same customer preview. | Current fields and available filters differ from the mockup; no fictional credit limits or status. |
| Customer 360 | More compact mobile action grid and activity rows; preserve extra tabs, data completion cues and configured action order. | More controls than reference; exact font/material/dock parity not achieved. |
| My Day | Compact work plan, priority next-visit panel with green highlight only when a real planned/active visit exists. | No invented distance/time; role-specific dock differs from artwork. |
| Active Visit | Adjusted timer size, spacing, actions; kept location evidence separate from local timer. | GPS evidence and additional controls require more space than artwork; no physical device verification. |
| Order 360 | New responsive two-column workspace (line items and actions), total, and improved timeline styling; existing action DOM reused and restored on close. | Remains a modal, not reference full-page workspace; no simulated shipping steps for direct invoices. |

## Test evidence
- `node --check web/app.js`: pass.
- Existing `tests/browser_luxe_candidate16.py`, rich fixture enabled, real local HTTP/SQLite with browser fetch bridge: 12 scenario groups passed, exit 0. Includes two viewport groups (overview, chart keyboard/pointer drill-down, directory, profile and return dialog, order open/close), daily workspace, planned visit save/timer/resume, 8 theme/viewport/profile groups. Browser uses reduced-motion; no live frame-rate measurement. No production data or physical GPS.
- Screenshots inspected: overview, order, mobile profile/day/visit/order. All 4 themes captured on 1440/390. No claim of exhaustive 68-screen QA or visual similarity percentage.
- Backend, database schema, Android, API contracts and original archive members unchanged except `web/app.js` and `web/style.css`. No GitHub or deployment changes.

## Release status
Candidate only. Preserve original UI (`?ui=luxe` opts into LUXE), existing security checks and workflows. Exact optical matching, full-page Order 360, visual regression on all views, real Android/motion tests, PostgreSQL and deployment remain open. Do not claim 100% parity or production readiness.
