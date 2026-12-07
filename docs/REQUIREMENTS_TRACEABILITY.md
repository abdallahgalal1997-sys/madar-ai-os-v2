# تتبّع المتطلبات

مصادر التخطيط: بروتوكول V3.0، `MADAR_AI_OS_MASTER_PROMPT_V1.md`، خارطة تطوير مدار v2.0، وتقرير 0.77.0. المرحلة Phase 01 والأولوية P0 لكل الصفوف.

| المعرّف | مصدر المتطلب | الاعتماديات | السورس والاختبارات | الحالة | الدليل والإصدار |
|---|---|---|---|---|---|
| P0-DB-001 | V3.0 §08 وخارطة v2.0 | حزمة 0.77.0 سليمة | `core.py`، `server.py`، `operations.py`، العمال و47 ملف SQL | VERIFIED LOCAL | `SQLITE_DEPENDENCY_AUDIT.md`، خط أساس 104 اختبارات، 0.78.0 |
| P0-DB-002 | V3.0 §08 وADR 0001 | 001 | `madar/storage.py` مسارات النواة وHTTP والنسخ. `tests/test_storage.py` | VERIFIED LOCAL | DB78-T01/T02/T03، وفحوص الاستضافة والنسخ والترقية، 0.78.0 |
| P0-DB-003 | V3.0 §08 و§09 | 002 | `core.command` و`server.Handler.handle_request`. اختبار `test_storage_rolls_back_finance_and_stock_when_command_record_fails` | VERIFIED LOCAL | DB78-T04: تراجع 9 أوامر وإعادة المحاولة بدون تكرار. suite يحتوي كذلك على التزامن والعزل والمطابقة، 0.78.0 |
| P0-DB-004 | V3.0 §08 | 002 + خادم ومشغّل | `madar/postgres_storage.py`، عقد الأوامر والتدقيق | PARTIAL | شريحة فقط مثبتة محليًا على PostgreSQL 17.12، 0.79.0 |
| P0-DB-004-A | V3.0 §08 وNEXT التنفيذ | 002 | `postgres_storage.initialize/read/write` و`postgres_migrations/001_commands.sql` | VERIFIED LOCAL | DB79-T01/T02، PostgreSQL 17.12 وpsycopg 3.2.6، 0.79.0 |
| P0-DB-004-B | V3.0 §08 و§09 | 004-A | `core.command/audit` وتخزين المحركين، `test_command_storage_contract.py` | VERIFIED LOCAL | DB79-T03–T06: تعارض/تزامن/عزل لقطة/تراجع على المحركين، 0.79.0 |
| P0-DB-005 | V3.0 §08 | 004 على الشريحة | `madar/postgres_migration.py` | PARTIAL | خمس جداول اصطناعية مثبتة في 0.80.0؛ بقية المال والمخزون غير منقولة |
| P0-DB-005-A | V3.0 §08 وخطة 0.79.0 | 004-A/B وSQLite 47 | `open_snapshot/preflight/import_snapshot`، `tests/test_postgres_migration.py` | VERIFIED LOCAL | DB80-T01–T09 في 0.80.0 |
| P0-DB-006 | V3.0 §08، خارطة v2.0 MAD-003 | 004 | عزل التطبيق في `core.role_for`. سياسات 003 في `003_sales_rls.sql` | PARTIAL | عزل الشريحة محليًا. جزء من HTTP متحقق محليًا في 0.85.0. باقي التقارير والعمال والملفات خارج نطاق الإثبات |
| P0-DB-007 | V3.0 §08 | 005 و006 | مطابقة مالية ومخزنية و`postgres_recovery.py` | PARTIAL | قبول 003 محليًا، قبول الترحيل والاستعادة الكاملة غير مثبت، 0.84.0 |
| P0-DB-005-B | V3.0 §08 وخطة 0.80.0 | SQLite 47 ومطابقة الأصل | `madar/operational_preflight.py` و`tests/test_operational_preflight.py` | VERIFIED LOCAL | DB81-T01–T04، العينة المتعددة الشركات، 0.81.0 |
| P0-DB-005-C | V3.0 §08 وخطة 0.81.0 | 005-A و005-B | `postgres_sales_migration.py` و002 و`tests/test_postgres_sales_migration.py` | VERIFIED LOCAL | DB82-T01–T08، شريحة رئيسي ودفعة نقدية، 0.82.0 |
| P0-DB-006-A | V3.0 §08 وخطة 0.82.0 | 005-C وPostgreSQL 003 | `madar/postgres_tenant.py` و`003_sales_rls.sql`، `tests/test_postgres_tenant.py` | VERIFIED LOCAL | DB83-T01–T07، شركتان وأدوار دخول حقيقية، 0.83.0 |
| P0-DB-007-A | V3.0 §08 وخطة 0.83.0 | 005-C و006-A | `madar/postgres_recovery.py` و`tests/test_postgres_recovery.py` | VERIFIED LOCAL | DB84-T01–T08، مجموعتان فعليتان معزولتان وشركتان على 003، 0.84.0 |
| P0-DB-006-B | V3.0 §08 وخارطة v2 MAD-003 | 006-A و007-A | `madar/server.py`، `madar/postgres_read.py`، `tests/test_postgres_http_read.py` | VERIFIED LOCAL | DB85-T01–09، شركتان ونسخة مستعادة على PostgreSQL 003، 0.85.0 |
| P0-DB-005-D | V3.0 §08 وخطة 0.85.0 | 005-C و006-A و007-A | `004_sales_returns.sql` و`postgres_sales_migration.py` و`test_postgres_sales_returns.py` | VERIFIED LOCAL | DB86-T01–08. القيد والرصيد والصالح والتالف والترقية والاستعادة من شركتين، 0.86.0 |
| P0-DB-005-E | V3.0 §08 وخطة 0.86.0 | 005-D و007-A | `005_customer_refunds.sql` و`postgres_sales_migration.py` و`test_postgres_customer_refunds.py` | VERIFIED LOCAL | DB87-T01–08. قيد الرد والنقدية والعزل والاستعادة، 0.87.0 |
| P0-DB-005-F | V3.0 §08 وخطة 0.87.0 | 005-E و007-A | `006_cash_custody.sql` و`postgres_sales_migration.py` و`test_postgres_cash_custody.py` | VERIFIED LOCAL | DB88-T01–08، حساب العميل والعهدة والخزينة والعزل والاستعادة |
| P0-DB-005-G | V3.0 §08 وخطة 0.88.0 | 005-F و007-A | `007_expenses.sql` و`postgres_sales_migration.py` و`test_postgres_expenses.py` | VERIFIED LOCAL | DB89-T01–08، مطابقة المستند والقيد ورصيد مصدر الصرف والعزل والاستعادة |
| P0-DB-005-H | V3.0 §08 وخطة 0.89.0 | 005-G و007-A | `008_purchase_recognition.sql` و`postgres_sales_migration.py` و`test_postgres_purchases.py` | VERIFIED LOCAL | DB90-T01–08، الكمية والقيود وحساب المورد والاستعادة |
| P0-DB-005-I | V3.0 §08 وخطة 0.90.0 | 005-H و007-A | `009_supplier_payments.sql` و`postgres_sales_migration.py` و`test_postgres_supplier_payments.py` | VERIFIED LOCAL | DB91-T01–08، المستحق والنقد والعزل والاستعادة |
| P0-DB-005-J | V3.0 §08 وخطة 0.91.0 | 005-H و005-I | `010_supplier_returns.sql` و`postgres_sales_migration.py` و`test_postgres_supplier_returns.py` | VERIFIED LOCAL | DB92-T01–08، كمية المرتجع والإشعار والمستحق التاريخي والاستعادة |
| P0-DB-005-K | V3.0 §08 وخطة 0.92.0 | 005-J و007-A | رد رصيد المورد نقدًا للخزينة | VERIFIED LOCAL | `madar/postgres_migrations/011_supplier_refunds.sql` و`madar/postgres_sales_migration.py`، اختبارات `test_postgres_supplier_refunds.py` وسجلات إصدار 0.93.0 |
| P0-DB-005-L | V3.0 §08 | 005-K و007-A | `madar/postgres_purchase_orders.py` و`012_purchase_orders.sql` و`test_postgres_purchase_orders.py` | VERIFIED LOCAL | DB94-T01–T09، 0.94.0 |
| P0-DB-005-M | V3.0 §08 | 005-L و007-A | `madar/postgres_inventory_counts.py` و`013_inventory_counts.sql` و`test_postgres_inventory_counts.py` | VERIFIED LOCAL | DB95-T01–T09، 0.95.0. الحصر المتبقي في [مصفوفة Phase 01](POSTGRESQL_PHASE_01_GAPS.md) |
| P0-DB-005-N | V3.0 §08 و§09 | 005-M و007-A | `madar/postgres_cash_periods.py` و`014_cash_periods.sql` و`test_postgres_cash_periods.py` | VERIFIED LOCAL | DB96-T01–T10، 0.96.0 |
| P0-DB-005-O | V3.0 §08 | 005-N و007-A | `madar/postgres_stock_custody.py` و`015_stock_custody.sql` و`test_postgres_stock_custody.py` | VERIFIED LOCAL | DB97-T01–T08 على مخطط 015. حالات الشحن والبيع والجرد من العهدة في الحزم التالية |
| P0-DB-005-P | V3.0 §08 | 005-O و007-A | `madar/postgres_stock_dispatch.py` و`016_stock_dispatch.sql` و`test_postgres_stock_dispatch.py` | VERIFIED LOCAL | DB98-T01–T08 على مخطط 016 |
| P0-DB-005-Q | V3.0 §08 | 005-P و007-A | `madar/postgres_custody_sales.py` و`017_custody_sales.sql` و`test_postgres_custody_sales.py` | VERIFIED LOCAL | DB99-T01–T08 على مخطط 017 |
| P0-DB-005-R | V3.0 §08 | 005-Q و007-A | `madar/postgres_finance_reports.py` و`018_finance_reports.sql` و`test_postgres_finance_reports.py` | VERIFIED LOCAL | DB100-T01–T07 على مخطط 018 |
| P0-DB-005-S | V3.0 §08 وخطة 0.100.0 | 005-R و007-A | `madar/postgres_product_catalog.py` و`019_product_catalog.sql` و`test_postgres_product_catalog.py` | VERIFIED LOCAL | DB101-T01–T07 على PostgreSQL 019 |
| P0-DB-005-T | V3.0 §08 وخطة 0.101.0 | 005-S و007-A | `madar/postgres_branding.py` و`020_company_branding.sql` و`tests/test_postgres_branding.py` | VERIFIED LOCAL | DB102-T01–T08 على PostgreSQL 020 |
| P0-DB-005-U | V3.0 §08 وخطة 0.102.0 | 005-T و007-A | `madar/postgres_workflow.py` و`021_workflow_drafts.sql` و`tests/test_postgres_workflow.py` | VERIFIED LOCAL | DB103-T01–T07 على PostgreSQL 021 |
| P0-DB-005-V | V3.0 §08 وخطة 0.103.0 | 005-U و007-A | `madar/postgres_teams.py` و`022_sales_teams.sql` و`tests/test_postgres_teams.py` | VERIFIED LOCAL | DB104-T01–T07 على PostgreSQL 022 |
| P0-DB-005-W | V3.0 §08 وخطة 0.104.0 | 005-V و007-A | `madar/postgres_contacts.py` و`023_customer_contacts.sql` و`tests/test_postgres_contacts.py` | VERIFIED LOCAL | DB105-T01–T07 على PostgreSQL 023. التحقق من مسار ملف العميل الحالي |
| P0-DB-005-X | V3.0 §08 وخطة 0.105.0 | 005-W و007-A | `madar/postgres_followups.py` و`024_customer_followups.sql` و`tests/test_postgres_followups.py` | VERIFIED LOCAL | DB106-T01–T07 على PostgreSQL 024 وSQLite 47 |
| P0-DB-005-Y | V3.0 §08 وخطة 0.106.0 | 005-X و007-A | `madar/postgres_location.py` و`025_visit_location.sql` و`tests/test_postgres_location.py` | VERIFIED LOCAL | DB107-T01–T07 على PostgreSQL 025 وSQLite 47 |
| P0-DB-005-Z | V3.0 §08 | 005-Y و007-A | `madar/postgres_quotations.py` و`026_quotations.sql` و`tests/test_postgres_quotations.py` | VERIFIED LOCAL | DB108-T01–T07 على PostgreSQL 026 وSQLite 47 |
| P0-DB-005-AA | V3.0 §08 وخطة 0.108.0 | 005-Z و007-A | `madar/postgres_notification_reads.py` و`027_notification_reads.sql` و`tests/test_postgres_notification_reads.py` | VERIFIED LOCAL | DB109-T01–T06 على PostgreSQL 027 وSQLite 47 في 0.109.0 |
| P0-DB-005-AB | V3.0 §08 وخطة 0.109.0 | 005-AA و007-A | `madar/postgres_sales_migration.py` و`028_appearance_preferences.sql` و`tests/test_postgres_appearance_preferences.py` | VERIFIED LOCAL | DB110-T01–T08؛ الجلسات مختبرة بسياسة تجريبية وموافقة القطع معلّقة |
| P0-DB-005-AC | V3.0 §08 وخطة 0.110.0 | 005-AB و007-A | `madar/postgres_push_history.py` و`029_push_history.sql` و`tests/test_postgres_push_history.py` | VERIFIED LOCAL | DB111-T01–T08؛ التحقق للأرشيف وتجارب SQLite المعزولة، تفعيل Push على PostgreSQL مفتوح |
| P0-DB-007-B | V3.0 §08 وخطة 0.111.0 | 005-AC | `madar/postgres_recovery.py` و`tests/test_postgres_cutover_rehearsal.py` | VERIFIED LOCAL | DB112-T01–T03 للترحيل والاستعادة والمطابقة والعزل في لقطة شركتين |
| P0-DB-007-C | V3.0 §08 وخطة 0.112.0 | 007-B | `madar/postgres_write.py` و`madar/postgres_recovery.py` و`tests/test_postgres_write.py` | VERIFIED LOCAL | DB113-T01–T05 لدورة مخزن رئيسي بلا تجهيز والتحقق من الرجوع؛ التشغيل الكامل مفتوح |
| P0-DB-007-D | V3.0 §08 وخطة 0.113.0 | 007-C | `madar/postgres_write.py` و`tests/test_postgres_cash_receipt.py` | VERIFIED LOCAL | DB114-T01–T05 لتحصيل الخزينة، التطابق، التزامن، العزل والتراجع |
| P0-DB-007-E | V3.0 §08 وخطة 0.114.0 | 007-D | `madar/postgres_write.py` و`tests/test_postgres_custody_write.py` | VERIFIED LOCAL | DB115-T01–T05 للتحصيل والعهدة والتسليم والعزل |
| P0-DB-007-F | V3.0 §08 وخطة 0.115.0 | 007-E | `madar/postgres_write.py` و`tests/test_postgres_return_write.py` | VERIFIED LOCAL | DB116-T01–T05 لمرتجع المخزن الرئيسي، المطابقة، التزامن، التراجع والعزل |
| P0-DB-007-G | V3.0 §08 وخطة 0.116.0 | 007-F | `madar/postgres_write.py` و`tests/test_postgres_refund_write.py` | VERIFIED LOCAL | DB117-T01–T06 للتحقق والمطابقة والتزامن والعزل والتراجع |
| P0-DB-007-H | V3.0 §08 وخطة 0.117.0 | 007-G | `madar/postgres_write.py` و`tests/test_postgres_expense_write.py` | VERIFIED LOCAL | DB118-T01–T05 لمصروفات الخزينة والعهدة والعزل والتزامن والتراجع |
| P0-DB-007-I | V3.0 §08 و§09، Master Prompt V1 §09، وخريطة التطوير | 007-H | `postgres_write.py` و`tests/test_postgres_custody_return_write.py` | VERIFIED LOCAL | 0.119.0 DB119-T01–T04، وجهة الصالح والتالف وحساب العميل وعزل الشركة والتراجع |
| P0-DB-007-J | V3.0 §08 وخطة 0.119.0 | 007-I | `postgres_write.py` و`core.py` | DEFERRED — LOCATION PRIORITY OVERRIDE | بروفة اعتماد وفوترة بيع مباشر من العهدة |

