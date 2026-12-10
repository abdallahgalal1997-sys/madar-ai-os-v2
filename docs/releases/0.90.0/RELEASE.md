# MADAR AI OS — DEVELOPMENT RELEASE

| السابق | الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.89.0 | 0.90.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-H |

## الإنجاز

- `008_purchase_recognition.sql` يضيف الموردين والاستلامات وفواتير المورد وروابطها. يصبح المخزون المعاد بناؤه شاملًا للاستلام. قيد الفاتورة `PURCHASES_CLEARING / AP` ويظهر مرة واحدة حتى عند تجميع عدة استلامات.
- `postgres_sales_migration.py` يضيف `--purchases` ويطابق كمية الاستلام وقيمته وربطه والفاتورة وقيدها ورصيد المورد. قيمة الاستلام المعلنة مستقلة عن مبلغ الفاتورة المعتمد. يرفض الفحص رابط مورد مختلف أو فاتورة بلا استلامها المرجعي.
- `postgres_storage.py` و`postgres_tenant.py` و`postgres_recovery.py` و`postgres_read.py` تمدد التهيئة والعزل والاستعادة وقراءة المخزون إلى 008. بصمة أصل 0.89.0 المتحقّق منه `dfa1adf338ab03a3fa3212a8cf51feee15d73a7d0c47cd5465aff2a1a99e932a`.

## الاختبارات

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12 في مجموعتين معزولتين، psycopg 3.2.6 وNode v24.22.3. بيانات اصطناعية واتصال loopback SCRAM.

| التشغيل | المكتشف | ناجح | فشل أو خطأ | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|
| أساس 0.89.0 | 195 | 194 | 0 | 1 | 0 |
| 0.90.0 كاملًا | 203 | 202 | 0 | 1 | 0 |
| اختبارات المشتريات | 8 | 8 | 0 | 0 | 0 |

أمر الاختبار `python -m unittest discover -s tests -v` مع إعدادَي PostgreSQL للمصدر والوجهة. للتشغيل المركّز أضف `-p test_postgres_purchases.py`. الاختبار الاختياري VAPID متخطّى لغياب pywebpush. السجلات داخل الحزمة.

| المعرّف | النتيجة | الدليل |
|---|---|---|
| DB90-T01 | الشركة أ استلمت 12 وحدة فانتقل المخزون من 19 إلى 31. فاتورة مجمعة بـ900 لعدد 10 وحدات بتكلفة مسجلة 860، مع وحدتين غير مفوترَتين. الشركة ب اعتمدت فاتورة فردية بـ120. النقدية وحساب العميل مطابقان للمصدر | `test_stock_and_supplier_liability_are_separate_and_unbilled_receipts_stay_open` |
| DB90-T02 | رفض ربط فاتورة باستلام من مورد مختلف أو فصل الاستلام المرجعي عنها | `test_rejects_other_supplier_links_and_missing_anchor` |
| DB90-T03 | رفض اختلاف القيد، ورفض لقطة تحمل دفعات مورد خارج الشريحة | `test_rejects_journal_differences_and_supplier_payments` |
| DB90-T04 | استيرادان متزامنان ثبّتا قيد الفاتورة المجمعة مرة واحدة، والمخزون وحساب المورد مطابقان | `test_concurrent_import_posts_one_invoice_per_group_and_reconciles_stock` |
| DB90-T05 | اختلاف المخزون المعاد بناؤه أدى إلى تراجع كل الصفوف | `test_wrong_reconstructed_stock_rolls_back_import` |
| DB90-T06 | ترقية 007 حفظت البيانات والأدوار ورفضت دمج لقطة مختلفة | `test_007_upgrade_preserves_data_and_grants_and_refuses_merge` |
| DB90-T07 | دور الشركة معزول عن الموردين والاستلامات والروابط للشركة الأخرى، وهو محدود عن الهاتف ورقم الفاتورة والكتابة | `test_company_roles_cannot_access_other_suppliers_or_protected_fields` |
| DB90-T08 | استعادة 008 وإعادة ربط الأدوار، ومطابقة مخزون الويب من PostgreSQL وحساب المورد في التقرير مع كشف SQLite | `test_restored_008_matches_stock_http_and_supplier_accounts` |

## النطاق والرجوع

P0-DB-005-H **VERIFIED LOCAL**. الاستلام المباشر والفاتورة الفردية أو المجمعة ضمن التحقق. المدفوعات ومرتجعات المورد وأوامر الشراء خارج الشريحة. الاستضافة والتشغيل اليومي وشاشة المورد تستخدم SQLite 47. PostgreSQL جزء من تجربة الترحيل ومطابقة المخزون وحساب المورد.

- التشغيل المعتاد `python -m madar.server --database ./madar.sqlite3`. [دليل 008](../../POSTGRESQL_PURCHASES_PILOT.md)
- للرجوع أوقف القراءة التجريبية، أو استعد حزمة 007 إلى مخطط مستقل. [الاستعادة](../../POSTGRESQL_SALES_RECOVERY.md)
- الحزمة `MADAR-AI-OS-0.90.0.zip`. البصمة والتحقق بعد فكها في تقرير التسليم الخارجي.

## اللي جاي

P0-DB-005-I لدفعات المورد من الخزينة ومطابقة أثرها على حساب المورد والنقدية. [الخطة](../../NEXT_EXECUTION_PLAN.md)
