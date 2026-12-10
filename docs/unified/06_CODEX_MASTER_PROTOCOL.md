# MADAR UNIFIED OS — MASTER EXECUTION PROTOCOL V1.0

DESIGN LOCK | BACKEND FIRST EVIDENCE | ONE CLICK | ADAPTIVE WORKSPACE | ZERO FEATURE LOSS | SELF-HOSTED | BATCH EXECUTION

## 1. المهمة
نفذ مشروعًا واحدًا بمراحل مترابطة داخل المستودع المستهدف، لا سلسلة نماذج HTML منفصلة. الواجهة MADAR LUXE GLASS هي طبقة عرض وتشغيل حقيقية لجميع القدرات المصرح بها، وليست محاكاة بيانات. لا تكرر وظيفة Backend موجودة. لا تنقل TypeScript إلى Python بالنسخ واللصق. لا تعدّل main ولا بيانات إنتاج؛ ابدأ بفرع عمل مستقل مثل `feature/unified-luxe-glass` بعد التحقق من المستودع وHEAD والاختبارات. إذا وجدت نسخة أحدث من Dev.27، حافظ عليها وأعد مطابقة الخريطة معها؛ لا تعمل downgrade. احتفظ بتصميم ORBIT كبديل دون حذف.

## 2. مصادر التنفيذ
- `MADAR-AI-OS-0.120.0-dev.27-V2.zip`: Python، SQLite schema 55، PostgreSQL pilot. مرجع الأساس المرفق وليس أمرًا بإعادة استبدال المستودع.
- `MADAR-AlFaris-5.1.3.zip`: TypeScript/React/D1؛ مرجع action registry، الصلاحيات، الأتمتة، التخصيص، التسعير، الأوفلاين.
- `Al-Faris-V2-v22-Source.zip`: TypeScript/React/D1؛ مرجع التنقل المتخصص، رحلة اليوم، التحصيل، إدخال المستندات والبحث. مسار platform في الأرشيف stub 404؛ لا تفترض جاهزية هذا المسار.
- ملفات 01–05 و07 في هذه الحزمة. احفظ الخريطة داخل `docs/unified/` وحدثها على نفس branch مع خطوط المصدر الفعلية بعد مطابقة HEAD.

## 3. Information Architecture — قفل المحتوى
خمس مساحات ثابتة في الكمبيوتر: الرئيسية، العلاقات، العمليات، المالية، الإدارة. لكل مساحة قائمة ثانوية قابلة للطي. الشريط العلوي: الشركة، البحث الشامل، التنبيهات، الحساب. رأس الشاشة: عنوان، سياق، إجراء رئيسي، فلاتر. مساحة العمل: المحتوى الرئيس حسب القالب، ولوحة التفاصيل عند الحاجة؛ لا تفرض مؤشرات أو شارتات على كل نموذج.

| مساحة | شاشات معتمدة معماريًا (الإتاحة وفق الصلاحية والوظيفة الفعلية) |
|---|---|
| الرئيسية | Executive Overview / My Day / Attention / Approvals / BI |
| العلاقات | Customers / Customer 360 / Suppliers / Supplier 360 / Prospects / Customer Intelligence |
| العمليات | Sales / Quotes / Orders / Fulfillment / Returns / Field / Territories / Inventory / Procurement |
| المالية | Collections / Receivables / Wallets / Handovers / Expenses / Supplier Accounts / Accounting / Reports |
| الإدارة | Employees / Teams / Targets / Company Settings / Access / Workflow / Appearance / Master Control منفصل |

الموبايل تجربة خاصة بالدور وليست تصغيرًا للكمبيوتر. Dock للمندوب: يومي، العملاء، إضافة سياقية، البيع، العهدة. المالك: الأداء والتنبيهات والموافقات والأقسام المناسبة؛ المحاسب: المالية والموافقات والحسابات. لا تعرض دورًا جديدًا بوصفه مفعلًا إن لم يسمح به نموذج الصلاحيات الحالي. القوالب الستة: Intelligence، Data Workspace، Profile 360، Transaction، Workflow، Field Operations. شاشة واحدة لكل كيان مع deep link ثابت، لا نسخ مكررة من نماذج البيع والتحصيل.

