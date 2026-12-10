# MADAR AI OS — DEVELOPMENT RELEASE

| السابق | الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.93.0 | 0.94.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-L |

## ما تم تنفيذه

- يضيف `madar/postgres_migrations/012_purchase_orders.sql` الأوامر المنفردة والمستندات المجمعة وبنودها وروابطها بالاستلامات. يحفظ المورد والصنف والمواعيد ومراجعاتها وأسباب الإلغاء. تحسب عروض PostgreSQL الكمية والحالة.
- تستخدم `madar/postgres_purchase_orders.py` قواعد العمل في SQLite للتحقق من حالات المصدر، وتقارن نتائج عروض PostgreSQL. يرفض الفحص روابط المورد أو الصنف الخاطئة، وتجاوز الكمية، والاستلام خارج تواريخ الأمر، واختلاف بنود المستند.
- يضيف `madar/postgres_sales_migration.py` خيار `--purchase-orders` ويضم مطابقة أوامر الشراء إلى التحقق المالي والمخزني السابق قبل تثبيت الاستيراد.
- تربط `madar/postgres_storage.py` التهيئة 012، ويضيف `madar/postgres_tenant.py` أدوار القراءة المعزولة، وتدعم `madar/postgres_recovery.py` النسخ والاستعادة لمخطط 012.
- بصمة حزمة الأصل 0.93.0 هي `2e40cc58c58dfccfe57ba5d25cc495bdd2994d69029db6a21abaf3a355b2995a`.

## الاختبارات الفعلية

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12 في مجموعتين معزولتين، psycopg 3.2.6 وNode v24.22.3. اللقطات اصطناعية لشركتين.

| التشغيل | مكتشف | ناجح | فشل أو خطأ | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|
| أساس 0.93.0 | 227 | 226 | 0 | 1 | 0 |
| 0.94.0 كاملًا | 236 | 235 | 0 | 1 | 0 |
| اختبارات أوامر الشراء | 9 | 9 | 0 | 0 | 0 |

الأمر الفعلي `python -m unittest discover -s tests -v` مع اتصالَي PostgreSQL. للاختبارات المركزة أضف `-p test_postgres_purchase_orders.py`. اختبار الإرسال Push متخطّى لغياب حزم الإرسال الاختيارية. [الأساس](baseline-tests.log) · [الاختبارات المركزة](focused-tests.log) · [النتيجة الكاملة](release-tests.log)

| الاختبار | معيار القبول والنتيجة | الدليل |
|---|---|---|
| DB94-T01 | بند من 10 وحدات استلم 4 وبقي 6 عند الإلغاء. بند ثان اكتمل بـ5. ثبتت روابط الفاتورة المجمعة للـ9 وحدات، وترتيب البنود والجدولة والمخزون وحساب المورد. بقي أمر الشركة الثانية مفتوحًا بعد استلام 2 من 5 | `test_grouped_and_standalone_orders_match_stock_invoice_and_schedule` |
| DB94-T02 | رفض نطاق 011 للأوامر الجديدة ورفض ربط استلام بأمر صنف مختلف | `test_rejects_out_of_scope_orders_and_wrong_receipt_product` |
| DB94-T03 | رفض الكمية الزائدة وتسلسل بنود المستند غير الصحيح | `test_rejects_received_above_order_and_invalid_group_numbering` |
| DB94-T04 | رفض استلام بتاريخ بعد الإلغاء | `test_rejects_receipt_after_cancellation` |
| DB94-T05 | الاستيراد المتزامن يعيد `imported` و`already_imported` مع تطابق الصفوف ومؤشرات الشركتين | `test_concurrent_import_reconciles_each_order_once` |
| DB94-T06 | فرق متعمّد في الكمية المتبقية يؤدي إلى التراجع عن جميع الصفوف | `test_order_projection_difference_rolls_back_all_rows` |
| DB94-T07 | الترقية من 011 تحفظ الصفوف والأدوار وترفض دمج لقطة أخرى | `test_upgrade_from_011_preserves_rows_and_grants_and_refuses_merge` |
| DB94-T08 | يرى كل دور أوامر ومستندات واستلامات شركته فقط. لم يحصل على صلاحية الكتابة أو قراءة أسباب الإلغاء وملاحظات المستند | `test_roles_isolate_orders_grouped_documents_and_links` |
| DB94-T09 | استعادة 012 في مجموعة مستقلة، ومطابقة حالات الشراء مع واجهة SQLite، ومطابقة المخزون عبر قراءة HTTP من PostgreSQL | `test_restored_012_aligns_with_purchase_workspace_and_stock_http` |

## المعمارية وحالة المشروع

P0-DB-005-L متحقق محليًا على بيانات اصطناعية. اختير ترحيل المستند المجمع مع أوامر الشراء للحفاظ على تسلسل البنود والجدولة. تدعم RLS قراءة الشريحة بحدود الشركة. يخضع الترحيل الإنتاجي الكامل لبوابة القبول في Phase 01. التشغيل المعتاد وإدارة مستندات الشراء على SQLite 47.

## التشغيل والترقية والرجوع

اتبع [README](../../../README.md) للتشغيل المستقل. جرّب الترقية عبر [دليل شريحة 012](../../POSTGRESQL_PURCHASE_ORDERS_PILOT.md). عند الرجوع استخدم 0.93.0 مع SQLite 47 أو استعد حزمة PostgreSQL 011 في مخطط مستقل. بصمة حزمة التسليم ونتيجة التشغيل بعد الفك في التقرير الخارجي.

## اللي جاي

P0-DB-005-M لترحيل مستندات الجرد ومراجعاتها وتسوية الفروق في المخزن الرئيسي. معيار القبول مطابقة الجرد والرصيد والحجز قبل وبعد التسوية مع العزل والتكرار والتراجع والاستعادة. [الخطة](../../NEXT_EXECUTION_PLAN.md)
