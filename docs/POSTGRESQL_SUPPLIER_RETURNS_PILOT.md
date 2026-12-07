# مرتجعات المورد قبل وبعد الفوترة في PostgreSQL 010

تضيف 010 مستندي المرتجع غير المفوتر والمفوتر للشركة نفسها. غير المفوتر يخصم من المخزون ومن الكمية القابلة للفوترة بلا قيد مالي. المفوتر يخصم من المخزون ويثبت إشعارًا دائنًا بقيد AP / PURCHASES_CLEARING. تقرير الدفعات التالية يحسب الاستحقاق بعد الإشعار الدائن. المرتجع لا يضيف حركة خزينة؛ الرد النقدي من المورد مرحلة منفصلة.

استخدم نسخة SQLite 47 اصطناعية، مع اتصال PostgreSQL معزول في `MADAR_POSTGRES_DSN` واسم مخطط في `MADAR_POSTGRES_SCHEMA`.

```sh
python -m madar.postgres_sales_migration dry-run /private/madar-synthetic.sqlite3 --supplier-returns
python -m madar.postgres_storage initialize-supplier-returns
python -m madar.postgres_sales_migration apply /private/madar-synthetic.sqlite3 --supplier-returns --synthetic
```

يشمل `--supplier-returns` عمليات 009. يتحقق الفحص من حدود الكمية الكلية وقيمة إشعارات الفاتورة المجمعة. إذا كانت فاتورة قد أُنشئت لاحقًا لاستلام مرتجع جزءٌ منه، يجب أن يثبت سجل التدقيق أن المرتجع غير المفوتر سبق الفاتورة. يترتب المرتجع المفوتر بعد قيد الفاتورة. يطابق PostgreSQL المستندات والرصيد والمخزون في المعاملة نفسها قبل التثبيت، ويعيد `already_imported` للبيانات المطابقة.

يحفظ الترحيل سبب المرتجع ومرجع الإشعار، وتحجب حقول الوصف عن دور القراءة التقني. تتحقق تجربة HTTP من المخزون في 010، ويُقارن تقرير حساب المورد مع كشف SQLite. شاشة المورد والكتابة اليومية تستخدم SQLite 47. للرجوع أوقف القراءة التجريبية أو استعد نسخة 009 لوجهة منفصلة. [الاستعادة](POSTGRESQL_SALES_RECOVERY.md)
