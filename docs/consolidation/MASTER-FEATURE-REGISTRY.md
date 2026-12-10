# MADAR FINAL — السجل المركزي للقدرات

تمت إعادة فتح 8 أرشيفات. 282 بندًا في سجل القدرات (يتضمن مجموعات واسعة وقدرات فرعية، وليس عدد وظائف مستقلة مثبتة). 10578 تعريفًا برمجيًا مرصودًا عبر الإصدارات، و168 سجل إجراء موثق في خرائط API القديمة.

Candidate 44 أساس مرشح وليس اعتمادًا للإنتاج. Luxe Glass أساسي وSimple Enterprise بديل؛ قاعدة بيانات ومنطق وصلاحيات موحدة.

الجدول التالي سجل نطاق موحد. VERIFY_REUSE = تحقق ثم أعد الاستخدام؛ VERIFY_RECOVER = تحقق من وجود المكافئ ثم استعد السلوك الناقص فقط؛ لا تدّع اكتمال الوظيفة من وجود اسم أو ملف. EXCLUDED يتغلب على أي مصدر قديم.

## الرئيسية

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M001 | نظرة عامة ومقارنة الفترات | C44 | VERIFY_REUSE_OR_RECOVER |
| M002 | يومي والمهام | C44 | VERIFY_REUSE_OR_RECOVER |
| M023 | الإشعارات والتنبيهات | C44 | VERIFY_REUSE_OR_RECOVER |
| M027 | قائمة موافقات موحدة | C44 | VERIFY_REUSE_OR_RECOVER |

## العلاقات

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M003 | ملف العميل | C44 | VERIFY_REUSE_OR_RECOVER |
| M004 | إنشاء عميل واستيراد | C44 | VERIFY_REUSE_OR_RECOVER |
| M006 | تسعير العميل والصنف | C44 | VERIFY_REUSE_OR_RECOVER |
| M016 | الموردون وكشف الحساب | C44 | VERIFY_REUSE_OR_RECOVER |
| M029 | تقسيم العملاء والعملاء المحتاجون اهتمام | C44 | VERIFY_REUSE_OR_RECOVER |
| M030 | بحث جودة البيانات والدمج | C44 | VERIFY_REUSE_OR_RECOVER |

## المالية

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M005 | تحصيل مستقل ورد مبلغ | C44 | VERIFY_REUSE_OR_RECOVER |
| M018 | مدفوعات الموردين | C44 | VERIFY_REUSE_OR_RECOVER |
| M019 | المحافظ والخزينة والعهدة | C44 | VERIFY_REUSE_OR_RECOVER |
| M020 | المصروفات | C44 | VERIFY_REUSE_OR_RECOVER |
| M021 | المحاسبة والتقارير المالية | C44 | VERIFY_REUSE_OR_RECOVER |

## العمليات

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M007 | طلب بيع موحد وعروض | C44 | VERIFY_REUSE_OR_RECOVER |
| M008 | حالات الطلب والتسليم | C44 | VERIFY_REUSE_OR_RECOVER |
| M009 | مرتجع مبيعات | C44 | VERIFY_REUSE_OR_RECOVER |
| M010 | الزيارات والخطة الأسبوعية | C44 | VERIFY_REUSE_OR_RECOVER |
| M011 | GPS ومسارات وتحليل الحركة | C44 | VERIFY_REUSE_OR_RECOVER |
| M012 | النمو والمستهدفات والمناطق | C44 | VERIFY_REUSE_OR_RECOVER |
| M013 | الكتالوج وتعديل الأصناف | C44 | VERIFY_REUSE_OR_RECOVER |
| M014 | المخزون وحركة الصنف والجرد | C44 | VERIFY_REUSE_OR_RECOVER |
| M015 | عهدة الأصناف والتحويلات | C44 | VERIFY_REUSE_OR_RECOVER |
| M017 | الشراء والاستلام الجزئي | C44 | VERIFY_REUSE_OR_RECOVER |
| M033 | طباعة المستندات | C44 | VERIFY_REUSE_OR_RECOVER |

