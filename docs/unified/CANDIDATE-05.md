# Candidate 05 — Active Visit and My Day

Base: Candidate 04. Enable via `/?ui=luxe`; legacy route remains default. The approved screenshots remain the design reference, not a pixel-perfect engineering specification.

## Delivered
- Rebuilt My Day hierarchy, with next planned visit or draft resume above plan figures, compact task/collection/custody/delivery rows, expandable details, and retained quick actions.
- Independent Active Visit dialog, glass material, serif live elapsed display, explicit location state, result and optional notes, bottom dock and context actions. The elapsed timer and draft are browser-memory-only; no persisted visit duration or background GPS is implied. Closing the dialog retains draft until save/discard or page reload. The backend records a manual visit on completion.
- Direct customer or planned visit from My Day, contextual sales, receipt and follow-up, actual save via existing `/visits` endpoint. Location requirement is re-read at save; fresh location captured if required, backend validates accuracy and radius. No false within-range indicator. Retry preserves pending body and idempotency key while the draft remains in browser memory.
- Additive `customer_id` to pending planned items in SQLite and PostgreSQL `/today` query implementations, so actions use authoritative ID, never name matching. No migration, permission bypass, accounting change or Android modification. PostgreSQL implementation not live-tested.

## Verification
- Browser targeted rich fixture: 6 PASS scenarios (desktop/mobile overview, drill, directory, profile/order; My Day; actual planned visit, timer and resume; direct customer visit, collection navigation and actual save; simulated GPS outside-radius denied and near accepted).
- Regression: 24 role/theme/viewport scenarios and real receipt passed in first run; runner reached time limit after 25 PASS lines. Tail ran independently, confirmed real receipt again, legacy route and restricted write/tenant denial. 27 unique regression PASS cases across the two runs. This is not a full project test-suite pass.
- Existing `test_today_shows_rep_progress_without_counting_other_users` passed on SQLite. `node --check web/app.js` passed. Tests use isolated SQLite and local HTTP API (browser harness forwards fetch). Location readings simulated; no physical device or native Android testing.
- Screenshot data is test data, not business data. No source repository or production database updated.

## Open gates
Not pixel-perfect; final design approval still required. Remaining visual refinements, complete navigation and 360 coverage for all 68 interfaces, native GPS tracking integration/physical device validation, persisted visit-session duration, and previously known PostgreSQL migration/acceptance issues remain. Do not classify as stable or production-ready. Never replace a newer repository version blindly.

## Commands
`LUXE_RICH_FIXTURE=1 LUXE_SCREENSHOTS=/tmp/luxe05 python tests/browser_luxe_candidate05.py`
`LUXE_SCREENSHOTS=/tmp/luxe05-regression python tests/browser_luxe_candidate05_regression.py`
`python -m unittest discover -s tests -p test_workflows.py -k test_today_shows_rep_progress`
