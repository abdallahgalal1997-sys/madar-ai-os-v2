# V8 — بروفة ترحيل بيانات المخطط 55

- نُقلت 87 مجموعة بيانات من SQLite 55 إلى PostgreSQL 031 في معاملة واحدة. طابقت بصمات الجداول بعد استرجاع نسخة من شركتين اصطناعيتين على خادم PostgreSQL مستقل.
- يستخدم الانحدار التاريخي نسخًا مبنية بترحيلات SQLite 47 الفعلية، وترتقي نسخ المقارنة قبل تشغيل كود SQLite الحالي عليها. بقيت ضوابط التوافق كما هي. أُصلح تحقق القراءة التجريبي للكتالوج وعروض الأسعار مع استمرار التحقق الصارم من الحقول المدعومة.

# V8 — قبول PostgreSQL المعزول

- نقطة البداية `52164e5` (Dev.31). نجحت ترقية 030→031 على PostgreSQL 17.12 وفحوص الكتالوج وقيود العزل للمرشح. نجحت بروفة نسخ واسترجاع بيانات اصطناعية.
- استُعيدت تغطية عقد الاستيراد التاريخي وشرائح البيع والمرتجعات والعزل باستخدام نسخ اختبار بالمخطط 47. تشغيل V2 مستمر على SQLite 55. راجع [قائمة القبول النهائية](docs/FINAL_RELEASE_CHECKLIST.md) للأدلة والبوابات المفتوحة.
- بُني APK تصحيحي وتحقق توقيعه. نجح اختبار نواة التتبع على JVM، بينما بقي اعتماد الجهاز الفعلي معلقًا.

# MADAR V2 — Dev.31 checkpoint

- Authorized predecessor: Dev.30 commit `58089b2`. Reused existing worktree; no new baseline extraction. Current 0.120.0-dev.31; Phase 04 Business Engine Completion partial; SQLite schema 55 / 93 tables unchanged. Not Stable or RC.
- New direct XLSX customer import, sheet/column mapping, row error preview, existing and intra-batch duplicate checks, owner-only scope and transactional revalidation; 100 rows / 30 columns / 512 KiB. Existing 20-row paste path retained. New optional parser dependency required for upload, Dockerfile updated.
- New selected-wallet customer refund via original AR/CASH posting engine, combined finance + collections authorization, explicit wallet and credit balance checks and atomic audit-linked allocation; no duplicated journal, revenue or implicit accounting policy. Existing collection remains on customer account.
- Targeted fixed-source suite 19/19 Python, 6/6 JS, two Chromium UI cases 1440/390 via real HTTP bridge passed. See `evidence/dev31-*`, `docs/V2_BUSINESS_DEV31.md`. No full regression, direct browser networking, Docker image build, live PostgreSQL or Android APK/device acceptance in this batch. No production changes.
- Opening balance posting, correction/date adjustment controls, expense funding, independent wallet counts, customer reassignment and other V2 gaps still pending. Do not silently set an accounting offset or change posting policy. Next: opening balance/correction safety design integrated into existing ledgers (draft/approval, periods and reconciliation), then remaining warehouse/CRM slices. PostgreSQL and Android external blockers unchanged.

## Historical Dev.30 checkpoint (unchanged evidence)
# MADAR V2 — Dev.30 checkpoint

- Authorized predecessor: Dev.29, commit `e9c6e6a`. Reused existing Git worktree. Original releases and production companies untouched.
- Current: 0.120.0-dev.30, SQLite schema 55/93 tables; Phase 07 relational candidate implemented but externally blocked from live verification. Not Stable or RC.
- Added PostgreSQL migration 031 containing all 17 missing same-name tables identified in Dev.29, plus commercial_total on quotations. Source DDL comparison now covers all 93 SQLite table names; this is static coverage only. New tables default-deny tenant access; session data is excluded from preflight and future transfer. Existing migrations and runtime compatibility guards remain unchanged.
- Separate schema-55 source preflight validates rows in 16 business tables plus quotations; live metadata comparison code reports actual catalog gaps when PostgreSQL is available. No row import or production runtime change. Added manual PG17 CI workflow, not run.
- Targeted final suite: 19 discovered, 18 passed, 1 skipped (live PostgreSQL). See evidence/dev30-targeted.log. Historical Dev.29 full regression retained; no new full regression claimed. No PostgreSQL server or psycopg available; installation failed due DNS/network. Android build metadata only aligned; still no APK or device test. No UI acceptance attempted in this slice.
- Exact next action: run live migration 031 in isolated PostgreSQL 17, reconcile real catalog differences, then build safe data migration and runtime read/write parity. Independently continue remaining business/UX/security gaps if live environment remains unavailable. See docs/V2_POSTGRES_CANDIDATE_DEV30.md.

## Historical Dev.29 checkpoint (unchanged evidence)
# MADAR V2 — Dev.29 checkpoint

