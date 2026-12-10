# Candidate 43 — Company Control Center

Base: Candidate 42. SQLite schema 57 unchanged; underlying application version unchanged. No previous file removed. Luxe UI only; the original non-Luxe layout remains available.

## Company workspace
- Owner-only configuration snapshot `/companies/{id}/company-control`, using existing company membership and role authorization; no central draft contents or other-tenant data exposed.
- Five sections: operational policies; users/teams; targets and incentives; field/notifications; central configuration. The owner can update discount/bonus limits, admin inventory transfer approval policy, default weekly visit target and default weekly performance policy through the original validated write endpoints. Individual targets and team assignment remain in the original team and employee workflows; default updates do not override individual exceptions. Existing account creation supports accountant and rep only. Accounting role has its original team-list view; rep has no settings center.
- Published workflow, two module switches, access/workspace versions, branding/print settings, visit radius and tracking configuration and missed-visit follow-up policy are visible to owners read-only. Master-only editing remains protected; this is not an authorization expansion. User appearance remains in account header, local shortcut arrangement remains device-specific, notification subscriptions remain in existing notification workspace. No new automation rules, role types, permission groups, or arbitrary workflow graph editor were introduced.
- Central master workspace has three tabs (configuration and roles; field policies; versions and audit history), preserving the original studios and publishing/approval paths. The existing base-role module list is explanatory and is not a preview of actual permissions.

## Verification
- `node --check web/app.js` and Python compilation passed.
- `python -m unittest discover -s tests -p test_company_control_v43.py`: 1 test passed (live values, four owner writes, central-only policy, denied accountant/rep/master without membership/foreign tenant, and unchanged other tenant).
- `test_master*.py` (8), `test_universal_config.py` (3), `test_commercial.py` (4), `test_performance.py` (5): 20 tests passed.
- `python tests/browser_luxe_candidate43.py`: 5 scenarios passed (owner 1440/390, accountant 390, rep 390, master 1440); real HTTP/SQLite bridge, saved discount and visit target through UI, checked read-only tabs and no viewport horizontal overflow or JS page errors. Screenshots use isolated test data.
- No full regression, native APK, actual PostgreSQL runtime, production deployment, or prior upgrade issue repair. The existing fixed role model and supported policy scope remain unchanged.
