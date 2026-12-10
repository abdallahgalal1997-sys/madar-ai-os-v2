# PostgreSQL 025 | مواقع الزيارات

تحفظ الشريحة سياسة الشركة، نقطة العميل المرجعية ومرجع أول زيارة ثبتتها، ومسافة كل زيارة متحققة ودقة الإشارة الرقمية. تتحقق البصمة من القيم نفسها. تقرير الترحيل يقتصر على أعداد البيانات والسياسة والبصمات دون إحداثيات.

جهّز PostgreSQL معزولًا واضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` خارج السورس. استخدم لقطة SQLite 47 اصطناعية مستقلة.

```bash
python -m madar.postgres_storage initialize-visit-location
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --visit-location
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --visit-location --synthetic
```

تعيد اللقطة المطابقة `already_imported`. استخدم مخططًا منفصلًا للقطة المختلفة. اتبع [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md) لتفعيل دور القراءة في مجموعة مستقلة.

عند تفعيل `--postgres-read-pilot-config` تقارن قراءة العمل الميداني سياسة الموقع والمسافة بعد التفويض. يقارن ملف العميل قائمة الزيارات والمسافات داخل نطاق الدور. دور خدمة القراءة يحصل على المسافة دون الإحداثيات أو الدقة. يستمر تسجيل الزيارات والتحقق من الموقع على SQLite، وقد ترد القراءة الاختيارية 503 عند اختلاف اللقطة.

للرجوع استخدم 0.106.0 مع SQLite 47 أو استعد نسخة PostgreSQL 024 في وجهة مستقلة.
