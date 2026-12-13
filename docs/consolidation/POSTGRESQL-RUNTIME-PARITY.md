# M280 PostgreSQL runtime parity

M280 remains BLOCKED. The normal HTTP application and ordinary workers use SQLite. The PostgreSQL-only staging server now uses the same MADAR HTTP entry point and a migrated schema for a limited set of staff routes. PostgreSQL read comparison and transaction, commerce and affiliate pilots have bounded staging evidence. Keep the production startup guard enabled until all active routes and workers run through the PostgreSQL backend with authorized read, write and transaction coverage.

Company routes below are relative to `/api/v1/companies/{company}`. The route families identify the existing backend entry points and their current capability. Further per-action evidence is required before a family can be accepted in production.

| Endpoint or entry point | Business service and SQLite execution | PostgreSQL implementation | Authorization | Read | Write and transaction | Evidence and remaining gap |
|---|---|---|---|---|---|---|
| `/api/v1/login`, `/api/v1/logout`, `/api/v1/me` | `core`, `server`, `storage` | `postgres_storage` session helpers through the isolated gateway and MADAR staff HTTP | Dedicated staging auth role for session data, separate staff tenant scope, and revocation checked before write replay | Staged identity and tenant list | Staged login and revocation | PostgreSQL staging verifies the auth role cannot read or write business records. Port full company workspace and Android bootstrap |
| `/api/v1/master/companies`, company root, members and activation | `core`, `company_control`, `server.workspace` | PostgreSQL staff HTTP company bootstrap for the sales and account workspace | Company membership, published access checks and scoped representative customers | Staged branding, workflow flags, catalog and recent sales documents | SQLite company provisioning and settings | Port membership, activation, company control and unsupported workspaces |
| `/api/v1/master/companies/{company}/access`, workflow and workspace control | `master_access`, `master_workspace`, `workflows` | `postgres_workflow` read comparison, configuration mappings | Restricted master routes in SQLite | Pilot workflow comparison | SQLite only | C14 populated workspace/access transfer; port authorized drafts, publication and effective permissions |
| `/customers`, `/customers/{id}/profile`, `/customers/{id}/account`, `/customers/{id}/statement` | `core`, `customer_profiles`, `followups`, `reports` | `postgres_read`, `postgres_contacts` | Optional company-bound 035 reader enforces RLS in PostgreSQL. HTTP checks membership, published access and representative assignment | Staged list, scoped contact details and recent order lines, and printable Cairo-period statements | Staged create/contact edit and atomic Excel import | Native HTTP and browser create, contact/scoped import; full profile, reassignment and customer lifecycle remain open |
| `/quotations`, `/sales-documents/quotations`, quotation print/convert | `quotations`, `sales_documents`, `commercial` | `postgres_quotations`, current snapshot plus legacy pilot | Staff session and company-bound staging write login; legacy pilot bound login | Scoped legacy and unified quote reads and unified print | Unified quote writes with main-stock or custody conversion on PostgreSQL staging | Unified quote creation, preview/printing, conversion and void are verified on PostgreSQL staging. Stored commercial total 22700 reconciles after catalog price changes. Standalone historical quote writes and follow-up integration remain open |
| `/orders`, `/sales-documents/orders`, delivery and cancellation | `core`, `sales_documents`, `commercial`, `stock_custody` | `postgres_transactions` and `postgres_write` | Dedicated test actor/tenant checks. Normal app uses SQLite policy | Recent unified orders in the staged web workspace | PostgreSQL stage creates and advances main-stock and representative-custody sales documents via HTTP | Chromium and native PostgreSQL verify source-scoped stock, reservation concurrency, direct and fulfillment sales, cancellation and cash custody. Standalone historical orders and delivery scheduling remain open |
| `/orders/{id}/returns`, `/returns/{id}/{action}` | `sales_returns` | `postgres_transactions`, older return/custody write pilots | Staff session, assigned customer scope and company-bound staging writer | Staff list and branded print of posted main-stock and custody returns | Request, approve, reject and receive returns from either stock source with stock, journal and audit updates | Native Chromium and PostgreSQL staging verify partial receipt, custody and main destinations, replay, outbox rollback and stock reconciliation. New custody sales exercised through the same return cycle |
| `/customers/{id}/receipts`, refunds, wallets and handovers | `core`, `treasury`, `financial_wallets`, `customer_refunds` | Current staff staging uses shared services via `postgres_finance`, `postgres_transactions` and existing journal posting | Company-bound writer and effective finance/collection policies before replay; representative own custody | Scoped treasury, wallet balance and movement history | Atomic independent receipt/refund, wallet creation and allocation, transfer, handover request and review | Native staging / Chromium role workflow; main bucket and idempotency protected. Full production runtime remains blocked |
| `/expenses`, `/expense-categories`, `/cash-counts`, `/posting-period` | `expenses`, `cash_counts`, `posting_periods`, `treasury` | Shared validation and existing PostgreSQL staff posting services; no schema change | Own representative expenses; office approval, owner-only category and cash-count settlement/period changes | Expense history, cash count position and history, posting-period state | Expense and review, cash count capture/review, period close/reopen with atomic audit/outbox | Native staging and browser; distributed wallet cash count remains unsupported; no Daily Close; production acceptance pending |
| `/products`, `/product-categories`, `/products/{id}/settings`, commercial policy and pricing | `core`, `catalog`, `commercial` | Shared services connected to staff HTTP and existing writer | Owner mutations, accountant read, company-bound SQL controls | Active catalog and management including archived products, price tiers | Creation with inventory opening, category and price/archive settings, customer tiers and pack/policy configuration | Native HTTP, live Chromium on isolated staging and quote price preservation; catalog publishing/Commerce and production acceptance pending |
| `/products`, inventory counts, stock transfers, movements | `catalog`, `stock_custody`, `inventory_counts` | `postgres_read`, inventory/custody/dispatch reconciliation slices | Legacy RLS and role scope for comparison path | Staff stock positions, scoped transfer and count history, pending custody counts, movement and reconciliation reports, reference-cost valuation and incident JSON/CSV | PostgreSQL staff requests, batch, approve/reject, partial/full receive, recovery, custody return, physical count capture and owner review/adjust/close, reference-cost and transfer policy editing | Native PostgreSQL and Chromium verify conservation, revisions, reservation limits, valuation and company-bound writes. Schedule revisions, incident/loss review and optional overdue worker verified in staging. Movement report matches migrated SQLite output; reconciliation detects materialized drift. Catalog settings and procurement writes remain open |
| Supplier, supplier ledger, purchase orders and receiving | `procurement`, `purchase_documents`, `purchase_orders`, `supplier_accounts`, `supplier_returns` | Shared services via `postgres_procurement` and `procurement_storage`, existing 035 projections and imports | Company-bound staff RLS, role and module checks before replay | Directory, scheduled grouped orders, receipts, uninvoiced, balances, ledger | Supplier create; orders, schedule, receive/cancel, single/group invoice, payment, both return paths and cash refund | Native PostgreSQL and Chromium verify quantity/ledger reconciliation, concurrency, closed periods, wallet protection, rollback and migrated report parity. Production acceptance and wallet/custody editing remain open |
| `/trial-balance`, `/account-ledger`, `/chart-of-accounts`, `/reconciliation`, `/finance-receivables`, `/receivables` | Shared report validation, chart and ledger projections, reconciliation, receivable directory and ageing | Existing PostgreSQL journal/account projections through staff HTTP | Office-only ledger/chart/reconciliation; representative own receivables; owner-only versioned chart rename and tenant-bound writer | Staged reports, historical opening/closing projections and scoped receivables | Chart name mutation with audit/outbox and idempotency; reports read-only | Native HTTP, migrated snapshot parity and Chromium; 036 customer opening creation/import is separately staged; other opening accounts and full report workspace remain open |
| `/customers/{id}/opening-balance`, `/opening-balances/preview`, `/opening-balances/batch` | Customer opening/correction shared journal, account views and reconciliation; AF513 historical reference | Opt-in PostgreSQL 036 after verified 035 cutover | Owner posts, accountant reads, role and company scope before replay, fresh bound DB roles | Versioned history and preview, known zero distinguished | Balanced signed delta journal and atomic batch, no history deletion | Native HTTP, Chromium, scope, replay, concurrency, period and independent restore; other opening accounts/stock imports, SQLite development support and production release remain open |
| `/reports` and other report families | `reports`, analytics | Legacy comparison pilots | Scope-specific | Partial | Report only | Port remaining HTTP filters and exports; no production acceptance |
| `/fieldwork`, `/prospects`, weekly plans and visits | `fieldwork`, `growth`, `visit_intelligence`, `followups` | PostgreSQL follow-up/location comparison and schema-57 mappings | SQLite field role and assigned-customer enforcement | Pilot partial | SQLite only | C14 targets and lead transfer. Port field workflows, weekly configuration and action permissions |
| `/location/*`, Android field routes | `location`, `mobile_connectivity` | Field tables migrate with archived device credentials; legacy reference-visit reads | Session/device/tenant checked by SQLite routes | SQLite runtime, legacy visit projection | SQLite GPS ingestion; commercial offline write parity open | C14 history preserved and device requiring re-enrollment. PostgreSQL ingest/policy and device acceptance open |
| `/business-intelligence`, sales and performance analytics | `business_intelligence`, `performance`, `finance_workspace` | Data mappings and partial finance projections | SQLite company and read restrictions | No full operational PostgreSQL equivalent | SQLite actions only | Port current reports and explainable actions |
| `/notifications`, scheduled notification workers | `notifications`, `web_push`, `push_tests` | Historical subscriptions/deliveries and read markers | Comparison pilot and existing SQLite authorization | Pilot markers | SQLite runtime delivery/read writes | PG snapshot preserves history and omits provider credentials; re-registration and native FCM pending |
| `/api/v1/master/companies/{company}/event-automation/*` and workers | `automation`, `server` | Snapshot rule/run maps only | SQLite master and action-level guards | SQLite only | SQLite work in a write transaction | Populated 035 transfer. Port scheduling, retries, actions and authorization |
| `/live-state`, `/outbox-revisions`, heartbeat | `cloud_connectivity` | `postgres_live_state` scoped owner fixture | Restricted owner projection | Test-only PG state | Existing writes are partial outbox events | C08 evidence; add per-object authorization, delivery, recovery and client integration |
| `/api/v1/blanca/catalog`, checkout, orders and management | `online_commerce`, `blanca_gateway` | `postgres_online_commerce` on 035 | Loopback fixture customer binding and management role checks | Real isolated HTTP | Atomic isolated checkout and publication | C10 catalog/checkout/order visibility. Public auth, integration, general execution and live scenarios open |
| `/api/v1/blanca/affiliate`, partner management and payout requests | `affiliate`, `blanca_gateway` | `postgres_affiliate` | Explicit partner scope and company owner checks in staging | Estimated commission | Nonfinancial requests and decision fixtures | C07/C10 staging. Financial liability, payout, refund, reconciliation and provider acceptance open |
| Migration, backup and restore CLI | `operations`, `operational_preflight` | `current_snapshot`, `postgres_migration`, `postgres_recovery` | Test-only import verifies dedicated clusters; fresh app and device sessions | 94 mapped-table fingerprints | Synthetic transaction and native staging backup/restore | C12/C14; populate all legacy tables, reconcile all operational variants and rehearse approved runtime cutover/restart/rollback |

