## 0.120.0-dev.31 — Business engine completion slice (partial)
- Bounded XLSX upload, worksheet and column mapping, non-writing row validation, atomic duplicate-safe import up to 100 customers; existing paste retained. Selected-wallet customer refunds via existing ledger, composite authorization and atomic allocation. No schema change or new financial policy. See docs/V2_BUSINESS_DEV31.md.

## 0.120.0-dev.30 — PostgreSQL V2 relational candidate (partial, blocked)
- Candidate migration 031 for 17 missing table names and commercial quotation total; isolated read-only preflight and live catalog comparison; no data import, runtime switch, or tenant grants. SQLite 55 unchanged. See docs/V2_POSTGRES_CANDIDATE_DEV30.md.

## 0.120.0-dev.29 — unified authorization and background access (partial, blocked)
- Centralize command-side permission requirements, including receipt side effects and replay. Check current read restrictions for existing business push subscriptions and queued diagnostics. Preserve base roles and existing subscriptions; no policy or schema migration. New security regression tests and source-reviewed route matrix. See PROJECT_STATUS.md.

## 0.120.0-dev.28 — foundation recovery and access rollback (partial, blocked)
- Restore prior access configuration as an unpublished draft with current membership validation and optimistic concurrency; master UI history action. Preserve timezone offsets in receivable ageing; fix Cairo-date test fixture. SQLite 55 unchanged. See PROJECT_STATUS.md.

## 0.120.0-dev.27 — V2 acceptance audit (partial, blocked)
- Extend wallet reconciliation in operational preflight, add fail-closed acceptance report, align server and Android versions. SQLite 55 unchanged. 28 targeted Python tests passed, one skipped; 6 JS tests passed. No APK, PostgreSQL runtime or production approval. See docs/V2_ACCEPTANCE_DEV27.md.

## 0.120.0-dev.26 — V2 Android field client (partial)
- Native field status UI, scoped queue counter, HTTPS browser workspace link, notification reopen and notification permission monitoring. Debug build script and optional CI workflow. SQLite 55 unchanged. 14 server tests, 6 JS tests and independent JVM tracking test passed; Android build blocked (Gradle/SDK absent). See docs/V2_ANDROID_DEV26.md.

## 0.120.0-dev.25 — V2 infrastructure readiness (partial)
- Read-only full schema 55 inventory with per-table SHA-256, verified restore rehearsal, and optional transactional PostgreSQL archive staging (not runtime migration; actual PG unavailable). Existing SQLite operational path and legacy PostgreSQL guard retained. See docs/V2_INFRASTRUCTURE_DEV25.md.

## 0.120.0-dev.24 — V2 Design Refinement (partial)
- Shared responsive design tokens and visual hierarchy; compact CRM search and actions; retained theme/tenant variables. SQLite 55 unchanged. 20 targeted Python tests passed; 12 browser design combinations and 2 operational scenarios passed. See docs/V2_DESIGN_DEV24.md.

## 0.120.0-dev.23 — V2 Operational Completeness (partial)
- Atomic batch transfers, customer purchase activity filters and owner-only paste import with duplicate protection. SQLite 55 unchanged; 12 targeted tests passed, browser assertions passed at 1440/390 px with teardown warning. See docs/V2_OPERATIONAL_DEV23.md.

## 0.120.0-dev.22 — V2 Financial Completeness (partial)
- Named CASH subledger accounts, internal transfers, selected-wallet receipts and rep handover approval. Guard legacy cash spending and aggregate cash counts. SQLite 55; 25 targeted Python tests and 4 browser scenarios. See docs/V2_FINANCIAL_COMPLETENESS_DEV22.md.

## 0.120.0-dev.21 — V2 Security & Permissions (partial)
- Opt-in restricted read-only profiles with four explicit read projections, minimal bootstrap, server-side rejection of legacy company APIs, document printing, CSV exports and company writes; base-role scope retained.
- Master draft/publish and separate restricted navigation; no schema migration. Legacy profiles unchanged. See docs/V2_SECURITY_DEV21.md. No full regression or production certification.

