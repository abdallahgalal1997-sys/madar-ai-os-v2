# MADAR Unity reference binding — owner decision 2026-12-30

**One existing product; no replacement mockup/application.** This is an intake bridge for the existing execution trace and accepted journeys, not a second progress registry.

## Precedence and provenance
- Identity, typography/design system, six brand bases and engineering method: owner-provided Control archive `madar-ai-os-e7c5eaad8ad90ff7ed77c4093f26edb5b86e25bb (1).zip`, SHA-256 `c77eae3fe295eba0604f6b0d3d6215905c7b07c0b947890bb2a2a2fe8e7b7736`; specifically `skills/madar-master-dna/SKILL.md` and `unity-design-system/SKILL.md`. The archive is a governance reference, not runnable product source. Its older status is not live state.
- Operational detail: owner-provided Al-Faris publish 48, commit `df808fdb288bcbc10d0bc0d5a17d239d0f9e83e0`: `MADAR-AlFaris-Frontend-Element-Inventory.csv` SHA-256 `64306845af37fb03b2ae2015b4b1cad4cc2dc6de3d2f8d29c046f06a6dd0278a`, HTML SHA-256 `cede51833ce764712337bb486c47640909299f79c8a95e79cf029bd31735d684`. Both contain 1,815 identical source IDs, 121 named components, 39 files, 11 areas. These are source positions, not 1,815 distinct product capabilities. The user's saved parity intake preserves each source ID, event, condition and suggested destination; none are considered accepted by count.
- Current product implementation and security constraints: original base `fbd02c55d3333feb1a4cf6f18d2b4ee4608ee2f0`, re-applied without overwriting provider work on `f7d9db888798bdecf1f1033b8d5b4f8a5d3d4a43`, `web/app.js` blob `633345b19bcc9bffbfd17caf7f5ba68cd17ad673`. Live Control state supersedes this historical base on subsequent work.

## First source-level crosswalk (located, not operationally accepted)
| Al-Faris area | Existing Unity anchor in web/app.js | Action |
|---|---|---|
| Shared structure | operatingWorkspace, operatingAccountControl | Preserve live mounted panels, role-derived route set, searchable navigation/sidebar, focus, quick actions; compare dialogs and action center. |
| Customers | accountsPanel, customerProfileHeader, customerOverview, customerContactControls, customerManagementControls | Verify profile fields and role-scoped actions; recover only missing supported actions. |
| Sale and documents | salesComposer, salesRecords, luxeSavedInvoice, madarPostedAccountButton, madarDailyAccount | Retain existing sale/return/ledger logic; validate missing Al-Faris fields against API. |
| Finance/receivables | salesReceiptPanel, customerStatementPanel, financeWorkspace, cashCountsPanel, accountLedgerPanel, customerCashRefundForm, returnsPanel | Keep independent receipts, handover/settlement, authorized corrections; no mandatory daily close. |
| Inventory/catalog | inventoryPanel, inventoryLedgerPanel, stockCustodyPanel, inventoryCountsPanel, luxeInventoryCenter | Compare stock and custody fields, previews and permissions. |
| Reports/filters | reportPanel, salesMarginPanel, inventoryValuationPanel, stockReconciliationPanel | Compare actual periods, filters and current metrics; no invented values. |
| My day/notifications | operatingWorkspace, noticeRows, focusNoticeRow, phoneNotifications | Inspect original notification/sync semantics; device evidence separate. |
| Operations/workflows | workflowFields, workflowSettings, editWorkflow, editWorkflowStudio | Compare scoped forms, tasks and approval actions; no excluded feature restoration. |
| Admin/settings | appearanceControls, applyAppearance, editWorkspaceConfig | Preserve company defaults, personal choices and scope. |
| Visits | fieldWorkspace, luxeVisitWorkspace, captureVisitLocation, trackingDashboard | Maintain owner-only GPS view and representative scoped capture; verify route/schedule gaps. |
| Platform admin | controlWorkspacePreview | Anchor is source-located only; verify actual platform routes, authorizations and entitlements separately. |

Source location does not establish equivalent behavior. Every FE ID must receive a reviewed disposition and target source/permission/API/test evidence, including generated elements; allowed outcomes retain/adapt/merge/defer/excluded/unsupported, with reasons. Check actual candidate differences before reopening previously verified features.

