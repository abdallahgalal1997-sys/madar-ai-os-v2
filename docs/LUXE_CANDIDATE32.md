# Candidate 32 — Operational Customer Directory

Base: Candidate 31. Screen 04/20. LUXE only; original directory remains accessible in legacy UI.

- Three server-computed metrics: total clients within search/filter scope, purchase activity within configured time window, positive balances.
- Server-paginated search and address-text filter, balance, representative, contact completeness, purchase activity, due visit and open order. Address is a single stored field, not a normalized province/city/district hierarchy.
- Direct contextual row actions reuse the existing priority and operation engines. Owner creation/import and permitted contact editing are retained. Visit start is representative-only per existing policy.
- The SQLite receivables read endpoint adds opt-in operational metadata (operational=1), address and focus filters. No financial posting, schema or migration changes. Older response structure is preserved.
- Offline preview reuses complete role-scoped captured V31 fixture rows, derives operational fields from captured orders and followups, filters locally and prevents writes. Its date boundary for purchase activity is day-level, not the live endpoint's timestamp precision. Other uncaptured endpoints remain unavailable.

## Evidence

- Node syntax check passed.
- Existing receivables tests: 3/3 passed (balance reconciliation, representative/tenant scope, search/contact filters).
- New live HTTP/SQLite browser suites: 3/3 role scenarios (owner desktop, accountant mobile, representative mobile). Compared API totals, verified scope, address/phone and focus filters, opened profile and submitted real receipts with exact 123-cent balance decrease; representative opened visit.
- Offline replay: 3/3 role scenarios including search, focus filtering, and blocked receipt writes.
- No PostgreSQL, Android, physical GPS, full-system regression, multi-page volume or custom-role acceptance in this candidate. No deployment or repository change.
