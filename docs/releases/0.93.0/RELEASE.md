# MADAR AI OS — DEVELOPMENT RELEASE

| السابق | الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.92.0 | 0.93.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-K |

## ما تم تنفيذه

- يضيف `madar/postgres_migrations/011_supplier_refunds.sql` مستند رد المورد وقيد CASH/AP. تعيد `sales_supplier_cash_check` بناء الخزينة وحساب المورد لكل دفعة ورد وفق ترتيب اليومية.
- يضيف `madar/postgres_sales_migration.py` خيار `--supplier-refunds`. تتحقق `_source_supplier_cash` من وجود الرصيد الدائن وقت الرد وحدود المبلغ، وتطابق `_target_supplier_cash` المستند والقيد والخزينة وحساب المورد قبل وبعد الرد.
- يتولى `madar/postgres_storage.py` ترقية المخطط إلى 011، ويضبط `madar/postgres_tenant.py` الوصول المقيد بالشركة. تدعم `madar/postgres_recovery.py` نسخ مخطط 011 واستعادته. يتحقق اختبار HTTP من مخزون 011 ويقارن رصيد المورد بكشف SQLite.
- بصمة أصل 0.92.0 المتحقق منه `c9be3859bde149136c118b74a791ccc78e6e2ab9e100041da8c8f5b8b3aeb8dc`.

## الاختبارات الفعلية

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12 في مجموعتين معزولتين، psycopg 3.2.6 وNode v24.22.3.

| التشغيل | مكتشف | ناجح | فشل أو خطأ | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|
| أساس 0.92.0 | 219 | 218 | 0 | 1 | 0 |
| 0.93.0 كاملًا | 227 | 226 | 0 | 1 | 0 |
| اختبارات الرد الجديدة | 8 | 8 | 0 | 0 | 0 |

`python -m unittest discover -s tests -v` مع اتصالَي PostgreSQL معزولين. للاختبارات المركزة أضف `-p test_postgres_supplier_refunds.py`. اختبار Push اختياري ومتخطّى لغياب حزم الإرسال الاختيارية. [سجل الأساس](baseline-tests.log) · [سجل الاختبارات المركزة](focused-tests.log) · [سجل الإصدار](release-tests.log)

| الاختبار | معيار القبول والنتيجة | الدليل |
|---|---|---|
| DB93-T01 | رد 50 من رصيد دائن 70 يترك 20 دائنًا، والنقدية 190 ← 240 بلا حركة مخزون وقت الرد. الشركة الثانية تستنفد كامل رصيدها الدائن برد 20 | `test_refund_increases_cash_and_reduces_credit_without_stock_movement` |
| DB93-T02 | رفض تقديم قيد الرد إلى وقت سابق لوجود الرصيد الدائن | `test_rejects_refund_without_credit_at_posting` |
| DB93-T03 | رفض مستند الرد ضمن 010 ورفض عدم تطابق قيمة المستند والقيد ضمن 011 | `test_refund_requires_explicit_scope_and_matching_journal_amount` |
| DB93-T04 | استيرادان متزامنان لنفس اللقطة يحفظان القيد والمستند مرة واحدة ويتطابق تقرير المصدر والهدف | `test_concurrent_import_reconciles_both_refunds_once` |
| DB93-T05 | فرق مصطنع في إعادة بناء نقدية الرد يؤدي إلى التراجع الكامل | `test_supplier_refund_projection_error_rolls_back_whole_import` |
| DB93-T06 | الترقية 010 إلى 011 تحفظ البيانات والأدوار وتمنع دمج لقطة مختلفة | `test_010_upgrade_preserves_bound_roles_and_refuses_merge` |
| DB93-T07 | دور الشركة يرى ردودها فقط، ولا يستطيع قراءة الملاحظات أو الكتابة | `test_supplier_refund_roles_are_company_scoped_and_cannot_write` |
| DB93-T08 | استعادة 011 وإعادة ربط الأدوار ومطابقة المخزون عبر HTTP وحساب المورد مع كشف SQLite | `test_restored_011_matches_supplier_statement_and_inventory` |

## المعمارية وحالة المشروع

P0-DB-005-K متحقق محليًا على بيانات اصطناعية. حدود المعاملة تشمل مطابقة المستندات والنقدية وحساب المورد والمخزون قبل تثبيت الاستيراد. التشغيل اليومي وشاشة كشف المورد يعملان على SQLite 47. اعتماد الترحيل الإنتاجي خارج الاختبار المحلي، وبوابة Phase 01 لا تزال مفتوحة.

## التشغيل والترقية والرجوع

لتشغيل SQLite اتبع [README](../../../README.md). للترقية التجريبية راجع [دليل شريحة 011](../../POSTGRESQL_SUPPLIER_REFUNDS_PILOT.md). يمكن الرجوع إلى حزمة 0.92.0 مع نسخة SQLite 47، أو تعطيل إعداد القراءة التجريبية، أو استعادة حزمة PostgreSQL 010 في مخطط مستقل. بصمة ZIP والتحقق بعد فك الضغط في تقرير التسليم الخارجي.

## اللي جاي

P0-DB-005-L لترحيل أوامر الشراء وربط الاستلامات الجزئية. يتحقق قبولها بمطابقة الكميات والحالات وحساب المورد والمخزون للشركتين، بالإضافة إلى الإعادة والعزل والتراجع والاستعادة. [خطة التنفيذ](../../NEXT_EXECUTION_PLAN.md)