The older comparison pilot deliberately retains SQLite as the reference and checks only mapped fields. Every production HTTP handler and worker affected by M280 still needs PostgreSQL routing and native data access. Current migration and recovery results do not change this limitation.


## PostgreSQL-only HTTP staging entrance

Prepare a synthetic C14 snapshot using the existing rehearsal and two independent disposable PostgreSQL clusters. With test environment, the existing mandatory source/restore DSNs and disposable-cluster confirmation configured, start the existing server command.

```sh
python -m madar.server --bind 127.0.0.1 --port 8080 --postgres-staging-schema "$MADAR_STAGING_SCHEMA"
```

The schema name must be a dedicated `madar_pilot_c14_` schema with a 32-character hexadecimal suffix and migration 035. The existing web entry point at `/` serves a bounded staff workspace for main-stock sales documents, unified quotations, independent receipts and customer statements. It has the standard login and shared operations components. Storefront, master workspace and live event polling remain outside this runtime. The covered endpoints are `/healthz`, `/readyz`, `POST /api/v1/login`, `POST /api/v1/logout`, `GET /api/v1/me` and these company routes:

- `GET /api/v1/companies/{company}` and the authenticated company logo
- `GET /customers` and `GET /customers/{id}`
- `GET /customers/{id}/account` for contact details, recent order lines and the account statement
- `GET /customers/{id}/statement` with optional `from` and `to` by Cairo date
- `GET /companies/{company}/customers/{id}/print` outside the API prefix, with the same date filters
- `GET /quotations` and `GET /quotations/{id}`
- `POST /sales-documents/quotations` and `POST /quotations/{quote-line}/{convert|void}` for unified quotes
- `GET /companies/{company}/sales-documents/{quotation-document}/print` outside the API prefix
- `POST /orders/{line}/returns`, `POST /returns/{reference}/{approve|reject|receive}`, and `GET /companies/{company}/returns/{reference}/print` outside the API prefix
- `POST /customers/{customer}/refunds` for a customer-level cash refund
- `POST /sales-documents/orders`
- `POST /orders/{order-line}/{approve|ready|ship|deliver|cancel}` for a sales document
- `POST /customers/{id}/receipts`

