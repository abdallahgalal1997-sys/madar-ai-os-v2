# Candidate 33 — Operational Customer 360

Base: Candidate 32. Screen 05/20. Existing legacy mode remains unchanged in presentation.

- The Customer 360 dialog now shows current balance, most recent posted sale line and receipt, customer contact and dynamic priority actions. The sale metric is explicitly a posted movement, not a grouped invoice total. Four primary tabs: activity, account, orders, followups/visits. Contact editing, pricing tier and owner tracking sites remain available in optional data details; permissions retained. Credit refunds remain available in the account view when the existing rules allow them.
- Account presents every ledger entry supplied by the server, newest posting sequence first, signed debit/credit amounts and the balance after each movement. Period filtering, print and the original detailed debit/credit table are retained. Activity shows the latest 12 entries/visits available, rather than claiming to be full history.
- Saved unified sales documents from the role-scoped company payload open the C26 invoice popup directly from posted invoice entries and the orders tab. Older single-line records retain their existing print links; mixed-status groups are not labeled as posted invoices. The original recent order/quote lists remain in expandable details. The profile endpoint still returns the most recent five original orders, quotes, visits and followups; no new pagination or schema added. Unified docs shown are those available in the existing company payload.
- No write endpoints, accounting rules, database schema or Android source modified.

## Acceptance

- `node --check web/app.js` passed.
- `tests/browser_luxe_candidate33.py`: 3/3 live HTTP/SQLite role scenarios, owner desktop, accountant mobile and rep mobile. Validated balance and last posted sale against server, all account rows, opening saved unified invoice from ledger, net amount, retained profile after close, 4 tabs, owner-only tracking editor availability, preselected receipt and exact 123-cent balance decrease after real write. Re-run after final mobile CSS changes passed.
- `tests/browser_luxe_candidate33_replay.py`: 3/3 offline scenarios with tab navigation and blocked writes. V33 preview preserves V32's role-scoped captured dataset; it contains no unified sales documents. Saved unified invoice popup is demonstrated in live-test screenshots, not in this offline fixture. Uncaptured queries remain unavailable.
- No full-system regression, custom restricted-role acceptance, large-volume ledger, period-specific acceptance, GPS write tests, PostgreSQL, Android/device tests or deployment performed in this candidate. No GitHub mutation.
