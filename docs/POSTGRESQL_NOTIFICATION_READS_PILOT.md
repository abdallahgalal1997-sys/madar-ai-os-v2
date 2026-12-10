# تجربة PostgreSQL 027 لحالة قراءة الإشعارات

استخدم لقطتين تجريبيتين لشركتين وإعدادات اتصال مخصصة خارج السورس. وثّق إعداد PostgreSQL وفق أدلة الشرائح السابقة. ابدأ بوجهة فارغة ثم شغّل:

```sh
python -m madar.postgres_storage initialize-notification-reads
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --notification-reads
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --notification-reads --synthetic
```

أعد الأمر الثالث وتحقق من `already_imported`. نفّذ النسخ والاستعادة والتفعيل من `madar.postgres_recovery` وفق نفس إعدادات الشرائح السابقة. خذ نسخة 026 معتمدة قبل تحديث أي وجهة تجريبية قائمة. ترقية DDL على الوجهة القائمة تبقي الاستيراد رافضًا للدمج من لقطة مختلفة.

تسجل واجهات تعليم الإشعارات كمقروء في SQLite. عند اختلاف لقطة PostgreSQL، تعيد واجهات القراءة التجريبية لذلك المستخدم 503 إلى حين تجهيز لقطة مطابقة أو تعطيل إعداد القراءة التجريبية. تجربة الترحيل لا ترسل Push أو تعيد تشغيل مهمة إرسال.

الاختبارات الكاملة للتجربة تحتاج إعداد `MADAR_TEST_POSTGRES_DSN` و`MADAR_TEST_POSTGRES_RESTORE_DSN` لمجموعتين معزولتين و`pg_dump` و`pg_restore`.
