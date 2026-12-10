# Candidate 06 — Server-observed visit evidence

Base: Candidate 05 archive, kept intact. The approved screenshots and product blueprint remain the visual and content reference. Enable LUXE with `/?ui=luxe`.

## Changes
- Additive authenticated GET `/api/v1/companies/{company}/customers/{customer}/tracking-evidence`. Rep-only, own assigned customer and own active tracking session, with existing restricted-read policy gates. Reuses visit intelligence from stored tracking observations; returns minimal state, observed time, last reading and accuracy, not coordinates, session IDs or other employees' data.
- States: no session, awaiting readings, stale, uncertain, not confirmed, observed. Observation only when an ongoing visit for the selected customer is supported by the latest fresh reliable reading. No inferred elapsed time while disconnected. Existing manual visit save, location enforcement, accounting and permissions unchanged.
- Separate local manual visit timer and server-observed duration in the mobile interface. Poll every 30 seconds while the dialog is open and document visible; refresh when returning to visible state, discard responses after closing. No new tracking collection or automatic visit posting. Stronger shared graphite glass separation, keyboard focus, reduced-motion-aware press interactions and compact visit layout.

## Verification
- `python -m unittest discover -s tests -p test_luxe_tracking_evidence.py`: 3/3 PASS.
- `python -m unittest discover -s tests -p test_location.py`: 14/14 PASS.
- `LUXE_SCREENSHOTS=/tmp/luxe06 python tests/browser_luxe_candidate06.py`: 3 PASS scenarios, real local HTTP/SQLite with simulated tracking events; observed 120,000 ms, stale value removed after resume, exactly one operational visit after manual save.
- `LUXE_RICH_FIXTURE=1 LUXE_SCREENSHOTS=/tmp/luxe06 python tests/browser_luxe_candidate05.py`: 6 PASS scenarios across desktop/mobile, existing drill, directory/profile/order, My Day, planned visit, direct collection navigation, GPS radius rejection/acceptance.
- `node --check web/app.js`: PASS. These are targeted tests, not a full project suite or all-role/theme acceptance.

## Limitations / release gates
No migration or native Android code change. Server duration is derived from the stored tracking evidence, not persisted to a manual visit record, and not a final automatic visit verification. GPS upload requires an active session/device, configured site and real readings; tests simulate those. No physical Android testing. New endpoint reuses the SQLite read path and the existing bounded analysis engine; production-scale performance and PostgreSQL acceptance remain unverified. Shared material refinement is not 100% visual parity; all 68 surfaces have not been migrated. No source repository or production data modified. Do not replace a newer repository release blindly.