نطاق P0-DB-007-A قبل التعديل: نسخ شريحة 003 ومطابقتها، استعادة في مجموعة جديدة دون صلاحيات المصدر، تفعيل ذري بعد ربط الأدوار، وفشل واقعي وإعادة آمنة. المخاطر: نقل OID، تغير اللقطة، تضارب المخطط، فقد sequence، وصول مبكر. معيار القبول: تطابق السجلات والتقارير والعزل والتراجع. المرجع للرجوع SQLite 47 و0.83.0.

نطاق 0.85.0 قبل التعديل: P0-DB-006-B. مقارنة قراءة كشف حساب العميل والإجماليات الحالية للمخزون من PostgreSQL 003 المستعاد على مسارات HTTP. الصلاحيات من SQLite مباشرة، والاتصال محدود بالشركة. المخاطر: اختلاف الأرقام والتواريخ، شركة أو دور خاطئ، وفشل الخدمة الاختيارية. القبول: مطابقة العقود والاستمرار الافتراضي، ورفض الفرق وفشل الاتصال ووصول خارج الشركة أو الدور. الرجوع بإلغاء خيار التجربة والعودة إلى SQLite 47.

نطاق 0.86.0 قبل التعديل: P0-DB-005-D. مطابقة وترحيل مرتجع مستلم من بيع الرئيسي إلى 004، مع سجل المرتجع والقيد والرصيد والصالح والتالف. القبول باختبار مصدر ووجهة على شركتين، عزل الأدوار، تراجع الاستيراد وإعادته، استعادة 003 و004، وإبقاء HTTP الافتراضي على SQLite 47. استيراد اللقطة إلى مخطط اختباري فارغ أو مطابق؛ لا دمج للبيانات.

