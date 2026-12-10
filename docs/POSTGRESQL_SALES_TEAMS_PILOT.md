# PostgreSQL 022 | فرق المبيعات وحركة الأصناف

ينقل الترحيل الفرق والعضويات الحالية وإسناد الطلب التاريخي. يظل الطلب والمرتجع المرتبط به على الفريق الذي سُجّل على الطلب وقت الإنشاء. تظل حركة الطلبات بلا فريق ضمن التقرير الإجمالي.

جهّز PostgreSQL معزولًا واضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` خارج السورس. استخدم لقطة SQLite 47 اصطناعية مستقلة.

```bash
python -m madar.postgres_storage initialize-sales-teams
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --sales-teams
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --sales-teams --synthetic
```

تعيد اللقطة المطابقة `already_imported`. تحتاج اللقطة المختلفة إلى مخطط مستقل. يتضمن [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md) التفعيل في مجموعة ثانية.

عند تفعيل `--postgres-read-pilot-config` يتحقق الخادم من دليل الفرق وحركة الأصناف بعد تفويض SQLite. تبقى المقارنة للمالك والمحاسب، وتظل قراءة المندوب محصورة في عملائه. يستخدم PostgreSQL تواريخ موحدة في المقارنة. قد تؤدي صيغة نصية قديمة عند حدود الفترة إلى فرق يتسبب في 503. يبقى تشغيل SQLite المعتاد مرجع الكتابة.

للرجوع استخدم 0.103.0 مع SQLite 47 أو استعد نسخة PostgreSQL 021 في وجهة مستقلة.
