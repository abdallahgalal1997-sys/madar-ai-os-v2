# Candidate 12 — Unified Action Engine

Base: `MADAR-UNIFIED-OS-LUXE-GLASS-CANDIDATE-11.zip`. Isolated local preview via `/?ui=luxe`. No database, backend, Android, deployment or GitHub changes.

## Scope
- Shared action descriptors (stable ID, title, icon, allowed condition, existing callback), common button renderer and ordered action surfaces. Integrated with Customer 360, the shared six-entity workspace (product, supplier, employee, territory, wallet, purchase), and contextual active visit shortcuts. Order 360 retains its existing phase-specific forms; not every legacy button is migrated.
- Global action palette on company workspace with search and state/role/module-based visibility. Opens existing sales/collection/quote/visit/follow-up/expense/handover/approval and directory entry points, when available. Global actions that need a record or amount open its existing selection/form; they do not bypass required data, review or confirmation.
- Personal action order (move earlier/later, reset) for global, customer and six-entity surfaces. Local browser storage keyed to account and company, with context/role scope where defined; no financial data stored. Not synced across devices or an admin role-level action policy. Preferences can never add missing or unavailable descriptors. No new write endpoint or privilege grant. Server-side checks remain authoritative even if an already-rendered UI is stale. Existing role-group customization remains in Control Studio.
- Responsive action palette and compact glass rows; no pixel-perfect certification. Legacy route preserved.

## Verification
- `node --check web/app.js`: passed.
- `python tests/browser_luxe_candidate12.py`: 4 scenario groups passed (owner 1440 and 390: search, reorder, reopen, customer context, real receipt POST and persisted ledger, restricted rep: unavailable sale/visit hidden, allowed collection remains, direct sale rejected 403, legacy preview off). No recorded JavaScript page errors or document overflow in tested scenarios. Graphite is the tested new palette theme; legacy classic also checked.
- `python tests/browser_luxe_candidate07.py`: 4 regression scenario groups passed (product and supplier flows on both widths, restricted actions/tenant rejection, legacy preserved).
- `python -m unittest discover -s tests -p 'test_master*.py'`: 8 passed; `python -m unittest discover -s tests -p 'test_restricted_views.py'`: 6 passed.
- Browser harness loads real HTML/CSS/JS with preview flag replaced, bridges fetch to real local HTTP server and temporary SQLite, and uses test storage to exercise ordering. Actual hardware, full browser routing, cross-device sync, and complete endpoint matrix not tested. Screenshots contain synthetic test data.

## Remaining
Admin-configured per-action policies/order need a versioned backend contract with tests. Order 360 and other legacy controls still need migration and a full permission/endpoint audit. Full visual migration and approval, PostgreSQL compatibility, Android device tests, service worker and production acceptance remain open. Compare against newer GitHub source before integrating. Do not claim stable or overwrite a newer release.