Reads apply company and representative scope. The custom restricted-read workspace still needs implementation. Writes use the same session cookie, response contract and idempotency key used at the existing API. The receipt route fingerprints the original path and body so that commands imported from SQLite remain replayable. Start the test with `PYTHONPATH=tests:. python -m unittest -v test_postgres_http_staging`, or use the strict staging runner.


## Company-bound account reader

The PostgreSQL HTTP staging server accepts `--postgres-staging-account-read-config PRIVATE_JSON` for customer detail, account, statement and printable statement data. It uses the existing tenant-bound transaction contract. Provide a private JSON object keyed by company ID, each with `user` and `password` fields for that company's dedicated PostgreSQL login. The reader connects to the same staging database as the server. A company missing from the configuration or a reader with missing permissions receives an unavailable response.

With the existing staging variables set, provision a fresh database login without ownership, role memberships or grants, then bind it through the staging command.

```sh
python -m madar.postgres_account_reader "$MADAR_STAGING_SCHEMA" "$MADAR_READER_LOGIN" "$MADAR_STAGING_COMPANY"
python -m madar.server --bind 127.0.0.1 --port 8080 --postgres-staging-schema "$MADAR_STAGING_SCHEMA" --postgres-staging-account-read-config "$MADAR_READER_CONFIG"
```