## First implementation slice
- Update actual shared JSON palette data, existing Web CSS and Native enum (not the discarded HTML mockup). Exact six owner-approved brand bases; Pearl retains a darker functional nav/ink variant for contrast, with exact brand swatch. Semantic financial/status colors unchanged.
- Extend actual operating route/task context motion only; keep existing skeleton, dialog, sheet, ripple/haptic, focus and reduced-motion behavior. No mocked backend, no animated fictitious financial amounts, no state or navigation handler changes.
- Existing five transaction unit tests and updated palette/token contrast check pass locally. No live browser, APK, CI, PostgreSQL operational or production acceptance claimed. Existing CI and provider work takes priority; reconcile active SHA and verify exact-source browser/native gates before adoption.

- The existing operating workspace acceptance test now asserts exact canonical brand swatches and CSS route motion under both system preferences on real role pages. The existing workflow retains all PostgreSQL, browser, JavaScript and Android gates, changes only its exact parent/diff guard and artifact label. Await accepted Neon parent before activation.


## Android native role workspace visual closure slice — user device feedback, 2026-12-31

Baseline `23cdf345712403837390e0cd49297ce94cd93520`: the user's actual phone images show the role switcher and OfficeActivity as a long vertical list, oversized brand block, Android action-bar double branding, outlined text blocks, and no role navigation. This slice changes native presentation on the same package and canonical candidate. Original Master DNA archive + two Al-Faris exports matched the three hashes above; the saved detailed reference sections 2–11 were consulted. The following records are scoped dispositions, not complete parity or release acceptance.

| Original FE source positions | Previous native behavior | Current target / disposition | Verification and limitation |
|---|---|---|---|
| FE-0740 | No persistent role workspace navigation | OfficeActivity + MadarUnityUi.navigation; improve with role-derived home, sales, accounts, owner-only stock, more; preserve actual GET membership and role scope | NativeWorkspacePresentationTest; real build/device visual review pending. FE-0741 is not claimed as equivalent. |
| FE-0736–FE-0739 | Personal theme dialog and six palettes exist | Retain six palettes + local light/dark and theme action in More/settings; no per-role layout change | Existing palette contract; company-default UI policy parity is not established. |
| FE-1288–FE-1291 | Text-only receivables values, refresh | Improve the authorized aggregate overview with clear financial metrics, actual counts, explicit day and refresh/recoverable error; do not invent monthly KPIs/cohort drilldowns | OfficeWorkspace minor-unit tests + exact build pending; non-supported cohort actions deferred. |
| FE-1324–FE-1328, FE-1332 | Text-only inventory name/stock/reserved | Improve owner-only actual item list with search, quantity and reserved distinction; no invented unit or available-to-sell formula | Existing /live-summary + role check; stock rows limited to 10; no movement drilldown claimed. FE-1329–FE-1331 deferred without verifying detail contract. |
| FE-0503–FE-0511, FE-1783–FE-1788 | Native aggregate receivables only; scoped field collections elsewhere | Retain totals/count/followups from /finance-receivables; detail by customer, quick actions, customer statements, payment correction and scheduled follow-up from office are not accepted by this slice | Server contracts preserved; full native per-customer parity remains open. |
| Reference sections 5–7 | Authorized field cached customer/product spinners + actual typed order/collection/visit/follow-up draft forms | Improve native selection through local searchable pickers preserving original adapter indices and existing typed commands, permissions and offline queue; expose primary operation from rep workspace | NativeWorkspacePresentationTest for normalized search plus existing BusinessIntent/queue tests. Detailed field/finance/print parity and real device still open. |
| Reference sections 3, 7–9 | Existing ReturnActivity, CustodyActivity, GpsActivity and actions | Retain actual workflows, dialogs, confirmations, role gates, error/loading/retry; harmonize shared shell and card styling; owner-only GPS link | Existing read/command/core regressions and exact-source build. No claim of native platform/store workspaces, push provisioning, commercial signing or full device acceptance. |

