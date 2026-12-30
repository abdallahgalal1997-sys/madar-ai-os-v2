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
