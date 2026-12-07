# MADAR AI OS — DEVELOPMENT RELEASE

| الإصدار السابق | الإصدار الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.86.0 | 0.87.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-E |

## أولًا — ما تم تنفيذه فعليًا

- `madar/postgres_migrations/005_customer_refunds.sql` يضيف مستند الرد النقدي من الخزينة مرتبطًا بالعميل داخل الشركة، وقيد AR/CASH، وعرضًا يقارن رصيد العميل والخزينة لكل رد. السبب محفوظ وصلاحية قراءته مخصصة لمسؤول القاعدة.
- `madar/postgres_sales_migration.py` يضيف `--refunds` ويحافظ على بصمات المستند والقيد والتاريخ. يحسب الرصيد والنقدية قبل وبعد القيد في SQLite وPostgreSQL، ويرفض الرد المبكر والفرق المالي أو الكسور في الوحدة الصغرى قبل تثبيت البيانات.
- `madar/postgres_storage.py` و`postgres_tenant.py` و`postgres_recovery.py` تمكّن تهيئة 005 والترقية والاستعادة وإعادة الربط. `postgres_read.py` يتأكد من تفعيل RLS الخاص بمستندات الرد قبل استخدام القراءة التجريبية.
- المصدر 0.86.0 تحقق ببصمة `fd14db726ca731c1df5e96218e5f6d4ce7a36f0a9dd6a6af075a66ad3f2c58ab` وفك مستقل. جرد الملفات في `changed-files.txt`.

## ثانيًا — الاختبارات الفعلية

Python 3.12، SQLite 3.53.1، PostgreSQL 17.12 بمجموعتين معزولتين، psycopg 3.2.6 وNode v24.22.3. اتصال loopback SCRAM وبيانات اصطناعية.

| التشغيل | مكتشف | ناجح | فشل أو خطأ | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|
| أساس 0.86.0 | 171 | 170 | 0 | 1 | 0 |
| 0.87.0 كاملًا | 179 | 178 | 0 | 1 | 0 |
| اختبارات الرد النقدي ضمن 0.87.0 | 8 | 8 | 0 | 0 | 0 |

أمر الأساس والإصدار `python -m unittest discover -s tests -v` مع `MADAR_TEST_POSTGRES_DSN` و`MADAR_TEST_POSTGRES_RESTORE_DSN`. الاختبار المركّز يضيف `-p test_postgres_customer_refunds.py`. سجلات `baseline-tests.log` و`release-tests.log` و`focused-tests.log` مرفقة. اختبار Push اختياري ومتخطّى لغياب pywebpush.

| Test ID | النتيجة الفعلية | الدليل |
|---|---|---|
| DB87-T01 | الشركة أ، رد 200 من 600 خفض الخزينة إلى 400 وترك للعميل 400 دائن. الشركة ب، رد 50 من 120 خفض الخزينة إلى 70 وترك 70 دائن. بصمة الحركات والمخزون ثابتة | PASS — `test_refund_reconciles_customer_and_cash_without_inventory_effect` |
| DB87-T02 | رفض قيد رد قُدّم على توفر الرصيد والنقدية رغم أن الإجمالي النهائي ممكن | PASS — `test_refund_posted_before_credit_and_cash_is_rejected` |
| DB87-T03 | رفض مصدر اختلف فيه القيد عن المستند | PASS — `test_journal_mismatch_is_rejected` |
| DB87-T04 | استيرادان متزامنان أعادا تثبيتًا واحدًا وإعادة دون تكرار. تطابق البصمات ووحدات القيد قبل وبعد الرد | PASS — `test_postgresql_matches_before_and_after_balances_and_replays_once` |
| DB87-T05 | اختلاف نصف وحدة صغرى في عرض الاختبار أدى لتراجع كامل وعودة تسلسل التدقيق لحالته الأصلية | PASS — `test_wrong_refund_projection_rolls_back_whole_import` |
| DB87-T06 | ترقية 004 حفظت البيانات والأدوار، وإعادة النسخة المطابقة نجحت، واستيراد لقطة مختلفة رُفض | PASS — `test_upgrade_preserves_existing_004_and_grants_scoped_refund_projection` |
| DB87-T07 | وظيفة RLS على مستوى الشركة ومفتاح العميل المركّب منعوا القراءة والربط العابرين. الكتابة وحقل السبب محميان | PASS — `test_isolates_refunds_and_protects_reasons_and_writes` |
| DB87-T08 | استعادة 005 على مجموعة مستقلة، ثم مطابقة كشف حساب وإجماليات المخزون عبر HTTP لشركتين | PASS — `test_restored_refund_matches_http_statement_and_unchanged_inventory` |

## ثالثًا — حالة المشروع والحدود

P0-DB-005-E **VERIFIED LOCAL** للرد النقدي من الرئيسي. ADR 0010 يحدد حدود هذه الشريحة. التشغيل اليومي على SQLite 47. الاستيراد التجريبي يقبل اللقطة الكاملة المطابقة ضمن العمليات المدعومة. عهدة المندوب والمصروفات وكتابة PostgreSQL الإنتاجية خارج الاختبار.

## رابعًا — التشغيل والتسليم والرجوع

- الحزمة الكاملة `MADAR-AI-OS-0.87.0.zip`، وبصمتها ونتائج فحص الأرشيف في تقرير التسليم الخارجي.
- التشغيل المعتاد `python -m madar.server --database ./madar.sqlite3`. أوامر إعداد 005 والمطابقة والاستيراد في [دليل الرد النقدي](../../POSTGRESQL_CUSTOMER_REFUNDS_PILOT.md).
- أوقف خيار قراءة PostgreSQL للرجوع إلى المسار المعتاد. احتفظ بنسخة 004 قبل الترقية لتستعيدها بصورة معزولة. الاستعادة التجريبية تدعم 003 و004 و005.

## خامسًا — اللي جاي

P0-DB-005-F لترحيل تحصيلات عهدة المندوب وتسليمها للخزينة، ومطابقة أثرهما على حساب العميل والعهدة والخزينة. [خطة التنفيذ](../../NEXT_EXECUTION_PLAN.md)
