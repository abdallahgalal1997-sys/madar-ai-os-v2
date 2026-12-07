# البيع والمرتجع والجرد من العهدة في PostgreSQL 017

تضيف الشريحة موقع العهدة إلى أوامر البيع والمرتجع والجرد. يُحتسب حجز تجهيز الطلب في الموقع الصحيح. يُعاد الصالح للبيع إلى الموقع المحدد، ويُحفظ التالف في المستند، وتتسجل قيمة المرتجع على حساب العميل عند الاستلام. تدخل تسوية الجرد المعتمدة فقط في حساب المخزون.

```sh
python -m madar.postgres_sales_migration dry-run /private/madar-synthetic.sqlite3 --custody-sales
python -m madar.postgres_storage initialize-custody-sales
python -m madar.postgres_sales_migration apply /private/madar-synthetic.sqlite3 --custody-sales --synthetic
```

استخدم `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` في بيئة معزولة ولقطة SQLite 47 ببيانات اصطناعية. تضمن الشريحة مطابقة حجز الموقع وكميات الشحنة المتبقية ومبلغ المرتجع وحساب العميل قبل التثبيت. يعيد التشغيل بنفس اللقطة `already_imported`. يتطلب أثر الحركات المال والمخزون أن يكون مثبتًا في تدقيق ومطابقة المصدر. الاستعادة التجريبية موثقة في [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md).
