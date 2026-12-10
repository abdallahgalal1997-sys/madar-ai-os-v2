# MADAR AI OS — DEVELOPMENT RELEASE

| السابق | الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.90.0 | 0.91.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-I |

## ما تم تنفيذه

- `009_supplier_payments.sql` يضيف مستند دفع المورد من الخزينة الرئيسية وقيد AP/CASH. عرض PostgreSQL يقارن الرصيدين قبل وبعد الدفع بترتيب اليومية.
- `postgres_sales_migration.py` يضيف خيار `--supplier-payments` ويحفظ بصمة الدفعة ووقتها ومرجع حساب المورد. يرفض الدفع قبل وجود الاستحقاق أو عند عدم كفاية النقد، ويطابق المستند والقيد والرصيد في المعاملة نفسها.
- `postgres_storage.py` و`postgres_tenant.py` و`postgres_recovery.py` و`postgres_read.py` تمدد التهيئة والعزل والاستعادة والقراءة التجريبية إلى 009. السبب أو الملاحظة خارج صلاحيات دور القراءة.
- الأصل 0.90.0 بصمته `bbb1cba74b75923713bf9d4c1827522f509e5d4d02897147f29f23fd925987af` وتحققنا من سلامته قبل التعديل.

## الاختبارات

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12 في مجموعتين معزولتين، psycopg 3.2.6 وNode v24.22.3. العينات اصطناعية والاتصال محلي.

| التشغيل | المكتشف | ناجح | فشل أو خطأ | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|
| أساس 0.90.0 | 203 | 202 | 0 | 1 | 0 |
| 0.91.0 كاملًا | 211 | 210 | 0 | 1 | 0 |
| اختبارات دفعات المورد | 8 | 8 | 0 | 0 | 0 |

الأوامر `python -m unittest discover -s tests -v` و`python -m unittest discover -s tests -p test_postgres_supplier_payments.py -v` مع تعيين مصدر ووجهة PostgreSQL. اختبار VAPID متخطّى بسبب الاعتماد الاختياري pywebpush. السجلات مرفقة.

| المعرّف | النتيجة | الدليل |
|---|---|---|
| DB91-T01 | دفعات الشركة أ بإجمالي 300 خفضت مستحق المورد من 900 إلى 600 والخزينة من 530 إلى 230. دفعة ب خفضت المستحق من 120 إلى 50 والنقد من 90 إلى 20. بقي المخزون وكشف العميل والعهدة كما كانوا | `test_supplier_liability_and_cash_fall_without_stock_movement` |
| DB91-T02 | رفض الدفع قبل إثبات الفاتورة أو فوق المستحق | `test_rejects_payment_before_recognition_and_over_liability` |
| DB91-T03 | رفض دفع يفوق النقدية وقت القيد ورفض اختلاف القيد عن مستند الدفع | `test_rejects_insufficient_historical_cash_and_wrong_journal_amount` |
| DB91-T04 | الاستيراد المتزامن نفّذ كل دفعة مرة واحدة، وظهر القيد AP/CASH دون حركة في كشف العميل | `test_concurrent_import_preserves_payments_and_payable_balances` |
| DB91-T05 | اختلاف رصيد النقدية التاريخي تسبب في التراجع عن جميع الصفوف | `test_wrong_historical_cash_projection_rolls_back_every_row` |
| DB91-T06 | حفظ الترقية من 008 البيانات والأدوار، ورفضت دمج لقطة مختلفة | `test_008_upgrade_preserves_existing_data_and_grants_without_merge` |
| DB91-T07 | منع قراءة دفعات شركة أخرى أو الكتابة فيها، ومنع قراءة الملاحظات والربط بمورد خارج الشركة | `test_company_roles_cannot_access_other_payments_or_private_notes` |
| DB91-T08 | استعادة 009 وإعادة ربط الأدوار، وتطابق المخزون المستعاد مع قراءة HTTP وحساب المورد مع كشف SQLite | `test_restored_009_matches_supplier_statement_and_unchanged_stock` |

## التشغيل والحدود

P0-DB-005-I متحقق محليًا. التشغيل المعتاد `python -m madar.server --database ./madar.sqlite3`. يبقى كشف المورد التشغيلي وكتابة العمليات على SQLite 47. PostgreSQL يعمل كجزء من تجربة ترحيل ومطابقة. شريحة 009 تستبعد مرتجعات المورد وردوده النقدية. [دليل التهيئة والرجوع](../../POSTGRESQL_SUPPLIER_PAYMENTS_PILOT.md)

## متابعة التنفيذ

P0-DB-005-J يراجع مرتجعات المورد قبل الفوترة وبعدها، ومطابقة الكمية وقيد المورد، مع بقاء رد المورد النقدي خارج الشريحة القادمة. [الخطة](../../NEXT_EXECUTION_PLAN.md)