## الإدارة

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M022 | الفريق والأداء | C44 | VERIFY_REUSE_OR_RECOVER |
| M024 | إدارة الشركات وإعدادات الواجهة | C44 | VERIFY_REUSE_OR_RECOVER |
| M028 | تخصيص مسارات وأتمتة متقدمة | C44 | VERIFY_REUSE_OR_RECOVER |
| M032 | مصادقة الإدارة المتقدمة | C44 | VERIFY_REUSE_OR_RECOVER |

## مشترك

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M025 | محرك الإجراءات السياقي | C44 | VERIFY_REUSE_OR_RECOVER |
| M026 | البحث الشامل والمفضلة | C44 | VERIFY_REUSE_OR_RECOVER |
| M031 | أوفلاين والمزامنة | C44 | VERIFY_REUSE_OR_RECOVER |

## العملاء وCRM

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M034 | تطبيع الهاتف | C44 | VERIFY_REUSE |
| M035 | تحديث بيانات الاتصال | C44 | VERIFY_REUSE |
| M036 | استيراد العملاء دفعة واحدة | C44 | VERIFY_REUSE |
| M037 | كشف حساب العميل | C44 | VERIFY_REUSE |
| M038 | جهات اتصال متعددة للعميل | OUT12 | VERIFY_RECOVER |
| M039 | ملاحظات العميل | OUT12 | VERIFY_RECOVER |
| M040 | تعديل جماعي للعملاء | OUT12 | VERIFY_RECOVER |
| M041 | دمج أنشطة العملاء | OUT12 | VERIFY_RECOVER |
| M042 | إعادة تعيين العميل | OUT12 | VERIFY_RECOVER |
| M043 | مراجعة العملاء المكررين | OUT12 | VERIFY_RECOVER |
| M044 | حفظ العروض والفلاتر | OUT12 | VERIFY_RECOVER |
| M045 | تسجيل نتيجة التعامل | OUT12 | VERIFY_RECOVER |
| M046 | تقسيم العملاء إلى مجموعات تحليلية | AF513 | VERIFY_RECOVER |
| M047 | العملاء المحتاجون اهتمام | AF513 | VERIFY_RECOVER |
| M048 | توحيد جغرافيا العملاء | AF513 | VERIFY_RECOVER |

## النمو واكتساب العملاء

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M049 | إعداد المستهدفات | C44 | VERIFY_REUSE |
| M050 | فرص العملاء المحتملين | C44 | VERIFY_REUSE |
| M051 | إنشاء فرصة عميل | C44 | VERIFY_REUSE |
| M052 | متابعة فرصة | C44 | VERIFY_REUSE |
| M053 | تحريك الفرصة بين المراحل | C44 | VERIFY_REUSE |
| M054 | ذكاء إعادة الطلب | OUT12 | VERIFY_RECOVER |
| M055 | إعادة تنشيط العملاء | OUT12 | VERIFY_RECOVER |
| M056 | البيع المتقاطع | OUT12 | VERIFY_RECOVER |
| M057 | فرص تحصيل المديونيات | OUT12 | VERIFY_RECOVER |
| M058 | متابعة عروض الأسعار | OUT12 | VERIFY_RECOVER |
| M059 | قيمة فرص الإيرادات | OUT12 | VERIFY_RECOVER |
| M060 | إدارة حالة فرصة الإيرادات | OUT12 | VERIFY_RECOVER |
| M061 | أدوات تنشيط نقطة البيع POS (تحقق من استقلالها عن الحملات) | OUT12 | VERIFY_RECOVER |