No database, endpoint, document amounts, business handlers, tenant checks, queued commands, GPS collection or FCM behavior changed. UI search filters only the authorized records already returned, not company-wide or historical data. Full visual/native operating acceptance, production signing and full Al-Faris parity remain explicit blockers. 


## Android scoped customer journey — continuation after RC2

Exact RC2 parent `01188400830b2b944991bd69e3c91c970487c93a`: the owner/accountant overview exposed receivables aggregates, but no customer directory or account drill-down; rep could choose a customer in a draft but could not inspect the real profile/ledger. Existing hosted synthetic and staging GET routes already implement `/customers` (array), `/customers/{id}/account` (customer + statement, contact, last order lines), and scoped rep `/mobile/business-context`. No new backend route, permissions, database or write engine required.

| Al-Faris source IDs | Disposition on native candidate | Contract / verification |
|---|---|---|
| FE-1336–FE-1339 | Implement directory, normalized name search, authorized price tier, select customer, empty/no-match and limited visible list with load more. No invented region/team fields or unreturned status. | Typed GET array only; owner/accountant/assigned rep; existing TLS+ASGI and staging tenant denial; NativeWorkspacePresentation and CustomerWorkspace tests. |
| FE-0103–FE-0109 | Implement name, actual signed balance, phone/address where present; unavailable fields explicitly absent. | Account customer ID and rep assignment verified, complete server statement balance must reconcile; no caching profile or ledger. |
| FE-1488–FE-1494, FE-1499–FE-1502, FE-1506–FE-1515, FE-1518 | Implement account navigation, loading/retry, latest-first paged display of full authorized entries, real reference, Cairo posting timestamp, debit/credit and verified before/after balance; back and refresh. | Complete account projection validated using integer minor units, including negative credit and undated entries; response cap fails closed; no inferred balance from partial list. |
| FE-1341–FE-1344 | Rep-only contextual sale/collection, and follow-up when the existing fresh business-context explicitly authorizes the selected customer and operation. Recheck context on form launch; company/customer/operation locked, exact preset validated before existing queue save; no new write route. | Typed scope checks and existing BusinessIntent/queue tests; existing real disposable TLS/ASGI command and idempotency coverage. Owner/accountant writes from this profile not added without an appropriate native command contract. |
| FE-1340, FE-1345–FE-1348, FE-1495–FE-1498, FE-1503–FE-1505, FE-1516–FE-1517 | Defer profile edits, other contextual actions, period/print/share, document drill-down and item-level expansion on native. These existing references must not be represented as working merely from a button; current hosted customer contract returns complete history with no approved query/print/detail API. | Web behavior preserved and native open gaps explicit. |

Current native detail groups overview/account/latest sales rows. Contact and account values fetched only after membership validation and again scope-checked before display; session/tenant mismatch or denied request clears content. No customer data printed into logs, serialized locally, or sent to an external provider. Financial and stock queue semantics unchanged. Existing hosted backend unchanged.


## Single-company representative daily navigation — continuation after RC3

Parent `42363812a0a64c5b3ff478cc72cdda6e09fd2c0d` (operational regression archive digest `745f903811e2ed974352f420df235ec4f5b07c91fbbfd36d1e24bed85c27ee47`, 747/747 and all 30 browser screenshot hashes verified). Original three locked reference files matched their recorded SHA-256; current detailed reference sections 2–4, 7 and 9 inspected. The previous native FieldActivity presented a long role/company list with actions and settings, whereas the reference's everyday mobile path exposes a fixed five-destination bar. Keep current actual activities and read/write APIs unchanged.

