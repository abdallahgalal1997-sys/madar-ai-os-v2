# Foundation 05 — Finance & Receivables (0.120.0-dev.12)

## Implementation
- Shared finance tabs for overview, debtors, collection history, treasury/custody, expenses, and (administrative roles only) cash count, chart of accounts and posting period.
- Overview reads existing /reports and separates period activity from current balances; handover and expense approvals use original write endpoints. No new financial posting logic or schema migration.
- GET /finance-receivables computes scoped positive balances, credits separately, next open collection followup status, balances by assigned representative, and estimated age buckets. Age estimate offsets credits against oldest debits solely for analytical purposes. It is **not** contractual invoice due-date ageing and changes no payment allocations. Missing or future posting dates cause the entire positive balance for that customer to be classified unknown. The totals reconcile to the existing customer account ledger.
- /receivables adds optional followup=all|overdue|today|future|unscheduled, Cairo date, applied server-side before pagination. Customer actions open existing scoped Customer 360. Collection history uses posted receipt transactions, not invoice totals.
- Treasury and expense records use responsive rows, retain role scope and existing approval/idempotency safeguards. Tabs survive workspace refresh; existing navigation shortcuts activate correct tab.

## Verification
- SQLite targeted tests: 11 passed (age boundaries, missing dates, scope, followup filtering, existing receivables search, handover/expense/journal/cash counts/report regressions).
- Chromium desktop 1440 and mobile 390: owner on both, representative and accountant on mobile. Browser test uses a local API proxy and synthetic data; records independent collection from debt list, checks balance, approves handover and expense, verifies server state and role restrictions.
- JS syntax check. No database migration. Not a full regression or PostgreSQL/physical Android acceptance.

## Remaining
- Multiple cashboxes, wallets and bank accounts, transfers between accounts, configurable payment methods, customer opening balance import and unified administrative amendment/approval center are not added in this iteration. Existing cash count reconciliation and posting period mechanisms are preserved; no claim of full accounting compliance.
- Actual contractual ageing requires agreed payment terms/due dates and a policy for allocating unlinked credits. Performance on large production ledgers and PostgreSQL parity remain unverified.
- UI currently uses existing roles; no new role or permission model introduced. Existing finance records are not changed by the new read endpoint.
