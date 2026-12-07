# Foundation 08B — partial

## Operation
Master → company → modules and roles. Switch procurement or advanced analytics on/off, create a named restriction template using rep/accountant as its immutable base, select permitted write groups, assign to matching members, save draft and publish. Draft is inert until published; stale draft/version is rejected. Unassigned members and existing companies preserve legacy behavior by default. The owner is not assignable. Removing an assignment restores the original base privileges, so publish only after review. The original role and customer scope always apply.

## Security boundaries
- `master_access.guard` gates company API writes before any operation or idempotency processing. A restricted template denies unknown write groups. This is an additional restriction, never a permission grant. Some operations span multiple business functions (e.g. selling affects inventory and ledger); the initiating action group controls the command, not each internal side effect.
- Optional modules: supplier/procurement endpoints and advanced business intelligence endpoint. Basic/legacy reports and shared journal, inventory and company data are not isolated by these switches. Pending workflows may be inaccessible while procurement is disabled; re-enable to finish them. No data deleted.
- Read-only profiles retain their base-role read scope; no custom role read or per-action approval policy yet. Profile assignment applies to company API calls, not global login/appearance. UI displays profile restrictions, but individual form buttons may remain visible and server rejects restricted writes. Existing automatic background actions are not stopped by this policy.
- The master preview lists proposed switches and write groups; it is not an impersonation or a complete effective permission simulator. History records publication versions but there is no one-click restore for access configurations yet.

## Verification
`PYTHONPATH=.:tests python -m unittest test_master_access test_master_workspace -v` — 8 passed. `node --check web/app.js` passed. `python tests/browser_access_v2.py` — desktop and mobile editor, draft/publish and owner navigation hiding procurement passed via Chromium API proxy. Upgrade 53→54 tested. No full regression, PostgreSQL, or Android real-device tests. Backup before upgrade. No live deployment.