## 0.120.0-dev.20 — V2 Integration audit (09A partial)
- Enforce collection permission independently for unified sales with receipts and legacy/unified delivery with receipts; hide companion receipt inputs in relevant UI.
- Enable current-schema read-only operational reconciliation without extending PostgreSQL import support. Report audit coverage and PostgreSQL compatibility explicitly.
- Baseline full discovery exposed 45 failures, 39 errors and 158 skips across 407 tests; 24 targeted tests passed after repairs, 4 Chromium scenarios passed, schema 54 unchanged. No complete post-fix regression or production acceptance. See docs/V2_INTEGRATION_DEV20.md.

## 0.120.0-dev.19 — V2 Universal Configuration (08C partial)
- Extend existing versioned workspace JSON without schema migration: up to four mobile shortcuts per base role; required phone/address on customer creation, contact edits and prospect conversion; custom print titles for invoices, quotations and customer statements.
- Master-only configuration status metadata, draft/publish/restore, and CRM action visibility for restricted write profiles. Server retains authorization checks.
- 17 targeted Python tests and 5 Chromium scenarios passed (local API proxy). No full regression, PostgreSQL or Android acceptance. See docs/V2_UNIVERSAL_CONFIG_DEV19.md.

## 0.120.0-dev.18 — V2 Master Access (08B partial)
- SQLite 54 additive migration, master-only versioned access drafts and publishing with optimistic concurrency and audit trail.
- Company switches for procurement and advanced BI endpoints; legacy reports and shared records remain available according to existing permissions.
- Named restrictive profiles based on rep/accountant, assigned to individual members; server enforces permitted write groups in addition to existing role checks. No permission elevation, no new independent role scopes.
- Responsive master editor and preview, module navigation switches and profile banner. Per-action UI visibility and full read isolation are not implemented.
- Eight targeted Python tests and three Chromium scenarios (API proxy) passed. No full regression, real Android or PostgreSQL acceptance.

## 0.120.0-dev.17 — V2 Master Control (08A partial)
- Responsive searchable company directory and per-company control center, role counts and configuration audit. Existing provisioning, branding, workflow and location policies retained.
- SQLite 53 additive migration: versioned role navigation order and initial page with master-only draft, preview, publish and restore. No authorization changes or module disabling.
- 9 targeted Python tests and 3 Chromium scenarios passed; see docs/V2_MASTER_DEV17.md.

## 0.120.0-dev.16 — V2 Business Intelligence (07 partial)
- Read-only period comparison, grouped journal analytics and line-level drill-down with original document links.
- Unified invoice counting, explicit missing-cost reference margin, existing scope and role restrictions, and preservation of legacy reports. SQLite 52 unchanged.
- 13 targeted Python tests and 4 Chromium role/viewport scenarios passed. See docs/V2_BUSINESS_INTELLIGENCE_DEV16.md for scope and limitations.

## 0.120.0-dev.15 — V2 Performance (06C partial)
- SQLite 52: additive performance policies and named territory assignments.
- Weekly company defaults and rep overrides for net sales, posted receipts, converted prospects, receipt commission and fixed target bonus; existing visit targets remain independent.
- Read-only incentive estimates; no payroll or ledger posting. Bonus requires every enabled goal, with at least one enabled goal. Sales and return attribution uses original order actor, receipts use receipt actor, and customer acquisition counts converted prospects only. Weeks use Cairo time and Saturday starts.
- Owner-only changes; accountant sees company performance and rep sees own performance. Territories are current named assignments, not geofences, route optimization, or reassignment of customers. Historic performance amounts remain live calculations, not closed payroll snapshots.
- Tests: 16 selected Python tests passed (performance, growth, commercial and finance); corrected old commercial migration test to exercise upgrade from schema 49 to current schema; Chromium through local API proxy four role/viewport scenarios passed; JS syntax checked. No full regression, PostgreSQL, or real Android acceptance.

## 0.120.0-dev.14 — V2 Growth (06B partial)