The binder grants column-level reads for the account projection. Logs and Git history must stay free of credentials. The staging service still uses its existing connection for configuration, catalog, commerce and other business writes. Authentication has a separate optional staging login. Printed branding comes from the existing settings lookup. Full least-privilege service separation and write policies remain M280 work.


## Dedicated authentication login

Create a fresh PostgreSQL login without ownership, memberships or grants and bind it on the disposable schema. Provide a private JSON object with its `user` and `password` to the staging server. Store this configuration outside Git.

```sh
python -m madar.postgres_auth "$MADAR_STAGING_SCHEMA" "$MADAR_STAGING_AUTH_LOGIN"
python -m madar.server --bind 127.0.0.1 --port 8080 --postgres-staging-schema "$MADAR_STAGING_SCHEMA" --postgres-staging-auth-config "$MADAR_AUTH_CONFIG"
```

This login reads the authentication columns of `users` and reads, inserts and deletes rows in `sessions`. The HTTP runtime rejects missing or expanded permissions. The business connection still checks staff authorization and posts operations. Across both connections, a transaction-scoped advisory lock lets an admitted write finish before logout and prevents revoked sessions from reaching idempotency replay. The account-reader configuration can be used alongside the authentication login. Production remains guarded.


## Company-bound independent receipt writer

