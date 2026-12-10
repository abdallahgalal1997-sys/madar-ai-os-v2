# MADAR AI OS — DEVELOPMENT RELEASE

| الإصدار السابق | الإصدار الحالي | المرحلة | Task ID |
|---|---|---|---|
| 0.85.0 | 0.86.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-005-D |

## أولًا — الإنجاز

- `madar/postgres_migrations/004_sales_returns.sql`: مرتجع مستلم، مرجع طلب مقيد بالشركة، ترتيب وتوقيت محفوظان. يقرأ كشف الحساب قيد المرتجع في حساب العميل، ويزيد المخزون بالكمية الصالحة. تقرير المرتجع يعرض الصالح والتالف والمبلغ والقيد.
- `madar/postgres_sales_migration.py`: خيار `--returns` لفحص المصدر، ورفض تجاوز الكمية أو اختلاف القيد أو مستند خارج الشريحة. يقارن البصمات وتقرير كل شركة داخل معاملة الاستيراد، ويرفض دمج هدف مختلف.
- `madar/postgres_recovery.py` و`postgres_tenant.py`: دعم استعادة 004 وإعادة ربط الأدوار في وجهة جديدة. ترقية 003 تحفظ البيانات والأدوار المربوطة، وقفل مشترك ينظّم الترقية وربط دور جديد. فحص إضافي لـRLS الخاص بالمرتجعات في `madar/postgres_read.py`.
- تحقق أصل 0.85.0 باستخدام SHA-256 `03c0d3bf1db250b7b6a36dc707e81fa73da394ee028c581956630347da9d7bfa` في مجلد مستقل، مع جرد التغييرات في `changed-files.txt`.

## ثانيًا — الاختبارات الفعلية

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12 في مجموعتين معزولتين، psycopg 3.2.6، Node v24.22.3. الاتصال loopback وبيانات شركتين اصطناعيتين.

| التشغيل | المكتشف | الناجح | فشل أو خطأ | متخطّى |
|---|---:|---:|---:|---:|
| 0.85.0 قبل التعديل | 163 | 162 | 0 | 1 |
| 0.86.0 كاملًا | 171 | 170 | 0 | 1 |
| الاختبارات الجديدة ضمن الإجمالي | 8 | 8 | 0 | 0 |

`python -m unittest discover -s tests -v` مع `MADAR_TEST_POSTGRES_DSN` و`MADAR_TEST_POSTGRES_RESTORE_DSN`. الاختبارات المركزة استخدمت `-p test_postgres_sales_returns.py`. سجل الأساس `baseline-tests.log` وسجل الإصدار `release-tests.log` وسجل الاختبارات المركزة `focused-tests.log`. تخطّى اختبار Push لغياب الاعتماد الاختياري pywebpush.

| اختبار | النتيجة الفعلية | الدليل |
|---|---|---|
| DB86-T01 | في الشركة أ مرتجع 1900، منه وحدة صالحة وأخرى تالفة. رصيد العميل −600 والمخزون 19 والحجز 3 والنقدية 600. الشركة ب مرتجع تالف بالكامل، رصيد 0 ومخزون 11 | PASS — `test_source_reconciles_customer_credit_and_only_sellable_stock` |
| DB86-T02 | رفض المعلّق ووجهة عهدة | PASS — `test_pending_return_or_unauthorized_destination_is_outside_slice` |
| DB86-T03 | رفض تجاوز الكمية التراكمية وفرق قيمة القيد | PASS — `test_cumulative_over_return_and_journal_mismatch_are_blocked` |
| DB86-T04 | استيرادان متزامنان أدّيا إلى تثبيت واحد وإعادة مطابقة واحدة، وتطابقت البصمات والقيد والحركة | PASS — `test_real_import_concurrency_and_replay_preserve_history` |
| DB86-T05 | حفظ بيانات وأدوار 003 بعد الترقية، بما فيها ربط دور تزامن مع تشغيلها. رفض إضافة لقطة مختلفة فوق الوجهة | PASS — `test_upgrade_preserves_existing_003_rows_and_role_grants_without_merge` |
| DB86-T06 | تغيير نتيجة عرض التالف أدى إلى تراجع كل الصفوف، مع بقاء معرف التدقيق | PASS — `test_verification_failure_rolls_back_every_imported_row` |
| DB86-T07 | دور الشركة شاهد مستنداته فقط. رُفض تعديل المستندات، ورفض قيد FK مرجع طلب من شركة أخرى حتى عند استخدام المسؤول | PASS — `test_postgresql_role_cannot_read_or_change_other_company_returns` |
| DB86-T08 | استعادة 004 وإعادة ربط الأدوار ثم قراءة كشف الحساب والإجماليات من HTTP، وأظهر كل كشف مرتجعه مرة واحدة | PASS — `test_restored_004_matches_existing_http_customer_and_inventory_contract` |

## ثالثًا — القرار والحدود

P0-DB-005-D **VERIFIED LOCAL** للمرتجع المستلم من الرئيسي. SQLite 47 هو التشغيل اليومي. تظل الحالات غير المستلمة والعهدة والرد النقدي والمشتريات خارج شريحة PostgreSQL الحالية. التحقق تم على بيانات اصطناعية، والترحيل الإنتاجي واستبدال محرك الكتابة غير معتمدين.

## رابعًا — التشغيل والتسليم والرجوع

- الحزمة الكاملة `MADAR-AI-OS-0.86.0.zip`. البصمة وتحقق تشغيل النسخة المستخرجة في تقرير التسليم الخارجي.
- للتشغيل المعتاد `python -m madar.server --database ./madar.sqlite3`. لقراءة واستيراد الشريحة بشكل اختياري، راجع [دليل 004](../../POSTGRESQL_SALES_RETURNS_PILOT.md) و[دليل الاستعادة](../../POSTGRESQL_SALES_RECOVERY.md).
- للرجوع أوقف تهيئة القراءة التجريبية وارجع إلى SQLite. احتفظ بحزمة 003 قبل ترقية PostgreSQL لاستعادتها إلى وجهة مستقلة عند الحاجة.

## خامسًا — التالي

P0-DB-005-E يضيف رد رصيد العميل نقدًا من الخزينة إلى شريحة PostgreSQL. يطابق حساب العميل والخزينة والمستند، ويختبر عدم ظهور حركة مخزون إضافية وإعادة الاستيراد الآمنة. راجع [خطة التنفيذ](../../NEXT_EXECUTION_PLAN.md).