- Authorized predecessor: 0.120.0-dev.28, commit `e2dad4b`; no fresh extraction from Dev.27. Reused the existing worktree. Original releases and production companies untouched.
- Current: 0.120.0-dev.29, SQLite schema 55, 93 tables. Phase 01/02 **partial**. Not Stable or release candidate. No production access/deployment or commercial acceptance.
- Unified write authorization now resolves all required groups for composite operations before execution/replay; base roles remain unchanged. Existing restrictions on combined sale/delivery receipts and selected-wallet receipts are retained centrally. Existing push workers now evaluate published restricted-read permissions and active membership before claiming business notifications or queued diagnostic sends. No subscription deletion or new accounting policy; already-dispatched network requests cannot be recalled. Restored read access can resume still-eligible queued messages.
- Source-reviewed current route/role matrix in `docs/V2_PERMISSION_MATRIX_DEV29.md`. This is not an independently verified route-by-route acceptance matrix; expanded roles, module controls and PostgreSQL permission enforcement remain incomplete.
- Regression reproduced on Dev.27 baseline: a restricted user still received a push claim (two deliveries instead of one). New regression tests: 3/3 passed on Dev.29 (business and diagnostics worker checks; finance + collections authorization and replay; unknown command fail-closed). JS 6/6 passed. Push tests simulate provider delivery and do not certify actual device notifications.
- PostgreSQL static DDL inventory: 30 migration SQL files, 77 distinct CREATE TABLE names, 17 SQLite table names absent from those statements (verify aliases/views); no live PostgreSQL server or psycopg, no compatibility guards changed. Android build metadata aligned, no Gradle/SDK/physical device validation, no APK. No new UI changes or browser acceptance in this slice.
- Evidence: `evidence/dev29-*`. Read `FEATURE_GAP_REGISTRY.md`, `ACCEPTANCE_MATRIX.md`, `NEXT_ACTIONS.md` for remaining scope. Git checkpoint delivered separately.

## Final fixed-source regression
Full Python discovery on fixed Dev.29 Python/JS source: 440 cases, 201 passed, 43 failures, 37 errors, 159 skipped (exit 1). All 80 failure/error cases are in PostgreSQL suites: 69 hit the legacy SQLite 47/48 snapshot guard, 11 hit missing psycopg. No non-PostgreSQL failure/error in this run. Mandatory skipped cases remain unresolved; this is not a commercial acceptance pass. Compared with Dev.27 (434, 194 passed, 81 failures/errors, 159 skipped), one non-PG failure is gone and six additional cases were discovered. See `evidence/dev29-full-python.log` and `evidence/dev29-full-disposition.log`.

## Historical Dev.28 checkpoint (unchanged evidence)
# MADAR V2 — Dev.28 checkpoint

- Authorized baseline: 0.120.0-dev.27, 667 files; Git tag `dev27-baseline`, baseline commit `9d7a5a8` (see delivery manifest for full hash).
- Current: 0.120.0-dev.28, SQLite schema 55, 93 tables. Phase 01 FOUNDATION RECOVERY **partial**, Phase 02/06 access rollback slice implemented. Not Stable, not release candidate; commercial acceptance blocked.
- No production deployment, credentials, or company database accessed. The baseline ZIP is retained unchanged. All runtime tests used synthetic companies and temporary databases. Git history is delivered separately as a bundle; no guarantee that this session's workspace persists.
- Source and tested functionality changes: master access historical restore as draft (including default version 0), revalidation against current members, tenant-scoped version history, optimistic concurrency; published config untouched until explicit publish. UI adds restore action. Receivable ageing preserves timezone-aware timestamps; naive SQLite timestamps remain UTC. Finance integration test now uses Cairo business date, not machine date. No new accounting policy, migration or new role granted. Existing three base roles and limited module scope remain.
- Baseline runtime: HTTP health/readiness/UI returned 200; synthetic SQLite test confirmed schema 55, 93 tables, integrity, direct invoice and receipt balance 9000 minor units; cross-tenant request 404. Targeted integration tests exercise restricted permissions and atomic sale/delivery. See `evidence/` for logs and exact test outcomes.
- Browser: baseline four sales/collection visibility cases passed. Dev28 access rollback UI passed 1440 and 390 CSS pixels via existing API bridge with actual HTTP backend. Native direct navigation denied by environment (`ERR_BLOCKED_BY_ADMINISTRATOR`); no claim of full browser or visual acceptance. Full-page screenshots are synthetic data; sticky header placement in full-page capture is not final design acceptance.
- Android: build script executed; exits 2 because Gradle unavailable. No APK or device test. PostgreSQL: no psycopg, PostgreSQL server/client or Docker in this environment. Legacy pilot intentionally guards schema 47/48; current 55 is not runtime compatible. Do not relax guard to pass tests.
- Full scope and exact next work: [Feature gaps](FEATURE_GAP_REGISTRY.md), [Acceptance](ACCEPTANCE_MATRIX.md), [Next actions](NEXT_ACTIONS.md). Historical detailed documentation remains intact.

## Final checkpoint test results
- Immutable Dev.27 full discovery: 434 cases, 194 passed, 44 failures, 37 errors, 159 skipped. The finance follow-up fixture used UTC machine date instead of Cairo date; fixed in Dev.28 and verified. Remaining failures/errors need individual disposition; many hit old PostgreSQL schema compatibility or missing driver. See full `evidence/baseline-python.log` (exit 1). This is not Dev.28 full regression.
- Dev.28 final source targeted suite: 27/27 Python passed, 0 skipped (`dev28-final-targeted.log`, exit 0). JavaScript 6/6 passed (`dev28-js.log`, exit 0). Access restore browser cases 2/2 via API bridge; baseline browser 4/4. Final full regression remains pending.
