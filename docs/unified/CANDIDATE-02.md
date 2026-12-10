# LUXE GLASS Candidate 02 — Approved-reference implementation

Base: Candidate 01 (Dev.27). Opt in at `/?ui=luxe`, ordinary URL retains existing UI. Visual references are in `design-reference/`. They are concept images, not operational screenshots. No backend code or schema changes. No GitHub push.

## Implemented
- New executive overview on management home with live BI period filter, actual sales/collections, previous-period comparison, weekly sales targets for reps with enabled targets, attention queue, and user-level analysis. Metrics drill through to existing BI with original date/kind. No invented regional analysis or missing comparison values.
- Layered CSS translucency, backdrop blur, champagne/emerald accents, glass rail, top commands, mobile dock, 4 existing themes.
- Updated customer directory and customer 360 layout; same existing actions and permissions.
- My Day highlights one pending planned visit (not chronological; backend supplies alphabetical order), plan link, existing actions.
- Order 360 opens real record and reuses original action nodes; direct invoices do not imply unrecorded shipping stages. Actual history remains available.

## Pending / acceptance limits
- Active Visit live tracking/timer and bottom-sheet interaction are not redesigned; existing manual visit UI remains. Full directory table/detail split, full mobile native experience and all 68 screen migrations pending. Visual match is approximate, not pixel-identical. The browser uses available system Arabic fonts, not bundled fonts. Test fixtures are sparse; absent targets/comparison rendered honestly. Legacy backend commercial blockers (PostgreSQL migration/dependencies) remain. No new server endpoints or permission grants.
- Scope: local SQLite fixture and Chromium via actual API HTTP forwarding. Not real Android device testing or production readiness.