A disposable C14 schema on migration 035 can use a dedicated PostgreSQL writer per company for the independent customer-receipt endpoint. Supply a private JSON file keyed by company ID with a `user` and `password` for each writer. The auth and account-read options can be used simultaneously.

```sh
python -m madar.postgres_receipt_writer "$MADAR_STAGING_SCHEMA" "$MADAR_RECEIPT_LOGIN" "$MADAR_STAGING_COMPANY"
python -m madar.server --bind 127.0.0.1 --port 8080 --postgres-staging-schema "$MADAR_STAGING_SCHEMA" --postgres-staging-receipt-write-config "$MADAR_RECEIPT_CONFIG"
```

Role binding installs disposable database policies and grants insert access only to receipt-side relations. The sequence helper uses fixed schema references and takes the staging locks shared with the existing writer. The transaction uses the existing receipt rules, closes over the authenticated actor, and rolls back the receipt, journal, audit, outbox and replay record together. Role absence or insufficient permission fails closed in configured mode. Staff sales, main-stock and custody returns and cash refunds use the separate sales writer when configured. The schema-wide sequence locks are a staging compatibility mechanism. Production write isolation and live acceptance remain open.


## Company-bound staff sales writer

Bind a dedicated staging login to each company and set `--postgres-staging-sales-write-config` to a private JSON object keyed by company ID. Each entry contains the login's `user` and `password`.

```sh
python -m madar.postgres_sales_writer "$MADAR_STAGING_SCHEMA" "$MADAR_SALES_LOGIN" "$MADAR_STAGING_COMPANY"
python -m madar.server --bind 127.0.0.1 --port 8080 --postgres-staging-schema "$MADAR_STAGING_SCHEMA" --postgres-staging-sales-write-config "$MADAR_SALES_CONFIG"
```

The configured role handles unified quote issuance, void and conversion alongside staff order creation, direct invoices, bundled receipts and main-stock and representative-custody fulfillment steps. Quote conversion applies the original commercial terms and publishes the existing events in the same transaction as the order and applicable stock and accounting changes. PostgreSQL policies restrict quote updates to issued lines and verify the matching conversion order. Online order fulfillment preserves the existing attribution event. Online checkout and online approval retain their existing staging paths. The allocator serializes writes with the receipt and existing sales paths using the same lock order. Row-level policies isolate companies and the stock projection enforces the company binding. The lock strategy and its provisioning remain specific to disposable staging.

### Company-bound sales returns and cash refunds

Use a fresh staging sales login with the current binding to pick up the additional column grants and policies. The configured writer uses the same lock order and company binding for sale return and refund sequence allocation. The return transition posts the received quantity, customer ledger effect, replay record and outbox in one transaction. Refunds check outstanding customer credit and the main cash balance before posting an independent AR/CASH journal entry. The applied return updates the linked affiliate estimate. Unallocated customer refunds hold the synthetic estimate under the existing affiliate rule. Custody sales returns now reuse the same return engine and company-bound writer, with pre/post verification of the total, main and representative projections. Received stock locations are filtered in the representative workspace. Wallet-selected refunds, affiliate payouts and commerce providers require separate acceptance.