- Effective-week company default and per-rep visit targets, inheritance and historical protection.
- Scoped prospect pipeline and owner conversion; regional text and rep summaries.
- SQLite 51 additive migration; see docs/V2_GROWTH_FOUNDATION.md.

## 0.120.0-dev.13 — V2 Field Sales (06A)

- Unified field workspace tabs with weekly progress, approved-plan comparisons and per-rep filtering; responsive visit and followup records, searchable customer selection, existing GPS session/analysis access.
- Separate manual registered visits and GPS observations; retain current fixed weekly target of 40 visits/rep. No new tracking, payroll or lead engine.
- No schema change (SQLite 50); corrected obsolete schema expectation in the location backup test. PostgreSQL import pilot still rejects schema 50.
- See docs/V2_FIELD_FOUNDATION.md for targeted tests and limitations.

## 0.120.0-dev.12 — V2 Finance & Receivables

- Unified finance tabs, period totals vs current balances, receivable age estimate and collection followup status, scoped debtor directory and collection history.
- Existing treasury, handover, expense, cash count, chart and period controls remain authoritative.
- No schema change (SQLite 50); see docs/V2_FINANCE_FOUNDATION.md.

## 0.120.0-dev.11 — V2 Inventory & Custody workspace

- Location-specific stock metrics, responsive stock rows, quantity formatting by current pack size, search and stock-state filters.
- Separate balances, transfers and custody-count review tabs; compact transfer records, piece/carton transfer entry, and existing approval, receipt, recovery and incident controls.
- Dedicated preparation/shipping queue based on existing sales lifecycle; owner actions and accountant read-only.
- No schema change (SQLite 50). See docs/V2_INVENTORY_FOUNDATION.md.

## 0.120.0-dev.10 — Commercial engine (SQLite development)

- Piece/carton conversion, bonus pieces on paid lines, wholesale/retail/default prices, owner-configured representative limits and deterministic document discounts.
- Exact commercial totals preserved on quotation conversion; stock and reference cost include bonus quantities. Operational sales report groups unified invoices.
- SQLite migration 050; existing documents keep their original totals. See docs/V2_COMMERCIAL_ENGINE.md for assumptions and limitations.

## 0.120.0-dev.9 — Unified sales documents (partial)

- Add SQLite migration 049, unified multi-line commercial documents, grouped lifecycle, fixed unit discounts and accompanying account receipts.
- See docs/V2_UNIFIED_SALES_DOCUMENTS.md for evidence and remaining gates.

## 0.120.0-dev.8 — V2 Sales Foundation (partial)
- Responsive sales and quotation composer with atomic batches of separate single-item documents, price verification, and compact records. See docs/V2_SALES_FOUNDATION.md for limits and validation.

# CHANGELOG

## 0.120.0-dev.7 — V2 CRM workspace
- Customer directory: scoped, paginated server-side search by name, phone, address and ID; balance, representative and contact-completeness filters; compact responsive rows.
- Customer profile: modal workspace with contact, sales, statement, collection, follow-up and visit history views; existing order and quotation forms open with selected customer.
- Existing roles, account-based collections, contact revisions and statement/print APIs retained. No schema change. Targeted SQLite and browser checks; production acceptance pending.

## 0.120.0-dev.6 — MADAR V2 foundation
- Shared responsive workspace navigation, desktop sidebar, mobile bottom navigation and drawer.
- New management daily dashboard and compact field daily dashboard using existing APIs.
- Shared theme tokens, section shortcuts, notification entry and refreshed login/master presentation.
- No schema or business engine changes; existing panels retained.

## 0.120.0-dev.5 — 2026-12-06
- Added owner-only recorded session routes with interruption boundaries and bounded point sampling.
- Added a local, interactive north-up map with recorded start and end and on-demand refresh.
- Reused location analysis quality checks and tested access control, offline event ordering and map rendering logic.

