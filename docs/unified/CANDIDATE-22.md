# Candidate 22 — Final Experience Audit (local, not stable)

Baseline: Candidate 21. Changes: command search of existing section headings and operational tabs, explicit Escape/cancel close and focus restoration, sidebar filter restoration after mobile drawer close. Existing handlers and permissions remain authoritative. No new endpoints, no schema changes, no GitHub or production changes.

Audit: 68 blueprint rows mapped to concrete source function/line evidence. 19 dedicated surfaces, 40 embedded screens, 9 partial coverage. These are structural classifications, NOT an acceptance score. Remaining gaps and planned content/actions are in SCREEN_AUDIT_V22.csv and JSON. All visual acceptance remains open.

Verification: node syntax check passed. 158 read-only replay navigation checks passed: 64 workspace, 88 tab, 6 Escape. Owner/accountant/rep at 1440 and 390 widths. Earlier mobile harness read hidden menu labels using inner_text (empty); corrected to text_content. Results combined from corrected desktop and mobile/rep runs; no actual browser hardware/performance check. Live fixture export captured 123 successful GET responses; 3 ambiguous customer-profile searches skipped. Snapshot has finite query coverage and no business writes. Previous write/security evidence retained, not rerun in this batch. Full 68-screen functional and visual acceptance, Master Control in replay, PostgreSQL, native Android remain open.

Reproduce locally with temporary test database:
`python tools/export_luxe_audit.py /tmp/luxe-audit-snapshot.json`
`python tools/build_luxe_audit_preview.py /tmp/luxe-audit-snapshot.json /tmp/luxe-audit-preview`
`LUXE_PREVIEW_HTML=/tmp/luxe-audit-preview/MADAR-LUXE-GLASS-INTERACTIVE-V22.html python tests/browser_luxe_candidate22_replay.py`

The supplied standalone HTML is offline and read-only, except local appearance preferences. The original web UI remains available by default; use `/?ui=luxe` on local server for the candidate. Do not overwrite a newer GitHub checkout.
