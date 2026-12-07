# ترحيل هوية الشركة إلى PostgreSQL 020

ترحّل الشريحة اسم العرض وتذييل المستند واللون ونوع الشعار وبايتاته ورقم المراجعة. تتحقق من بصمة الشعار وحالتي عدم التخصيص وإزالة الشعار. تحفظ العلاقة بالشركة، وتتحقق من مطابقة الهوية والمخرجات قبل تثبيت الاستيراد.

جهّز قاعدة PostgreSQL معزولة واضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` خارج السورس. شغّل الأوامر على لقطة SQLite 47 اصطناعية مستقلة.

```bash
python -m madar.postgres_storage initialize-company-branding
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --company-branding
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --company-branding --synthetic
```

تعيد اللقطة المطابقة `already_imported`. استخدم مخططًا مستقلًا للّقطة المختلفة. تتبع [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md) مع مجموعة مستقلة وأدوار جديدة.

عند تفعيل `--postgres-read-pilot-config` في بيئة التجربة، يقارن الخادم هوية الشركة في مساحة العمل وإعدادات الماستر والشعار والمطبوعات بعد التفويض. يُرجع 503 إذا اختلفت نتيجة PostgreSQL عن SQLite. يحتفظ مسار الطباعة ببيانات المستندات من SQLite ويقرأ الهوية المقترنة من PostgreSQL. يستخدم الشعار مسار أصول الشركة المحمي الحالي.

الرجوع عبر 0.101.0 مع SQLite 47 أو استعادة نسخة PostgreSQL 019 في وجهة مستقلة.