## 0.120.0-dev.4 — 2026-12-06
- Added an owner-only field sessions dashboard with Cairo date, representative and session status filters.
- The dashboard shows capture and receipt times separately and opens visit, activity and incident analysis without raw coordinates.
- Added HTTP coverage of permission checks, freshness, filtering and paging plus JavaScript dashboard state tests.

## 0.120.0-dev.3 — 2026-12-06
- Added read-only visit and activity analysis derived from scoped field session events.
- Used historical site revisions and the pinned company policy with accuracy, dwell and departure checks.
- Added indicators for overlaps, weak and mock readings, timing discontinuities, implausible movement and tracking gaps.

## 0.120.0-dev.2 — 2026-12-06
- Connected the Android field launcher to the existing MADAR sign-in, membership list, device enrollment, and work session.
- Added encrypted device and session state, persisted offline stop, network-constrained retries, and scoped batch acknowledgements.
- Added Android build configuration. APK build and device testing are pending.

## 0.120.0-dev.1 — 2026-12-06
- Added opt-in company tracking settings, device-bound work sessions, atomic offline event batches and versioned customer tracking sites.
- Added SQLite migration 048, a dedicated PostgreSQL 030 migration for rehearsal, and master/owner controls.
- Started the Android foreground collector, encrypted queue and HTTPS upload sources. See `docs/AI_DEVELOPMENT_CONTEXT.md` for verification and remaining integration.

## 0.119.0 — 2026-12-05
- Added isolated PostgreSQL custody-sale return requests, decisions and mixed-condition receipt.
- Matched selected stock destinations, available units and customer credit against SQLite.
- See `docs/releases/0.119.0/RELEASE.md`.

## 0.118.0 — 2026-12-05
- Added isolated PostgreSQL treasury and representative custody expense writes and review.
- Matched SQLite balances, tested competition with handovers, retries, roles and rollback.
- See `docs/releases/0.118.0/RELEASE.md`.

## 0.117.0 — 2026-12-05
- Added isolated PostgreSQL customer cash refunds with customer credit and treasury limits.
- Verified SQLite parity, shared-cash concurrency, role isolation, and full transaction rollback.
- See `docs/releases/0.117.0/RELEASE.md`.

## 0.116.0 — 2026-12-05
- Added the isolated PostgreSQL main-warehouse return lifecycle and shared SQLite quantity validation.
- Verified original-price credit, sellable/damaged allocation, authorization, rollback and replay.
- See `docs/releases/0.116.0/RELEASE.md`.

## 0.115.0 — 2026-12-05
- Added isolated PostgreSQL representative collections and custody handover approval/rejection.
- Matched SQLite balances and verified reservations, authorization, retries, and rollback.
- See `docs/releases/0.115.0/RELEASE.md`.

## 0.114.0 — 2026-12-05
- Added a synthetic PostgreSQL cash receipt on the customer account, independent from invoices.
- Verified SQLite parity, overpayment, replay, closed-period rejection and transaction rollback.
- See `docs/releases/0.114.0/RELEASE.md`.

## 0.113.0 — 2026-12-05
- Added a synthetic PostgreSQL write rehearsal for approval and invoicing of an existing main-stock order.
- Verified SQLite parity, replay, permissions, failure inside the transaction and recovery to a clean destination.
- See `docs/releases/0.113.0/RELEASE.md`.

## 0.112.0 — 2026-12-04
- Added read-only verification of a restored PostgreSQL pilot against its archived state.
- Rehearsed migration, repeated import, recovery and scoped reads from one populated two-company snapshot.
- See `docs/releases/0.112.0/RELEASE.md`.

## 0.111.0 — 2026-12-04
- Added PostgreSQL 029 for private, non-operational Push history with credentials projected out.
- Verified archive restore, retry deduplication on SQLite and no retrospective replay on fresh registration.
- See `docs/releases/0.111.0/RELEASE.md`.

## 0.110.0 — 2026-12-04
- Added PostgreSQL 028 for per-account appearance preferences, verified by exact import and recovery fingerprints.
- Added an explicit synthetic migration option that excludes source sessions without removing source records or bypassing guards on Push state.
- See `docs/releases/0.110.0/RELEASE.md`.

