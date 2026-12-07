# MADAR AI OS — DEVELOPMENT RELEASE

| السابق | الحالي | المرحلة | المهمة |
|---|---|---|---|
| 0.87.0 | 0.88.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-F |

## الإنجاز

- `006_cash_custody.sql` يضيف مستند تسليم العهدة وحالاته، وقيد التحويل الداخلي، وعرض مطابقة أرصدة العهدة والمعلّق. يفرض ارتباط المندوب والمراجع بشركتهما وعزل صفوف التسليم.
- `postgres_sales_migration.py` يضيف `--custody` ويقارن قيود التحصيل والتسليم، ويسجل المعلق والمرفوض، ويمنع اعتماد ترتيب تاريخي يصرف من العهدة قبل توفر الرصيد. كشف حساب العميل يحتفظ بالتحصيل مرة واحدة.
- `postgres_storage.py` و`postgres_tenant.py` و`postgres_recovery.py` و`postgres_read.py` تمدد التهيئة والعزل والاستعادة واختبار القراءة إلى 006. تحققت من SHA-256 لأصل 0.87.0 `79fc0ed33c35c8ce33f2d46f311571df64b9cc59d27dd2f34cef50eac0cc45b5`. فرق الملفات في `changed-files.txt`.

## الاختبارات

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12 في مجموعتين معزولتين، psycopg 3.2.6 وNode v24.22.3. الاختبارات ببيانات اصطناعية واتصال محلي SCRAM.

| التشغيل | المكتشف | الناجح | الفاشل أو الخطأ | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|
| أساس 0.87.0 | 179 | 178 | 0 | 1 | 0 |
| 0.88.0 كاملًا | 187 | 186 | 0 | 1 | 0 |
| اختبارات العهدة الجديدة | 8 | 8 | 0 | 0 | 0 |

`python -m unittest discover -s tests -v` مع إعدادَي PostgreSQL للمصدر والوجهة. الأمر المركّز يضيف `-p test_postgres_cash_custody.py`. السجلات في هذا المجلد. اختبار VAPID متخطّى لغياب pywebpush.

| المعرّف | النتيجة الفعلية | الدليل |
|---|---|---|
| DB88-T01 | المندوب أ حصّل 300 وسلّم 200، فتبقى 100 بعهدته منها 25 معلّقة، والخزينة زادت من 400 إلى 600. في الشركة ب حصّل 90 وسلّم 40، فتُرك 50 منها 10 معلّقة. كشف العميل والمخزون ثابتان عند التسليم | `test_custody_delivery_never_changes_customer_or_stock` |
| DB88-T02 | رفض تسليم قبل توفر النقدية ورفض مبلغ معلق يفوق العهدة | `test_premature_handover_and_excess_pending_are_rejected` |
| DB88-T03 | رفض مراجع من شركة ثانية ورفض القيد المخالف للمستند | `test_cross_company_review_and_incorrect_posting_are_rejected` |
| DB88-T04 | استيرادان متزامنان نفذا الترحيل مرة واحدة. التحصيل يظهر في كشف العميل وقيد التسليم يخص الخزينة والعهدة | `test_concurrent_import_posts_one_custody_transfer_and_one_customer_receipt` |
| DB88-T05 | تراجع كامل عند اختلاف رصيد عرض العهدة | `test_wrong_position_rolls_back_all_inserted_rows` |
| DB88-T06 | حفظ الأدوار والبيانات بعد ترقية 005، ورفض دمج اللقطة المختلفة | `test_005_upgrade_preserves_data_and_roles_and_refuses_merge` |
| DB88-T07 | رفض دور الشركة قراءة عهدة غيرها أو تعديلها | `test_company_roles_cannot_read_or_write_other_company_custody` |
| DB88-T08 | استعادة 006 ومطابقة كشف حساب العميل الفعلي عبر HTTP مع رفض طلب من شركة أخرى | `test_restored_006_serves_one_receipt_and_no_handover_in_customer_statement` |

## الحدود والتشغيل والرجوع

P0-DB-005-F **VERIFIED LOCAL**. الكتابة اليومية وشاشة الخزينة على SQLite 47. PostgreSQL هنا لاستيراد لقطة مطابقة وقراءة تجريبية لكشف الحساب، مع اختبار أرصدة العهدة والخزينة في تقارير الترحيل. استضافة الإنتاج وترحيل المصروفات والمشتريات خارج الإثبات الحالي.

- التشغيل المعتاد `python -m madar.server --database ./madar.sqlite3`. [دليل 006](../../POSTGRESQL_CASH_CUSTODY_PILOT.md)
- للرجوع أوقف خيار القراءة التجريبية. استعد حزمة 005 إلى مخطط اختبار منفصل إذا لزم. [دليل الاستعادة](../../POSTGRESQL_SALES_RECOVERY.md)
- الحزمة `MADAR-AI-OS-0.88.0.zip`، والبصمة ونتيجة التشغيل بعد فكها في تقرير التسليم الخارجي.

## اللي جاي

P0-DB-005-G لترحيل مصروفات الخزينة والعهدة، ومطابقة قيد المصروف ورصيد مصدره. [خطة التنفيذ](../../NEXT_EXECUTION_PLAN.md)