نطاق 0.87.0 قبل التعديل: P0-DB-005-E. رد الرصيد الدائن من الخزينة الرئيسية في 005. القبول بمطابقة المستند والقيد والرصيد والنقدية قبل وبعد القيد، وعدم تأثير الرد النقدي على المخزون، مع العزل والتكرار والتراجع والاستعادة.

نطاق 0.88.0 قبل التعديل. يضيف P0-DB-005-F تحصيلات عهدة المندوب وتسليمها بحالاتها الثلاث، ويطابق حساب العميل والعهدة والخزينة مع العزل والتراجع والاستعادة.

نطاق 0.89.0 قبل التعديل. يضيف P0-DB-005-G ترحيل مصروف الخزينة والعهدة وفئاتها، مع التحقق من الرصيد والقيد والحالة والعزل والتراجع والاستعادة.

نطاق 0.90.0 قبل التعديل. يضيف P0-DB-005-H استلام المورد المباشر وإثبات فاتورته الفردية أو المجمعة، ومطابقة المخزون والقيد وحساب المورد. مراحل الدفع والمرتجع وأوامر الشراء خارج هذه الشريحة.

نطاق 0.91.0 قبل تعديل الكود. تنقل P0-DB-005-I دفعة المورد من الخزينة الرئيسية، وتطابق المستند وقيد AP/CASH ورصيد المورد والخزينة قبل وبعد القيد، وتتحقق من ثبات المخزون.

