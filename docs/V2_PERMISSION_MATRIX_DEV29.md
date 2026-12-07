# Dev.29 — Current SQLite permission matrix (source-reviewed)

This describes the **existing** three base company roles, not a claim that every V6 role is implemented or every route independently tested. O = owner, A = accountant, R = rep, M = master. `R own` means existing customer, custody, actor or session scope as enforced by the named engine. Master is not implicitly a member of companies. All company routes require company membership; absent membership yields 404. The legacy custom write profile intersects, never elevates, base role. Restricted read profiles are read-only and only expose the selected four allowlisted projections; all other company API reads and document/CSV routes are denied (logo permitted). Legacy write-only profiles retain base-role reads. Only procurement and advanced analytics currently have optional module switches. The base roles below are a source inspection inventory; route-level behavioral certification remains open. No new commercial or accounting policy is activated.

## Company API GET — base role and data scope

Prefix `/api/v1/companies/{company}` unless noted. Grouped routes share permission conditions.

| Route(s) | Base access | Enforcement / qualifier |
|---|---|---|
| root workspace | O/A/R | `server.workspace`, customer/order/custody scope, restricted projection replacement |
| `/restricted-view/{customers,catalog,orders,receivables}` | O/A/R with explicit restricted profile | selected view only; owner currently cannot be assigned a restricted profile |
| `/location/sessions`, `/location/sessions/{id}/route` | O | `tracking_report`, `tracking_route` |
| `/location/sessions/{id}/analysis` | O/R own | `visit_intelligence.readable_session` |
| `/customers/{id}/tracking-sites` | O/R own | `location.customer_sites` |
| `/orders/{id}/history` | O/A/R own | `core.permitted_order` |
| `/customers/{id}/{profile,statement}` | O/A/R own | `customer_profiles`, `customer_statements`, `core.permitted_customer` |
| `/push`, `/push/test/{id}` | O/A/R | own subscription/session and company; diagnostic status ownership |
| `/notifications`, `/notifications/{id}` | O/A/R | audience and recipient in `notifications.INBOX`; restricted profiles denied |
| `/today` | R own | `today.workspace` |
| `/delivery-overview`, `/delivery-performance`, `/delivery-performance/orders` | O/A | `today` |
| `/financial-wallets` | O/A | `financial_wallets.workspace` |
| `/finance-receivables`, `/receivables` | O/A/R own | `finance_workspace`, `receivables` |
| `/followups` | O/A/R own | `followups` |
| `/field-performance`, `/field-prospects`, `/fieldwork` | O/A/R own | `performance`, `growth`, `fieldwork` |
| `/stock-custody-counts` | O/A | `inventory_counts.pending_custody` |
| `/stock-custody/{rep}/products/{id}/counts` | O/A/R own custody | `custody_scope` |
| `/products/{id}/inventory-counts` | O/A | `inventory_counts.workspace` |
| `/products/{id}/inventory-ledger` | O/A/R own custody | `inventory_ledger`, R cannot use `all` or `main` |
| `/stock-transfers`, `/stock-transfers/{id}`, `/stock-transfers/{id}/incidents`, `/stock-transfers/{id}/incidents/{incident}` | O/A/R own | `stock_custody`, `stock_dispatch_incidents` |
| `/inventory-valuation` | O/A | `inventory_valuation` |
| `/suppliers/{id}/uninvoiced-receipts`, `/suppliers/{id}/statement`, `/supplier-balances`, `/purchase-documents`, `/purchase-orders`, `/procurement` | O/A | procurement module + domain role checks |
| `/item-report` | O/A/R own | `item_reports`, additional office-only filters |
| `/cash-counts`, `/posting-period`, `/chart-of-accounts`, `/sales-margin`, `/stock-reconciliation`, `/reconciliation`, `/account-ledger`, `/trial-balance` | O/A | domain role checks |
| `/stock-dispatch-incident-report` and `.csv` | O/A | `stock_dispatch_incidents` |
| `/business-intelligence` | O/A/R own | analytics module + `business_intelligence` |
| `/reports` | O/A/R own | `reports` |
| `/companies/{company}/logo` (non-API) | M or O/A/R | `branding.logo`; safe logo exception |
| `/companies/{company}/{quotations,orders,returns,customers,sales-documents}/{id}/print`, `/companies/{company}/orders/{id}/print-with-receipts` (non-API) | O/A/R own | permitted customer/order/quote; posted document status; restricted reads denied |

## Company API POST — base role and restrictive write groups

Every matched command passes `master_access.guard_command` before engine execution or replay. Group requirements are additional to the base role below. The members action is owner-only and intentionally not a custom-profile grant. Procurement routes additionally require the procurement module. No arbitrary unknown group is granted to restricted profiles.