## المبيعات والتسعير

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M062 | سياسة تجارية | C44 | VERIFY_REUSE |
| M063 | إعدادات تسعير الصنف | C44 | VERIFY_REUSE |
| M064 | تخصيص سعر العميل | C44 | VERIFY_REUSE |
| M065 | حل السعر الفعلي | C44 | VERIFY_REUSE |
| M066 | شرائح الأسعار | C44 | VERIFY_REUSE |
| M067 | خصم نقدي ثم خصم نسبي لكل تصنيف | AF22 | VERIFY_RECOVER |
| M068 | بونص لكل تصنيف وتوزيع الخصومات على البنود | AF22 | VERIFY_RECOVER |
| M069 | اختيار السعر المناسب للبيع اليومي | AF22 | VERIFY_RECOVER |
| M070 | الطلب المؤكد كفاتورة وفق السياسة | AF22 | VERIFY_RECOVER |
| M071 | مستند بيع متعدد البنود | C44 | VERIFY_REUSE |
| M072 | قراءة مستند البيع | C44 | VERIFY_REUSE |
| M073 | انتقالات حالة مستند البيع | C44 | VERIFY_REUSE |
| M074 | طباعة المستند | C44 | VERIFY_REUSE |
| M075 | إنشاء عرض سعر | C44 | VERIFY_REUSE |
| M076 | تحويل أو إلغاء عرض سعر | C44 | VERIFY_REUSE |
| M077 | دورة حياة عرض السعر | C44 | VERIFY_REUSE |
| M078 | إجراءات البيع المجمعة | C44 | VERIFY_REUSE |
| M079 | معاينة المخزون قبل تأكيد الطلب | OUT12 | VERIFY_RECOVER |
| M080 | مسودة طلب وتعديلها | OUT12 | VERIFY_RECOVER |
| M081 | بيع مباشر دون عرض سعر | OUT12 | VERIFY_RECOVER |
| M082 | طلب موافقة نقص المخزون | OUT12 | VERIFY_RECOVER |

## التوزيع والمرتجعات

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M083 | نظرة عامة على التسليمات | C44 | VERIFY_REUSE |
| M084 | الطلبات المسلمة | C44 | VERIFY_REUSE |
| M085 | أداء التسليم | C44 | VERIFY_REUSE |
| M086 | طلب مرتجع | C44 | VERIFY_REUSE |
| M087 | استلام كمية المرتجع | C44 | VERIFY_REUSE |
| M088 | اعتماد أو رفض المرتجع | C44 | VERIFY_REUSE |
| M089 | مرتجع على حساب العميل أو فاتورة | AF513 | VERIFY_RECOVER |
| M090 | اعتماد المرتجع مع استلام المخزون | AF513 | VERIFY_RECOVER |

## المشتريات والموردون

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M091 | إضافة مورد | C44 | VERIFY_REUSE |
| M092 | تحقق من الصنف لدى المورد | C44 | VERIFY_REUSE |
| M093 | استلام مشتريات | C44 | VERIFY_REUSE |
| M094 | أمر شراء | C44 | VERIFY_REUSE |
| M095 | استلام أمر شراء | C44 | VERIFY_REUSE |
| M096 | إلغاء أمر شراء | C44 | VERIFY_REUSE |
| M097 | مستند شراء | C44 | VERIFY_REUSE |
| M098 | جدولة وإعادة جدولة التوريد | C44 | VERIFY_REUSE |
| M099 | كشف حساب المورد | C44 | VERIFY_REUSE |
| M100 | فاتورة مورد | C44 | VERIFY_REUSE |
| M101 | فاتورة شراء مجمعة | C44 | VERIFY_REUSE |
| M102 | مدفوعات المورد | C44 | VERIFY_REUSE |
| M103 | رد مبلغ مورد | C44 | VERIFY_REUSE |
| M104 | استلامات غير مفوترة | C44 | VERIFY_REUSE |
| M105 | مرتجع المورد وخصمه | C44 | VERIFY_REUSE |
| M106 | مرتجع استلام غير مفوتر | C44 | VERIFY_REUSE |

