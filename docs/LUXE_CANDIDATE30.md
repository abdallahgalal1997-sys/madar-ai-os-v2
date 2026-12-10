# Candidate 30 — Operational First / My Day (screen 02 of 20)

Baseline: Candidate 29. Scope: LUXE rep My Day only; existing management dashboard and legacy UI are retained. No backend/schema/Android changes or deployment.

- Next planned or active visit, using existing visit engine and customer address if available.
- Planned visit progress; server-reported net posted sales for assigned customers (not necessarily sales by the rep); receipts recorded by this rep today according to `/today`. Sales is not invented when report is unavailable.
- Due followups retrieved from the role-scoped `/followups?status=open`, searchable by customer/name/phone/address/note with reason filters; fallback explicitly states preview-only. The collection count counts due collection tasks, not customer debt. The existing plan preview is limited to five; full plan opens via its existing workspace.
- Existing dynamic customer cards/actions; delivery confirmation and treasury handover reuse existing forms in the shared popup; no duplicated transaction logic. Completed deliveries and other shortcuts remain accessible.
- End-of-day review uses the shared popup. No server-side day lock/close exists; review is not accounting close or proof of handover approval. Existing handover request and approval workflow remains authoritative.
- Read-only HTML generated from V29 isolated test API snapshot and current frontend assets. Missing endpoints may show demo-missing, no mutations.

## Evidence
14 live HTTP/SQLite browser checks: 4 groups on each of desktop graphite, mobile graphite, mobile cloud; plus actual delivery and actual handover request from UI. See `tests/browser_luxe_candidate30.py` and evidence log. Browser sensor/handset performance, complete regression matrix, PostgreSQL and Android not revalidated. 3 read-only replay checks via existing `tests/browser_luxe_candidate28_replay.py` on V30 HTML. `node --check web/app.js` passed. Existing C29 unresolved issues still apply.
