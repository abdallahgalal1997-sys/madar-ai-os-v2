# مسميات الحسابات وتقاريرها في PostgreSQL 018

يرحل هذا المخطط اسم الحساب الخاص بكل شركة والمراجعة وتاريخ التغييرات. يبقى كود الحساب ثابتًا عند تغيير الاسم. الرجوع للاسم القياسي يحافظ على رقم المراجعة. يطابق المستورد بصمة الأستاذ الكاملة متضمنة معرّف القيد والمبلغ والحسابين والمرجع والتاريخ بعد التطبيع إلى UTC.

```sh
python -m madar.postgres_sales_migration dry-run /private/madar-synthetic.sqlite3 --finance-reports
python -m madar.postgres_storage initialize-finance-reports
python -m madar.postgres_sales_migration apply /private/madar-synthetic.sqlite3 --finance-reports --synthetic
```

استخدم `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` ولقطة SQLite 47 اصطناعية معزولة. عند تفعيل خيار قراءة PostgreSQL القائم وتهيئة 018، تقارن مسارات دليل الحسابات والأستاذ وميزان المراجعة استجابة PostgreSQL بعقد SQLite بعد التحقق من صلاحيات المستخدم. عند اختلاف التقرير ترجع 503. قد يكشف التحقق اختلافًا في تفسير صيغة تاريخ قديمة قرب نهاية اليوم. الكتابة على SQLite 47. [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md)