## 0.109.0 — 2026-12-04
- Added PostgreSQL 027 for exact per-user notification read history and guarded inbox reads.
- Verified synthetic migration, repeat import, backup/restore, and inbox parity.
- See `docs/releases/0.109.0/RELEASE.md`.

## 0.108.0 — 2026-12-04
- Added PostgreSQL 026 for quotation history, order linkage and guarded reads.
- Verified restored profile and print, and one-time conversion on SQLite at the saved quote price.
- See `docs/releases/0.108.0/RELEASE.md`.

## 0.107.0 — 2026-12-04
- Added PostgreSQL 025 for visit location settings, anchors and historical checks.
- Verified restored fieldwork and customer profile distance, and location acceptance on restored SQLite.
- See `docs/releases/0.107.0/RELEASE.md`.

## 0.106.0 — 2026-12-04
- Added PostgreSQL 024 for follow-up policies, follow-ups, weekly plans, plan items and visits.
- Verified restored follow-up lists, Today counters and idempotent missed-visit completion on restored SQLite.
- See `docs/releases/0.106.0/RELEASE.md`.

## 0.105.0 — 2026-12-04
- Added PostgreSQL 023 for customer contact fields and revisions.
- Verified restored profiles and denied cross-company or representative access.
- See `docs/releases/0.105.0/RELEASE.md`.

## 0.104.0 — 2026-12-04
- Added PostgreSQL 022 for sales teams, representative memberships and historical order attribution.
- Verified restored item movements and access for owners, accountants and representatives.
- See `docs/releases/0.104.0/RELEASE.md`.

## 0.103.0 — 2026-12-04
- Added PostgreSQL 021 trial migration for workflow drafts and pinned order versions.
- Verified master-only HTTP access and continuation of restored SQLite orders under their original rules.
- See `docs/releases/0.103.0/RELEASE.md`.

## 0.102.0 — 2026-12-04
- Added PostgreSQL 020 trial migration for company identity, revisions and exact logo bytes.
- Verifies tenant-scoped branding and logo reads plus print parity after isolated recovery.
- See `docs/releases/0.102.0/RELEASE.md`.

## 0.101.0 — 2026-12-04
- Added PostgreSQL 019 trial migration for company product categories and settings.
- Reconciles catalog rows, legacy defaults, archive revisions and role-scoped quantities after restore.
- See `docs/releases/0.101.0/RELEASE.md`.

## 0.100.0 — 2026-12-04
- Added PostgreSQL 018 trial migration for company-specific chart names and revisions.
- Compares the full ledger and checks chart, account ledger and trial balance through the opt-in PostgreSQL HTTP read.
- Verified isolated recovery, concurrent repeat import and rollback on a mismatch.
- See `docs/releases/0.100.0/RELEASE.md`.

## 0.99.0 — 2026-12-03
- Added PostgreSQL 017 trial migration for sales, return destinations and reviewed counts from representative custody.
- Reconciles the reserved and on-hand balances per stock location, the customer credit, and open return requests.
- Verified repeat import, rollback, tenant isolation and restoration of custody stock and customer balances.
- See `docs/releases/0.99.0/RELEASE.md`.

## 0.98.0 — 2026-12-03
- Added PostgreSQL 016 trial migration for stock shipments, partial receipts, recoveries, incidents and overdue alert keys.
- Reconciles shipping states and stock across the main warehouse, representatives and in-transit quantities.
- Verified restored stock and available quantity through the opt-in PostgreSQL inventory HTTP read.
- See `docs/releases/0.98.0/RELEASE.md`.

## 0.97.0 — 2026-12-03
- Added PostgreSQL 015 trial migration for representative stock custody, direct transfers, and transfer approval preferences.
- Replays transfer history with main-warehouse stock and reservations, and reconciles the main and representative location views.
- Added isolated backup and recovery coverage for the direct-transfer slice.
- See `docs/releases/0.97.0/RELEASE.md`.

