# MADAR AI OS — DEVELOPMENT RELEASE

| السابق | الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.88.0 | 0.89.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-G |

## الإنجاز

- `007_expenses.sql` يضيف شجرة فئات المصروفات ومستنداتها والحالات والقيود والعزل، ويحسب العهدة بعد الصرف والحجز المشترك للمصروفات والتسليمات.
- `postgres_sales_migration.py` يضيف خيار `--expenses` ويطابق حالة كل مصروف وقيده ومصدره، ويرفض الصرف قبل توفر الرصيد أو عند اختلاف القيد أو تداخل الشركات. يضبط الفحص الجاف علاقات شجرة الفئات قبل بدء الاستيراد.
- `postgres_storage.py` و`postgres_tenant.py` و`postgres_recovery.py` و`postgres_read.py` تمدد التهيئة والعزل والاستعادة واختبار كشف العميل إلى 007.
- بصمة أصل 0.88.0 المتحقّق منه `8292cd14d9be948b464b33dab5537828057c20b6a2c73e68f56d93ada2086205`. فرق الملفات في `changed-files.txt`.

## الاختبارات

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12 في مجموعتين معزولتين، psycopg 3.2.6 وNode v24.22.3. الاختبارات اعتمدت بيانات اصطناعية واتصالًا محليًا.

| التشغيل | المكتشف | ناجح | فشل أو خطأ | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|
| أساس 0.88.0 | 187 | 186 | 0 | 1 | 0 |
| 0.89.0 كاملًا | 195 | 194 | 0 | 1 | 0 |
| اختبارات المصروفات | 8 | 8 | 0 | 0 | 0 |

أمر التحقق `python -m unittest discover -s tests -v` مع إعدادَي PostgreSQL للمصدر والوجهة. للتشغيل المركّز `-p test_postgres_expenses.py`. السجلات داخل الحزمة. اختبار VAPID اختياري ومتخطّى لغياب pywebpush.

| الاختبار | النتيجة | الدليل |
|---|---|---|
| DB89-T01 | أ خزينتها من 600 إلى 530 وعهدة المندوب من 100 إلى 70، والمحجوز 37 (تسليم 25 ومصروف 12). ب خزينتها 90 وعهدتها 35 والحجز 15. المخزون وكشف العميل كما كانا | `test_cash_and_custody_expenses_respect_all_statuses` |
| DB89-T02 | رفض مصروف سيولته لم تتوفر وقت القيد في أي من المصدرين | `test_rejects_expenses_before_available_cash_or_custody` |
| DB89-T03 | رفض دورة في فئات المصروف ورفض مجموع المعلّقات فوق العهدة | `test_rejects_category_cycles_and_combined_pending_overcommit` |
| DB89-T04 | استيرادان متزامنان أتما التثبيت مرة واحدة. استيراد الفئة الفرعية قبل الأب حافظ على المرجع | `test_concurrent_import_reconciles_expenses_and_child_before_parent` |
| DB89-T05 | اختلاف عرض العهدة أدى إلى تراجع كل الصفوف | `test_wrong_custody_projection_rolls_back_import` |
| DB89-T06 | ترقية 006 حفظت البيانات والأدوار، ورفضت دمج اللقطة المختلفة | `test_006_upgrade_preserves_data_and_grants_and_refuses_merge` |
| DB89-T07 | دور الشركة لا يرى مصروف شركة أخرى، ولا يقرأ الملاحظة الخاصة أو يكتب قيمة المصروف | `test_company_roles_cannot_access_other_expenses_or_protected_notes` |
| DB89-T08 | استعادة 007 وإعادة تفعيل الأدوار، ثم تطابق كشف العميل عبر HTTP | `test_restored_007_matches_http_statement_without_expenses` |

## نطاق الإصدار والتشغيل

P0-DB-005-G **VERIFIED LOCAL**. المصروفات المُرحّلة في نطاق الخزينة الرئيسية وعهدة المندوب. الكتابة اليومية وشاشة المصروفات على SQLite 47. الاستيراد التجريبي يقبل لقطة مطابقة وينقل الملاحظات دون منح دور القراءة الوصول إليها. لا يشمل التحقق ترحيل بيانات الإنتاج.

- التشغيل المعتاد `python -m madar.server --database ./madar.sqlite3`. [دليل 007](../../POSTGRESQL_EXPENSES_PILOT.md)
- للرجوع أوقف القراءة التجريبية، أو استعد نسخة 006 السابقة في مخطط مستقل. [الاستعادة](../../POSTGRESQL_SALES_RECOVERY.md)
- الحزمة `MADAR-AI-OS-0.89.0.zip` وبصمتها في تقرير التسليم الخارجي.

## اللي جاي

P0-DB-005-H يضيف استلام المشتريات وإثبات فاتورة المورد، ومطابقة الكميات والقيد وحساب المورد. [الخطة](../../NEXT_EXECUTION_PLAN.md)