نطاق 0.92.0 قبل التعديل. تضيف P0-DB-005-J مرتجع المورد قبل الفوترة أو بعدها، وتطابق الكمية والمخزون وقيد الإشعار الدائن ورصيد المورد عند الدفع التالي.

نطاق 0.93.0 قبل التعديل. تضيف P0-DB-005-K رد الرصيد الدائن نقدًا، مع مطابقة القيد CASH/AP والمستحق قبل وبعد الرد وثبات المخزون.

نطاق 0.94.0 قبل التعديل. تشمل P0-DB-005-L أوامر الشراء والاستلامات الجزئية، والمستندات المجمعة اللازمة لحفظ البنود، وتواريخ التسليم ومراجعاتها. معيار القبول مطابقة الكميات والحالات والفواتير والمخزون لشركتين. الرجوع إلى 0.93.0 مع SQLite 47 أو نسخة PostgreSQL 011 مستقلة.

نطاق 0.95.0 قبل التعديل. تشمل P0-DB-005-M ترحيل الجرد الرئيسي وتسوياته، ومراجعة الرصيد والحجز وقت القيد حسب سجل التدقيق، وتجميع قائمة الفجوات المتبقية قبل بوابة Phase 01. المخاطر هي الترتيب داخل نفس الثانية، اختلاف حالة المراجعة، أو خصم مخزون محجوز. معيار القبول مطابقة المصدر والهدف لشركتين، فشل ذري عند الاختلاف، عزل، إعادة آمنة واستعادة مستقلة. الرجوع إلى حزمة 0.94.0 على SQLite 47 أو استعادة 012 في وجهة منفصلة.

