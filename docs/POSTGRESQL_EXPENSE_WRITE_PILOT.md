# بروفة المصروفات على PostgreSQL

تُجرى البروفة على بيانات اصطناعية ومخطط 029 مستعاد في PostgreSQL منفصل وغير منشور. اضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` للوجهة.

```sh
python -m madar.postgres_write BUNDLE COMPANY ACTOR CATEGORY REQUEST_UUID --operation create-expense --amount 100 --note 'مصروف انتقال' --synthetic
python -m madar.postgres_write BUNDLE COMPANY ACCOUNTANT EXPENSE REVIEW_UUID --operation approve-expense --synthetic
```

المبلغ بوحدات العملة الصغرى، والفئة ضمن فئات الشركة القائمة. للمالك والمحاسب، الصرف من الخزينة يقيد مباشرةً في حدود النقد. للمندوب، الطلب يظل معلقًا ويحجز من متاح العهدة مع طلبات التسليم والمصروفات المعلقة. قبول المحاسب أو المالك يقيد المصروف من العهدة، ورفضه باستخدام `reject-expense` يحرر الحجز. نفس مفتاح العملية يعيد نتيجتها عند تطابق المدخلات.

شغّل `python -m unittest discover -s tests -p test_postgres_expense_write.py -v` على مجموعتين معزولتين. الرجوع باستعادة أرشيف ما قبل الكتابة في وجهة نظيفة. تشغيل HTTP اليومي مستمر على SQLite.
