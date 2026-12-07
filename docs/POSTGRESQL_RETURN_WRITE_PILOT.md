# بروفة مرتجع المخزن الرئيسي على PostgreSQL

التجربة على بيانات اصطناعية ومخطط 029 مستعاد في PostgreSQL مختلف عن المصدر وغير منشور. اضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` للوجهة:

```sh
python -m madar.postgres_write BUNDLE COMPANY ACTOR ORDER REQUEST_UUID --operation request-return --qty 2 --synthetic
python -m madar.postgres_write BUNDLE COMPANY ACCOUNTANT RETURN APPROVE_UUID --operation approve-return --synthetic
python -m madar.postgres_write BUNDLE COMPANY ACCOUNTANT RETURN RECEIVE_UUID --operation receive-return --sellable-qty 1 --synthetic
```

الرفض يستخدم `reject-return`. طلب المرتجع يحتاج فاتورة من المخزن الرئيسي، ويأخذ في الحسبان الطلبات القائمة والكميات المرتجعة. المندوب يطلب لعميل معيّن له. المالك أو المحاسب يعتمد أو يرفض أو يستلم. الاستلام يقيد كامل قيمة المرتجع من البيع الأصلي لحساب العميل ويضيف الصالح فقط. رصيد النقد يظل وفق سنداته. عند ترك `--sellable-qty` تُسجّل الكمية كلها صالحة وفق قاعدة SQLite الحالية.

الاختبار `python -m unittest discover -s tests -p test_postgres_return_write.py -v` مع مجموعتي PostgreSQL المعزولتين. الرجوع باستعادة أرشيف ما قبل الكتابة في وجهة نظيفة. الرد النقدي ومرتجع عهدة المندوب والانتقال الفعلي خارج قبول هذه البروفة.
