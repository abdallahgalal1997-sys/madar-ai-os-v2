# MADAR Unity — reviewed methods (2026-12-29)
Reviewed upstream guidance; original local adaptation in .agents/skills/madar-unity-delivery/SKILL.md. No blindly installed upstream package or script. Check license and exact source before upgrades.

| Source | Reviewed blob or tree SHA | License/use |
|---|---|---|
| android/skills security/android-permissions-security/SKILL.md | e7553ea901d54a95171e17d8cae21a1b22edc3cf | Apache-2.0; least privilege |
| android/skills testing/testing-setup/SKILL.md | 5403c8a9cc80e59da88e399b45496adeff8aec90 | Apache-2.0; existing Java core and APK/device strategy |
| obra/superpowers systematic-debugging/SKILL.md | 49ac00f03e8d6cd4e5bcc231baab562530e0841d | MIT; root cause, evidence |
| obra/superpowers verification-before-completion and test-driven-development | tree 522986dabe61efd8bee711a6ffe30df679cf6195 | MIT; verify current test evidence |
| nextlevelbuilder/ui-ux-pro-max-skill cli/assets/skills/design-system/SKILL.md | tree 336a501bafa5d34c3d91f39b45d35636d410252b | MIT; consistent semantic tokens only |
| github/awesome-copilot skills/playwright-generate-test/SKILL.md | 5d80435fe1697ca3d572bc653df877e503643b85 | MIT; not installed, MCP TypeScript requirements differ from current Python Playwright |

Initial milestone: six shared palettes, theme mode, customer search and scoped sale/receipt context, existing GPS session/route read dashboard, native styling helper. Remaining: all screen-by-screen UI acceptance, advanced Al-Faris transaction fields against verified API, privacy-safe street-map provider, real Android install/GPS/FCM and release signing. No production approval.

## V6 visual gate review · 2027-01-01

Desktop customer work and rep mobile navigation share the existing plain JS stack. No upstream code was copied into the runtime. ADAPT applies only to previously pinned methods. REFERENCE is conceptual. REJECT is specific to this batch. No star counts used. For every non-imported option the added runtime size and fee are zero. Comparative package size, transitive vulnerabilities, maintenance cadence and Arabic conformance are unverified, not an approval for later installation. License labels are a repository-level screen only. * Recheck exact files and exceptions before redistribution.

