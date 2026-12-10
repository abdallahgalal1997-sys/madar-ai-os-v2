# دفعات المورد من الخزينة في PostgreSQL 009

تضيف 009 مستند دفع مرتبط بحساب المورد داخل الشركة. ينخفض المستحق والنقد بنفس المبلغ بقيد مدين AP ودائن CASH. يحتفظ المورد بالفاتورة والدفع كحركتين مستقلتين، ويحتفظ المخزون بحركة الاستلام الأصلية وحدها.

استخدم لقطة SQLite 47 اصطناعية، واتصال مسؤول PostgreSQL معزول في `MADAR_POSTGRES_DSN`، ومخططًا مستقلًا في `MADAR_POSTGRES_SCHEMA`.

```sh
python -m madar.postgres_sales_migration dry-run /private/madar-synthetic.sqlite3 --supplier-payments
python -m madar.postgres_storage initialize-supplier-payments
python -m madar.postgres_sales_migration apply /private/madar-synthetic.sqlite3 --supplier-payments --synthetic
```

الخيار `--supplier-payments` يشمل مسارات 008. يعتمد الفحص على ترتيب اليومية في المصدر لإثبات وجود مستحق ونقدية كافيين قبل كل دفعة. يعيد PostgreSQL بناء الرصيدين من البيانات التي استوردها. يشمل التقرير المستند والقيد وأرصدة قبل وبعد الدفع. أي فرق يردّ معاملة الاستيراد. إعادة اللقطة المطابقة تعطي `already_imported`، واللقطة المختلفة تحتاج مخططًا اختباريًا جديدًا.

تقيد القراءة بأدوار الشركة وتحفظ ملاحظات الدفع دون السماح لدور القراءة بالاطلاع عليها. كشف المورد التشغيلي والكتابة تستخدم SQLite. قارنّا كشف المورد بتقرير PostgreSQL بعد استعادة 009 والتحقق من المخزون عبر واجهة القراءة التجريبية. [استعادة النسخ](POSTGRESQL_SALES_RECOVERY.md) · [القراءة التجريبية](POSTGRESQL_HTTP_READ_PILOT.md)

مرتجعات المورد وردوده النقدية وأوامر الشراء خارج الشريحة. للرجوع أوقف القراءة التجريبية، أو استعد حزمة 008 السابقة في مخطط مستقل.
