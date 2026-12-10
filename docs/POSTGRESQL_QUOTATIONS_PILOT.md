# PostgreSQL 026 | عروض الأسعار

ترحّل الشريحة رقم العرض وتاريخه والعميل والصنف والكمية وسعر الوحدة وقت الإصدار وحالته والطلب الناتج. يُشتق انتهاء الصلاحية عند القراءة. يقارن المستورد العرض المحوّل بالطلب في العميل والصنف والكمية والإجمالي.

جهّز PostgreSQL معزولًا واضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` خارج السورس. استخدم لقطة SQLite 47 اصطناعية مستقلة.

```bash
python -m madar.postgres_storage initialize-quotations
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --quotations
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --quotations --synthetic
```

تعيد اللقطة المطابقة `already_imported`. استخدم مخططًا آخر للّقطة المختلفة. [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md).

عند تفعيل `--postgres-read-pilot-config` يقارن التطبيق القائمة والملف والطباعة بعد التفويض. تظل الكتابة والتحويل على SQLite، ويوقف الفرق القراءة المقترنة. للرجوع استخدم 0.107.0 مع SQLite 47 أو استعد نسخة PostgreSQL 025 في وجهة مستقلة.
