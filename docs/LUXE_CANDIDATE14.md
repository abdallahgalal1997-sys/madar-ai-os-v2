# Candidate 14 — Event & Automation Engine

Baseline: MADAR-UNIFIED-OS-LUXE-GLASS-CANDIDATE-13. SQLite migration 056 (additive). Core version remains dev.27; this is not a stable release.

## Contract
- Master Control → company → Automation Studio → Event Engine.
- One active rule per supported event: `invoice.posted`, `receipt.posted`, `visit.recorded`. Optional assigned-customer condition; follow-up type, note, and due date 0–30 days from **processing**, not from original event. No arbitrary code, destinations, financial actions or messages.
- Rule activation begins at the latest audit ID in the company; no replay of older events. Disabling a rule stops processing its remaining events; reactivation requires creating a new rule and does not replay the disabled interval. Existing follow-ups remain. Grouped invoices may have one source event per child invoice, hence one follow-up per matching event, not per customer or group.
- Process committed audit events in order, at most 20 per invocation. Current company membership, field write permission, and customer scope of the original event actor are rechecked. Missing/forbidden sources are permanently skipped and logged. The follow-up is created through existing domain logic and currently has the existing `manual` source classification; automation provenance is recorded separately in `automation_runs`.
- Cursor, follow-up and execution history commit atomically. A transient/unexpected failure rolls back the batch; next invocation retries it. Concurrent drains serialize through SQLite write transactions. No independent retry/backoff/dead-letter system yet. Master log shows last 100 executions and pending count.
- The design borrows bounded typed events, explicit activation, permissions checks and audit from AlFaris 5.1.3 phase6-automation. It is not a direct port or its full workflow runtime.

## Local processing / optional scheduling
Manual confirmed processing in the UI or a trusted local deployment operator may run (replace placeholders, never run against a PG-pilot deployment):

```sh
python -m madar.automation_worker --database /absolute/path/madar.sqlite3 --company COMPANY_UUID --master-email EXISTING_MASTER_EMAIL --sqlite-primary
```

The CLI requires an existing migrated SQLite database and actual master account, processes one bounded batch, prints counts and exits. It relies on trusted OS/database access, not web login. A host scheduler can invoke this command periodically using the service account and correct working directory; no scheduler has been installed or enabled by this candidate. Monitor failures and pending count. Do not use on PostgreSQL pilot/dual runtime. New HTTP routes reject the pilot explicitly. PostgreSQL migration parity remains outstanding.

## Verification
13 targeted unittest cases passed, including 5 new event tests, permissions, migration, and previous workflow/follow-up regressions. Browser automation passed at 1440 and 390 px using actual isolated SQLite and HTTP via test bridge. No production data used. No comprehensive suite, Android device or PostgreSQL run. Visual match is not certified.

Before upgrading real data take a validated backup. To roll back the executable to Candidate 13, use the pre-upgrade SQLite backup (older executable rejects schema 56); reconcile subsequent real transactions before restoration. Disabling rules does not reverse transactions or erase created follow-ups. No GitHub changes.