| Reference source IDs | Previous behavior and disposition | Target and verification |
|---|---|---|
| FE-0780–0782, FE-0798, FE-0818–0822 | Improve single-company representative landing and navigation; company identity, clear daily title, compact home, direct tab destinations. The operations tab opens the existing general business form, not a new standalone sale form. More groups settings and additional actions. | FieldActivity, NativeWorkspacePresentation, MadarUnityUi. Exact online single-rep membership and canonical company only; mixed/multiple companies retain explicit existing company picker; no scope expansion. Unit tests for role/online/membership constraints and destinations. |
| FE-0784–0785 | Retain actual RC3 customer directory/detail and account actions; direct customer tab removes searching for destination in long list. | Existing CustomerActivity, fresh scoped account reads; unchanged source. |
| FE-0789–0790 | Retain real sync status, last acknowledgement, pending tracking controls, explicit online/offline/failure recovery, preserved drafts. More links back to active session controls. | Existing tracking/business queue, FieldState, BusinessActivity and workers unchanged. |
| FE-0783, FE-0786–0788, FE-0800–0816 | Preserve current unread count only when returned, theme/push settings and existing actions; defer unsupported notification center, full command palette, direct sale preset, language/advanced display/password/workflow controls, live today metrics and daily reports until their native contracts and authorization are established. | No fabricated metrics, inert controls or pretend platform functions. This is navigation parity only, not all reference behaviors. |
| Sections 3, 7, 9: storekeeper / platform administration | Hosted phone bootstrap explicitly allowlists owner/accountant/rep memberships and rejects master users (preview/phone_https.py). Do not widen grants, seed accounts, authorize platform data or expose fake role workspaces in this presentation batch. | Defer until exact role and separate scoped API/DB/auth acceptance are available. No hosted redeploy or master access change. |

No new route, financial write, stock movement, data cache, notification provider, or permission. Existing scope denial and queue behavior preserved. Fixed bottom destinations are on the daily home only; destination activities keep their own back behavior. Single-company compact home resets selection on scope loss; role/company mixed and offline scenarios retain the prior recovery/selector. Local JVM core and parser checks are not visual/device acceptance. RC4 exact-source Android build, full operational regression and physical device review remain required.


## Restricted warehouse workspace (post-RC4)

Reference sections 3, 7 and 9: warehouse responsibilities and stock custody movement. Source-backed design decision: current membership schema supports owner/accountant/rep only. Define an explicitly restricted warehouse overlay of the accountant role rather than creating a new database role or inheriting unrestricted accountant reads.
- Warehouse-only stock balances, representatives and transfer progress: bounded, searchable, company-filtered projections, no product prices, customer data, journal or treasury.
- Narrow opt-in commands: issue request, approve/reject existing pending stock transfers. Existing stock transaction, approval policy, audit, ledger and idempotency mechanisms remain authoritative. Warehouse reads are not the inventory write group in general. Receipt with purchase cost, adjustment/loss, recovery, finance and settings are not granted.
- Existing platform access draft/publish editor gains an assignable warehouse template and accurate preview of the narrow command surface. Existing read-only profiles remain read-only. Profile cannot mix warehouse with other scopes or write groups.
- Existing Unity web shell uses actual restricted projection/command routes, not a sample. Device-native warehouse screen, hosted role/runtime acceptance, actual platform billing and master mobile workspace remain open; no hosted or production changes, no standalone APK.
- New disposable SQLite and PostgreSQL HTTP acceptance exercises stock purchase, transfer request/replay, approval, rep receipt, quantity reconciliation, cross-company and financial denial, and revocation before replay. Invalid combined profile configurations are rejected. Local syntax and isolated SQLite projection/command contract checks do not constitute full acceptance; exact CI evidence required.


## Android native warehouse role — continuation of the restricted web warehouse

Locked reference material re-read: Master/Unity archive, Al-Faris CSV/HTML hashes match original binding; detailed reference sections 2, 3, 7, 9 (current SHA-256 918efadf3e056b63c24dd02a7a1fd6e0530f63852a8f9022b1f5fbbf69d208ce). FE-0800 (stock contextual action), FE-1054/1055 (warehouse quantity display and paging), FE-1460/1464 and FE-1557 (pending transfer, decision versus actual receipt). Existing product has explicit warehouse profile over accountant base; RC4 OfficeActivity/CustodyActivity otherwise showed base accountant routes, and generic hosted custody projection rejects restricted profiles.

