# تجربة PostgreSQL 028

تتطلب التجربة مصدر SQLite 47 ووجهة معزولة، وإعدادات اتصال PostgreSQL خارج السورس. خذ نسخة المصدر كاملة وخزّنها بأمان قبل التجربة. اختر مخططًا منفصلًا فارغًا للاستيراد:

```sh
python -m madar.postgres_storage initialize-appearance-preferences
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --appearance-preferences --fresh-sessions
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --appearance-preferences --fresh-sessions --synthetic
```

إعادة أمر الاستيراد تعيد `already_imported` إذا طابقت البيانات. يمكن حذف خيار `--fresh-sessions` من الأمرين عندما تكون اللقطة بدون جلسات. مع الخيار يعرض التقرير عدد صفوف الجلسات المستثناة. تظل لقطة المصدر كاملة ويظل وجود بيانات Push سببًا لرفض الاستيراد. اختبار دخول جديد يحتاج نسخة SQLite معزولة وتهيئة الاستعادة الحالية. خيار الاستيراد لا يسجل خروجًا من النظام الجاري.

للتراجع عن التجربة، استخدم صورة SQLite الأصلية في بيئتها المعتمدة وأبق وجهة 028 معزولة. قبل ترقية وجهة 027، التقط نسخة احتياطية وتحقق من استعادتها. ترقية المخطط على وجهة قديمة لا تفتح قبول دمج لقطة مختلفة.
