# Candidate 13 — Workflow & Automation Studio

Base: Candidate 12 ZIP. Local preview only, `/?ui=luxe`, master account → company → configuration. Existing backend, migrations, and Android unchanged.

## Implemented
- Workflow Studio: live preview of the four supported approval/fulfillment combinations, including owner/accountant approval, owner preparation/shipping, owner/eligible rep delivery, and invoice posting. Collections explicitly remain independent of the order sequence. Role descriptions indicate base roles, not an authorization grant.
- Server-backed draft save with expected active version and expected draft ID, explicit publish confirmation, block publication of unsaved edits, restore old release as a new draft, current published flow and history, and open-order count. Existing backend pins each order to its original flow version. No arbitrary stage editor or new workflow runtime.
- Automation Studio: current missed-visit follow-up policy loaded from server, editable with confirmation. The backend derives outstanding missed-visit follow-ups when reading the list; completion persists the result. No background scheduler added. Turning off the policy does not erase completed or manual follow-ups. Unlike versioned sales workflow, this policy applies immediately after confirmation and has no versioned draft contract.
- AlFaris 5.1.3 `docs/phase6-automation.md`, workflow-action-registry and automation-runtime inventory reviewed as reference. General event rules, retries, external channels and execution log remain unsupported in this studio and are explicitly labeled. No TypeScript runtime or D1 data migrated.

## Verification
- `node --check web/app.js`: passed.
- `python tests/browser_luxe_candidate13.py`: 3 groups passed (1440 and 390 workflow/automation; legacy and authorization). Actual isolated HTTP/SQLite operations: save, publish, unsaved-edit guard, restore as draft, enable/disable automation, confirmation guard, master-only 403, other company's version unchanged. No recorded JS exceptions or horizontal overflow. Graphite tested. Browser fixture bridges real HTTP fetches; not a production URL/device test.
- Five existing workflow tests passed: old orders pinned to original version, stale drafts and restoration, reservation/delivery, missed-visit follow-up close-once and actual-visit suppression. Logs in evidence.
- Screenshots are synthetic fixture data. No claim of pixel-perfect approval, full regression, PostgreSQL parity or Android readiness.

## Remaining
General workflow/action event runtime and versioned automation configuration require separate backend implementation and acceptance (including transaction consistency, tenant isolation, duplicate prevention, permissions, retries, audit). Per-action admin customization, visual migration of remaining screens, PostgreSQL and Android acceptance remain open. No GitHub/deployment changes. Compare newer source before integration.