| Reference / previous actual behavior | Native disposition / verified contract |
|---|---|
| Inventory and warehouse balances; searchable and paged view | Dedicated native WarehouseActivity in existing Unity Java shell; server-search and bounded 50-row pages for stock, representatives and transfers; IDs, names, quantities, reserved/free, received/remaining, status only. No price or financial result. |
| Stock action and transfer decision | Explicit product + representative selection, quantity input, request issue; review pending transfer approve/reject. Existing CustodyCommand and encrypted single pending slot, exact idempotency UUID and ACK verification. No optimistic posting, no new mutation route; actual receipt remains representative action. |
| Role-aware company entry | Fresh membership overlay marker only for exact accountant warehouse profile. Existing base role remains unchanged. Do not launch office on warehouse marker; deny stale office/custody entry and revalidate company/account/session and allowed commands before reads/writes/replay. |
| Hosted TLS/ASGI synthetic preview | New source-backed read endpoint over exact scope checked by narrowly typed SECURITY DEFINER warehouse function under existing company-bound reader binding. No direct users/finance/stock relation grants, no arbitrary query execution. Only exact GET warehouse query allowed in ASGI. Existing hosted service is **not** updated: its prior operational reader binding lacks the new routine; an explicitly authorized isolated upgrade and actual HTTPS role test remain required before delivery. |
| Operational acceptance | Extended real SQLite/PostgreSQL warehouse day to check native read envelope, role and tenant denial, quantity agreement and read-only revocation; expanded real disposable synthetic TLS/ASGI test for scoped reader routine, commands and idempotency/revocation. Native pure Java test covers exact route/search/role/quantities/command list; local Java 21 compiler source/target 17 is not an Android SDK build. |

No broader warehouse procurement/cost, stock adjustments, multi-location warehouse model, platform admin, or device/production acceptance is implied. Existing stock workflow and all financial records remain authoritative. No APK handoff until exact source build/operational checks and authorized hosted/device acceptance. 

## V6 visual gate • 2027-01-01 • 89e2215
Owner V6 takes priority over older visual restrictions. Keep operational screens and Android unchanged. Implement the presentation as web/unity, exported through the existing web shell, design tokens, amount normalization, Cairo day and daily balance functions. A scoped client data port supplies synthetic data only. Never wire synthetic login or client role checks to operational access. Prior Site v8, source 6f765dac, was read-only. Retain rollback in Site history.

| Reference positions (group, not acceptance) | Prior web anchor → gate | Intended path and limits |
|---|---|---|
| App FE-0748…0849, Today 1413…1487, RepDay 1608…1627 | operatingWorkspace → shell, search, day | demo account → company → owner overview or rep plan. Pinned quick actions, keyboard and phone tabs. Defer non-journey routes and permissions. |
| Detail 1539…1602 | customerOverview → directory/profile | scoped search → balance → activity → sale/collection with customer retained |
| SaleComposer 1123…1178, especially 1150…1166 | salesComposer → cart | product → quantity and authorized tier price → optional receipt → confirm once. Independent ledger entries. No arbitrary price override. Owner per-piece discounts and bonus simulated. Rep terms, document discounts and payment splits deferred. |
| OperationForm 1059…1121, CustomerStatementButton 1488…1518 | salesReceiptPanel, customerStatementPanel → receipt/ledger | check amount against due, show projection, period opening and running balance |
| DocumentPage 0124…0139 | luxeSavedInvoice, madarDailyAccount → document | Cairo-day summary, latest closing, print. Image sharing deferred |
| AppearanceEditor 0315…0364 | operatingAccountControl → settings | personal palette, mode and language. Company administration deferred |

Only the named behaviors are in this visual gate. Ranges identify source groups, may include other elements. Per-position parity, native, operational data and all other roles remain open.

### V6 visual review revision on 19f9b9fe3c0037b88113c4eeaff2d58a6118e848
Owner requests a larger revision before visual approval. Keep this strictly within the first gate. No new services, external scripts or dependencies. Original orbital illustration, navy, silver and gold master artwork, existing Noto and palette data. Existing Playwright and Node test tools. Responsive guidance reviewed at https://developer.android.com/develop/adaptive-apps/guides/canonical-layouts and https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html for reference only.

- Today and RepDay → compare sales with payments on a shared scale, separate balance series, date drill-down, direct payment from ranked debtors, type-filtered activity. Rep sees the next unvisited account, completion counter and contextual sale or payment. Personal/company settings preserved.
- Detail and SaleComposer → customer opening plus day flows before sale. Price tier, inline catalog and quantity, optional payment, review, confirm. At phone width the live net and review remain in reach. Search and keyboard paths coexist with the item picker. DocumentPage shows the company and customer in the printable invoice.
- Evidence in the existing Control record. Use preview/export_unity.py against an empty output directory. Only for local tests, copy tests/unity_visual.html and tests/unity_visual.js beside the export. Test driver is excluded from Site packaging. Same fixture and inputs as v9, four button activations plus two field edits vs five plus two. No elapsed-time improvement claim.

