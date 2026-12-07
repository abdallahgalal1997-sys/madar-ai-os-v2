# MADAR AI OS — DEVELOPMENT RELEASE

| الإصدار السابق | الإصدار الحالي | المرحلة | Task ID |
|---|---|---|---|
| 0.84.0 | 0.85.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-006-B |

## أولًا — ما تم تنفيذه فعليًا

- `madar/server.py`، `Handler.read_api` و`make_server`: خيار محلي لاستخدام PostgreSQL في كشف العميل وإجماليات المخزون. تتم المصادقة والعضوية وتفويض العميل والموقع قبل الوصول إلى قاعدة البيانات التجريبية.
- `madar/postgres_read.py`، `SalesReadPilot`: خريطة شركة–دور بخادم الويب، معاملة قراءة وRLS، وحساب الحركة والأرصدة من `sales_account_entries`، والمخزون الكلي من `products` و`sales_stock_check`. يتم قبول النتيجة بعد مطابقتها مع SQLite لنفس الطلب.
- نطاق المخزون مثبت على الكلي الحالي، بما فيه المحجوز والمتاح. تاريخ الحركات والعهدة والمواقع والكتابة تبقى على SQLite. يحافظ كشف الحساب على القيم الصحيحة والتمثيل النصي التاريخي لنفس اللحظة.
- بصمة أصل 0.84.0 المتحقق منه `c9aa6bf288b6073f8fc59bdcfa675b4690ad81f4e94e4db9bcf6d8fd98a528c5`. راجعت السورس والماستر والخارطة وخطة الاستمرار، وفُصل الأصل عن النسخة المعدلة. قائمة التغييرات في `changed-files.txt`.

## ثانيًا — الاختبارات الفعلية

Python 3.12.16، SQLite 3.53.1، psycopg 3.2.6، PostgreSQL 17.12 معزول في مجموعتين واتصال loopback SCRAM، وNode v24.22.3. المخططات تُستعاد في مجموعة جديدة قبل تمرير طلبات HTTP الفعلية. بيانات اصطناعية.

| التشغيل | مكتشف وبدأ | ناجح | فاشل | أخطاء | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|---:|
| أساس 0.84.0 قبل التعديل | 154 | 153 | 0 | 0 | 1 | 0 |
| 0.85.0 كاملًا | 163 | 162 | 0 | 0 | 1 | 0 |
| اختبارات HTTP الجديدة ضمن الإجمالي | 9 | 9 | 0 | 0 | 0 | 0 |

الأمر `python -m unittest discover -s tests -v` مع `MADAR_TEST_POSTGRES_DSN` و`MADAR_TEST_POSTGRES_RESTORE_DSN`. الاختبار المركّز يضيف `-p test_postgres_http_read.py`. سجلَا `baseline-tests.log` و`release-tests.log` ونتائج `focused-tests.log` ضمن الحزمة. تخطّى الاختبار VAPID لغياب pywebpush. الاختبارات الحالية لا تغطي HTTP إنتاجي أو عمليات PostgreSQL خارج الشريحة أو Android أو PITR.

| Test ID | بيانات الاختبار | المتوقع والفعلي | الدليل |
|---|---|---|---|
| DB85-T01 | شركتان ومالك ومحاسب وحركة كاملة ومفلترة | كشف متطابق مع الأصل، 1900 مدين و600 دائن ورصيد 1300. الفترة لها رصيد أول −600، والمخزون 18 والمحجوز 3 والمتاح 15 | PASS — `test_full_period_and_inventory_match_default_http_responses` |
| DB85-T02 | محاسب عضو في شركتين وطلبان بمعرّفات متقاطعة | جلسة واحدة تصل للأولى ثم الثانية ثم الأولى بأرصدة 1300 و300 و1300. الطلبان المتقاطعان 404 | PASS — `test_one_cookie_switches_between_companies_without_data_leak` |
| DB85-T03 | مندوب مكلّف ومندوب آخر | كشف العميل للمكلّف فقط. الإجمالي محجوب من المندوب، ويقرأ موقع عهدته فقط | PASS — `test_rep_sees_assigned_customer_and_own_location_only` |
| DB85-T04 | دور شركة خاطئ ومسؤول PostgreSQL ووجهة مفقودة | 503 للطلب المصرّح بالتجربة، و401/404/400 للجلسة المفقودة والنطاق والخطأ في المرشّح قبل الاتصال. الشركة غير المفعلة تبقى على SQLite | PASS — `test_wrong_login_and_missing_database_fail_only_after_sqlite_authorization` |
| DB85-T05 | تغيير قيد ومخزون في PostgreSQL بعد الاستعادة | 503 دون أرقام. تعطيل التجربة يعيد الرصيد والمخزون الأصليين | PASS — `test_finance_or_stock_differences_return_no_pilot_numbers` |
| DB85-T06 | سند تحصيل HTTP أثناء وضع التجربة | سُجّل التحصيل على SQLite، رصيد 1200، PostgreSQL بقي على إيصال واحد، والقراءة التجريبية القديمة أعادت 503 | PASS — `test_existing_receipt_write_stays_on_sqlite_and_stale_read_is_rejected` |
| DB85-T07 | عنوان استماع عام أو أصل خارجي | رفض تهيئة وضع التجربة المحلي | PASS — `test_configured_pilot_refuses_non_loopback_or_public_origin` |
| DB85-T08 | إيصال بتاريخ offset تاريخي قبل منتصف ليل القاهرة | كشف كامل مطابق. كشف فترة مختلف رُفض بـ503 مع استمرار نتيجة SQLite القديمة في الوضع العادي | PASS — `test_legacy_offset_near_cairo_midnight_keeps_default_and_rejects_filtered_mismatch` |
| DB85-T09 | إيقاف RLS لدفتر اليومية في الوجهة الاصطناعية | 503 بلا كشف مالي | PASS — `test_disabled_database_row_security_blocks_pilot` |

## ثالثًا — القرار المعماري وحالة المشروع

ADR 0008 يبقي قرار التفويض والكتابة في المسار المعتاد ويعزل التجربة خلف خيار محلي. P0-DB-006-B **VERIFIED LOCAL** للعقد الموضح. يبقى 006 الشامل **PARTIAL**. قرارات تنسيقات التواريخ القديمة والتبديل الكامل لمسارات المخزون والمالية خارج هذا الإصدار.

## رابعًا — التسليم والتشغيل والترقية والرجوع

- الحزمة الكاملة `MADAR-AI-OS-0.85.0.zip`. تقرير التسليم الخارجي يتضمن بصمتها وتشغيل النسخة المستخرجة.
- التشغيل المعتاد `python -m madar.server --database ./madar.sqlite3`. الترقية من 0.84.0 على نسخة اختبار احتياطية من SQLite. لم تتغير ترحيلات SQLite 47 أو PostgreSQL 003.
- خيار `--postgres-read-pilot-config /private/madar-pg-read.json` متاح وفق [دليل HTTP](../../POSTGRESQL_HTTP_READ_PILOT.md). أوقفه للرجوع الفوري إلى مسارات SQLite. راجع [الاستضافة المستقلة](../../SELF_HOSTING.md) للتشغيل المعتاد.

## خامسًا — اللي جاي

P0-DB-005-D: إضافة مرتجع البيع المستلم من الرئيسي إلى الشريحة التجريبية. يقارن القيود وأرصدة العملاء وكميات الصالح والتالف ويثبت رفض الفروق وإعادة الاستيراد الآمنة والعزل. [خطة التنفيذ](../../NEXT_EXECUTION_PLAN.md)
