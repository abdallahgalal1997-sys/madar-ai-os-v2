# Candidate 23 — Operational First: screen 01

Baseline: Candidate 22 ZIP. Scope: executive overview only, plus its directly linked order filter and preview builder. No backend/schema changes. Existing management-day content retained behind a collapsed disclosure; rep day untouched. Remaining 19 screens are not redesigned in this candidate.

- Default period: this month. Net sales and collections use BI current/previous data; chart daily/cumulative, with drill-through. Net profit is deliberately unavailable: BI reference margin is not verified net accounting profit. The profit tile links to period analysis, not a claimed profit statement.
- Sales target, visits and converted prospects use the existing weekly field-performance API (current week); order workload and pending approvals use current workspace records, not the selected financial period. Weekly values are labelled. Order workload counts existing unified order-list records; mixed documents can appear as separate rows. The new active filter includes all open stages and clears old filters.
- Alerts omit zero counts, display unavailable counts as dashes, and link to the relevant decision category. Team summary shows up to three actor groups ranked by net sales; details preserve period. Field metrics open the existing relevant tab, not a new report. The region-level comparison itself is not implemented here.
- The previously visible daily dashboard is collapsed by default; all its actions remain available.

Validation: `tests/browser_luxe_operational_dashboard.py` (five owner/accountant desktop/mobile/theme combinations plus one rep check), using real local HTTP API and isolated SQLite fixtures. Verified values, four periods, chart interaction, receipt drill, field/growth/current-order/target/approval navigation, daily disclosure, and layout. Replay smoke tested on owner desktop/mobile, accountant mobile, rep mobile. No full regression or device/PG test; visual identity maintained but no claim of pixel-perfect acceptance.

Offline preview uses Candidate 22 captured test responses. The preview builder now supports first unfiltered BI page replay and derives filtered details only where the captured base list is complete and grouping can be mapped safely; otherwise reports unavailable. It is read-only and does not access production data. Not all detail filters are captured.
