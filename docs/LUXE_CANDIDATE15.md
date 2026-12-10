# Candidate 15 — Smart Notification Engine

Base: Candidate 14, SQLite schema 56, core version dev.27 unchanged. Local candidate, not stable or merged.

## Implemented
- Existing notification inbox and Web Push delivery retained. The shared SQLite inbox query now classifies visible events by sales, finance, field, inventory; priority high (pending operational action / shipment issue) or normal (information). Audience rules are unchanged for existing events. No configurable recipient routing or priority rules yet.
- GET notifications supports category/priority filters with existing status/page parameters. Total, unread and high-priority unread counts remain global to the user's active inbox, independent of filters. Per-user read markers are retained; read-all marks all active visible notifications, not just filtered results.
- Automation-created open follow-ups now surface as a notification to the currently assigned rep via the actual `followup.created` audit and successful automation run. No additional audit record or duplicate delivery path. Completed follow-ups disappear. Reassignment uses existing customer assignment scope.
- LUXE notification center has compact responsive rows, priority indicators, local per-user/company filter preferences, refresh on entry, and existing 45-second visible-page polling. Navigation refetches current event first; expired items cannot open stale operations. Orders open their exact 360 record; handovers, expenses, returns and weekly plans target the record when present in the loaded workspace; stock transfers retain their original exact routing. Automation follow-up opens the customer's tasks tab (profile feed remains bounded). Missing targets ask for refresh; no automatic financial decision. Read-marking and device controls require notifications write permission; old restricted read projections remain in force. Web Push claims now reject users whose restricted read scope excludes the legacy inbox.
- Existing push sender, service worker, device subscription and diagnostic flow retained. Tests exercise local delivery with a fake provider, not actual handset/FCM. No new Android build, no notification scheduling/deployment, no preference sync or configurable delivery rules. Existing PostgreSQL compatibility still unresolved; no new migration.

## Verification
- `node --check web/app.js`: pass.
- 14 targeted backend tests pass (3 new notification tests, 5 event automation tests, 6 existing notification/stock/push regressions). Evidence in `docs/unified/evidence/luxe-candidate15-backend.log`.
- 3 browser scenarios pass (1440px and 390px owner: category filtering, exact order, handover and plan; 390px rep: automation notice and customer task). Browser test loads actual HTML/CSS/JS with preview selector enabled and bridges fetch to isolated HTTP/SQLite; no API payload mocks. No horizontal overflow or captured JS page errors in these cases. Evidence in `docs/unified/evidence/luxe-candidate15-browser.log`.
- Full regression suite, production HTTPS push, native Android, PostgreSQL and pixel-perfect reference acceptance not performed. Do not deploy as stable or overwrite newer GitHub work.
