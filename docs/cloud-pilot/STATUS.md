# MADAR Cloud — bounded V11.1 execution
Owner authorized cloud pilot on 24 Dec 2026. Release base 5b075f0e1486cccf5f024d0bb865d98443b92e2e. No merge, deploy, tags, paid inference, overage, customer data or scope expansion.

## Actual verified baseline
- Run 51460934078, tested trigger commit 1ca1750707844215d2e11149c6361e12ca3240b4, on the exact release source plus cloud instrumentation.
- OpenRouter synthetic connectivity: successful, reported inference cost 0. No source sent.
- Acceptance job 159025902445 completed success: Python 710/710 (unittest OK, no skips reported), JS 12/12, Android core step successful. Two disposable PG16 service containers initialized. Artifact 17718905716 (expires 26 Dec 2026 UTC). All four previously failing local targets are covered in the passing suite; no model patch was applied. This supersedes the earlier local failing summary for this environment, not the full product release gate.
- No product code changes, production or physical device/FCM acceptance. Keep M280 release gate subject to per-case snapshot/restore/isolation and operational parity review; do not claim 100% product ready.

## Bounded repair route
Workflow .github/workflows/cloud-bounded-repair.yml triggers ONLY on an explicit commit changing docs/cloud-pilot/REPAIR-TASK.json on candidate/cloud-m280-pilot. No sentinel has been created because no reproducible baseline failure exists. Existing monitoring stays hourly. The workflow uses the approved reviewed skill guidance (Superpowers systematic debugging/TDD/verification, Supabase security and PostgreSQL, UI/UX Pro Max; no upstream third-party scripts executed). First a focused Python unittest reproduces a failure; if healthy, the worker stops with no OpenRouter call. Infrastructure or skips block repair. A single model call uses openrouter/free and provider data_collection=deny, requires cost=0, a restricted source excerpt only (no raw logs, fixtures, keys or real data), exact old/new replacement and an explicit file/region/source hash. Reject oversized, unsafe or non-unique edits. Only madar/**/*.py implementation files allowed, no tests, migrations/config, sensitive paths. Validate in a separate read-only runner without model secret, then strict staging with disposable PostgreSQL plus JS and Android core. Only on full success does an isolated trusted publisher create agent/cloud-repair-<run>-<attempt>; no merge or deployment. If a job is blocked, stop and review rather than retry automatically. The Python/YAML checks and failure->patch->pass synthetic rehearsal succeeded in development; no actual cloud repair execution proved yet.

## Task format
Use only for a NEW verified failing target. Director writes one decision after reviewing real evidence (not model speculation), confirms no duplicate and remaining free quota. Set base_sha to exact head parent of trigger commit; source_sha256 = SHA-256 of exact UTF-8 tracked source file. target = unittest module/class/method; start/end inclusive range limited to 150 lines and 12KB; one file only.
```json
{"decision_id":"MADAR-EXAMPLE-001","base_sha":"<actual 40 hex SHA>","target":"test_module.Class.test_case","file":"madar/module.py","start":10,"end":50,"expected_behavior":"Exact expected behavior from verified test","source_sha256":"<actual source SHA-256>","evidence_run_id":123}
```
Never create a task with illustrative values. One attempt only for each new evidence+target; don't repeatedly spend compute on unchanged failures. A blocked or passed reproduction is not a repair. Candidate publication may require repo write permission. A real run must verify the full regression and candidate branch/hash before calling a repair successful.

## Next
Review baseline case-level evidence and outstanding M280 runtime/restore/isolation gates, then security/RBAC, finance/inventory, four-experience visual acceptance, storefront/affiliate, Android/offline/real push. The bounded Python worker is not an unrestricted multi-language developer; additional scoped test routes require verification as those stages are reached. No new modules.
