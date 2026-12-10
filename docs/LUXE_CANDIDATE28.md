# Candidate 28 — GPS Visit Integration

Baseline: Candidate 27. Scope: LUXE web preview; no changes to business backend, database schema, Android or GitHub.

## Implementation
- Existing rep visit workspace opens the shared operation popup above the active visit for sales and collections. Follow-up reuses the existing customer profile forms through that popup; closing it returns to the visit. The underlying visit is not dismissed by these actions.
- Lock customer selection in the nested sale/collection UI without disabling form serialization. An unrelated draft cannot be resumed from the visit. Closing the popup restores the normal form and customer controls.
- A successful server write triggers the normal workspace refresh and resumes the same visit draft (same local start time, notes, result and location reading). A local session list records successful sale, receipt and follow-up operations; no entry is shown for an unsuccessful save. The documents themselves are persisted via the unchanged customer/sales/follow-up endpoints, not via a new visit association table.
- A request to visit a different customer while a draft is active shows the existing visit and a warning, rather than reassigning it. Existing role checks remain authoritative. Location readings remain separate from local elapsed time and server-observed tracking duration. Under a mandatory policy, the server checks a fresh location at completion (100m radius / max 50m accuracy); capture during the draft is explicitly a reading, not approval. Start is still local, with optional manual capture, not a server-validated start event.

## Acceptance and limitations
- `tests/browser_luxe_candidate28.py`: 10 groups passed (1440px and 390px): conflict guard, receipt and customer lock, sales, follow-up, wrong customer and GPS rejection/valid completion. Browser GPS is simulated, API writes are real HTTP against an isolated SQLite database. Existing location anchor pre-registered in fixture.
- `tests/browser_luxe_candidate24.py`: 13 groups passed across three roles; existing native popup, review, draft, actual order/quote and receipt writes.
- `tests/browser_luxe_candidate28_evidence.py`: 3 groups passed with simulated location-event timestamps forwarded to actual backend: observed duration, stale duration clearance, manual completion. Adapted original C06 test to use directory and scoped profile action (old global selector became ambiguous). Original C06 historical file unchanged.
- `tests/browser_luxe_candidate28_replay.py`: 3 groups passed. Offline HTML reuses V27 synthetic snapshot and C28 web code; no writes except demo-only appearance state, no network service. It may omit unrecorded queries and cannot validate physical GPS.
- Session draft and operation list remain in memory, not persisted across page reload; no durable visit-to-document foreign key or server-side active session record. GPS proof is enforced at finish only if configured. Actual handset, Android background tracking, PostgreSQL and deployment are not tested.
