# بروفة التحصيل إلى الخزينة على PostgreSQL

تحتاج مجموعتين PostgreSQL منفصلتين ولقطة SQLite اصطناعية. أنشئ أرشيف مخطط 029 واستعده إلى مخطط يحمل نفس الاسم في وجهة غير منشورة. اضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA`.

```sh
python -m madar.postgres_write /path/to/isolated-bundle COMPANY ACTOR CUSTOMER COMMAND_UUID --amount 123 --synthetic
```

`123` بوحدات العملة الصغرى. يستخدم الأمر معرّف العميل ويقبل مالك الشركة أو المحاسب. يُكتب قيد مدين الخزينة ودائن حسابات العملاء، ويعرض الرد معرف السند والرصيد الجديد. كرّر الطلب بنفس المعرف والمبلغ لاسترجاع النتيجة المحفوظة. اختلاف المبلغ أو المستخدم مع نفس المفتاح يرفض الطلب.

شغّل `python -m unittest discover -s tests -p test_postgres_cash_receipt.py -v` مع `MADAR_TEST_POSTGRES_DSN` و`MADAR_TEST_POSTGRES_RESTORE_DSN` و`pg_dump` و`pg_restore`. توثّق الاختبارات التراجع عند توقف القيد أو سجل الأحداث. عند الحاجة للرجوع، استعد أرشيف ما قبل الكتابة في قاعدة معزولة نظيفة وتحقق منه. تشغيل التطبيق اليومي مستمر على SQLite.