## الكتالوج والمخزون

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M107 | دليل المنتجات | C44 | VERIFY_REUSE |
| M108 | تصنيفات المنتجات | C44 | VERIFY_REUSE |
| M109 | تعديل المنتج | C44 | VERIFY_REUSE |
| M110 | وحدات التعبئة والكرتونة | AF513 | VERIFY_RECOVER |
| M111 | الجرد والتسجيل | C44 | VERIFY_REUSE |
| M112 | مراجعة الجرد | C44 | VERIFY_REUSE |
| M113 | الجرد المعلق للعهد | C44 | VERIFY_REUSE |
| M114 | دفتر حركة الصنف | C44 | VERIFY_REUSE |
| M115 | تقييم المخزون | C44 | VERIFY_REUSE |
| M116 | تعديل التكلفة المرجعية | C44 | VERIFY_REUSE |
| M117 | التحقق من موقع المخزون | C44 | VERIFY_REUSE |
| M118 | التحقق من الكمية المتاحة | C44 | VERIFY_REUSE |
| M119 | سياسة موافقة التحويل | C44 | VERIFY_REUSE |
| M120 | إنشاء تحويل مخزون | C44 | VERIFY_REUSE |
| M121 | مراجعة التحويل | C44 | VERIFY_REUSE |
| M122 | تاريخ التحويلات | C44 | VERIFY_REUSE |
| M123 | إعادة جدولة التحويل | C44 | VERIFY_REUSE |
| M124 | تحريك الشحن | C44 | VERIFY_REUSE |
| M125 | تحويلات مجمعة | C44 | VERIFY_REUSE |
| M126 | حوادث شحن المخزون | C44 | VERIFY_REUSE |
| M127 | مراجعة حادثة شحن | C44 | VERIFY_REUSE |
| M128 | تقرير الحوادث وتصديره | C44 | VERIFY_REUSE |
| M129 | مطابقة المخزون | C44 | VERIFY_REUSE |
| M130 | سياسة المخزون وأنماط الموافقة | AF513 | VERIFY_RECOVER |

## التحصيل والعهد والخزينة

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M131 | أرصدة المحافظ | C44 | VERIFY_REUSE |
| M132 | إنشاء محفظة | C44 | VERIFY_REUSE |
| M133 | تخصيص المحفظة | C44 | VERIFY_REUSE |
| M134 | تحويل بين المحافظ | C44 | VERIFY_REUSE |
| M135 | تحصيل مستقل | C44 | VERIFY_REUSE |
| M136 | مراجعة تسليم الأموال | C44 | VERIFY_REUSE |
| M137 | حركات المحافظ | C44 | VERIFY_REUSE |
| M138 | موقف النقدية | C44 | VERIFY_REUSE |
| M139 | رد مبلغ للعميل | C44 | VERIFY_REUSE |
| M140 | طلب تسليم نقدية | C44 | VERIFY_REUSE |
| M141 | اعتماد أو رفض التسليم | C44 | VERIFY_REUSE |
| M142 | عهدة الفريق المشتركة وتحديد صاحب الحساب | AF513 | VERIFY_RECOVER |
| M143 | كشف حساب عهدة الفريق | AF513 | VERIFY_RECOVER |
| M144 | تمييز حالات التحصيل والمراجعة | AF22 | VERIFY_RECOVER |
| M145 | عكس التحصيل | OUT12 | VERIFY_RECOVER |
| M146 | تعديل بيانات التحصيل | OUT12 | VERIFY_RECOVER |
| M147 | متابعة التحصيل المستحق | OUT12 | VERIFY_RECOVER |
| M148 | سياسات وسائل الدفع | OUT12 | VERIFY_RECOVER |
| M149 | تخصيص التحصيل على المديونية | OUT12 | VERIFY_RECOVER |
| M150 | تعديل العهدة | OUT12 | VERIFY_RECOVER |
| M151 | عكس إيصال التحصيل | OUT12 | VERIFY_RECOVER |
| M152 | تسوية عهدة: استعادة الإجراء وفصله عن الإغلاق اليومي | AF22 | VERIFY_RECOVER |