نطاق 0.96.0 قبل التعديل. حزمة P0-DB-005-N تغطي جرد الخزينة وتسوياته وإقفال الفترات. معيار القبول مطابقة النقد التاريخي ومرجع القيد وإعادة تشغيل تاريخ الإقفال وعزله، وإثبات رفض قيد جديد في فترة مغلقة على مخطط الاختبار قبل الاستعادة وبعدها. الرجوع إلى SQLite 47 وإصدار 0.95.0 أو استعادة PostgreSQL 013 في مكان منفصل.

نطاق 0.97.0 قبل التعديل. تغطي P0-DB-005-O عهدة المخزون والتحويل المباشر، حالات الطلب والرفض والاعتماد، والرصيد والمحجوز على مستوى الشركة والصنف والمندوب. قبولها مطابقة الأثر والتدقيق، والعزل والاستعادة وإعادة آمنة على شركتين. الشحنات وحركات الاستلام والبيع والجرد من العهدة تتبع حزمتين لاحقتين. الرجوع إلى SQLite 47 وإصدار 0.96.0 أو حزمة PostgreSQL 014 في وجهة مستقلة.

نطاق 0.98.0 قبل التعديل. حزمة P0-DB-005-P تشمل الشحن والاستلام الجزئي والاسترداد والفاقد المعتمد وحفظ تنبيه التأخير. معيار القبول مطابقة التاريخ وكميات الرئيسي والعهدة وقيد النقل والمحجوز لشركتين، والتراجع والعزل والاستعادة. الرجوع إلى 0.97.0 على SQLite 47 أو استعادة 015 في وجهة منفصلة.