### V6 customer workflow review on 1346356eaaa3f05e3649eacd4719efba59a1f290

Owner direction combines performance and daily actions, one popup and ready defaults with optional personalization. Stay inside first visual acceptance. Keep the existing synthetic port, finance helpers, original identity, palettes, native sources and network restrictions unchanged.

- Customer list / Detail / SaleComposer / OperationForm / DocumentPage. Expose sale and payment on each eligible customer row. Open the customer task in one native HTML dialog, reusing it for product selection and confirmation. Closing returns to the source view with search, filters, ordering and page retained when still available. Refresh the account from the simulation after posting. Reference guidance only at https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/ and https://carbondesignsystem.com/components/data-table/usage/ . No dependency added.
- Personalization. Keep default actions usable. Limit optional pins to three, order them, allow reset, select customer columns and save named filters for customers or transactions. Store layout preferences in this browser per sample company and role. Rep retains next visit actions and uses the quick menu for pins. No account sync or production permissions implied.
- Compare with v10. Starting on a visible customer row, opening sale or payment now takes one action instead of opening the profile first. The profile path retains four clicks plus two edited fields for the tested invoice. The local driver tests the task, cancel and resume, list focus, columns, filters and role-specific pins. Keep the driver outside deployment. See Control for run evidence. Human task times, print output, native parity and full WCAG conformance remain unverified.

### V6 review 12 • Al-Faris interaction fidelity

Explicit owner direction after Site 11. Use Al-Faris for UX detail and MADAR for visual identity. Read the owner's published Al-Faris 48 source df808fdb288bcbc10d0bc0d5a17d239d0f9e83e0 directly, without running it or accessing business data. Rechecked both inventory hashes, Operational DNA, and the identity archive. Product base f5739e32c9146e9fe52b0c2afe996e6b06dc905c. Existing visual gate only. Earlier deferrals for document discount, method splits and document images are superseded for the simulation below.

| Al-Faris app/workspace.tsx | Change from 11 within the customer journey | Boundary |
|---|---|---|
| CustomerEntries 785–837, Detail 1019–1067, customer-profile-layout.tsx | Search by phone, assignment and district. Show assignee, contact, amount due, actions and four sections. Overview pairs facts and activity. Sales shows invoices. Account shows opening, invoices and payments. Follow-ups can be added, rescheduled and closed with an outcome. Filter by open follow-ups or visits. | Synthetic non-dialable numbers and local session state. Existing MADAR followup reason, date, note and outcome. Customer edit approvals, private accountant notes, quote/order/return history and edits remain outside this review. |
| ProductLines 345–358, SaleComposer 602–642 | Category and SKU search, box price, paid and issued units, owner item discount and bonus plus whole-document discount, review and return to edit. Gross, deductions, prior balance, combined due and remaining balance. | Use MADAR tier prices and cumulative piastre allocation from web/app.js sales composer. No category percent, cross-product free items, free-only invoices or expanded sale rights. |
| PaymentParts 430, OperationForm 574–575 | Explicit pay-later or collect-now choice, cash/transfer/wallet/InstaPay, simulated destination and optional reference, splits sum to total. Review and post to a single synthetic receipt. | Split metadata stays local. Real split support is unverified. No simulated bank call, no approval policy change or settlement discount. |
| CustomerStatementButton 972–988, Detail 1053, DocumentPage | Date range, running and current balances, expandable lines with discounts, tender detail, document drill-down and return to statement. Same-day collection appears on the invoice. Print and prepare paginated PNG files with optional native browser share. | No data transmitted automatically. PNG preparation checked. Physical output, delivery, device sharing and visual matching of exported images are unverified. |
| App mobile navigation | Direct sale at center for reps and More drawer. Other roles retain their pinned quick menu. | The activity destination remains available. A separate custody workspace is beyond the current review gate. |

