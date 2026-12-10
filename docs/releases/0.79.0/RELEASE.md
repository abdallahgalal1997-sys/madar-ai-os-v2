# MADAR AI OS — DEVELOPMENT RELEASE

| الإصدار السابق | الإصدار الحالي | المرحلة | المهام |
|---|---|---|---|
| 0.78.0 | 0.79.0 | Phase 01 — Core Architecture & Production Foundation | P0-DB-004-A، P0-DB-004-B |

## أولًا — ما تم تنفيذه فعليًا

- `madar/postgres_storage.py`: اتصال psycopg اختياري، UTC، مخطط تجربة مستقل، ترجمة فئات SQLSTATE، قراءة REPEATABLE READ READ ONLY، كتابة READ COMMITTED، وقفل advisory لمفتاح الشركة والأمر داخل المعاملة.
- `madar/postgres_migrations/001_commands.sql`: ترقية مرقمة لمرجع الشركات والهوية و`commands/audit/outbox` بقيد فريد مركب ومفاتيح خارجية. PostgreSQL حدثه معرف bigint identity.
- `madar/core.py`: `command/audit` تستخدم عقد بحث وتسجيل صغيرًا. نفس بصمة الطلب وسياسة التكرار والتعارض موجودة في النواة للمحركين. `madar/storage.py` التنفيذ الذي يستخدمه HTTP والعمال. `requirements-postgres.txt` مشغّل اختياري.
- تحققت من ZIP 0.78.0 وبصمته `f55943c2440dc4001c3881625caa5f3f8b9003c82ab9f420bf909c07f2d2a876`، وفصلت الأصل عن التعديل. راجعت ملفات التشغيل والتوثيق وMaster Prompt وخارطة v2.0. التنفيذ تدريجي على Python/SQLite وفق V3.0، مع تجربة PostgreSQL محدودة.

## ثانيًا — الاختبارات الفعلية

Python 3.12.16، SQLite 3.53.1، PostgreSQL 17.12، psycopg 3.2.6، Node v24.22.3. اختبارات SQLite وPostgreSQL محلية ببيانات اصطناعية. خادم PostgreSQL يعمل على loopback فقط مع SCRAM. عُزلت حزم trixie بوضع APT مؤقت وفحص التوقيع، دون تثبيت على النظام. بصمات الحزم وسجلات APT مرفقة. تعذر فتح Unix socket في هذه البيئة، ثم اجتاز الخادم والعميل فحص TCP المحلي.

| التشغيل | مكتشف | بدأ | ناجح | فاشل | أخطاء | متخطّى | Exit |
|---|---:|---:|---:|---:|---:|---:|---:|
| خط الأساس 0.78.0 قبل التعديل | 108 | 108 | 107 | 0 | 0 | 1 | 0 |
| 0.79.0 على نفس الأمر مع PostgreSQL وDSN الاختبار | 118 | 118 | 117 | 0 | 0 | 1 | 0 |
| اختبارات PostgreSQL داخل مجموعة 0.79.0 | 6 | 6 | 6 | 0 | 0 | 0 | 0 |
| عقد SQLite الجديد داخل مجموعة 0.79.0 | 4 | 4 | 4 | 0 | 0 | 0 | 0 |

أمر الأساس والإصدار: `PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests -v`. للإصدار تم ضبط `MADAR_TEST_POSTGRES_DSN` ومجلد psycopg على `PYTHONPATH` في الجلسة المعزولة. `node --check web/app.js` و`node --check web/sw.js` و`python -m compileall -q madar tests` نجحت. سجلات التشغيل: `baseline-tests.log` و`release-tests.log`. تخطى اختبار تشفير Push بسبب غياب pywebpush. لم تُنفّذ اختبارات نقل بيانات بين المحركين أو RLS أو تشغيل الإنتاج أو اختبارات جهاز Android، فهذه الأعمال لم تبدأ أو تعتمد على مراحل لاحقة.