## المالية والمحاسبة

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M153 | تصنيفات المصروفات | C44 | VERIFY_REUSE |
| M154 | تسجيل مصروف | C44 | VERIFY_REUSE |
| M155 | مراجعة المصروف | C44 | VERIFY_REUSE |
| M156 | جرد نقدية مستقل | C44 | VERIFY_REUSE |
| M157 | مراجعة جرد النقدية | C44 | VERIFY_REUSE |
| M158 | شجرة الحسابات | C44 | VERIFY_REUSE |
| M159 | تعديل اسم الحساب | C44 | VERIFY_REUSE |
| M160 | دفتر الحسابات | C44 | VERIFY_REUSE |
| M161 | ميزان المراجعة | C44 | VERIFY_REUSE |
| M162 | المطابقة المالية | C44 | VERIFY_REUSE |
| M163 | فترات الترحيل المحاسبي المستقلة عن الإغلاق اليومي | C44 | VERIFY_REUSE |
| M164 | أعمار المديونيات | C44 | VERIFY_REUSE |
| M165 | مساحة العمل المالية | C44 | VERIFY_REUSE |
| M166 | الأرصدة المدينة | C44 | VERIFY_REUSE |
| M167 | الأرصدة التاريخية والافتتاحية | AF513 | VERIFY_RECOVER |
| M168 | استبدال الأرصدة الافتتاحية بضوابط | AF513 | VERIFY_RECOVER |
| M169 | سجل تعديل المستندات | AF513 | VERIFY_RECOVER |

## العمل الميداني والفريق

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M170 | خطة أسبوعية وإضافة زيارة | C44 | VERIFY_REUSE |
| M171 | حذف عنصر من الخطة | C44 | VERIFY_REUSE |
| M172 | إرسال واعتماد ومراجعة الخطة | C44 | VERIFY_REUSE |
| M173 | تسجيل زيارة | C44 | VERIFY_REUSE |
| M174 | سياسات الأداء | C44 | VERIFY_REUSE |
| M175 | المناطق | C44 | VERIFY_REUSE |
| M176 | احتساب الأداء | C44 | VERIFY_REUSE |
| M177 | إجماليات النشاط | C44 | VERIFY_REUSE |
| M178 | إنشاء فريق | C44 | VERIFY_REUSE |
| M179 | تعيين عضو | C44 | VERIFY_REUSE |
| M180 | سياسة الموقع | C44 | VERIFY_REUSE |
| M181 | تسجيل جهاز وإلغاؤه | C44 | VERIFY_REUSE |
| M182 | جلسة تتبع | C44 | VERIFY_REUSE |
| M183 | إيقاف جلسة تتبع | C44 | VERIFY_REUSE |
| M184 | استقبال أحداث الموقع | C44 | VERIFY_REUSE |
| M185 | مواقع العميل المرجعية | C44 | VERIFY_REUSE |
| M186 | التحقق من نطاق الزيارة والمسافة | C44 | VERIFY_REUSE |
| M187 | تسجيل دليل التحقق | C44 | VERIFY_REUSE |
| M188 | مسارات الحركة وتقسيمها | C44 | VERIFY_REUSE |
| M189 | تحليل دليل الزيارة والموقع | C44 | VERIFY_REUSE |
| M190 | سجل مواقع الزيارات | C44 | VERIFY_REUSE |
| M191 | تقرير جلسات التتبع | C44 | VERIFY_REUSE |

## المتابعات والمهام

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M192 | إنشاء متابعة | C44 | VERIFY_REUSE |
| M193 | تحديث وإعادة جدولة المتابعة | C44 | VERIFY_REUSE |
| M194 | سياسة المتابعات | C44 | VERIFY_REUSE |
| M195 | معالجة المتابعة الفائتة | C44 | VERIFY_REUSE |
| M196 | شاشة يومي دون إغلاق يومي | C44 | VERIFY_REUSE |
| M197 | ترتيب قائمة المهام اليومية | AF22 | VERIFY_RECOVER |

## ذكاء الأعمال والتقارير

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M198 | فرص النمو | C44 | VERIFY_REUSE |
| M199 | مقارنة الفترات والتحليل التجميعي | C44 | VERIFY_REUSE |
| M200 | المناطق حسب العميل | C44 | VERIFY_REUSE |
| M201 | هامش البيع بالتكلفة المرجعية لا صافي الربح | C44 | VERIFY_REUSE |
| M202 | تقارير حركة وأداء الصنف | C44 | VERIFY_REUSE |
| M203 | تقارير مقيدة بنطاق المستخدم | AF513 | VERIFY_RECOVER |

