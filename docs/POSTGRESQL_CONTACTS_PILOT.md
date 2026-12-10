# PostgreSQL 023 | وسائل اتصال العملاء

يحفظ الترحيل الهاتف والعنوان ومراجعة العميل. يبقى الصف المفقود على الافتراضي بمراجعة صفر بينما تحتفظ إزالة الحقول بمراجعتها المسجلة. تحتوي نتائج الترحيل على الأعداد والبصمات دون قيم حقول الاتصال.

جهّز PostgreSQL معزولًا واضبط `MADAR_POSTGRES_DSN` و`MADAR_POSTGRES_SCHEMA` خارج السورس. استخدم لقطة SQLite 47 اصطناعية مستقلة.

```bash
python -m madar.postgres_storage initialize-customer-contacts
python -m madar.postgres_sales_migration dry-run /path/to/synthetic.sqlite3 --customer-contacts
python -m madar.postgres_sales_migration apply /path/to/synthetic.sqlite3 --customer-contacts --synthetic
```

تعيد اللقطة المطابقة `already_imported`. تتطلب اللقطة المختلفة مخططًا منفصلًا. استخدم [دليل النسخ والاستعادة](POSTGRESQL_SALES_RECOVERY.md) لتفعيل القراءة في مجموعة ثانية.

عند تفعيل `--postgres-read-pilot-config` تتحقق قراءة ملف العميل من سلطة التطبيق قبل فتح نطاق شركة وعميل في PostgreSQL. ترفض القراءة المقترنة اختلاف تعيين المندوب أو القيم. تظل الكتابة عبر SQLite. لا يوجد مسار تصدير مخصص لوسائل الاتصال في هذه الشريحة.

للرجوع استخدم 0.104.0 مع SQLite 47 أو استعد نسخة PostgreSQL 022 في وجهة مستقلة.
