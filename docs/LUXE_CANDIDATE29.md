# Candidate 29 — Universal Operations Integration

Baseline C28; web LUXE preview only. No database, backend, Android or GitHub changes.

## Changes
- Global action palette now renders collapsible branches: sale, collection, returns, follow-up, visit and other operations. Default order follows the approved tree; existing personal action ordering is respected within branches, with branch order based on the first ranked action. Search matches action labels, hints and branch labels; matches automatically expand. Branches open by default and can collapse.
- Mobile primary sale button opens the global operation tree for users with an available sale action. Existing sales workspace still accessible from navigation/search. Restricted/read-only roles retain navigation behavior.
- Global customer chooser uses only scoped company customer records; search by name, phone, address. Return chooser only offers customers with an invoiced order and remaining return quantity. New follow-up, return and individual visit launch existing customer/visit forms, without duplicating business rules or requiring a page transition.
- Order's 'collect for customer' action opens the existing unified receipt popup for that customer. Existing profile and visit shortcuts retain their behavior. Legacy UI unchanged in source.

## Test evidence
- 104 unit/integration tests in `test_workflows`, `test_commercial`, `test_sales_documents` passed on isolated SQLite. These are not an exhaustive system test.
- C29 browser integration: 8 groups passed on 1440 and 390 px across owner, rep, accountant. Tree search/collapse, global customer picker with rep scope, mobile sale button, global visit, actual follow-up writes. Integrated financial scenario: original invoice and approval through API; receipt and return request through actual browser; accountant approve/receive and rep cash handover through API. Verified stock 28 -> 29; account balance 0 -> -4750 minor units after return; custody 9500 -> 0; treasury cash 0 -> 9500; customer balance unchanged on handover.
- C24 13 popup browser groups and C28 10 GPS groups passed on C29 prior to final branch-order refinement. GPS simulated, no physical handset. Offline replay 3 groups passed on final build. Final C29 integration rerun passed.
- Historical C12 script is retained unchanged. It no longer passes end-to-end because it assumes the collection action navigates to a page instead of opening a modal; new C29 access test checks personal group order and scoped global controls. The restricted customer-profile shortcut timed out during the attempted older path and is not verified; the restricted global receipt flow and server rejection of sales are verified.

## Remaining
- Not every legacy entry point, form or non-customer action was migrated: expense, cash handover, procurement, inventory and planned visit still link to their existing workspaces. Order-level collection routing changed but not separately exercised in C29 browser integration. No new preparation document semantics or category discount engine. Persistent draft/visit associations and GPS validation at start remain open, as in C28. No production/PG/Android/device testing. Offline HTML is read-only using C27 synthetic API snapshot; uncaptured data may be missing.
- This concludes the planned six candidate stages at web integration level, not production acceptance. Resume Operational First screen 02 (My Day) only after reviewing the shared action tree; remaining gaps stay in backlog.
