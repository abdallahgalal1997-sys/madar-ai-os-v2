# MADAR AI OS — DEVELOPMENT RELEASE

| الإصدار السابق | الإصدار الحالي | المرحلة | المهام |
|---|---|---|---|
| 0.79.0 | 0.80.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-A |

## أولًا — ما تم تنفيذه فعليًا

- `madar/postgres_migration.py`: `open_snapshot` يفتح backup SQLite 47 للقراءة فقط ويتحقق من سلامته ومفاتيحه وأعمدته. `preflight` ينتج عدد الصفوف والبصمة لكل جدول دون اتصال PostgreSQL أو طباعة قيم الصفوف.
- `import_snapshot`: يستورد `companies` و`users` و`commands` و`audit` و`outbox` إلى PostgreSQL التجريبي schema 1. يحافظ على المعرفات ونصوص JSON ويحوّل التواريخ إلى الزمن المكافئ UTC. يرفض هدفًا مختلفًا ويعيد نتيجة خالية من الإدراج عند إعادة نفس اللقطة. يتحقق من بصمات الهدف قبل commit ويحدّث identity داخل نفس المعاملة.
- `tests/test_postgres_migration.py`: تسعة اختبارات لقراءة SQLite وPostgreSQL الفعلي. `docs/POSTGRESQL_SNAPSHOT_MIGRATION.md`: خريطة الجداول وخطوات التشغيل والتراجع.
- فحصنا أساس 0.79.0 وبصمته `916c9407c15e8004985955526f396e055f08cb8961f1892a89859f547a44a767`، وراجعنا خطة التنفيذ وMaster Prompt وخارطة v2.0. SQL SQLite وSQL PostgreSQL السابقان بقيا كما هما.

## ثانيًا — الاختبارات الفعلية

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12، psycopg 3.2.6، Node v24.22.3. المثيل المحلي من حزم Debian الموثقة في 0.79.0 مع اتصال loopback وSCRAM. بيانات الاختبار اصطناعية.

| التشغيل | مكتشف | بدأ | ناجح | فاشل | أخطاء | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.79.0 الأساس | 118 | 118 | 117 | 0 | 0 | 1 | 0 |
| 0.80.0 كاملًا | 127 | 127 | 126 | 0 | 0 | 1 | 0 |
| اختبارات الاستيراد الجديدة داخل 0.80.0 | 9 | 9 | 9 | 0 | 0 | 0 | 0 |

الأمر الفعلي `python -m unittest discover -s tests -v` من جذر كل نسخة، مع `MADAR_TEST_POSTGRES_DSN` في بيئة الاختبار. فحص JavaScript `node --check web/app.js` و`node --check web/sw.js` و`python -m compileall -q madar tests` نجحت. السجلات الفعلية في `baseline-tests.log` و`release-tests.log`. تخطّى اختبار تشفير Push لأن `pywebpush` غير مثبّت. لم تُنفذ اختبارات نقل البيانات المالية والمخزنية الكاملة أو RLS أو اختبار إنتاج، فهي خارج الشريحة.

| Test ID | العينة | المتوقع والفعل المثبت | دليل P0-DB-005-A |
|---|---|---|---|
| DB80-T01 | backup به شركتان وDSN غير صالح | تقرير دون PostgreSQL أو تغيير المصدر، وقيم الهوية والحمولة غائبة | `test_dry_run_uses_read_only_snapshot_without_postgres_configuration` |
| DB80-T02 | قاعدة WAL حية ونسخة بمخطط 46 | رفض المصدرين | `test_rejects_live_wal_database_and_unverified_schema` |
| DB80-T03 | FK بمرجع مفقود | رفض المصدر مع ثبات بصمته | `test_rejects_corrupt_foreign_key_without_changing_the_source` |
| DB80-T04 | تاريخ بدقة فوق 6 منازل وJSON تالف | رفض مع موقع الصف، دون إصلاح صامت | `test_rejects_malformed_timestamp_and_json_instead_of_silently_reformatting` |
| DB80-T05 | نص عربي ومسافات JSON ومعرفات 500/501 وتوقيت offset | تطابق بصمات الجداول وحفظ النص وإعادة مطابقة ثم توليد 502 | `test_exact_contents_survive_import_retry_and_next_id` |
| DB80-T06 | اختلاف صف شركة في الهدف | رفض واحتفاظ بصف الهدف دون استيراد | `test_rejects_different_nonempty_target_without_merging` |
| DB80-T07 | هدف مطابق وتسلسل identity مرتد | رفض دون تعديل التسلسل | `test_rejects_identical_target_if_the_next_generated_id_is_stale` |
| DB80-T08 | فشل آخر جدول Outbox | عودة الجداول الخمسة إلى الفراغ، التسلسل كما كان، ونجاح الإعادة بعد رفع سبب الفشل الاصطناعي | `test_late_failure_rolls_back_all_five_tables_and_allows_retry` |
| DB80-T09 | اتصالان يستوردان نفس اللقطة | واحد imported والثاني already_imported وبصمات متطابقة | `test_parallel_imports_commit_exactly_one_copy` |

## ثالثًا — التغييرات المعمارية

ADR 0003: لقطة ثابتة بدل مصدر حي؛ هدف فارغ أو مطابق بالكامل؛ معاملة PostgreSQL واحدة مع قفل الجداول حتى مقارنة البصمات وضبط identity. لا جدول مالي جديد ولا تعديل لتشغيل HTTP أو العمال أو نقل جلسات. الرجوع عبر عدم استخدام المخطط التجريبي وإبقاء SQLite المصدر.

## رابعًا — حالة المشروع

P0-DB-005-A **VERIFIED LOCAL**. 004 و005 شاملين **PARTIAL**. P0-DB-006 RLS وP0-DB-007 قبول الترحيل الكامل لم يبدأا. نتائج PostgreSQL حقيقية ضمن الجداول الخمسة فقط. لا بيانات عملاء حقيقية ولا نشر إنتاجي.

## خامسًا — التسليم والتشغيل والترقية والرجوع

الحزمة الكاملة `MADAR-AI-OS-0.80.0.zip`. SHA-256 والدليل من الحزمة المستخرجة في تقرير التسليم.
- تشغيل SQLite: `python -m madar.server --database ./madar.sqlite3`. مخطط التشغيل 47. للترقية أنشئ نسخة احتياطية متحققًا منها باستخدام الإصدار السابق، ثم اختبر 0.80.0 على نسخة منفصلة.
- تشغيل الشريحة ببيانات اصطناعية: `python -m madar.operations backup SOURCE SNAPSHOT` ثم `python -m madar.postgres_migration dry-run SNAPSHOT`. هيئ PostgreSQL تجريبيًا كما في `docs/POSTGRESQL_PILOT.md`، ثم `python -m madar.postgres_migration apply SNAPSHOT --synthetic`.
- الرجوع: أوقف التجربة دون حذف البيانات. احتفظ بقاعدة SQLite الحالية، واختبر 0.79.0 على نسخة متحقّق منها قبل العودة. لا استعادة تلقائية تؤدي لفقد معاملات بعد النسخ.

## سادسًا — اللي جاي

P0-DB-005-B: جرد خريطة الدفتر والعملاء والموردين والعهد والخزائن والمخزون والحجوزات، وإثبات Dry Run متعدد الشركات بالأرصدة والكميات ومطابقة المصدر قبل استيرادها. يعتمد على محركين في بيئة معزولة، وقواعد الحسابات الحالية، واعتماد أي قرار مالي جوهري قبل تغيير السياسة.