| Route(s) | Base access | Group / conditions |
|---|---|---|
| `/location/devices`, `/location/sessions`, `/location/sessions/{id}/{stop,events}` | R own | field; session/device credential |
| `/location/devices/{id}/revoke` | O/R own | field |
| `/customers/{id}/tracking-sites` | O | field |
| `/posting-period/{close,reopen}`, `/chart-of-accounts/{code}` | O | finance |
| `/push`, `/push/test`, `/push/unsubscribe`, `/notifications/{all,id}/read` | O/A/R own | notifications |
| `/members` | O | owner-only, no overlay grant |
| `/customers`, `/customers/import` | O | customers |
| `/customers/{id}/profile` | O/A | customers |
| `/customers/{id}/commercial` | O | customers |
| `/customers/{id}/receipts` | O/A/R own | collections |
| `/customers/{id}/refunds` | O/A | collections |
| `/products`, `/product-categories`, `/products/{id}/{settings,commercial,reference-cost}` | O | inventory |
| `/commercial-policy`, `/sales-teams`, `/sales-team-members` | O | sales |
| `/sales-documents/{orders,quotations}`, `/orders/batch`, `/quotations/batch`, `/orders`, `/quotations`, `/quotations/{id}/{convert,void}` | O/A/R own | sales; unified order with receipt also collections |
| `/orders/{id}/{approve,delivery-schedule}` | O/A | sales |
| `/orders/{id}/{ready,ship,cancel}` | O | sales |
| `/orders/{id}/deliver` | O/R own | sales; receipt also collections |
| `/orders/{id}/returns` | O/A/R own | sales |
| `/returns/{id}/{approve,reject,receive}` | O/A | sales |
| `/stock-transfer-settings` | O | inventory |
| `/stock-transfers`, `/stock-transfers/batch` | O/A/R own | inventory; R return only |
| `/stock-transfers/{id}/{approve,reject,schedule,recover}` | O/A | inventory |
| `/stock-transfers/{id}/receive` | R own | inventory |
| `/stock-transfers/{id}/incidents` | O/A/R own | inventory |
| `/stock-transfers/{id}/incidents/{incident}/{approve,dismiss}` | O | inventory |
| `/stock-custody/{rep}/products/{id}/counts` | O/A/R own custody | inventory |
| `/stock-custody/{rep}/products/{id}/counts/{count}/{adjust,close}` | O | inventory |
| `/products/{id}/inventory-counts` | O/A | inventory |
| `/products/{id}/inventory-counts/{count}/{adjust,close}` | O | inventory |
| `/suppliers` | O | procurement |
| `/purchase-documents`, `/purchase-documents/{id}/schedule`, `/purchase-orders`, `/purchase-orders/{id}/{receive,cancel}`, `/suppliers/{id}/{invoices,payments,refunds}`, `/supplier-receipts`, `/supplier-receipts/{id}/{invoice,returns,unbilled-returns}` | O/A | procurement |
| `/financial-wallets` | O | finance |
| `/financial-wallets/{transfers,handovers}` | O/A | finance |
| `/financial-wallets/receipts` | O/A | finance AND collections |
| `/cash-counts` | O/A | finance |
| `/cash-counts/{id}/{adjust,close}`, `/expense-categories` | O | finance |
| `/expenses` | O/A/R own custody | finance |
| `/expenses/{id}/{approve,reject}`, `/handovers/{id}/{approve,reject}` | O/A | finance |
| `/handovers` | R own | finance |
| `/weekly-plan-items`, `/weekly-plan-items/{id}/remove`, `/visits`, `/weekly-plans/{id}/submit` | R own | field |
| `/weekly-plans/{id}/{approve,revise}` | O/A | field |
| `/followups`, `/followups/{id}/{complete,reschedule}`, `/missed-visit-followups/{id}/complete` | O/A/R own | field |
| `/field-targets`, `/field-performance-policy`, `/field-territories` | O | field |
| `/field-prospects`, `/field-prospects/{id}/advance` | O/R own | field; conversion to customer owner-only |

## Global / master / non-HTTP

- Public health/readiness/static endpoints intentionally expose only readiness or public assets; login is public with credential verification. Logout revokes session and push subscription. `/api/v1/me` and `/api/v1/me/appearance` require identity and return/update that user's data only.
- Master GET `/master/companies` and company `{access,overview,workspace,configuration-status,location-policy,branding,workflow}`; POST company provisioning, `{access,workspace,workflow}/{draft,publish}`, `location-policy`, `branding`, `automatic-followups`, `visit-location`: master-only. Prefix `/api/v1`. Master configuration does not grant a role's base access.
- Push acknowledgement `/api/v1/push-tests/{id}/ack` is capability-token based, secure transport only; does not read business data. Business push claim and queued diagnostics now recheck current access and company membership, not only the subscription's initial permissions. Already-dispatched provider requests cannot be recalled. Subscriptions are retained and eligible queued events may resume after an explicit restoration of read access; their normal TTL still applies.
- Current permission model has not been migrated to PostgreSQL runtime; SQLite checks are not a substitute for PostgreSQL role/row-level security. Role expansion, independent read/write groups, all-module switches, exhaustive per-route negative tests and any business-policy decisions remain open.

## Dev.31 additive route delta

| Route | Base role | Write group |
|---|---|---|
| `/customers/import/workbook`, `/customers/import/preview` | O | customers (read-only preview; no command record) |
| `/financial-wallets/refunds` | O/A | finance AND collections, also on replay |