### Company-bound stock transfer writes

The same staging sales login now handles the single/batch stock-transfer routes and approval, rejection, receive and recover actions under the existing inventory action policy. The representative can request a return and receive their own dispatch. The office can issue or recover shipments and review requests. The fixed transaction lock includes transfer policy settings and the ledger relations. New transfers, movements, audit and outbox share one transaction; the total company stock is conserved across main, transit and representative positions. The bounded browser list and forms exercise requests and receipt. The approved policy already stored in PostgreSQL controls automatic dispatch; editing that setting still requires acceptance. Schedule revisions, detailed history, incident loss settlement and optional isolated overdue processing passed native staging, with Chromium acceptance of the report and review path.


### Local schedule continuation (baseline 0145b85)
Schedule revision API and staging UI implemented, native PostgreSQL acceptance pending. The shared contract and SQLite HTTP regression passed. The scoped function requires a fresh staging sales binding; no production activation. Incident reporting, loss settlement, detailed history, overdue worker and full regression remain open.

### Local incident continuation (baseline bc6e4b8)
Implemented staging incident creation and review, stock reconciliation, scoped history/detail and filtered JSON report, plus existing staging transfer UI actions. Native PostgreSQL and browser acceptance remain pending; fresh company writer binding required. Dedicated report UI/CSV, overdue processing, full transfer history and production cutover remain open. Local contract/SQLite HTTP tests only; M280 remains blocked.

Local overdue/reporting continuation: staging-only opt-in collector and atomic audit/outbox, scoped paginated transfer history, incident CSV and report UI implemented. Native acceptance and notification inbox/push remain open; M280 BLOCKED.

### Native stock reporting acceptance

The owner continuation passed actual native PostgreSQL after correcting recursive incident INSERT RLS through the dispatch view. A narrow scope-checked validation function confirms the amount and reporter against the current progress without recursive expansion. Existing command replay protection and company-bound writer lock order are preserved. Chromium executes schedule changes, representative reporting, office review and report refresh. The opt-in server worker was started and observed to persist a fresh revision alert; the collector emits audit/outbox once per schedule revision under concurrency. The central notification projection and actual phone delivery remain separate M280 acceptance work.

### Staff field operations
Shared fieldwork, visit location, followups and growth services now use the isolated PostgreSQL staff writer with explicit company binding, field-action authorization and scoped plan deletion. Endpoints: /fieldwork, /weekly-plan-items, /weekly-plans/{id}/{action}, /visits, /field-targets, /followups, /missed-visit-followups/{id}/complete and /field-prospects. Native HTTP cases in test_postgres_field_runtime verify plan lifecycle, manual followup lifecycle, location and prospect conversion/first sale. Missed visit PostgreSQL acceptance, policy administration, tracking sessions, inbox and actual phone delivery are not certified. M280 remains blocked.

### Field inbox and missed visits
The same shared inbox query and user-specific markers run on isolated PostgreSQL. GET /notifications and /notifications/{event}, POST /notifications/{event|all}/read; filters, audience restriction, user-specific read state, and assignment events are verified via native staff HTTP. Chromium confirms the plan approval inbox in the actual staging UI. Missed visit completion now has native test evidence, including one-time completion. The inbox does not imply push delivery, and production and cross-platform acceptance remain blocked.

### Daily operations, performance, intelligence and bounded automation
GET /today (representative), /delivery-overview, /delivery-performance and /delivery-performance/orders (office), /reports, /business-intelligence (module gated), /field-performance; POST /field-performance-policy and /field-territories (owner). Shared SQL and accounting calculations with PostgreSQL adapter, role scoped and Cairo period windows. Existing web panels integrated in isolated staging. Master-only /event-automation, /automatic-followups and /visit-location use validated shared services and isolated serialized writes; /master/automation-companies only lists companies to platform master. The opt-in one-shot worker requires explicit separate test clusters; no scheduled background or production worker is certified. Native evidence is partial, not live acceptance. Fresh field/scoped writer binding required.

