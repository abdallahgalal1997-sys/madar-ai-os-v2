# رد الرصيد الدائن من المورد في PostgreSQL 011

عند رد مبلغ من المورد، يزداد النقد في الخزينة الرئيسية ويُستهلك بنفس القيمة جزء من الرصيد الدائن لديه. يطابق الترحيل المستند والقيد CASH/AP وفق ترتيب اليومية الأصلية. وحدات المخزون لا تتغير عند تسجيل الرد. يحتفظ التقرير بفصل الإشعار الدائن الناتج من مرتجع البضاعة عن النقدية التي ردّها المورد.

استخدم لقطة SQLite 47 اصطناعية، واتصال PostgreSQL معزول في `MADAR_POSTGRES_DSN` واسم المخطط في `MADAR_POSTGRES_SCHEMA`. حدد بيانات الدخول في البيئة المحلية أو ملف اعتماد محمي.

```sh
python -m madar.postgres_sales_migration dry-run /private/madar-synthetic.sqlite3 --supplier-refunds
python -m madar.postgres_storage initialize-supplier-refunds
python -m madar.postgres_sales_migration apply /private/madar-synthetic.sqlite3 --supplier-refunds --synthetic
```

يشمل الخيار شريحة 010. يراجع الترحيل قيود الصلاحية والمبلغ ومستند الرد، ويرفض تجاوز الرصيد الدائن وقت القيد أو اختلاف البيانات بين المصدر والهدف. إعادة اللقطة نفسها تعطي `already_imported`، واللقطة المختلفة تحتاج مخططًا منفصلًا. أدوار القراءة محددة بالشركة، وتحجب الملاحظة. الكتابة وشاشة كشف المورد في التشغيل المعتاد على SQLite 47. تدعم [الاستعادة](POSTGRESQL_SALES_RECOVERY.md) حزمة 011 في PostgreSQL مستقل.
