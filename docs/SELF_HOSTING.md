# استضافة مدار على سيرفر مستقل

الحزمة تشغّل مدار على جهاز أو VPS تملكه. تعمل نسخة SQLite الحالية بتطبيق واحد ووحدة تخزين دائمة. الوصول العام عبر Caddy، ويظل منفذ تطبيق Python داخل شبكة الحاويات. يوفر Caddy شهادة HTTPS وتجديدها تلقائيًا للدومين العام الموجّه للسيرفر. [متطلبات HTTPS في Caddy](https://caddyserver.com/docs/automatic-https)

## أول تشغيل

1. جهّز Linux عليه Docker وDocker Compose، ووجّه سجل DNS للدومين إلى عنوان السيرفر، واسمح بالوصول إلى المنفذين 80 و443.
2. فك الحزمة على السيرفر وافتح مجلد `madar-ai-os`.
3. انسخ ملف الإعدادات واكتب الدومين في `MADAR_DOMAIN` بدون بروتوكول أو مسار. اترك اسم قاعدة البيانات الافتراضي عند بدء شركة أو بيئة جديدة.

```sh
cp .env.example .env
# عدّل MADAR_DOMAIN في .env
docker compose config --quiet
docker compose build app
docker compose run --rm --no-deps app python -m madar.server --create-master admin@example.com
docker compose up -d
docker compose ps
```

يطلب أمر إنشاء الماستر كلمة المرور في الطرفية. افتح الدومين عبر HTTPS وسجّل الدخول بالحساب الذي أنشأته. يمكن مراجعة الجاهزية من `/readyz` وحالة الخدمة من `/healthz`.

تبقى قاعدة البيانات في وحدة `madar_data` منفصلة عن الحاوية. وتبقى بيانات شهادات Caddy في وحدتيه. أوامر التشغيل المعتادة تعتمد على وحدات التخزين المسماة. [وحدات التخزين الدائمة في Docker Compose](https://docs.docker.com/compose/gettingstarted/)

## فحص قبول النشر

شغّل الأمر التالي من مجلد النسخة التي تريد قبولها. الأمر يختبر عنوان الاستخدام من جهة العميل، لذلك يُفضّل تشغيله أيضًا من شبكة خارج السيرفر عند أول نشر.

```sh
python -m madar.deployment_check https://madar.example.com --verify-redirect --wait 90
```

يتحقق الفحص من شهادة HTTPS واسم الدومين، ومن تحويل HTTP إلى HTTPS عند إضافة الخيار، ثم من حالة الخدمة وجاهزية قاعدة البيانات ورقم الإصدار وملفات الواجهة. يراجع كذلك أن الواجهة البرمجية الخاصة بالحساب ترفض طلبًا دون جلسة. كل الطلبات للقراءة فقط. يدعم `--ca-file` بيئات الشهادات الخاصة باستخدام ملف السلطة الموثوقة، ويدعم `--allow-http-loopback` أثناء التطوير المحلي. [التحقق من الشهادات في Python](https://docs.python.org/3/library/ssl.html#ssl.create_default_context)

## تنبيهات الموبايل على Chrome لأندرويد

تحتاج الخدمة إلى مدار على عنوان HTTPS. يعمل استقبال التنبيه من خلال Service Worker عند وصول رسالة Push. يحتاج الجهاز اتصالًا بالإنترنت، وتتحكم صلاحيات Chrome وأندرويد في ظهور التنبيه على شاشة القفل. [Push في Service Worker](https://developer.mozilla.org/en-US/docs/Web/API/ServiceWorkerGlobalScope/push_event)

فعّل عامل الإرسال الاختياري مرة واحدة على السيرفر:

```sh
umask 077
python -m pip install -r requirements-push.txt
python -m madar.web_push keys .env.push
docker compose --env-file .env --env-file .env.push --profile push up -d --build
docker compose --env-file .env --env-file .env.push --profile push logs --tail=30 push
python -m madar.deployment_check https://madar.example.com --verify-redirect --verify-push --wait 90
```

يتحقق `--verify-push` من ملف Service Worker وآخر إشارة تشغيل من عامل الإرسال خلال دقيقة، مع مطابقة مفتاحه لإعدادات التطبيق. فحص الجاهزية يتأكد من عمل العامل، واختبار الموبايل يتحقق من التوصيل والعرض.

احتفظ بملف `.env.push` باعتباره سرًا للسيرفر. استخدم ملفي الإعدادات عند تشغيل Compose أو ترقيته مع خدمة Push. بعد التشغيل، افتح مدار على Chrome في أندرويد، ومن «الإشعارات» اضغط «تفعيل تنبيهات الموبايل»، واسمح بالإشعارات. افتح إعدادات إشعارات شاشة القفل إذا كانت مخفية.

١. اضغط «إرسال تنبيه تجريبي» واقفل الشاشة فورًا. أول محاولة إرسال تبدأ بعد ١٥ ثانية على الأقل. عامل Push يفحص قائمة الإرسال كل ١٥ ثانية عند خلوّه من المهام السابقة.
٢. راقب ظهور التنبيه على شاشة القفل، ثم ارجع إلى «الإشعارات» واضغط «تحديث الحالة» لو لزم الأمر. «خدمة الإرسال قبلت التنبيه» تعني قبول الرسالة، و«المتصفح أكّد عرض التنبيه التجريبي» تعني نجاح طلب عرض الإشعار على الجهاز. ظهور محتواه على شاشة القفل تحدده إعدادات الجهاز.
٣. لاختبار إشعار العمل أيضًا، نفّذ إجراء يوجّه إشعارًا للحساب، مثل اعتماد خطة زيارة من حساب المحاسب، بينما شاشة المندوب مقفولة والجهاز متصل بالإنترنت.

يمكن طلب تنبيه تجريبي مرة كل دقيقة لكل متصفح مسجّل. الانتظار لتأكيد العرض ينتهي بعد ١٥ دقيقة. التنبيه التجريبي لا يظهر في صندوق إشعارات العمل.

ينقل التنبيه رسالة عامة إلى الجهاز. يتم استعراض التفاصيل داخل مدار بعد الدخول. بدء الاشتراك يخص الأحداث الجديدة، وإيقافه أو تسجيل الخروج يفصل المتصفح. بعد استعادة قاعدة البيانات يفعل المستخدمون تنبيهات أجهزتهم مرة أخرى.

## النسخ الاحتياطي التلقائي

تبدأ خدمة `backup` بعد جاهزية التطبيق. تحفظ أول نسخة، ثم تحفظ نسخة كل 24 ساعة افتراضيًا، وتحتفظ بآخر 7 نسخ. تتحقق من سلامة النسخة الجديدة قبل تدوير الأقدم. بعد إعادة التشغيل يستمر الموعد من أحدث ملف محفوظ. النسخ محفوظة في وحدة `madar_backups` على نفس السيرفر. [ترتيب بدء الخدمات في Docker Compose](https://docs.docker.com/compose/how-tos/startup-order)

يمكن تغيير المدة والعدد من `MADAR_BACKUP_INTERVAL_HOURS` و`MADAR_BACKUP_RETAIN` في `.env`. لتطبيق الإعدادات أو أخذ نسخة فورية ومراجعة آخر اسم:

```sh
docker compose up -d backup
docker compose logs --tail=30 backup
docker compose exec backup python -m madar.backup_worker --once
docker compose exec backup python -m madar.backup_worker --healthcheck
```

لتصدير أحدث نسخة إلى جهاز آخر أو إلى مساحة تخزين خارج السيرفر، ابدأ بإنشاء الملف المحلي بالأوامر التالية:

```sh
latest=$(docker compose exec -T backup python -m madar.backup_worker --healthcheck) || exit 1
(umask 077; docker compose exec -T backup cat "/var/lib/madar-backups/$latest" > "$latest")
```

## أخذ نسخة احتياطية ونقلها

تنجز الأوامر نسخة متسقة من ملف SQLite حتى أثناء التشغيل، ثم تتحقق من سلامتها وعلاقاتها. اختر اسمًا جديدًا لكل نسخة.

```sh
docker compose exec app python -m madar.operations backup \
  /var/lib/madar/madar.sqlite3 /var/lib/madar/backup-2026-11-30.sqlite3
docker compose exec app python -m madar.operations verify /var/lib/madar/backup-2026-11-30.sqlite3
(umask 077; docker compose exec -T app cat /var/lib/madar/backup-2026-11-30.sqlite3 > backup-2026-11-30.sqlite3)
```

عدّل مسار المصدر إذا غيّرت `MADAR_DB_FILENAME`. احتفظ بالنسخة المصدّرة خارج نفس السيرفر، وتعامل معها كملف بيانات شركة.

## الاستعادة على قاعدة منفصلة

تكتب الاستعادة إلى ملف جديد وتتحقق منه، وتلغي جلسات الدخول المنقولة مع النسخة. للتبديل على نفس السيرفر، أوقف استقبال العمليات أثناء التبديل حتى يبدأ التطبيق على قاعدة الاستعادة.

```sh
docker compose exec -T app sh -c 'umask 077; cat > /var/lib/madar/imported.sqlite3' < backup-2026-11-30.sqlite3
docker compose exec app python -m madar.operations restore \
  /var/lib/madar/imported.sqlite3 /var/lib/madar/restored.sqlite3
docker compose stop proxy backup
# غيّر MADAR_DB_FILENAME في .env إلى restored.sqlite3
docker compose up -d --force-recreate app proxy backup
docker compose exec backup python -m madar.backup_worker --once
docker compose ps
```

راجع الجاهزية ثم سجّل الدخول مجددًا وطابق بيانات الشركات والأرصدة. يبقى ملف القاعدة السابق في الوحدة لحد ما تعتمد الاستعادة.

## تحديث إصدار

صدّر نسخة احتياطية قبل التحديث. استبدل ملفات المصدر بالحزمة الجديدة واحتفظ بملف `.env` ووحدات البيانات. أعد بناء التطبيق وشغّله. يطبّق مدار ترقية قاعدة البيانات عند بدء التشغيل.

```sh
docker compose up -d --build
docker compose ps
python -m madar.deployment_check https://madar.example.com --verify-redirect --wait 90
```

## تشغيل محلي أو خلف وكيل موجود

التشغيل المحلي يبدأ بواسطة `python -m madar.server` ويستمع على `127.0.0.1` افتراضيًا. يمكن تحديد مسار البيانات والبروتوكول العام والمنفذ بواسطة `MADAR_DATABASE` و`MADAR_PUBLIC_ORIGIN` و`MADAR_PORT` و`MADAR_BIND`. يتطلب الاستماع خارج loopback عنوان HTTPS عامًا في الإعدادات، ويحتاج وضع الاستضافة إلى وكيل HTTPS أمام التطبيق.

حزمة هذه النسخة تشغيل مستقل أحادي الخادم على SQLite. PostgreSQL والعقد المتعددة وتدقيق الإنتاج تحت الحمل لها مرحلة توسع مستقلة.

## فحص الاستعادة والترحيل قبل الترقية (V2 Dev.25)
راجع `docs/V2_INFRASTRUCTURE_DEV25.md` لتجربة استرجاع مع مقارنة جميع الجداول، وفحص سلامة أحدث نسخة باستخدام `python -m madar.backup_worker --verify-latest`. التشغيل الفعلي ما زال على SQLite؛ أرشيف PostgreSQL التجريبي ليس بديلًا لقاعدة التشغيل.
