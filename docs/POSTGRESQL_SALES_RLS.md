# تجربة العزل لشريحة البيع على PostgreSQL 003

يتطلب PostgreSQL 15 أو أحدث لعروض `security_invoker`، وبيئة معزولة وبيانات اصطناعية. الإصدار المختبر PostgreSQL 17.12. اتبع [تهيئة الاستيراد](POSTGRESQL_SALES_PILOT.md) واعتمد إعدادات الاتصال من البيئة. في وجهة اختبار مستقلة يملكها المسؤول:

```sh
python -m madar.postgres_storage initialize-sales-rls
python -m madar.postgres_sales_migration dry-run /path/to/synthetic-backup.sqlite3
python -m madar.postgres_sales_migration apply /path/to/synthetic-backup.sqlite3 --synthetic
python -m madar.postgres_tenant PILOT_LOGIN COMPANY_ID
```

يمكن تهيئة 003 عبر تحديث المخطط التجريبي 002 في مكانه أو بدء مخطط مستقل. يجب أن يوجد معرف الشركة المستورد والدور المحدود مسبقًا. أنشئ تسجيل دخول منفصل لكل شركة، بلا عضويات أو صلاحيات مسبقة في المخطط. خزّن أسرار الدخول خارج الكود وأغلق وصول الشبكة إلا لبيئة الاختبار. افصل اتصال المالك عن حسابات التطبيق.

افتح اتصال اختبار بهوية الشركة عبر `postgres_storage.connect(tenant_dsn, schema)` ثم استخدم `postgres_tenant.tenant_transaction(db, schema, company)` للقراءة. نفّذ تعديل ملاحظة التسليم فقط مع `writable=True`. يُرفض الطلب إذا اختلفت الشركة عن الربط الموثوق. للحصول على جلسة شركة ثانية، افتح اتصالًا بهويتها. لا تعِد تخصيص جلسة بهوية قاعدة بيانات مختلفة عن الشركة المربوطة. تتحقق العروض من الصلاحيات نفسها، وأعمدة التدقيق المتاحة محدودة إلى مراجع وتوقيت الحركة.

لا تعتمد إعادة استخدام المخطط 003 بعد استعادة من مجموعة PostgreSQL أخرى قبل المراجعة وإعادة الربط واختبارات العزل. راجع [ADR 0006](ADR/0006-postgresql-sales-tenant-rls.md). تحقق القبول المحلي لهذه الشريحة فقط، وواجهات الويب والعمال على SQLite 47.

راجع [دليل النسخ والاستعادة لشريحة 003](POSTGRESQL_SALES_RECOVERY.md) لتوليد نسخة معزولة وإعادة ربط هويات الأدوار بعد المطابقة.
