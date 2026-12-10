# MADAR LUXE GLASS Candidate 08 — Field Management / Universal 360

Base: exact supplied Candidate 07 archive. No GitHub changes. Preview remains `/?ui=luxe`.

## Implemented
- Weekly performance workspace: totals for posted net sales, recorded visits, receipt collections and converted prospects; ranking by selected metric; search and owner team filter (when assignments exist).
- Employee 360 for sales representatives: one-click access from ranking or global search; targets, incentive estimates, weekly visit history and plans, prospects, named territories, and owner-only recorded GPS routes. Owner can set visit target and performance policy for selected rep and week, including inherited company policy.
- Territory 360: named area, assigned representative, matching prospects and owner reassignment. No customer or prospect ownership mutation implied by assignment.
- Existing detailed performance controls retained under advanced settings. Legacy UI remains selectable. No API or database schema changes. Uses the existing tenant-scoped API and backend authorization, not new authentication policy.

## API contracts reused
GET `/field-performance?week=...`, `/fieldwork?week=...`, `/field-prospects`, `/location/sessions?from=...&to=...&rep=...&page=...`, `/location/sessions/{id}/route`; POST `/field-targets`, `/field-performance-policy`, `/field-territories` (all under `/api/v1/companies/{id}`).

## Evidence and limits
Browser test uses isolated HTTP/SQLite test fixture, synthetic GPS records, Chromium at 1440 and 390 widths, owner Obsidian, representative Ivory, legacy owner Ivory. It checks scoped visits, prospect access, route display, target and policy writes, territory assignment and role-specific actions. No physical Android verification. No actual road map, geospatial boundaries, route planning or real-time navigation. Representative profiles are for sales reps only, not HR/payroll. Incentives remain estimates, not payable amounts. Territory reassignment is named responsibility only. Design reference parity remains unapproved; no claim of pixel-perfect equivalence. PostgreSQL migration/production acceptance blockers remain open. Do not overwrite newer GitHub baseline without comparing changes.
