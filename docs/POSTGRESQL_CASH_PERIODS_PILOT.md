# جرد الخزينة وإقفال الفترات في PostgreSQL 014

يدعم 014 تاريخ جرد الخزينة ومراجعاته وقيدي العجز والزيادة. يحتفظ بالقيد مرة واحدة، وبمرجع آخر حركة خزينة، ويطابق النقد التاريخي. يراجع سجل إقفال الفترة وإعادة فتحها ويطابق حدها بتوقيت القاهرة. رصيد الشركة الأخرى مستقل.

```sh
python -m madar.postgres_sales_migration dry-run /private/madar-synthetic.sqlite3 --cash-periods
python -m madar.postgres_storage initialize-cash-periods
python -m madar.postgres_sales_migration apply /private/madar-synthetic.sqlite3 --cash-periods --synthetic
```

تتطلب التجربة `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` بيئة معزولة ونسخة SQLite 47 اصطناعية. يحمل هذا الخيار أيضًا بيانات شريحة 013. يتوقف إذا غاب دليل التدقيق اللازم للنقد أو التاريخ، أو اختلف مرجع القيد أو حالة الفترة. عند إعادة نفس اللقطة تكون النتيجة `already_imported`. الترحيل يثبت القيود القديمة أولًا ثم الإقفال.

بعد الترحيل، يمنع حارس PostgreSQL إدراج قيد في وقت أقدم من نهاية آخر يوم مغلق، حسب تاريخ القاهرة. يبدأ وقت السماح عند الحد نفسه. التغيير المتزامن للإقفال مع إدراج قيد لنفس الشركة يتسلسل في READ COMMITTED. أثبت الاختبار القاعدة في قاعدة البيانات مباشرة على مخطط التجربة. واجهة التطبيق والكتابة المالية اليومية تستخدم SQLite 47. [النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md)