| Test ID | المتطلب | البيانات | المتوقع والفعلي | الدليل والحالة |
|---|---|---|---|---|
| DB79-T01 | 004-A | تهيئة مخطط مرتين ومحاولة كتابة في معاملة القراءة | إصدار 1 مرة واحدة، والكتابة مرفوضة، واتصال UTC | VERIFIED LOCAL، `test_migration_restarts_and_read_is_read_only` |
| DB79-T02 | 004-A | ترقية ثانية مفقودة بعد إنشاء مخطط وتجهيز 001 | إلغاء DDL ورقم الإصدار، ثم نجاح إعادة التهيئة | VERIFIED LOCAL، `test_migration_failure_rolls_back_schema_and_versions` |
| DB79-T03 | 004-B | مفتاح واحد، إعادة الطلب، اختلاف المنفذ أو البيانات، وشركتان | نتيجة واحدة لكل شركة، تعارض عند اختلاف الطلب، والتدقيق والحمولة يطابقان الأصل | VERIFIED LOCAL، `test_replay_checks_actor_and_payload_and_scopes_keys_by_company` على المحركين |
| DB79-T04 | 004-B | FK يفشل عند كتابة نتيجة الأمر بعد التدقيق وOutbox | صفر أثر بعد الفشل، ثم تسجيل واحد بنفس المفتاح عند إعادة المحاولة | VERIFIED LOCAL، `test_constraint_at_final_write_rolls_back_audit_and_outbox_then_retries` على المحركين |
| DB79-T05 | 004-B | اتصالان وطلبان متزامنان بنفس المفتاح | نفس النتيجة للأمرين وصف واحد في كل من الأمر والتدقيق والـOutbox | VERIFIED LOCAL، `test_parallel_retries_commit_one_result_and_one_event` على المحركين |
| DB79-T06 | 004-A/B | اتصال قراءة بينما اتصال آخر يثبت أمرًا | ثبات لقطة القراءة ثم ظهور الأثر في معاملة تالية | VERIFIED LOCAL، `test_read_snapshot_holds_during_concurrent_commit` على المحركين |

## ثالثًا — التغييرات المعمارية

ADR 0002: إبقاء المسارات القائمة على SQLite وتقسيم تجربة PostgreSQL إلى عقد محدود في الأوامر والتدقيق والأحداث. معاملة PostgreSQL تسلسل المنافسين على نفس الشركة والمفتاح دون تشغيل قفل SQLite العام. PostgreSQL identity قد ينتج فجوات بعد التراجع؛ أثر الصفوف محفوظ وفق الاختبارات. لا تغييرات في ملفات SQL الـ47 الخاصة بـSQLite أو قواعد المال. مخطط PostgreSQL التجريبي مستقل عن التطبيق.

## رابعًا — حالة المشروع

004-A و004-B **VERIFIED LOCAL**. 004 الكاملة **PARTIAL** لأن HTTP والعمال وSQL المجال لم تتحول. P0-DB-005 و006 و007 **NOT STARTED**. إثبات فصل مفتاح أمر بين شركتين لا يشكّل إثبات RLS أو صلاحيات PostgreSQL. بوابة الإنتاج مفتوحة.

## خامسًا — التسليم والتشغيل والترقية والرجوع

`MADAR-AI-OS-0.79.0.zip` يحتوي المشروع والاختبارات والتقارير. بصمة ZIP وفحص الأرشيف المستخرج في تقرير تسليم الحزمة.

- تشغيل SQLite المحلي: `python -m madar.server --database ./madar.sqlite3`. لإنشاء حساب جديد أول مرة: `python -m madar.server --create-master master@example.test --database ./madar.sqlite3`.
- ترقية تجريبية: أنشئ نسخة باستخدام `python -m madar.operations backup SOURCE DESTINATION` في 0.78.0 وفحصها باستخدام `python -m madar.operations verify DESTINATION`. شغّل 0.79.0 على النسخة وتحقق من الصحة والمطابقة والعزل. SQLite يظل بالمخطط 47.
- تشغيل PostgreSQL: وثيقة `../../POSTGRESQL_PILOT.md`. بعد ضبط متغيرات الاتصال لمثيل اختبار، `python -m madar.postgres_storage check` و`python -m madar.postgres_storage initialize`. يعاد أمر التهيئة بنفس الإصدار.
- الرجوع: أوقف التجربة، احتفظ بنسخة حديثة من قاعدة SQLite وافحصها، واختبر 0.78.0 على النسخة ثم استخدمه عند الحاجة. لا استرجاع للقطة أقدم يتجاوز حركات لاحقة، ولا حذف لمخطط PostgreSQL من التطبيق.

## سادسًا — اللي جاي

P0-DB-005-A: لقطة SQLite اصطناعية للقراءة فقط، Dry Run وخريطة الجداول الخمسة، ثم اختبار استيراد محدد على PostgreSQL مع الحفاظ على المعرفات والتواريخ وتطابق عدد الصفوف والحمولات عند الإعادة. مسارات المال والمخزون وRLS لها بوابات مطابقة لاحقة. الوثيقة `../../NEXT_EXECUTION_PLAN.md`.