## تخصيص الشركات والأمان

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M204 | إعداد سياسات الوصول | C44 | VERIFY_REUSE |
| M205 | نشر السياسة | C44 | VERIFY_REUSE |
| M206 | صلاحيات فعالة | C44 | VERIFY_REUSE |
| M207 | حماية الإجراءات | C44 | VERIFY_REUSE |
| M208 | إعداد مساحة العمل حسب الدور | C44 | VERIFY_REUSE |
| M209 | نشر إعدادات مساحة العمل | C44 | VERIFY_REUSE |
| M210 | سياسة بيانات الاتصال | C44 | VERIFY_REUSE |
| M211 | صحة المنصة | C44 | VERIFY_REUSE |
| M212 | قواعد تشغيل الشركة والموافقات وتعديل الفواتير | AF513 | VERIFY_RECOVER |
| M213 | إدارة ونشر واستعادة سياسات التشغيل | AF513 | VERIFY_RECOVER |
| M214 | فحص جاهزية الشركة للتشغيل | AF513 | VERIFY_RECOVER |
| M215 | تهيئة الشركة وعقد الإعداد | AF513 | VERIFY_RECOVER |
| M216 | مصادقة إدارية متعددة العوامل | AF513 | VERIFY_RECOVER |
| M217 | ملفات قراءة محدودة الصلاحية | C44 | VERIFY_REUSE |

## Workflow Studio

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M218 | كتالوج مراحل وإجراءات Workflow Studio | AF513 | VERIFY_RECOVER |
| M219 | تعريف مخطط دورة العمل والشروط | AF513 | VERIFY_RECOVER |
| M220 | تنفيذ دورة العمل ومراحلها | AF513 | VERIFY_RECOVER |
| M221 | إصدارات ونشر دورات العمل | AF513 | VERIFY_RECOVER |
| M222 | محاكاة دورة العمل قبل نشرها | AF513 | VERIFY_RECOVER |
| M223 | عقود إجراءات موثقة وصلاحياتها | AF513 | VERIFY_RECOVER |
| M224 | صلاحية الوصول إلى سجل دورة العمل | AF513 | VERIFY_RECOVER |

## Automation Studio

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M225 | أتمتة متابعة الفاتورة والتحصيل والزيارة | C44 | VERIFY_REUSE |
| M226 | تشغيل ومعالجة القواعد | C44 | VERIFY_REUSE |
| M227 | تعطيل قاعدة | C44 | VERIFY_REUSE |
| M228 | أحداث Workflow وإشعار داخل التطبيق | AF513 | VERIFY_RECOVER |
| M229 | تأخير وجدولة ومحاولات إعادة التنفيذ | AF513 | VERIFY_RECOVER |
| M230 | تحديد المستلم | AF513 | VERIFY_RECOVER |
| M231 | قنوات غير مدعومة لا تعتبر منجزة | AF513 | VERIFY_RECOVER |
| M232 | مراقبة تنفيذ الأتمتة وإعادة المحاولة | AF513 | VERIFY_RECOVER |

## UI Studio والواجهة

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M233 | تخصيص القوائم حسب الدور | AF513 | VERIFY_RECOVER |
| M234 | تخصيص بطاقات يومي | AF513 | VERIFY_RECOVER |
| M235 | تخصيص الاختصارات | AF513 | VERIFY_RECOVER |
| M236 | كثافة العرض Compact | AF513 | VERIFY_RECOVER |
| M237 | خدمة حفظ ونشر تخصيص الواجهة | AF513 | VERIFY_RECOVER |
| M238 | إعدادات مظهر الشركة | AF513 | VERIFY_RECOVER |
| M239 | شجرة المنتجات الموحدة | C44 | VERIFY_REUSE |
| M240 | ملخص الفاتورة | C44 | VERIFY_REUSE |
| M241 | مساحة الزيارة | C44 | VERIFY_REUSE |
| M242 | مركز الموافقات | C44 | VERIFY_REUSE |
| M243 | مركز المهام | C44 | VERIFY_REUSE |
| M244 | مركز المبيعات | C44 | VERIFY_REUSE |
| M245 | مركز المشتريات | C44 | VERIFY_REUSE |
| M246 | مركز المخزون | C44 | VERIFY_REUSE |
| M247 | مركز إدارة الشركة | C44 | VERIFY_REUSE |
| M248 | إعدادات المظهر | C44 | VERIFY_REUSE |
| M249 | رموز التصميم المشتركة | DESIGN | VERIFY_ADAPT |
| M250 | قواعد التصميم والقبول البصري | DESIGN | VERIFY_ADAPT |
| M251 | قائمة تشغيل مبسطة حسب الدور | AF22 | VERIFY_RECOVER |
| M268 | مرجع واجهة Luxe Glass السابقة | C25 | VERIFY_REFERENCE |

