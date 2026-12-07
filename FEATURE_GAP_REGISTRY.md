# V2 feature gap registry — Dev.31

Status is evidence-limited. Scope is inherited from the authorized handoff and V6 protocol; no scope removal. This is a subsystem-level register; action-by-action inventory still pending.

| ID | Area | Verified current slice / remaining scope | Status | Severity / evidence |
|---|---|---|---|---|
| F01 | Foundation | SQLite 55/93 tables and real HTTP smoke test; full regression disposition and screen/engine audit pending | PARTIALLY IMPLEMENTED | P1; sqlite-smoke.log, baseline-python.log |
| S01 | Tenant and access | Scoped HTTP tests, restrictive read/write profiles, master historical restore as draft; source-reviewed current route matrix, centralized composite command guard, background notification authorization; new roles, per-route negative coverage, all module gates and concurrency pending | INTEGRATION TESTED (slice) | P1; dev29-security.log; V2_PERMISSION_MATRIX_DEV29.md; test_master_access |
| U01 | Premium UX | Existing four themes/app shell retained; master restore UI exercised at 1440/390 via API bridge; full role screen review, RTL/LTR, accessibility, all themes and real browser acceptance pending | PARTIALLY IMPLEMENTED | P1/P2; dev28-browser.log |
| B01 | Finance | Account-level receipt, wallet and ageing subset verified; selected-wallet refund and atomic reconciliation verified; opening balances, corrections/date edits, independent expense spending/counts, payment policies, GL/history reconciliation pending | PARTIALLY IMPLEMENTED | P1; test_finance_workspace/test_financial_wallets |
| B02 | Inventory | Existing custody, stock/reservation and transfer engines retained; independent warehouses, unified transfer approvals, full counts, damage and reorder/expiry pending | PARTIALLY IMPLEMENTED | P1; baseline-python.log; handoff |
| B03 | Commercial | Existing unified sales/order/delivery tests and independent collections; standalone bonus, flexible prices and return policy pending | PARTIALLY IMPLEMENTED | P1; test_integration_v2 |
| B04 | CRM/Growth | Existing CRM and text import; bounded direct XLSX mapping/row preview and atomic import up to 100 verified; reassignment, reorder opportunities, visit from profile pending | PARTIALLY IMPLEMENTED | P1/P2; handoff |
| B05 | BI | Existing BI; verify counts/costs, export and custom reports, retention/growth pending | PARTIALLY IMPLEMENTED | P1/P2; handoff |
| M01 | Field | Existing tracking, plans and targets retained; geographic territories/maps, route planning, operational automatic visit approval, physical acceptance pending | PARTIALLY IMPLEMENTED | P1; handoff |
| M02 | Incentives | Existing configurable weekly targets; flexible effective-dated commissions, salary/incentive approvals and closing pending | POLICY PENDING / PARTIAL | P1; handoff |
| M03 | Android | Source retained; Gradle/SDK, APK, native push and physical-device tests pending | EXTERNALLY BLOCKED | P1; android-build.log |
| C01 | Master | Access history now restorable and scoped; complete module/role/workflow/form/field/document/workspace builders, live preview, real system monitoring and releases pending | INTEGRATION TESTED (slice) | P1; dev28-browser.log |
| I01 | PG runtime | Pilot not production runtime, accepts older schema only; candidate migration 031 adds the 17 missing table names and commercial quotation total; source preflight and metadata diff implemented, live DDL unverified; actual relational data import, runtime reads/writes, reconciliation, tenant isolation, concurrency, restore and hosting pending | EXTERNALLY BLOCKED / PARTIAL | P0 release gate; postgres_migration.py, baseline-python.log |
| I02 | Hosting | Existing self-hosting files; real host HTTPS, backup/restore and load acceptance pending | UNTESTED | P1; handoff |
| R01 | Commercial certification | End-to-end role-specific lifecycle, full regression, device, owner approval, production rollback all pending | NOT STARTED (full gate) | P0 release gate |
