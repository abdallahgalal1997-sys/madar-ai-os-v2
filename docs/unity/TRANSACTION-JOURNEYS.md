# Unity: transaction content checkpoint
Reference: owner's Al-Faris UI/UX extraction (2026-12-29, sections 5–7). One candidate, original identity.
- Customer scoped sale and collection input search (name, phone, code if present, recorded address, id). Search never silently reassigns an existing transaction draft.
- Draft line quantity shows paid pieces and total outgoing pieces including bonus. Arabic decimal digit/mark normalization retains validation; no new API fields.
- Collection customer statement and projected balance are read-only; POST contract remains current amount-only, no alternate payment/wallet/discount or approvals implied.
- Posted order document table uses its authorized document id, first line ref and customer to show actual full statement day projection: opening, invoices, independent and associated receipts, returns, other movement and close. No duplicate deduction or double posting. Current account balance shown separately. Dates use Cairo. Invalid/undated/unreconciled statement never presented as confirmed daily amounts. Original server print unchanged.
- No access or financial service changes, no new provider, no real data. Browser, native-device and owner acceptance separately gated. Payment splits, notes, category bonuses and full printed format remain gated on API and owner validation. Native APK not modified in this web checkpoint.
