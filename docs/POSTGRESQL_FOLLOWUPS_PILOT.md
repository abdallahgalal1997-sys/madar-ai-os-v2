# PostgreSQL 024 | متابعات العملاء والزيارات

تنقل الشريحة سياسة التوليد والمتابعة ومؤلفها والعميل والموعد وبيانات الإغلاق. تنقل الخطط الأسبوعية وبنودها والزيارات للحفاظ على مرجع المتابعة التلقائية ومنع إعادة عرض الزيارات المنفذة أو التي أغلقت متابعتها.

جهّز PostgreSQL معزولًا واضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` خارج السورس. استخدم لقطة SQLite 47 اصطناعية مستقلة.

```bash
python -m madar.postgres_storage initialize-followups
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --followups
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --followups --synthetic
```

تعيد اللقطة المطابقة `already_imported`. استخدم مخططًا مستقلًا للّقطة المختلفة. اتبع [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md) قبل تفعيل دور الشركة في المجموعة الثانية.

عند تفعيل `--postgres-read-pilot-config` يتحقق الخادم من قائمة المتابعات وعدد الخطط والزيارات ومعاينة المتابعات في يومي بعد التفويض. تُعرض نتائج SQLite المطابقة. تظل الكتابة وإغلاق المهمة في SQLite، وقد ترد المقارنة 503 إذا تغيّر المصدر بعد التقاط اللقطة. بيانات الموقع المرجعي ونتائج تحقق GPS تتبع الحزمة التالية.

للرجوع استخدم 0.105.0 مع SQLite 47 أو استعد نسخة PostgreSQL 023 في وجهة مستقلة.
