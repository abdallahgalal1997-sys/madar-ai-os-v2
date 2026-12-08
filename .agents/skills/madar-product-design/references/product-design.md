# MADAR ORBIT — Design direction candidate

Existing editable Figma frames (not formally approved):
- Desktop operations: https://www.figma.com/design/Q8EI8AqWBLh0NsR0DSD3Z9?node-id=11-152
- Mobile today: https://www.figma.com/design/Q8EI8AqWBLh0NsR0DSD3Z9?node-id=11-268
- Active visit: https://www.figma.com/design/Q8EI8AqWBLh0NsR0DSD3Z9?node-id=11-354
- Customer 360: https://www.figma.com/design/Q8EI8AqWBLh0NsR0DSD3Z9?node-id=11-397

## Composition and identity
Cairo Arabic; typography hierarchy, intentional whitespace and compact information density. Desktop owners/accountants use information-rich workspaces; mobile representatives get one clear primary action, contextual detail, and field-ready targets. Use the map only for spatial work, not as decoration or as a replacement for business data. Distinguish planned from actual visits. Use icons from existing MADAR source (`iconPaths` in `web/app.js`), with consistent size and stroke, supplemented only when necessary. Color is not the sole indicator of status. Preserve existing company branding and per-user appearance configuration.

## Component contracts (candidate)
- Button: primary, secondary, quiet, destructive; default, hover, active, focus, disabled, loading; text label, optional icon, minimum mobile 44px.
- Input/select: label, hint, value, error, required, disabled, focus; errors must not rely on color. Search and filters auto-apply only where consistent with existing behavior.
- Navigation: RTL desktop rail and mobile tab bar; current route, focus, disabled or permission-hidden; labels and icons. Maintain complete access to allowed modules.
- Schedule item: time, client, activity type, locality, state, action; selected, complete, overdue, upcoming, in-progress; expose semantic status. Use list/table semantics.
- Status: tracking active, interrupted, off duty, unverified, verified; never imply GPS validation without real evidence.
- Customer account: identity, current balance and currency, activity, statement, orders; keep financial sign semantics intact. Use existing API and permission checks.
- Dialog/sheet: clear title, explicit close, cancel and action; focus trap and restore, escape support where appropriate, no destructive action without appropriate review.
- Feedback: empty state with useful next action, inline validation, retryable error, loading skeleton, offline/pending sync, success confirmation after backend acknowledgement only.

## Motion
Use subtle 120ms feedback, 180ms transitions, 240ms panel entrance. Animate transform/opacity where possible, never obscure transaction completion or cause layout shifts. Under prefers-reduced-motion, remove nonessential movement. Never animate a timer as if it were tracking if the service is disconnected.

## Review gate
No production changes before user approves visual direction. Do not claim Figma library publication, live GPS, working timer, real data integration or full accessibility from a static design. Compare screenshots side by side; preserve core actions, check actual Arabic text and amounts. Use approved Figma node IDs and document visual deviations. Color values in tokens.json are proposed, not a finalized brand decision.
