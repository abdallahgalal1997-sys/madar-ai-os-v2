# Candidate 11 — Control Studio

Base: `MADAR-UNIFIED-OS-LUXE-GLASS-CANDIDATE-10.zip`. Local preview via `/?ui=luxe`. No backend, database migration, Android, GitHub or production changes.

## Scope
- Master access editor: per-member live preview of existing restriction groups (8), current versus draft status, 4 read-only view categories, and the existing 2 optional modules. Distinguishes blocked from *subject to base role*; never claims group selection grants individual permission. Unexpected stale assignment is shown fail-closed. Existing draft and publish endpoints, optimistic revision checks, server-side authorization and audit trail retained. Explicit confirmation and unsaved-change guard for LUXE publication. No impersonation, no access to tenant transactions by the master preview.
- Master workspace editor: live structural preview of the five grouped workspace areas, selected home, navigation order and up to four mobile shortcuts plus More. Preview is the base-role configuration, not a simulation of effective restrictions; optional pages and permissions can further change live navigation. Existing required-contact/document title settings and history/restore workflow retained. Unsaved-change guard on publication. No independent card/action visibility persistence; current workspace contract only supports home/order/mobile and existing settings.
- LUXE master surfaces and responsive preview styling. Not a pixel-perfect reference match. Default UI retains legacy access editor and workflow.
- AlFaris 5.1.3 `server-source-v40/lib/ui-contract.ts` and `workflow-action-registry.ts` inspected for design principles: bounded registry, explicit groups and role-sensitive presentation. No TypeScript code or wider legacy permission model ported. No new permission or action endpoint added. Dev.27 role set remains owner/accountant/rep; only rep/accountant custom restriction profiles. Owner cannot be assigned a custom restriction profile in existing contract.

## Verified
- `node --check web/app.js` PASS.
- `python -m unittest discover -s tests -p 'test_master*.py'` 8 passed.
- `python -m unittest discover -s tests -p 'test_restricted_views.py'` 6 passed.
- `python tests/browser_luxe_candidate11.py` 4 scenario groups passed: desktop and mobile master edit/preview/draft, actual publication, unsaved changes rejected, rep sale blocked and receipt accepted by real server, home/mobile configuration published, actual rep home, tenant isolation, master-only config endpoints, legacy UI. No captured JS errors/document horizontal overflow in these scenarios. Only graphite tested for new UI; screenshots represent temporary SQLite test data. Browser harness loads actual HTML/CSS and JS with only preview switch replaced; forwards HTTP to real local server due runner loopback navigation limitation. Actual URL routing, hardware and full regression not tested.

## Remaining
Fine-grained action registry and per-company action visibility/order require contract and backend review; role expansion (manager, warehouse, dispatch) not implemented. Complete role/action/endpoint matrix and negative tests, full visual migration, PostgreSQL blockers, Android device tests, user design acceptance and integration with newer GitHub remain outstanding. Do not publish as stable or overwrite newer source.
