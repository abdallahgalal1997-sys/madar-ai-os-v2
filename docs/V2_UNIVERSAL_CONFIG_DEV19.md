# Dev.19 — Universal Configuration (partial)

Base: 0.120.0-dev.18. SQLite schema remains 54; optional workspace JSON extensions are backwards-compatible with existing saved configurations in the new application. No automatic conversion of existing customer records. Existing company records, permissions and workflow engines remain in place.

## Operation
Master > Company > Workspace configuration. Select role and up to four distinct mobile shortcuts; More is always present. Unavailable modules are omitted from actual navigation. Phone and address can be individually required at the company level. Name remains mandatory. Required fields are validated on the server for customer creation, contact updates and prospect conversion; existing incomplete customers remain readable and transact normally. The prospect region is currently carried over into the address field, as before. No arbitrary fields or conditional form rules.

Invoice/quotation/statement titles are configurable, escaped as text, and applied at print time, including reprints of historical documents. Financial data and reference suffixes are not modified. No freeform document designer or snapshot of historical presentation settings. Draft changes are inactive until published. Restore a prior version by making it a draft and publishing it. Older app versions may reject edited extended configuration on publish; backup before deployment or rollback.

CRM profile and directory hide selected collection, sales, contact and followup actions when the published restrictive profile denies writing. Other screens may still display denied actions, which the server checks under the existing access guard. No fine-grained read isolation or role elevation. Configuration status is master-only metadata (schema/app version, configuration revisions and drafts); not a live uptime, device, or sync monitor.

## Verification
- 8 previous master workspace/access Python tests passed; 9 targeted new configuration, growth, contact, branding tests passed. `node --check web/app.js` and Python compile check passed.
- 5 Chromium scenarios: configure/publish on desktop and mobile, rep custom navigation, required customer form, restricted CRM actions. API proxy to live local SQLite test server; not a real Android device.
- Full regression, production data, PostgreSQL and APK not tested. The published Fares service was not modified.

## Next
Independent roles, fine-grained reads, remaining server/UI permission coverage, full field and document builder, centralized operational health, and integrated acceptance testing before any production rollout.