نطاق 0.99.0 قبل التعديل. حزمة P0-DB-005-Q تشمل طلبًا محجوزًا ومبيعًا من العهدة، والمرتجع إلى العهدة أو الرئيسي، والجرد وتسويته. تحفظ المطابقة الرصيد والمحجوز والرصيد قيد النقل وحساب العميل. تحقق على شركتين مع PostgreSQL وعزل وتكرار واستعادة. الرجوع إلى 0.98.0 على SQLite 47 أو PostgreSQL 016 في وجهة منفصلة.

نطاق 0.100.0 قبل التعديل. حزمة P0-DB-005-R تحفظ الاسم المخصص لكل حساب وشركة ورقم المراجعة والعودة للاسم القياسي، وتطابق سجل الأستاذ وميزان المراجعة في نفس فترة القاهرة. القبول على شركتين مع العزل والتراجع والاستعادة وثبات القيود. الرجوع إلى 0.99.0 على SQLite 47 أو استعادة PostgreSQL 017 في وجهة منفصلة.

نطاق P0-DB-005-S من 0.100.0. المخطط 019 والمستورد والاستعادة ومسار الكتالوج HTTP. المخاطر تشمل فرز أسماء التصنيفات، حدود الشركة، كميات عهدة المندوب وربط المستندات التاريخية. القبول بمطابقة اللقطة والكتالوج والأرصدة لشركتين، مع تراجع ذري واستعادة مستقلة. الرجوع إلى 0.100.0 مع SQLite 47 أو نسخة PostgreSQL 018 في وجهة منفصلة.

نطاق P0-DB-005-T من 0.101.0. مخطط 020 والمستورد والاستعادة وقراءة الهوية والملفات عبر HTTP. المخاطر نوع ونسخة الصورة وعزل الوصول وتسرب أصول شركة إلى مطبوعات أخرى. القبول بالمطابقة البايتية والحقول والمطبوعات لشركتين بعد الاستعادة، مع التكرار والتراجع. خطة الرجوع 0.101.0 مع SQLite 47 أو استعادة نسخة 019 في وجهة مستقلة.

نطاق P0-DB-005-U من 0.102.0. مخطط 021 والمستورد والاستعادة وعرض الماستر. المخاطر تفعيل مسودة عند الاستيراد أو تبديل إصدار الطلب وتعريض المسودة لمستخدم تشغيل. القبول بمطابقة المسودة والسجل والمراحل والإصدارات، والتراجع والعزل والاستعادة ومتابعة الطلب بإصداره الأصلي. الرجوع 0.102.0 مع SQLite 47 أو استعادة 020 في مكان مستقل.

نطاق P0-DB-005-V هو حفظ فرق المبيعات والعضوية الحالية والإسناد التاريخي للطلب. المخاطر تشمل إسناد المرتجع إلى الفريق الحالي وإسقاط الطلبات القديمة بلا فريق وتسرب تقارير شركة. القبول بمطابقة الحركات والعزل والاستعادة والتكرار والتراجع. الرجوع 0.103.0 مع SQLite 47 أو استعادة 021 في وجهة مستقلة.

