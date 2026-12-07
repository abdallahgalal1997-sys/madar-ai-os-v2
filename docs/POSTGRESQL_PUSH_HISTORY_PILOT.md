# تجربة PostgreSQL 029 لأرشيف Push

استخدم لقطة SQLite 47 اصطناعية ووجهة PostgreSQL معزولة. احتفظ بملف الأصل وإعدادات الاتصال منفصلة:

```sh
python -m madar.postgres_storage initialize-push-history
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --push-history --fresh-sessions
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --push-history --fresh-sessions --synthetic
```

أعد الاستيراد للتحقق من `already_imported`. احذف `--fresh-sessions` فقط إذا كانت العينة دون جلسات. يتضمن التقرير بصمات الصفوف المنقّحة وعدّها. الحقول غير المؤرشفة هي `session_hash` و`endpoint` و`p256dh` و`auth` و`ack_token` و`key_hash`. نسخة الأرشيف لا تشغّل مزود Push. فحص الجاهزية والتفعيل الفعلي يتطلبان جهازًا وعاملًا واحدًا وخطة للرسائل المعلّقة.

احتفظ بنسخة 028 قبل الترقية على وجهة اختبار. احتفظ بلقطة المصدر الأصلية، وعند الرجوع إلى تشغيل حي مستقبلاً طابق ما أرسله العامل منذ اللقطة قبل بدء عامل واحد.