## 4. Content map & 360 contract
- Executive: صافي المبيعات، التحصيل، المرتجعات، المصروفات حسب الفترة؛ شارت رئيسي ومقارنة سابقة، تفصيل حسب اليوم/المندوب/الفريق/الصنف/العميل حسب API. لا تطلق صافي ربح محاسبي على reference margin؛ تعرض التكلفة المفقودة وتغطية التقييم. كل رقم قابل للتفصيل في السجلات المصرح بها.
- Customer 360: الاسم والحالة والاتصال والمندوب والموقع عند توافرهم، رصيد وكشف حساب، إجراءات بيع/عرض/تحصيل/مرتجع/زيارة/متابعة/اتصال/موقع حسب القدرة الفعلية. تبويبات النشاط والحساب والطلبات والزيارات والمتابعات والتسعير، بدون إعادة اختيار العميل. مرتجع لا يفتح POST إلا بعد اختيار الطلب/السطر المسموح، وليس مرتجع حساب عام مخترعًا.
- Order 360: رأس المستند والسطور والإجمالي، الحالة والتاريخ، خط سير المراحل، سجل الحركة، الإجراءات المسموحة. التحصيل مستقل عن الفاتورة، مع ربط سياقي عند السماح. لا تحسب المال مرتين.
- Product 360: بيانات الصنف والأسعار والوحدات والرصيد والمحجوز والمتاح والجرد وسجل الحركة حسب API؛ التكلفة مقيدة.
- Supplier 360: الرصيد وكشف الحساب، طلبات الشراء والاستلام والفواتير والمدفوعات والمرتجع. منع تجاوز الكمية المستلمة.
- Employee/Territory 360: المستهدفات، الزيارات، التغطية، الأداء والعهد وفق نطاق البيانات، وربط المسار فقط عند توافر بياناته. لا تتبع خارج ساعات العمل أو دون صلاحية.
- Finance 360: الخزينة والمحافظ والتحصيل والتسوية والمصروفات وكشف الحساب والدفاتر حسب الصلاحيات؛ سجل الحركة وليس مجموعات أرقام وهمية.

## 5. One Click engine
انشئ registry واحدًا لكل إجراءات الواجهة. الحد الأدنى للعقد: actionId ثابت، entityType، requiredContext، labelAr/En، endpointBuilder، method، payloadSchema، eligibility (role + server access + record ownership/state + feature toggle)، confirmPolicy، cacheInvalidation، errorHandling، idempotencyPolicy، sourceRef، acceptanceTest. تحقق من handler الفعلي قبل تعبئة الحقول؛ غير المحقق يبقى hidden/unavailable ولا يطلق طلبًا عشوائيًا. لا تستنتج الصلاحية من اسم الدور أو مجرد وجود endpoint. افتح الإجراء بضغطة واحدة مع السياق جاهزًا؛ إتمام العمليات المالية يتطلب المراجعة والتأكيد والتحقق من السيرفر. امنع التكرار عبر المفتاح المتطابق عند إعادة المحاولة حسب core.command، ولا تفترض أن جميع POST المبكرة تمر عبره. احتفظ بحالة القائمة والفلاتر عند إغلاق التفاصيل. الإجراءات العامة في command palette تستخدم registry نفسه. لا تستخدم صلاحيات AlFaris النصية مباشرة في Dev.27.

### أمثلة مصدرية، ليست allowlist نهائية
| action | API (company-scoped) | شرط إضافي |
|---|---|---|
| customer.open | GET /customers/{customer}/profile | permitted_customer؛ restricted read profiles لها API خاص |
| customer.statement | GET /customers/{customer}/statement | نفس scope + قراءة مصرح بها |
| sale.create | POST /sales-documents/orders | payload من sales_documents.create، وموافقة collections إضافية إذا تضمن receipt_amount |
| collection.create | POST /customers/{customer}/receipts | collections + customer scope + core.receive |
| order.advance | POST /orders/{order}/{action} | state/role/group؛ action whitelist من المصدر |
| visit.record | POST /visits | rep، سياق موقع حسب policy |
| followup.complete | POST /followups/{id}/complete | handler ownership/state |
| purchase.receive | POST /purchase-orders/{id}/receive | owner/accountant + procurement enabled |

كل مسار مختصر أعلاه يُسبق `/api/v1/companies/{company}`. لا ترسل حقولًا غير مثبتة في الكود؛ اعمل contract tests لكل payload وسلوك الرد. API موحدة في Frontend؛ الـBackend مصدر الحقيقة، وليس local state أو حسابات تجريبية.