## 0.96.0 — 2026-12-03
- Added PostgreSQL 014 trial migration for treasury counts, shortage and surplus adjustments, and period closing records.
- Reconciles counts and settlements against historical cash and verifies period close/reopen evidence against Cairo day boundaries.
- Enforces the imported period boundary for new PostgreSQL journal inserts on the pilot schema and verifies the guards after restore.
- See `docs/releases/0.96.0/RELEASE.md`.

## 0.95.0 — 2026-12-03
- Added PostgreSQL 013 trial migration for main-warehouse inventory counts and reviews.
- Replays stock and reservations by audit order, independently reconciles the approved delta, and verifies isolated restore and matching HTTP stock totals.
- Documented remaining Phase 01 tables and acceptance checks.
- See `docs/releases/0.95.0/RELEASE.md`.

## 0.94.0 — 2026-12-03
- Added PostgreSQL 012 trial migration for standalone and grouped purchase orders, partial receipts, cancellations and scheduling.
- Reconciles receipt links and quantities, purchase order and document states, inventory and supplier invoices.
- Verified replay, rollback, tenant isolation, upgrade and recovery.
- See `docs/releases/0.94.0/RELEASE.md`.

## 0.93.0 — 2026-12-03
- Added PostgreSQL 011 trial migration for cash returned by suppliers against existing supplier credit.
- Reconciles the CASH/AP posting and the cash and supplier balances in source journal order.
- Verified replay, full rollback, company isolation, upgrade from 010 and recovery.
- See `docs/releases/0.93.0/RELEASE.md`.

## 0.92.0 — 2026-12-03
- Added PostgreSQL 010 trial migration for supplier returns before and after invoicing.
- Reconciles stock, invoiceable quantities, supplier credits and the historical balances before later payments.
- Verified replay, rollback, company scope, upgrade and restore.
- See `docs/releases/0.92.0/RELEASE.md`.

## 0.91.0 — 2026-12-03
- Added PostgreSQL 009 trial migration for main-cash supplier payments.
- Reconciles payable and cash balances before and after each payment, preserving inventory movements.
- Verified replay, rollback, scoped reads, upgrade and restore.
- See `docs/releases/0.91.0/RELEASE.md`.

## 0.90.0 — 2026-12-03
- Added PostgreSQL 008 trial migration for direct supplier receipts and single or consolidated supplier invoices.
- Reconciles inventory, invoice journal amounts and supplier balances while preserving unbilled receipts.
- Verified replay, rollback, tenant isolation, upgrade and recovery.
- See `docs/releases/0.90.0/RELEASE.md`.

## 0.89.0 — 2026-12-03
- Added PostgreSQL 007 trial migration for treasury and custody expenses, with category hierarchy and review states.
- Reconciles per-document journal posting, available cash and representative custody.
- Verified replay, rollback, scoped expense access, upgrade and recovery.
- See `docs/releases/0.89.0/RELEASE.md`.

## 0.88.0 — 2026-12-03
- Added PostgreSQL 006 trial migration for representative collections and cash handovers.
- Reconciles customer receipts, posted transfers, pending holds and representative custody.
- Verified replay, rollback, tenant permissions, upgrade and recovery.
- See `docs/releases/0.88.0/RELEASE.md`.

## 0.87.0 — 2026-12-03
- Added opt-in PostgreSQL 005 import for main-cash customer refunds on the customer account.
- Reconciles the refund document and journal, customer credit and cash before and after posting, with unchanged stock movements.
- Verified replay, rollback, scoped reads, 004 upgrade and 005 recovery over actual PostgreSQL servers.
- See `docs/releases/0.87.0/RELEASE.md`.

## 0.86.0 — 2026-12-03
- Added opt-in PostgreSQL 004 import for received main-warehouse sales returns.
- Reconciles customer and journal values and sellable/damaged quantities per document, with rollback on differences.
- Verified replays, tenant boundaries, upgrade, recovery and HTTP reads for the returns slice.
- See `docs/releases/0.86.0/RELEASE.md`.