### Tracking lifecycle
Existing /location/devices, /location/devices/{id}/revoke, /location/sessions and /location/sessions/{id}/{stop|events}, /customers/{id}/tracking-sites and tracking-evidence, owner session listings/route and scoped analysis are implemented in PostgreSQL isolated staging; master /location-policy. Staff writer company binding plus tracking actor restrictions; no direct front-end DB access. Synthetic native HTTP and Chromium verify lifecycle, scoped route and recovered offline GPS events, not Android hardware/native FCM or live cross-platform acceptance. No production activation.

### Scoped connectivity, access and invoice print

GET /connectivity, /mobile/status, /mobile/field-access, /live-state and /live-summary use authenticated staging PostgreSQL and scoped projections. Owner-only /outbox-revisions; restricted profiles receive access-only state and allowlisted restricted views. Master-only /access draft/publish uses shared validation and serialized PostgreSQL transactions. Unified /sales-documents/{id}/print verifies posted ledger and tenant/representative scope. Controlled browser polling refreshes scoped summaries; it is not full event replay, Android synchronization, or production acceptance. Evidence must match the source revision; M280 remains blocked.

### Master settings

Master-only /workflow, /workspace and /branding read and serialized write routes share SQLite services with PostgreSQL adapters. Old orders retain their workflow version; contact policy and branded print titles/identity read published settings. Staging browser exposes these supported editors; navigation customization is not applied by the flat staging workspace. Company activation, member administration, full Studio and production runtime gates remain open.

### Account creation and basic appearance

GET/POST /members for owner only, only on already bound companies, in isolated staging administrative transaction with runtime membership locks and shared password hashing. No arbitrary role promotion, existing email linking, account deletion or new company activation. POST /me/appearance uses authenticated user and row lock for revision-safe basic palette/font preferences. Four experience and company/role preferences are separate gaps. Production administrative least privilege remains to be accepted.

### Isolated company activation

Master GET/POST /master/companies uses shared company provisioning and durable pending marker. Company read/write/print requests deny pending tenants, including after restart without a loaded binding. Private operator binder uses existing scoped sales writer grants, verifies the candidate map including existing tenants, atomically replaces private configuration, and requires runtime restart. Independent customer receipt uses configured scoped receipt or sales writer; scoped account statements for new companies stay isolated. Existing legacy staging fallback paths are not production acceptance. M214/M215 partial; no production change.

### Employee session lifecycle

Owner/master POST /members/{id}/revoke-sessions (company-scoped, explicit confirmation) invalidates existing sessions for single-company representative/accountant accounts only. Per-user creation lock plus existing shared/exclusive session locks ensure in-flight commands finish and old-token retries fail; re-authentication remains possible. No account deletion, global multi-company suspension, device credential rotation, MFA or production approval.

### C14 BLANCA integrated staging

Explicit C14 loopback gateway on the same PostgreSQL HTTP server/DSN and configured company writer, shared test-only commerce/affiliate engines and staff fulfillment. Fixture-only customer/partner link allowlists; owner management and session-locked checkout. Public catalog/checkout, publication, stock reservation and order revenue, channel marker, partial return and affiliate estimate exercised together. No production public identities, payment/shipping, dedicated commerce service DB grants or commission payout accounting. Default routes stay closed without explicit gateway; M280 not closed.

### Commerce identities 037

Disposable additive migration preserves original 035 snapshot contract and 036 opening balances; fresh bindings required. Owner default-off signup policy, DB-persisted pending non-staff identity, verified owner review (new customer or explicit existing matching contact), optional partner eligibility, persisted rate counters, session revocation and disabled referral denial. Existing C07/C14 fixture mode still supported. Chromium registration, purchase and revoked browser privacy; HTTP concurrent signup, tenant denial, restart and rate limit. Email ownership verification and least-privilege commerce service writer remain production gates.