| Upstream | Decision | License screen | Effect / compatibility |
|---|---|---|---|
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | ADAPT | MIT | Pinned design-system method above. Use semantic tokens and one density scale, no imported style generator. |
| [anthropics/skills](https://github.com/anthropics/skills) | REFERENCE | Mixed per skill | Review explicit workflow boundaries only. No skill bundle, third-party tools or opaque assets. |
| [obra/superpowers](https://github.com/obra/superpowers) | ADAPT | MIT | Pinned verification and debugging methods above. Reproduce before editing, isolate the fixture, reconcile postconditions. |
| [github/awesome-copilot](https://github.com/github/awesome-copilot) | REFERENCE | MIT | Test scenario ideas. Existing browser tooling avoids changing test languages or installing MCP. |
| [shadcn-ui/ui](https://github.com/shadcn-ui/ui) | REFERENCE | MIT | Composable controls. Would introduce unneeded styling and build assumptions. |
| [carbon-design-system/carbon](https://github.com/carbon-design-system/carbon) | REFERENCE | Apache-2.0 | Filter group before rows, explicit sort and pagination. Native DOM keeps Arabic table semantics. |
| [microsoft/fluentui](https://github.com/microsoft/fluentui) | REFERENCE | MIT* | Density and directional icon behavior. Avoid an additional token system. |
| [adobe/react-spectrum](https://github.com/adobe/react-spectrum) | REFERENCE | Apache-2.0 | Internationalization and keyboard interaction. React dependency unsuitable for this route. |
| [radix-ui/primitives](https://github.com/radix-ui/primitives) | REFERENCE | MIT | Focus boundaries. Native dialog is sufficient here. |
| [ant-design/ant-design](https://github.com/ant-design/ant-design) | REJECT | MIT* | A parallel component suite and React runtime conflict with the existing shell. |
| [mui/material-ui](https://github.com/mui/material-ui) | REJECT | MIT core | No React migration, theme bridge or commercial grid dependency. |
| [TanStack/table](https://github.com/TanStack/table) | REFERENCE | MIT | Headless sorting and pagination concepts. Fixed small page sizes are enough here. |
| [TanStack/virtual](https://github.com/TanStack/virtual) | REJECT | MIT | No measured rendering bottleneck. Virtualizing statements adds focus and printing risk. |
| [floating-ui/floating-ui](https://github.com/floating-ui/floating-ui) | REFERENCE | MIT | No anchored overlay dependency. Use native dialogs and responsive sheets. |
| [ueberdosis/tiptap](https://github.com/ueberdosis/tiptap) | REJECT | MIT core | Rich text is outside this workflow and would add a new input surface. |
| [apache/echarts](https://github.com/apache/echarts) | REFERENCE | Apache-2.0 | Series selection and drill-down. A single short SVG series avoids another runtime. |
| [chartjs/Chart.js](https://github.com/chartjs/Chart.js) | REFERENCE | MIT | Keep a textual value for every point, avoid canvas-only output. |
| [lucide-icons/lucide](https://github.com/lucide-icons/lucide) | REFERENCE | ISC / MIT* | Consistent optical scale. Original inline geometric paths, no copied assets. |
| [motiondivision/motion](https://github.com/motiondivision/motion) | REJECT | MIT core | CSS transitions and prefers-reduced-motion cover this phase without a runtime. |
| [tabler/tabler-icons](https://github.com/tabler/tabler-icons) | REFERENCE | MIT | Coherent stroke weight and tap area. No second icon set. |
| [android/nowinandroid](https://github.com/android/nowinandroid) | REFERENCE | Apache-2.0 | Adaptive Android guidance only, no Compose or Java conversion. |
| [android/architecture-samples](https://github.com/android/architecture-samples) | REFERENCE | Apache-2.0 | Keep UI and data providers separate. Preserve existing native stack. |
| [android/skills](https://github.com/android/skills) | REFERENCE | Apache-2.0 | Existing security and testing pins above. Native acceptance is separate. |
| [microsoft/playwright](https://github.com/microsoft/playwright) | ADOPT | Apache-2.0 | Managed Playwright locators for interactive QA. Python runner 1.62.0 available, local Chromium target missing. No browser runtime bundled. |
| [dequelabs/axe-core](https://github.com/dequelabs/axe-core) | REFERENCE | MPL-2.0 | Candidate accessibility scan only. No verified local build used. |
| [GoogleChrome/lighthouse](https://github.com/GoogleChrome/lighthouse) | REFERENCE | Apache-2.0 | Performance and accessibility review categories. No score recorded. |
| [w3c/aria-practices](https://github.com/w3c/aria-practices) | REFERENCE | W3C terms* | Dialog title, keyboard access and focus management. No imported implementation. |
| [SAP/ui5-webcomponents](https://github.com/SAP/ui5-webcomponents) | REFERENCE | Apache-2.0 | Operational list and detail hierarchy. No additional Web Components framework. |

### Actual materials
- Source web/madar-identity.webp unchanged, Git blob c8c4e398386f65266795a8f2e24e4dc572ddda4b. Unity palette data v2. Cairo date, ledger and Arabic digit helpers extracted verbatim from web/app.js by preview/export_unity.py.
- Noto Sans Arabic 2.005, system fonts-noto-core (Google, SIL OFL 1.1). Regular and Bold shipped unchanged with Noto-LICENSE.txt. SHA256 Regular 504d7407d86875acf7d04dfaa0fd7524d0b8797723bc4aa18022f29db25b0b6e, Bold ded6fc7359ca36d15d7aab9ef0c066e21ce48b26a069994d6602fa2cb9a1b952. [Source](https://github.com/notofonts/arabic).
- Managed Chrome Playwright interface version not disclosed. Used locators to operate demo role selection, language, settings and read the in-browser harness results. Node 24.24.0 built-in assertions exercised the synthetic port. No remote scripts, analytics, model calls, payment services or installed UI packages.
- [Carbon table usage](https://carbondesignsystem.com/components/data-table/usage/), [APG dialog](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/), [WCAG](https://www.w3.org/TR/WCAG22/), [Playwright snapshots](https://playwright.dev/docs/test-snapshots). No AA certification or pixel-diff baseline claimed.

### Product and accessibility research
Public guidance, not authenticated product testing. All interaction designs are original.

- [Apple](https://developer.apple.com/design/human-interface-guidelines/right-to-left) — Mirror directional icons and UI, isolate codes and numbers.
- [Linear](https://linear.app/docs/search) — Global and current-list search serve different scopes.
- [Stripe](https://docs.stripe.com/dashboard/search) — Support lookup by customer or document number.
- [Shopify](https://help.shopify.com/en/manual/custom-data/navigating-content) — Keep filters visible with results.
- [Notion](https://www.notion.com/help/views-filters-and-sorts) — Use the same records in filtered views.
- [Raycast](https://manual.raycast.com/action-panel) — Show context actions in place and expose Ctrl K.
- [Revolut](https://help.revolut.com/en-US/business/help/managing-my-business/viewing-my-account-statements/how-to-get-a-monthly-statement/) — Scope balances by period.
- [Slack](https://slack.com/help/articles/201374536-slack-keyboard-shortcuts) — Keep keyboard routes discoverable.
- [Figma](https://help.figma.com/hc/en-us/articles/360041064174-Access-design-tools-from-the-toolbar) — Group tools near the object.
- [SAP Fiori](https://www.sap.com/design-system/fiori-design-ios/page-types/list-report) — List → filter → detail.
- [Odoo](https://www.odoo.com/documentation/master/applications/finance/accounting/customer_invoices.html) — Distinguish invoices from payments.
- [Dynamics 365](https://learn.microsoft.com/en-us/dynamics365/fin-ops-core/dev-itpro/user-interface/workspace-form-pattern) — Role-specific entry and task priority.
- [Zoho](https://www.zoho.com/us/books/help/contacts/other-actions.html?src=other-actions) — Customer-account actions near balances.
- [Salesforce](https://help.salesforce.com/s/articleView?id=sf.accessibility_screen_reader.htm&language=en_US&type=5) — Keep a compact record header before detail.
- [WCAG](https://www.w3.org/TR/WCAG22/) — Focus, target size and responsive content.
- [Android](https://developer.android.com/develop/ui/views/layout/responsive-adaptive-design-with-views) — Native view adaptation is a later gate.