نطاق P0-DB-005-W هو حفظ وسائل الاتصال ومراجعاتها دون إظهار الهاتف أو العنوان في تقرير الترحيل. المخاطر تشمل تسرب حقول بعد تبديل سياق الاتصال أو تغيير المندوب أو ظهور قيمة افتراضية بدل إزالة الحقول بمراجعة محفوظة. القبول بمطابقة الملف والعزل لشركتين والاستعادة والتراجع. الرجوع 0.104.0 مع SQLite 47 أو استعادة 022 في وجهة مستقلة.

نطاق P0-DB-005-X هو حفظ متابعة العميل وسياسة التوليد وتبعياتها في الخطط والزيارات. المخاطر فقد المرجع أو إعادة إظهار متابعة مغلقة أو تغيّر نتائج الاستعادة بتغيّر اليوم. القبول بمطابقة الصفوف والقوائم وصفحة يومي وعدم تكرار إغلاق الزيارة الفائتة، وعزل شركتين. الرجوع على 0.105.0 وSQLite 47 أو نسخة 023 مستقلة.

نطاق P0-DB-005-Y هو حفظ نقطة العميل المرجعية وسياسة التحقق ودقة ومسافة كل زيارة موثقة. المخاطر تبديل زيارة التثبيت أو فقد الدقة أو كشف الحقول الخاصة. القبول بالتطابق والعزل والاستعادة واستمرار التحقق داخل النطاق على SQLite. الرجوع 0.106.0 أو استعادة PostgreSQL 024 في وجهة مستقلة.


## P0-LOC وFIELD SALES

| المعرّف | المرحلة المشتركة | الحالة | الدليل |
|---|---|---|---|
| P0-LOC-000 | FS-000 | VERIFIED LOCAL | مصدر 0.119.0 وبصمته في ذاكرة التطوير، ADR 0030، مراجعة `visit_location.py`، `postgres_location.py` وواجهات HTTP |
| P0-LOC-001 | FS-001 | VERIFIED LOCAL / PostgreSQL BLOCKED | `location.py`، SQLite 048، PostgreSQL 030، ضوابط الأدوار، إعدادات الماستر، مواقع العملاء ومراجعاتها، واختبارات HTTP في `test_location.py` |
| P0-LOC-002 | FS-002 | IMPLEMENTED (source), BUILD BLOCKED | `FieldActivity` و`FieldApi` وخدمة الموقع؛ البناء والاختبار الفعلي مطلوبان |
| P0-LOC-003 | FS-003 | IMPLEMENTED (source), NOT VERIFIED (Android) | `TrackingService`، `SessionClock`، التوقف عند انتهاء النافذة، والإشعار. بناء وتشغيل الخدمة مطلوبان |
| P0-LOC-004 | FS-004 | IMPLEMENTED (source), NOT VERIFIED (Android) | استقبال الخادم مختبر؛ `FieldState` و`FieldSyncWorker` والطابور المشفر؛ ترتيب الإيقاف والرفع مختبر على JVM |
| P0-LOC-006 | FS-005 | VERIFIED LOCAL (HTTP) | تصنيف الحركة والسكون والانقطاع من القراءات المتصلة دون تداخل زمني |
| P0-LOC-007 | FS-006 | VERIFIED LOCAL (HTTP) | استخراج الوصول والمغادرة والمدة من نطاقات الموقع وإصدار السياسة المثبت |
| P0-LOC-008 | FS-007 | IN PROGRESS | مؤشرات تداخل المواقع والموقع المحاكى والدقة والانقطاع والساعة والانتقال والزيارات القصيرة والممتدة. مراجعة الإدارة والجهاز معلقتان |
| P0-LOC-009–010 | FS-008، FS-009، FS-014 | IN PROGRESS | لوحة جلسات المالك والتحليل وخريطة المسار المسجل على الويب. الخرائط الأساسية وتخطيط المسارات قيد التطوير |
| P0-LOC-011–012 | FS-015، FS-016 | PLANNED | عبور Gate A ثم اختبار الأجهزة Gate B |
| FS-010–013 | تطوير أعمال الميدان | PLANNED | اكتشاف السوق، العملاء، المستهدفات، الأداء والحوافز |
| FS-017–018 | التجربة والإطلاق | PLANNED | التشغيل التجريبي والقبول التجاري |