## 0.85.0 — 2026-12-03
- Added an opt-in local HTTP read pilot for customer statements and current aggregate stock on restored PostgreSQL 003.
- Resolves existing SQLite permissions before opening a read-only connection under the target company login. Checks exact business values against SQLite.
- Verified company switching, customer and stock location permissions, rejection on stale data and unavailability, and existing SQLite receipt writes.
- See `docs/releases/0.85.0/RELEASE.md`.

## 0.84.0 — 2026-12-02
- Logical backup and isolated restore for the PostgreSQL 003 sales pilot with an exact data and reconciliation manifest.
- Fresh target login bindings and atomic activation after validation. Source grants and local role identifiers are excluded.
- Verified replay, restore rollback, activation rollback and cross-company isolation on two real PostgreSQL clusters.
- See `docs/releases/0.84.0/RELEASE.md`.

## 0.83.0 — 2026-12-02
- Added opt-in PostgreSQL 003 row isolation for the sales pilot with a dedicated login bound to each company.
- The scoped transaction clears a recycled session's old context. Account and stock views enforce the querying role's row policies.
- Verified a populated PostgreSQL 002 upgrade, preserved balances, blocked cross-company access and restricted the pilot write path to the delivery note.
- See `docs/releases/0.83.0/RELEASE.md`.

## 0.82.0 — 2026-12-02
- Opt-in PostgreSQL schema 002 for a synthetic main-warehouse sale and cash receipt on the customer account.
- Exact row manifests and independent pre-commit ledger, balance, stock and reservation comparison.
- Verified replay, concurrent imports, rollback on a verification failure, and company-scoped foreign keys. SQLite schema 47 and the HTTP backend remain unchanged.
- See `docs/releases/0.82.0/RELEASE.md`.

## 0.81.0 — 2026-12-02
- Added financial and inventory SQLite backup preflight, schema/dependency mapping and per-company reconciliation metrics.
- Reuses the running accounting and stock reconciliation rules and flags unknown openings and incompatible source values.
- No changes to SQLite or PostgreSQL schema files and no finance or stock import. See `docs/releases/0.81.0/RELEASE.md`.

## 0.80.0 — 2026-12-02
- Read-only SQLite backup preflight with canonical counts and checksums.
- Atomic five-table import into the initialized PostgreSQL pilot, exact replay, conflict rejection, and transactional audit identity reseeding.
- Tested concurrent import, late target failure with rollback, and forensic counts on PostgreSQL 17.12. Existing SQLite and HTTP deployment remain on schema 47.
- See `docs/releases/0.80.0/RELEASE.md`.

## 0.79.0 — 2026-12-02
- Opt-in PostgreSQL pilot for the shared command, audit and outbox contract with transactional migrations.
- Exercised rollback, repeatable reads, replay and concurrent writes on PostgreSQL 17.12 and SQLite.
- HTTP, workers and the existing SQLite schema 47 are unchanged as deployment targets.
- See `docs/releases/0.79.0/RELEASE.md`.

## 0.78.0 — 2026-12-02
- SQLite storage boundary used by the core, HTTP read/write transactions, migrations, backup and workers.
- Storage-level transaction tests and late-failure rollback/replay checks for nine finance and stock commands.
- SQLite schema remains 47. PostgreSQL integration and RLS are blocked pending an isolated server and driver.
- See `docs/releases/0.78.0/RELEASE.md`.

## 0.77.0 — 2026-12-02
- Added read-only stock reconciliation API and Arabic report for owner/accountant.
- Compare source-document quantities against total and location balances, reservations and posted sale movements; flag negative dispatch remainder and unverified legacy openings.
- Added regression and HTTP authorization tests, corruption detection, pagination, and read-only checks.
- No data migration, no finance/workflow policy change. SQLite schema version remains 47.
- See `docs/RELEASE_0.77.0.md` for evidence, limits and upgrade/rollback.

## 0.76.0
- Previous baseline supplied in full by the owner. Existing functionality and history retained in README and roadmap; this changelog starts at 0.77.0.
