# بروفة الرد النقدي للعميل من الخزينة على PostgreSQL

تُجرى البروفة على بيانات اصطناعية ومخطط 029 مستعاد في PostgreSQL مختلف عن المصدر وغير منشور. اضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` للوجهة:

```sh
python -m madar.postgres_write BUNDLE COMPANY ACTOR CUSTOMER REQUEST_UUID --operation refund-customer --amount 100 --reason 'رد رصيد دائن' --synthetic
```

المبلغ بوحدات العملة الصغرى. المالك أو المحاسب فقط يسجّل السند لعميل داخل الشركة. يتحقق الأمر من رصيد العميل الدائن ونقد الخزينة المتاح. السند مدين لحسابات العملاء ودائن للخزينة، ويُسجل على العميل. تكرار مفتاح العملية بنفس المدخلات يعيد النتيجة، وتغيّر المدخلات مع المفتاح نفسه يُرفض.

الاختبار `python -m unittest discover -s tests -p test_postgres_refund_write.py -v` مع مجموعتي PostgreSQL المعزولتين. الرجوع باستعادة أرشيف ما قبل الكتابة في وجهة نظيفة. التشغيل اليومي يستمر على SQLite.
