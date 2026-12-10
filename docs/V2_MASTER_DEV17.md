# MADAR V2 Foundation 08A — Master Control

Base: 0.120.0-dev.16. SQLite schema 53 (additive workspace releases and drafts). Back up the database before upgrade. No production deployment performed.

## Implemented
- Searchable company directory, per-company control center, role counts and configuration audit history. Reuses original company creation, branding, workflow draft/publish, visit and automatic follow-up policy and tracking policy functions.
- Master-only workspace configuration per company and existing role: owner, accountant, rep. Choose initial page and reorder sidebar / drawer. No authorization changes; all role-accessible sections remain visible. Bottom quick navigation stays fixed. Existing selected page in an open session takes priority; published initial page is applied on fresh load.
- Draft and publish are separate. Optimistic checks on active version and draft ID reject stale changes. Publishing creates immutable numbered config; restore saves a prior release as a new draft. Preview is a navigation-only mockup of draft settings without company operational data. Branding and workflow keep their own existing separate policies and releases.

## Evidence
- `PYTHONPATH=.:tests python -m unittest test_master_workspace test_performance`: 9 tests passed (permissions, tenant scope, draft conflict, publish/restore, migration, existing target/commission regressions).
- `node --check web/app.js`: pass.
- `PYTHONPATH=.:tests python tests/browser_master_v2.py`: 3 scenarios passed (master 1440 and 390, rep fresh load honors published home) via local HTTP API proxy in Chromium.
- Older performance migration test now explicitly migrates from schema 51 to current, instead of assuming previous migration always means 51.

## Limitations
No arbitrary custom roles, fine-grained permission editing, disabling business modules, whole-app preview/impersonation, document template builder, centralized source deployment/rollback, monitoring, PostgreSQL schema parity, full regression or Android device acceptance. Master cannot use workspace config to bypass membership permissions. Existing workflow builder supports approval/fulfillment modes, not arbitrary workflow graphs. New config does not change accounting data or historical operations. No data from published Fares instance was migrated or modified.
