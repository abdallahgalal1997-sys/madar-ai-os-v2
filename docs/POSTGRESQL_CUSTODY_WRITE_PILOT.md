# بروفة تحصيل المندوب وتسليم العهدة على PostgreSQL

تُجرى البروفة على بيانات اصطناعية ومخطط 029 مستعاد في PostgreSQL منفصل وغير منشور. يحدد `MADAR_POSTGRES_DSN` الوجهة و`MADAR_POSTGRES_SCHEMA` اسم مخططها. مبالغ الأوامر بوحدات العملة الصغرى. استخدم مفتاحًا مختلفًا لكل إجراء منطقي وكرّره عند إعادة الإرسال.

```sh
python -m madar.postgres_write BUNDLE COMPANY REP CUSTOMER RECEIPT_UUID --operation collect-custody --amount 1000 --synthetic
python -m madar.postgres_write BUNDLE COMPANY REP - REQUEST_UUID --operation request-handover --amount 500 --synthetic
python -m madar.postgres_write BUNDLE COMPANY ACCOUNTANT HANDOVER REVIEW_UUID --operation approve-handover --synthetic
```

يستخدم الرفض `--operation reject-handover` بدل الاعتماد. التحصيل لعميل المندوب المعيّن. طلب التسليم يخصم من المتاح مع مراعاة طلبات التسليم والمصروفات المعلّقة. الاعتماد للمالك أو المحاسب في الشركة، ويسجل مدين الخزينة ودائن عهدة المندوب. الرفض يحرر الحجز، ورصيد العميل يتأثر بالسند وحده.

شغّل `python -m unittest discover -s tests -p test_postgres_custody_write.py -v` مع متغيري مجموعتي الاختبار `MADAR_TEST_POSTGRES_DSN` و`MADAR_TEST_POSTGRES_RESTORE_DSN`. الرجوع باستعادة أرشيف ما قبل الكتابة في قاعدة معزولة نظيفة والتحقق من بصماته. تشغيل HTTP اليومي يستخدم SQLite. التفعيل المرحلي يحتاج قبول بقية الكتابة والجلسات وPush.
