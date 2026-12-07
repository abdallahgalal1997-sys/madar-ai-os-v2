# PostgreSQL 021 | مسودات سير العمل

يحفظ الترحيل رقم المسودة وإصدارها الأساس وإعدادات الاعتماد والتجهيز ومُعرّف منشئها. تبقى المسودة منفصلة عن نسخ النشر. يقارن المستورد الإصدار وقواعد الاعتماد والتجهيز لكل طلب مفتوح بالإصدار المثبت في الطلب.

جهّز PostgreSQL معزولًا واضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` خارج السورس. استخدم لقطة SQLite 47 اصطناعية مستقلة.

```bash
python -m madar.postgres_storage initialize-workflow
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --workflow
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --workflow --synthetic
```

تعيد اللقطة المطابقة `already_imported`. استخدم مخططًا مستقلًا عند اختلاف اللقطة. اتبع [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md) لمجموعة منفصلة وأدوار جديدة.

عند تفعيل `--postgres-read-pilot-config` يقارن مسار الماستر المسودة والمنشور والسجل وعدد الطلبات المفتوحة. تبقى كتابة المسودات ونشرها ومتابعة الطلبات في SQLite. دور الخدمة في PostgreSQL يقرأ أعمدة المسودة لشركة واحدة مع حجب معرّف الفاعل، وتفويض المستخدم يتم عبر جلسة التطبيق. ظهور فرق في القراءة التجريبية يؤدي إلى 503.

الرجوع عبر 0.102.0 مع SQLite 47 أو استعادة PostgreSQL 020 في وجهة مستقلة.