## 6. LUXE GLASS Design System — قفل التجربة
- Obsidian/Midnight (dark)، Ivory/Platinum (light)؛ تغيير الثيم لا يغير مكان عناصر أو صلاحيات. قيم الألوان السابقة مقترحة وتُراجع contrast قبل الاعتماد. زجاج حقيقي محدود للشريط والتنقل والفلاتر والـsheets؛ fallback opaque للأجهزة الضعيفة، لا blur لكل سطح. Solid للبيانات، metallic accent للإجراء الرئيسي. لا card grid افتراضي.
- أرقام مالية واضحة، خط عربي واحد مع fallback محلي قانوني، RTL/LTR صحيح، tabular numbers، spacing grid 4/8، أيقونات خطية موحدة. لا شعارات مولدة تلقائيًا أو تبديل هوية غير مصرح.
- شارتات موحدة مع axis/tooltip/units/period/empty/loading/error، drill-down حقيقي، تقليل الحركة. استخدم منحنى لا يخدع في قيمة النقاط أو المحور، ولا تجمع فترات مختلفة. لا chart decoration بلا قرار عملي.
- الحركة: ضغط 100–120ms، tabs 180ms، drawer 240ms، sheet 280ms، chart 350ms أهداف قابلة للضبط؛ honor reduced-motion. أزرار لمس 44px، keyboard focus، contrast WCAG AA، لا تعتمد على اللون وحده. أداء الموبايل أولًا؛ virtualize عند الحاجة، lazy load، abort stale requests.
- قبل التعميم: نموذج مرجعي من ثلاث شاشات Executive / Customer360 / Active Visit باستخدام بيانات اختبار من API، معاينة 390x844 و1440x900، RTL/LTR، الثيمات الأربعة. اعتماد الشكل من المستخدم قبل استبدال الواجهة الحالية على نطاق واسع. لو Figma غير متاح لا تدعِ كتابة تصميم فيه؛ screenshots واضحة من branch اختبار. لا تعيد بناء الهوية عند كل شاشة.

## 7. مراحل التنفيذ داخل نفس المشروع
A. Baseline audit: جرد API + payload + permission + view + existing tests على HEAD. احتفظ بمخرجات مقارنة Dev.27 مع HEAD. اختبر تشغيل الأصل قبل تغيير، لا تختصر الحصر إلى ملفات أسماء فقط.
B. Contract + architecture: إصدار registry وعقود API موحدة، route/feature manifest، RBAC matrix لكل action مع اختبارات رفض عبر tenant/role/record/state؛ تغطية مقروءة قبل exposure. أي فجوة تصنف reuse/compose/port/build/defer مع مبررات.
C. Design foundation + shell: tokens والمواد والثيمات وcomponents، nav حسب الصلاحية، command palette، drawers، mobile dock. النموذج المرجعي واعتماد بصري (بوابة، لا تعطّل اختبارات مستقلة).
D. UI migration batches: (D1) Customer360 + sales + collection + my day؛ (D2) inventory + procurement + order fulfillment + returns؛ (D3) finance + accounting + BI + drilldowns؛ (D4) management + Master + notifications + permissions. طبق كل مجموعة كاملة ثم اختبارات تكامل؛ أعد استخدام الوظائف من السورس ولا تتوقف عند شكل الشاشة.
E. Legacy concepts بعد إثبات gap: action registry versions، approval aggregation، customer attention/cohorts، search، price/pack rules، workflow simulation، offline. لا تستورد D1 data schema أو auth كاعتماد إنتاجي. احفظ قواعد الحساب في Backend. التوسعة التي تغير المحاسبة أو صلاحيات أو schema تحتاج ADR + migration reversible/forward recovery + اختبارات، واعتماد قبل cutover.
F. Release gates: اختبار regression كامل، Playwright للأدوار والثيمات وRTL والموبايل؛ Android physical acceptance، backup/restore، HTTPS، PostgreSQL parity إن كان مطلوبًا لقطع SQLite، reconciliation وعزل tenant. لا Stable حتى تغلق الموانع. حزمة إصدار قابلة للاستضافة الذاتية مع release notes وأدلة test logs.

## 8. ضوابط الكريدت وعدم التكرار
استعمل الخريطة لتحديد الملفات ذات الصلة؛ لا تعيد قراءة الأرشيفات كلها لكل batch. سجل `docs/unified/STATE.md` فيه HEAD/version، completed IDs، verified tests، open gaps، next batch. اعمل التغييرات المترابطة مرة واحدة، شغّل targeted tests أثناء التطوير وfull suite عند بوابات القبول، لا تدّع النجاح دون logs. لا تعد بناء تطبيق Android لمجرد CSS أو تغيير وثائق. لا تستهلك وقتًا في إعادة إنشاء mock HTML. ثبّت `AGENTS.md` وفق قواعد المستودع، لا تمحُ قواعد موجودة. كل commit محدد ومع rollback واضح. إذا تعذر عامل خارجي (Gradle/Figma/PG/physical device) سجله كـBLOCKED وليس PASS؛ أكمل ما لا يعتمد عليه.

## 9. تعريف DONE
ميزة DONE فقط إذا ثبتت بعقد API + صلاحيات وأمان + واجهة متاحة حسب الدور + اختبار happy/negative path + عرض responsive + reconciliation عند تأثير مالي/مخزني + دليل قابل للمراجعة. ما لم يثبت يبقى mapped أو candidate أو blocked. لا نشر تلقائي ولا merge main بدون الموافقة. المطلوب في أول تشغيل: جرد HEAD، تقرير الاختلافات، وتحديث الخريطة ثم بدء العمل في الفرع المعزول بناء على الموجود؛ لا استبدال عشوائي للسورس.
