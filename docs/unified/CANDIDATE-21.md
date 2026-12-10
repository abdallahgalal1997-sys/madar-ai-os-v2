# Candidate 21 — Operational Workspace Consistency

Based on Candidate 20. Scope: shared glass surfaces for operational tabs, record tables, filters and metrics; focusable labelled table regions; internal section index with visible selected state and accessible target IDs; compact desktop overview; mobile operational tabs minimum 44px. Legacy UI is not targeted by the CSS or the new DOM enhancements.

Evidence: 14 real SQLite/browser regression PASS groups (before final mobile tab size override); 13 offline replay navigation PASS cases after the override. The preview uses unchanged isolated Candidate 20 GET fixtures, with Candidate 21 frontend code, and intentionally rejects business writes; it is not a live backend. Procurement checks cover navigation and rendering only, not writes or all tables.

Backend and schema unchanged. No GitHub deployment, physical device or PostgreSQL validation. No claim of pixel-perfect parity or screen-by-screen completion.
