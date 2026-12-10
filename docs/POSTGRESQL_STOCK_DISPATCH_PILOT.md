# الشحن والاستلام الجزئي في PostgreSQL 016

يستورد المخطط مستندات الشحن وحركات الاستلام والاسترداد والبلاغات ومفاتيح تنبيه التأخير. يجب أن يساوي المشحون المستلم زائد المسترد زائد الفاقد المعتمد زائد المتبقي قيد النقل. يحافظ الفحص على المنفذ والمراجع والترتيب وفق سجل التدقيق، ويمنع رصيدًا تاريخيًا سالبًا. تحفظ مفاتيح التنبيه لكل شحنة ومراجعة للموعد لدعم الترحيل بدون تكرار السجلات.

```sh
python -m madar.postgres_sales_migration dry-run /private/madar-synthetic.sqlite3 --stock-dispatch
python -m madar.postgres_storage initialize-stock-dispatch
python -m madar.postgres_sales_migration apply /private/madar-synthetic.sqlite3 --stock-dispatch --synthetic
```

يلزم اتصال PostgreSQL معزول في `MADAR_POSTGRES_DSN` ومخطط `MADAR_POSTGRES_SCHEMA` ولقطة SQLite 47 اصطناعية. يضم هذا الخيار شريحة 015. عند إعادة نفس اللقطة يرجع `already_imported`. المعاملة تتراجع عند اختلاف الرصيد أو البصمة. يقرأ مسار المخزون التجريبي إجمالي الكميات قيد النقل من PostgreSQL عند تمكينه ويطابقها مع SQLite. يعمل التخزين التشغيلي وعامل إشعارات الشحن على SQLite 47. [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md)