## Android والمزامنة والإشعارات

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M252 | مركز الإشعارات | C44 | VERIFY_REUSE |
| M253 | تسجيل حدث إشعار | C44 | VERIFY_REUSE |
| M254 | تعليم كمقروء | C44 | VERIFY_REUSE |
| M255 | اشتراك Push | C44 | VERIFY_REUSE |
| M256 | إلغاء اشتراك | C44 | VERIFY_REUSE |
| M257 | تسليم الإشعارات | C44 | VERIFY_REUSE |
| M258 | العمل دون اتصال وقائمة انتظار | AF513 | VERIFY_RECOVER |
| M259 | مراقبة مزامنة العمليات | AF513 | VERIFY_RECOVER |
| M260 | تبعيات العمليات في قائمة الانتظار | AF513 | VERIFY_RECOVER |
| M269 | خدمة التتبع الأصلية في Android | C44 | VERIFY_REUSE |
| M270 | قائمة انتظار أحداث الموقع | C44 | VERIFY_REUSE |
| M271 | تشفير قائمة الانتظار | C44 | VERIFY_REUSE |
| M272 | مزامنة الأحداث من التطبيق | C44 | VERIFY_REUSE |
| M273 | توقيت جلسات التتبع | C44 | VERIFY_REUSE |
| M274 | بناء APK للإصدار الموحد | C44 | VERIFY_REUSE |

## المستندات والاستيراد

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M261 | طباعة فاتورة | C44 | VERIFY_REUSE |
| M262 | طباعة مرتجع | C44 | VERIFY_REUSE |
| M263 | طباعة كشف الحساب | C44 | VERIFY_REUSE |
| M264 | هوية المستندات والشعار | C44 | VERIFY_REUSE |
| M265 | تحديث هوية المستندات | C44 | VERIFY_REUSE |
| M266 | استيراد بيانات بدء التشغيل | AF513 | VERIFY_RECOVER |
| M267 | تصدير المستندات | AF513 | VERIFY_RECOVER |

## البنية التحتية والاختبارات

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M275 | مرجع ترحيل PostgreSQL التاريخي | V107 | VERIFY_REFERENCE |
| M276 | اختبار جاهزية الترحيل والاستعادة | V107 | VERIFY_REFERENCE |
| M277 | عامل النسخ الاحتياطي | C44 | VERIFY_REUSE |
| M278 | فحص مالي ومخزني قبل الإطلاق | C44 | VERIFY_REUSE |
| M279 | قبول الإصدار واختبارات التحقق | DEV27 | VERIFY_REFERENCE |
| M280 | ترحيل PostgreSQL ومطابقة المخطط الحالي | C44 | RELEASE_BLOCKER |

## مستبعد بقرار المالك

| ID | القدرة | المصدر | القرار |
|---|---|---|---|
| M281 | الحملات التسويقية | OUT12 | EXCLUDED |
| M282 | الإغلاق اليومي | C44 | EXCLUDED |

## حدود الجرد

الجرد الساكن لا يثبت تشغيل الوظائف. بعض البنود مجموعات واسعة وبعضها تفاصيل منها؛ لا تُجمع الأعداد باعتبارها وظائف مستقلة. خرائط API التاريخية قد تتضمن مسارات متوقفة أو غير متصلة بالواجهة. فهرس الرموز الآلي لا يلتقط كل صيغة JavaScript/TypeScript أو كل SQL أو كل سلوك ضمني؛ يجب استخدامه لتتبع ما لم يربط بالسجل، وإغلاق كل قرار قبل الإصدار. لم يُدمج الكود ولم تُشغّل اختبارات جديدة.