No new package. Reuse local Canvas and file sharing with a download fallback. API references https://developer.mozilla.org/en-US/docs/Web/API/HTMLCanvasElement/toBlob and https://developer.mozilla.org/en-US/docs/Web/API/Navigator/share . Explicit payment choice adds one button activation on the tested paid path. Full parity and user acceptance are open. Control carries the single run record.

### V6 review 13 • Customer windows and visual continuity

The owner reaffirmed frontend-only review. Preserve all existing backend conditions for later binding once the interfaces are finished and approved. No service integration, operational writes or Android changes. The existing Unity preview uses in-browser synthetic data only.

- Product base 2b648ab885c052c42b3a9c3361751d06d5adf519. Al-Faris 48 CustomerEditor (447–471), ContactButton (338–339), CustomerEntries (774–837) and lib/operational-ux.ts supply the interaction reference.
- MADAR web/app.js customer input, contact and tier controls supply the field and role references. Preview creation and editing are restricted to the owner. The sale picker carries the search into the form, returns on cancel and opens the sale on save. Optional details expand in place. The previous draft price stays visible until the user accepts the current price.
- Directory views expose incomplete contact details, visits and follow-ups. The home list opens the customer's follow-up section. Contact choices prepare a local note and send nothing.
- Synthetic phone format, retail examples, assignment and revisions are preview fixtures only. No claim of production parity or real authorization checks. No new dependency.

### V6 review 14 • MADAR inventory and customer directory (C01)

- Inventory baseline 4afa42ada147a25d008478a5145b5a321aa8c2e6. All 282 registry IDs and names match the execution trace and the control matrix at 56a9940319e2185b362b4c3b4eaa3377aacd5bc9. Historical evidence and exclusions are retained. The separate index of 182 source locations across six surfaces can overlap the registry. Neither count establishes runtime coverage. No private inventory or test driver is part of the preview.
- C01 groups M029, M044, M046 and M047 for review. Al-Faris 48 CustomerEntries and MADAR web/app.js guide the interaction and field choices. Filter by rep and district, save the selection, adjust columns, density and width, expand the customer dialog, or choose a side summary on screens at least 1080 CSS pixels wide. Small screens keep the dialog. The selected scope drives the metrics. Outstanding amounts imply no due date. Today's reminders and all open follow-ups have distinct shortcuts.
- Browser QA on the isolated export passed 1616 assertions including five viewport sizes and both directions. Synthetic fixture tests passed. This review changes presentation only. No added library, service binding, native client changes or production writes. Owner visual approval is pending.

### V6 review 15 • Simpler navigation and direct receipt access

- Baseline 6e7fbd8a7576cb9eb66cdb147d66a5fd2f8359a8 and private review 14. M001, M002, M023, M026, M037, M135, M196, M243, M251 and M252 guide the UI audit. Existing MADAR contracts, Al-Faris 48 Today, RepDay and CustomerStatementButton remain references. No new dependencies.
- Selecting a receipt in search, activity, notifications or customer history highlights its own row in the scoped statement. Ordinary statements stay unselected. Daily sales and payments have scoped lists and totals. Dismissing a selected record restores the daily list and its position. A single bell, desktop workspace switch and an explicit customer link in the split summary replace repeated controls. Representative mobile navigation uses More and Sell.
- Same local fixture and Arabic layout, 390 × 844 and 1280 × 800, across owner, representative and accountant. Count enabled rendered buttons by exact data-a including parameters, restricted to an open dialog where applicable. Compare home, quick menu, customers, row tools, profile, statement, collection, activity, notices and settings, plus desktop split. In 63 samples, total appearances changed from 1392 to 1333. Extra occurrences of identical actions per sample fell from 128 to 17 (35 to 9 samples affected). Of 111 fewer repeats, 59 were consolidated and 52 now have distinct destinations. Kept shortcuts for chart detail, activity, the next visit and split view. Counts are neither feature totals nor a usability score.
- Local fixture checks and 1655 browser assertions passed. Inspected desktop and phone views. Actual user timing, physical device testing, full accessibility and complete function parity remain unverified. Synthetic frontend only, no integration or backend changes. Visual approval pending.
