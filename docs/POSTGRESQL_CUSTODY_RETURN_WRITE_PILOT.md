# بروفة كتابة مرتجع بيع العهدة على PostgreSQL

تعمل البروفة على بيانات اصطناعية ومخطط 029 مستعاد إلى PostgreSQL منفصل وغير منشور. اضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` للوجهة.

```sh
python -m madar.postgres_write BUNDLE COMPANY ACTOR ORDER REQUEST_UUID --operation request-custody-return --qty 2 --synthetic
python -m madar.postgres_write BUNDLE COMPANY ACCOUNTANT RETURN APPROVAL_UUID --operation approve-custody-return --synthetic
python -m madar.postgres_write BUNDLE COMPANY ACCOUNTANT RETURN RECEIPT_UUID --operation receive-custody-return --sellable-qty 1 --stock-destination main --synthetic
```

- الافتراضي في الاستلام هو عهدة المندوب المحددة في البيع. يمكن استخدام `main` أو معرف مندوب من الشركة نفسها. يسجل التالف في مستند المرتجع ويبقى خارج المتاح.
- سعر البيع الأصلي يحدد قيمة المرتجع. عند الاستلام تخفض القيمة رصيد العميل ويظل النقد منفصلًا. الطلب يحجز كمية من حد الفاتورة، والاعتماد يسمح بالاستلام، والرفض باستخدام `reject-custody-return` يحرر كمية المرتجع.
- استخدم مفتاحًا مختلفًا لكل خطوة. عند إعادة إرسال الخطوة نفسها بالمفتاح والمدخلات نفسها يعود الرد السابق. مسار `request-return` وأوامر مراجعته يظل لمرتجع البيع من الرئيسي.
- شغّل `python -m unittest discover -s tests -p 'test_postgres_*return_write.py' -v` على مجموعتين معزولتين. عند الرجوع استعد أرشيف البروفة السابق إلى وجهة نظيفة. التشغيل اليومي عبر HTTP مستمر على SQLite.
