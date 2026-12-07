# MADAR AI OS — DEVELOPMENT RELEASE

| الإصدار السابق | الإصدار الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.81.0 | 0.82.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-C |

## أولًا — ما تم تنفيذه فعليًا

- `madar/postgres_migrations/002_sales.sql` و`postgres_storage.initialize_sales`: مخطط PostgreSQL يضيف دورة بيع من المخزن الرئيسي، وقيد الفاتورة، وإيصال نقدي على العميل، وحركة المخزون والحجز. يحافظ على المفاتيح المركبة ومراجع الشركة وعلى rowid صريح للحركات التي تتطلب ترتيبًا.
- `madar/postgres_sales_migration.py`: `source_metrics` يفحص المصدر داخل نفس لقطة القراءة ويوقف العملية لو فيه بيانات خارج الشريحة أو نتيجة Dry Run تحتاج مراجعة. `target_metrics` يعيد حساب الدفتر والرصيد والنقدية والمخزون والحجز من PostgreSQL. `apply_snapshot` يقارن النتيجتين قبل commit.
- `madar/postgres_migration.py`: `import_tables` يعيد استخدام البصمة والمعاملة وإعادة الاستيراد، ويدعم التاريخ وrowid عند طلبهما. بقيت شريحة 001 مدعومة منفصلة. `operational_preflight.snapshot_report` متاح لإعادة استخدام مطابقة المصدر داخل المعاملة.
- الأصل 0.81.0 مفتوح ومتحقق منه. SHA-256 `d48865fddaae6aa3b755a6a364cb28460e99db546b8f9f57522915ce43119e73`. مراجعة خطة التنفيذ وMaster Prompt وخارطة v2.0.

## ثانيًا — الاختبارات الفعلية

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12، psycopg 3.2.6 وNode v24.22.3. PostgreSQL مثبت محليًا من حزم Debian وباتصال loopback SCRAM. بيانات اصطناعية.

| التشغيل | مكتشف | بدأ | ناجح | فاشل | أخطاء | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0.81.0 الأساس | 131 | 131 | 130 | 0 | 0 | 1 | 0 |
| 0.82.0 كاملًا | 139 | 139 | 138 | 0 | 0 | 1 | 0 |
| اختبارات البيع الجديدة ضمن 0.82.0 | 8 | 8 | 8 | 0 | 0 | 0 | 0 |

الأمر لكل إصدار `python -m unittest discover -s tests -v` مع PostgreSQL المحلي و`MADAR_TEST_POSTGRES_DSN`. سجلَا `baseline-tests.log` و`release-tests.log` موجودان هنا. تخطّى اختبار Push لتشفير VAPID بسبب غياب pywebpush. فحص `node --check web/app.js` و`node --check web/sw.js` و`python -m compileall -q madar tests` نجح. لم ينفذ اختبار الإنتاج أو RLS أو Android أو الترحيل المالي والمخزني الكامل.

| Test ID | العينة | المتوقع والفعلي | دليل P0-DB-005-C |
|---|---|---|---|
| DB82-T01 | شركتان، طلب مسلم وطلب محجوز وإيصال نقدي | رصيد العميل 1300، نقدية 600، مخزون الرئيسي 18، حجز 3؛ مخزون الشركة الأخرى 11، ثابت المصدر | `test_dry_run_has_independent_customer_receipt_and_stock_holds` |
| DB82-T02 | مورد خارج نطاق الشريحة | رفض صريح دون تجاهل بيانات | `test_a_different_operational_slice_is_rejected` |
| DB82-T03 | فرق في قيد SQLite ووجهة غير مهيأة | رفض Dry Run قبل الاتصال | `test_unresolved_dry_run_is_rejected_before_connection` |
| DB82-T04 | PostgreSQL 001 ثم 002، بيع وإيصال اصطناعي | بصمات وأرقام متطابقة، UTC وموعد البيع وrowid وإيصال مرتبط بالعميل، replay دون زيادات | `test_exact_import_replay_and_utc_provenance` |
| DB82-T05 | عرض PostgreSQL يعيد كمية خاطئة رغم تطابق الصفوف | رفض المطابقة بعد الإدراج فتراجع كل الجداول وظل تسلسل التدقيق كما كان | `test_wrong_target_stock_view_rolls_back_even_when_table_hashes_match` |
| DB82-T06 | تشغيل نسختين بالتوازي | imported واحدة ثم already_imported | `test_concurrent_imports_commit_only_one_copy` |
| DB82-T07 | تغيير سعر في الهدف بعد الاستيراد | رفض إعادة التنفيذ مع بقاء الهدف كما هو | `test_different_target_is_untouched` |
| DB82-T08 | محاولة ربط طلب بعميل شركة أخرى في PostgreSQL | قيد FK المركب رفض الكتابة وحافظ على المرجع الصحيح | `test_composite_reference_rejects_a_customer_from_another_company` |

كشفت محاولة التطوير الأولى تداخل متغير قائمة الجداول ونتائج البصمة عند تعميم المستورد. فُصل المتغيران، ثم اجتازت الاختبارات المركزة والكاملة.

## ثالثًا — القرار المعماري وحالة المشروع

ADR 0005: PostgreSQL 002 شريحة اختيارية منفصلة. التشغيل الفعلي للويب والعمال SQLite 47. العزل المختبر هنا على اتساق FK للشركة، ولا يثبت RLS تحت دور التطبيق. P0-DB-005-C **VERIFIED LOCAL** لشريحة البيع فقط. 004 و005 الكاملان **PARTIAL**. RLS وقبول الإنتاج والنسخ والاستعادة على PostgreSQL لم يبدأوا ضمن الشريحة.

## رابعًا — التسليم والتشغيل والرجوع

`MADAR-AI-OS-0.82.0.zip` الحزمة الكاملة، وستجد SHA-256 ودليل الفك والتشغيل في تقرير التسليم.
- التشغيل اليومي `python -m madar.server --database ./madar.sqlite3`. استخدم من 0.81.0 نسخة احتياطية متحققًا منها عند اختبار الترقية، واحتفظ بالأصل.
- PostgreSQL اختبار فقط: `python -m madar.postgres_storage initialize-sales` ثم `python -m madar.postgres_sales_migration dry-run SNAPSHOT` و`python -m madar.postgres_sales_migration apply SNAPSHOT --synthetic` حسب `../../POSTGRESQL_SALES_PILOT.md`.
- الرجوع بتعطيل استخدام التجربة وإبقاء SQLite 47، واختبار سورس 0.81.0 على نسخة منفصلة قبل العودة. لا استعادة قديمة تلقائية أو حذف للمخطط التجريبي.

## خامسًا — اللي جاي

P0-DB-006-A: فصل دور المالك عن التطبيق المحدود، واختبار عزل شريحة PostgreSQL ومنع وصول شركة لصفوف شركة أخرى وتبديل سياق الشركة داخل المعاملة. الاعتماد: بيئة معزولة ولقطة اصطناعية متعددة الشركات. القبول تحت دور غير مالك المخطط وبالقيود والإيجابيات والسلبيات، دون تغيير خلفية تشغيل الويب.
