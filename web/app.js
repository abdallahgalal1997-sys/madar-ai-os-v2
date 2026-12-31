// Shared presentation selection model (no API or business writes).
const MadarExperiences = (()=>{
  const options=Object.freeze([
    Object.freeze({id:'luxe',name:'Luxe Glass',label:'زجاج فاخر',caption:'مساحات عمل وقائمة مزدوجة'}),
    Object.freeze({id:'simple',name:'Simple Enterprise',label:'إدارة مؤسسية',caption:'تبويبات أفقية وجداول كثيفة'}),
    Object.freeze({id:'command',name:'Operations Command',label:'قيادة العمليات',caption:'مسارات عمل وتنقل سياقي'}),
    Object.freeze({id:'productivity',name:'Productivity Workspace',label:'مساحة الإنجاز',caption:'قائمة مختصرة وإجراءات مباشرة'})
  ]);
  const valid=id=>options.some(o=>o.id===id);
  const select=(query,stored)=>valid(query)?query:valid(stored)?stored:'luxe';
  const grouped=id=>id==='luxe'||id==='command';
  const visible=(mode,ids,active,areas,drawer=false)=>{
    const area=areas.find(a=>a[3].includes(active));
    return !drawer&&grouped(mode)&&area?ids.filter(id=>area[3].includes(id)):[...ids];
  };
  return Object.freeze({options,valid,select,grouped,visible});
})();
// All four experiences share the complete Candidate 44 workspace. The old
// non-Luxe implementation is retained as an explicit diagnostic reference only.
const requestedUI = new URLSearchParams(location.search).get('ui');
// Explicit staging preview; never changes the saved legacy presentation.
const operatingPreview = requestedUI === 'operating';
const luxePreview = new URLSearchParams(location.search).get('ui') === 'luxe' || (requestedUI !== 'legacy' && /^https?:$/.test(location.protocol));
// Device-local appearance for the explicit Unity preview; no business writes or schema change.
const unityPalettes=Object.freeze([
 ['royal','كحلي ملكي'],['titanium','تيتانيوم'],['emerald','زمردي'],['amethyst','بنفسجي'],['burgundy','خمري'],['pearl','لؤلؤي']
]);
function unityAppearance(account,settings){
 const fallback={palette:'royal',mode:settings?.mode==='dark'?'dark':'light'};
 if(!account)return fallback;
 try{const saved=JSON.parse(localStorage.getItem('madar-unity-appearance:'+account)||'null');
 return {palette:unityPalettes.some(p=>p[0]===saved?.palette)?saved.palette:'royal',mode:['dark','light'].includes(saved?.mode)?saved.mode:fallback.mode};}catch{return fallback;}
}
function unitySetAppearance(account,settings,patch={}){
 const current=unityAppearance(account,settings),next={...current,...patch};
 if(!unityPalettes.some(p=>p[0]===next.palette))next.palette='royal';
 if(!['dark','light'].includes(next.mode))next.mode='light';
 try{if(account)localStorage.setItem('madar-unity-appearance:'+account,JSON.stringify(next));}catch{}
 document.documentElement.dataset.madarPalette=next.palette;
 document.documentElement.dataset.theme=next.mode==='dark'?'navy':'classic';return next;
}
const experienceStorageKey = 'madar-ui-experience-v102';
let savedExperience;try{savedExperience=localStorage.getItem(experienceStorageKey);}catch{}
let activeExperience = operatingPreview ? 'operating' : MadarExperiences.select(requestedUI,savedExperience);
if(luxePreview){document.documentElement.dataset.ui='luxe';document.documentElement.dataset.experience=activeExperience;}
function experienceName(){return operatingPreview?'مساحة العمل':MadarExperiences.options.find(o=>o.id===activeExperience).name;}
function changeExperience(id){
  if(operatingPreview||!MadarExperiences.valid(id)||!luxePreview)return;
  activeExperience=id;document.documentElement.dataset.experience=id;
  try{localStorage.setItem(experienceStorageKey,id);}catch{}
  if(/^https?:$/.test(location.protocol)){const url=new URL(location.href);url.searchParams.set('ui',id);history.replaceState(null,'',url);}
  document.querySelectorAll('.experience-name').forEach(n=>n.textContent=experienceName());
  document.querySelectorAll('.experience-picker').forEach(n=>n.value=id);
  document.querySelector('#workspace .v2-shell')?.dispatchEvent(new Event('madar-experience-change'));
}
function experienceControl(){
  if(operatingPreview||!luxePreview)return '';
  const picker=el('select',{className:'experience-picker',onchange:()=>changeExperience(picker.value)},
    MadarExperiences.options.map(o=>el('option',{value:o.id},o.name)));
  picker.value=activeExperience;picker.setAttribute('aria-label','تجربة واجهة مدار');
  return el('label',{className:'experience-control'},el('span',{},'الواجهة'),picker);
}
const workspace = document.querySelector('#workspace');
const session = document.querySelector('#session');
const brand = document.querySelector('.brand');
const notice = document.querySelector('#notice');
const operatingIndicator=document.getElementById('madar-connectivity');
const operatingLiveSummary=document.getElementById('madar-live-summary');
let operatingConnectionObserver;
function restoreOperatingStatus(){
  operatingConnectionObserver?.disconnect();operatingConnectionObserver=null;
  if(operatingIndicator&&operatingLiveSummary){notice.before(operatingIndicator,operatingLiveSummary);}
}
function operatingStatusControl(){
  const dot=el('span',{className:'operating-connection-dot'});
  const label=el('span',{className:'operating-connection-label'});
  const summary=el('summary',{},dot,label);summary.setAttribute('aria-live','polite');
  const detail=el('details',{className:'operating-connection'},summary,
    el('div',{className:'operating-popover operating-connection-body'},el('h2',{},'حالة الاتصال'),operatingIndicator,operatingLiveSummary));
  function update(){
    const state=operatingIndicator.dataset.connection;
    const stale=Boolean(operatingLiveSummary.querySelector('button'));
    detail.dataset.connection=stale?'stale':state||'checking';
    label.textContent=stale?'تحديث متاح':state==='ONLINE'?'متصل':state==='OFFLINE'?'غير متصل':state==='SYNC ERROR'?'تعذر التحديث':'جارٍ التحقق';
    summary.title=label.textContent;summary.setAttribute('aria-label','حالة الاتصال: '+label.textContent);
  }
  operatingConnectionObserver=new MutationObserver(update);
  operatingConnectionObserver.observe(operatingIndicator,{attributes:true,childList:true,subtree:true});
  operatingConnectionObserver.observe(operatingLiveSummary,{attributes:true,childList:true,subtree:true});
  update();return detail;
}
function operatingAccountControl(activeUser,logout){
  const summary=el('summary',{},el('span',{className:'operating-avatar'},uiIcon('person')),el('span',{className:'operating-account-label'},'حسابي'),uiIcon('arrow'));
  summary.setAttribute('aria-label','حسابي وإعدادات المظهر');
  const content=el('div',{className:'operating-popover operating-account-body'},el('div',{className:'operating-account-identity'},el('strong',{},'حسابي'),el('bdi',{},activeUser.email)),appearanceControls(activeUser),logout);
  const details=el('details',{className:'operating-account'},summary,content);
  details.addEventListener('keydown',e=>{if(e.key==='Escape'&&details.open){e.preventDefault();details.open=false;summary.focus();}});
  return details;
}
const roles = {owner:'مالك', accountant:'محاسب', rep:'مندوب'};
const states = {waiting:'بانتظار الاعتماد', invoiced:'مفوتر',
  preparing:'قيد التجهيز', ready:'جاهز للشحن', shipped:'تم الشحن', cancelled:'ملغى'};
const errors = {
  invalid_loss_reason:'اكتب سبب عدم إتمام التعاقد.', invalid_next_followup:'راجع تاريخ المتابعة القادمة.', invalid_proposal:'راجع تفاصيل العرض المبدئي.',
  wallet_count_unsupported:'الجرد الإجمالي غير متاح عند وجود أرصدة موزعة. جرد الحسابات المستقلة لم يُنفذ بعد.',
  wallet_main_insufficient:'رصيد الخزينة الرئيسية غير كافٍ. حوّل الرصيد من الحساب المناسب أولًا.',
  wallet_insufficient_balance:'رصيد الحساب المصدر غير كافٍ.', wallet_same_account:'اختر حسابين مختلفين.', wallet_name_exists:'اسم الحساب مستخدم بالفعل.', wallet_not_found:'الحساب المالي غير موجود.',
  commercial_limit:'الخصم أو البونص يتجاوز صلاحية المندوب.',
  sales_pack_changed:'عدد القطع بالكرتونة اتغير. حدّث البيانات.',
  invalid_sales_quantity:'راجع الكمية والبونص؛ الحد 10000 قطعة لكل صنف.',
  invalid_sales_unit:'وحدة البيع غير متاحة لهذا الصنف.',
  invalid_sales_discount:'خصم الوحدة لازم يكون أقل من سعرها.',
  sales_receipt_requires_invoice:'التحصيل المصاحب متاح بعد إصدار الفاتورة فقط.',
  invalid_sales_batch:'أضف من صنف واحد إلى ٣٠ صنفًا بكميات صحيحة.',
  duplicate_sales_product:'الصنف مكرر. اجمع الكمية في سطر واحد.',
  sales_price_changed:'سعر صنف اتغير. حدّث الصفحة وراجع الأسعار قبل الحفظ.',
  login_failed:'البريد أو كلمة المرور غير صحيحة.',
  login_required:'سجّل الدخول مرة أخرى.',
  password_length:'كلمة المرور لازم تكون ١٢ حرف على الأقل.',
  email_exists:'البريد ده مسجل بالفعل.',
  stock_short:'الكمية المطلوبة أكبر من المتاح.',
  invalid_delivery_fields:'راجع اسم المستلم وملاحظة التسليم.',
  invalid_order_delivery_date:'راجع ميعاد التسليم المتوقّع.',
  order_delivery_unavailable:'تحديد الميعاد متاح للطلبات المفتوحة في دورة فيها تسليم.',
  order_delivery_schedule_changed:'ميعاد التسليم اتغيّر. حدّث الشاشة قبل الحفظ.',
  invalid_amount:'أدخل مبلغًا أكبر من صفر.',
  insufficient_custody:'المبلغ أكبر من العهدة المتاحة للتسليم.',
  handover_reviewed:'الطلب اتراجع بالفعل. حدّث الصفحة علشان تشوف حالته.',
  order_not_waiting:'الطلب خرج من حالة انتظار الاعتماد.',
  automation_rule_exists:'توجد قاعدة نشطة لهذا الحدث بالفعل.',
  invalid_automation_rule:'راجع إعدادات القاعدة والتأكيد.',
  automation_sqlite_only:'محرك الأحداث متاح على SQLite فقط حاليًا.',
  workflow_changed:'الدورة اتغيّرت. حدّث الصفحة وجرّب تاني.',
  draft_changed:'المسودة اتغيّرت. افتح محرر الدورة من جديد.',
  invalid_stage:'الإجراء غير متاح في المرحلة الحالية للطلب.',
  insufficient_customer_credit:'المبلغ أكبر من الرصيد المستحق للعميل.',
  insufficient_cash:'رصيد الخزينة أقل من مبلغ الصرف.',
  expense_reviewed:'المصروف اتراجع بالفعل. حدّث الصفحة علشان تشوف حالته.',
  expense_category_exists:'فيه تصنيف بنفس الاسم تحت نفس التصنيف الرئيسي.',
  expense_category_not_found:'تصنيف المصروف غير متاح.',
  sales_team_exists:'فيه فريق متسجل بنفس الاسم.',
  sales_team_not_found:'فريق المبيعات غير متاح.',
  invalid_tracking_policy:'راجع ساعات الدوام وأيامه وحدود إعدادات التتبع.',
  invalid_tracking_filter:'اختار فترة من ١ إلى ٣١ يوم وتأكد من صحة الفلاتر.',
  tracking_analysis_limit:'حجم قراءات الجلسة أكبر من الحد المتاح للتحليل.',
  tracking_policy_changed:'إعدادات التتبع اتعدّلت من جلسة تانية. افتح الإعدادات من جديد.',
  customer_site_changed:'الموقع اتعدّل من جلسة تانية. افتح بياناته من جديد.',
  invalid_location_coordinates:'راجع خط العرض وخط الطول.',
  visit_location_required:'الشركة بتطلب الموقع لتسجيل الزيارة. حدّث الصفحة وحاول تاني.',
  invalid_visit_location:'قراءة الموقع غير صالحة. حاول مرة تانية.',
  visit_location_expired:'قراءة الموقع اتأخرت. خُد قراءة جديدة.',
  visit_location_inaccurate:'دقة الموقع أقل من المطلوب. جرّب من مكان بإشارة أفضل.',
  visit_outside_radius:'أنت خارج نطاق ١٠٠ متر من موقع العميل المسجّل.',
  visit_location_denied:'اسمح بالوصول للموقع من إعدادات المتصفح وحاول تاني.',
  visit_location_unavailable:'تعذّر الحصول على موقعك. تأكد من تشغيل الموقع واتصال الجهاز.',
  invalid_followup_fields:'راجع بيانات المتابعة.',
  followup_not_found:'المتابعة غير متاحة أو اتقفلت بالفعل.',
  followup_completed:'المتابعة متقفلة بالفعل.',
  past_followup_date:'موعد المتابعة لازم يكون النهارده أو بعده.',
  invalid_outcome:'سجّل نتيجة المتابعة.',
  invalid_field_date:'راجع التاريخ المحدد.',
  invalid_target:'المستهدف لازم يكون عدد صحيح من صفر إلى 10000.',
  past_target_week:'لا يمكن تغيير مستهدف أسبوع انتهى.',
  prospect_duplicate_customer:'يوجد عميل بنفس الاسم أو الهاتف. راجع دليل العملاء قبل التحويل.',
  invalid_prospect_stage:'لا يمكن تنفيذ هذا الانتقال في المرحلة الحالية.',
  invalid_performance_policy:'راجع قيم المستهدفات والعمولة والحافز.',
  invalid_territory:'راجع اسم المنطقة والمندوب.',
  invalid_prospect_fields:'راجع بيانات العميل المحتمل.',
  past_plan_date:'اختار تاريخ زيارة من النهارده أو بعده.',
  plan_empty:'أضف زيارة واحدة على الأقل قبل إرسال الخطة.',
  plan_not_draft:'تعديل الزيارات متاح في مسودة الخطة.',
  duplicate_planned_visit:'العميل متسجّل بالفعل في الخطة لنفس اليوم.',
  invalid_plan_stage:'حالة الخطة اتغيّرت. حدّث الصفحة.',
  planned_visit_unavailable:'التسجيل متاح في يوم الزيارة بعد اعتماد الخطة.',
  planned_visit_completed:'الزيارة المخططة متسجلة بالفعل.',
  invalid_phone:'راجع رقم تليفون العميل.',
  invalid_address:'العنوان لازم يكون في حدود ٢٥٠ حرف.',
  contact_changed:'بيانات التواصل اتعدّلت. افتح الملف من جديد قبل الحفظ.',
  invalid_quotation_expiry:'اختار تاريخ انتهاء من النهارده أو بعده.',
  quotation_closed:'عرض السعر اتقفل بالفعل.',
  quotation_expired:'صلاحية عرض السعر انتهت.',
  invalid_company_logo:'اختار صورة PNG أو JPEG بحجم لا يتجاوز ٥١٢ كيلوبايت.',
  product_archived:'الصنف مؤرشف. فعّله قبل تسجيل طلب أو عرض جديد.',
  product_category_exists:'اسم التصنيف موجود بالفعل.',
  product_category_not_found:'تصنيف الصنف غير متاح.',
  product_changed:'إعدادات الصنف اتغيّرت. حدّث الصفحة قبل الحفظ.',
  web_push_unavailable:'تنبيهات الموبايل تحتاج إعداد Push واتصال HTTPS.',
  push_worker_unavailable:'خدمة إرسال التنبيهات مش متاحة دلوقتي. لو استمرت المشكلة بلّغ مسؤول مدار.',
  push_test_subscription:'فعّل تنبيهات الموبايل على المتصفح ده قبل بدء الاختبار.',
  push_test_cooldown:'استنى دقيقة بين كل اختبار والتاني.',
  push_permission:'اسمح بالإشعارات من إعدادات المتصفح والموبايل.',
  invalid_push_subscription:'تعذّر تفعيل التنبيهات. استخدم Chrome على أندرويد.',
  notification_not_found:'الإشعار ده ما بقاش متاح. حدّث القائمة.',
  invalid_cash_count_review:'اكتب سبب القرار.',
  cash_count_not_found:'الجرد ده غير متاح.',
  cash_count_reviewed:'فرق الجرد اتراجع بالفعل أو الجرد مطابق.',
  cash_count_stale:'فيه حركة خزينة أو جرد أحدث. ابدأ جرد جديد قبل اعتماد التسوية.',
  invalid_procurement_fields:'راجع بيانات المورد أو الاستلام.',
  invalid_purchase_document_lines:'أضف من صنف واحد لحد ٣٠ صنف في أمر الشراء.',
  duplicate_purchase_product:'الصنف اتكرر. اجمع كميته في سطر واحد.',
  invalid_purchase_expected_date:'راجع موعد التوريد.',
  purchase_schedule_changed:'الموعد اتغيّر من جلسة تانية. حدّث الشاشة قبل التعديل.',
  purchase_order_not_found:'أمر الشراء غير متاح.',
  purchase_order_closed:'أمر الشراء مكتمل أو اتلغى المتبقي منه.',
  purchase_order_quantity_exceeded:'الكمية أكبر من المتبقي في أمر الشراء.',
  supplier_receipt_not_found:'مستند الاستلام غير متاح.',
  invalid_invoice_receipts:'اختار من استلام واحد لحد ٣٠ استلام لنفس المورد.',
  supplier_invoice_exists:'تم إثبات فاتورة لهذا الاستلام بالفعل.',
  supplier_refund_exceeds_credit:'المبلغ المسترد أكبر من الرصيد اللي لصالحك عند المورد.',
  supplier_receipt_fully_returned:'كل كمية الاستلام رجعت للمورد. اختار استلام فيه كمية متبقية.',
  supplier_return_requires_credit:'الاستلام اتفوتر. سجّل المرتجع بإشعار خصم.',
  supplier_return_requires_invoice:'اثبت فاتورة المورد قبل تسجيل إشعار الخصم.',
  supplier_return_quantity_exceeded:'الكمية أكبر من المتبقي من الاستلام.',
  supplier_return_credit_exceeded:'مجموع الخصومات أكبر من مبلغ الفاتورة.',
  supplier_payment_exceeds_balance:'المبلغ المدفوع أكبر من المستحق للمورد.',
  supplier_exists:'اسم المورد مسجّل بالفعل في الشركة.',
  supplier_not_found:'المورد غير متاح للشركة.',
  invalid_customer_import:'الصق من 1 إلى 20 صفًا بالترتيب: الاسم، الهاتف، العنوان.',
  customer_import_duplicate:'يوجد اسم أو هاتف مكرر في الدفعة أو دليل العملاء. لم يتم حفظ أي صف.',
  invalid_stock_transfer:'راجع اتجاه التحويل والصنف والمندوب والكمية.',
  invalid_stock_incident:'راجع كمية البلاغ وسبب التسجيل أو القرار.',
  stock_incident_pending:'فيه بلاغ مفتوح للشحنة دي بالفعل.',
  stock_incident_not_found:'بلاغ فرق الاستلام غير متاح.',
  stock_incident_reviewed:'تمت مراجعة البلاغ بالفعل.',
  stock_incident_quantity_exceeded:'الكمية أكبر من المبلغ عنها أو المتبقي في الطريق. راجع الكمية الحالية.',
  invalid_stock_expected_date:'راجع موعد الاستلام المتوقع.',
  stock_schedule_changed:'موعد الاستلام اتغيّر. حدّث الشاشة قبل الحفظ.',
  stock_dispatch_closed:'الشحنة اتقفلت. راجع سجل التحويلات.',
  stock_dispatch_not_found:'الشحنة دي غير متاحة.',
  stock_dispatch_quantity_exceeded:'الكمية أكبر من المتبقي في الطريق. حدّث الشاشة وراجع الكمية.',
  invalid_stock_dispatch_note:'راجع الملاحظة واكتب سبب الرد عند تسجيل رجوع البضاعة.',
  invalid_stock_transfer_settings:'راجع إعداد اعتماد تحويلات المخزون.',
  stock_location_not_found:'المخزن أو عهدة الأصناف المطلوبة غير متاحة.',
  stock_transfer_not_found:'تحويل المخزون ده غير متاح.',
  stock_transfer_reviewed:'تمت مراجعة التحويل ده بالفعل.',
  invalid_inventory_cost:'راجع تكلفة الوحدة. الحد الأقصى ١٠ ملايين جنيه.',
  inventory_cost_changed:'تكلفة الصنف اتغيّرت. حدّث التقرير قبل الحفظ.',
  invalid_inventory_count_review:'اكتب سبب مراجعة فرق الجرد.',
  inventory_count_not_found:'سجل الجرد ده غير متاح.',
  inventory_count_reviewed:'الجرد مطابق أو تمت مراجعته بالفعل.',
  inventory_count_stale:'سجّل جرد أحدث بعد آخر حركة على الصنف قبل التسوية.',
  inventory_count_reserved:'العد الفعلي أقل من الكمية المحجوزة. راجع حجوزات الصنف قبل التسوية.',
  invalid_inventory_count:'راجع الكمية المعدودة والملاحظة.',
  inventory_count_changed:'حصلت حركة على الصنف. حدّث رصيد الجرد وراجع العد قبل الحفظ.',
  invalid_cash_count:'راجع المبلغ المعدود والملاحظة. الحد الأقصى للملاحظة ٢٥٠ حرف.',
  cash_count_changed:'فيه حركة خزينة جديدة. حدّث رصيد الجرد وراجع المبلغ قبل الحفظ.',
  invalid_posting_period:'اختار تاريخ إقفال صالح لغاية النهارده وبعد آخر إقفال.',
  posting_period_changed:'حالة الإقفال اتغيّرت. حدّث الصفحة قبل الحفظ.',
  posting_period_open:'الترحيل مفتوح بالفعل.',
  posting_period_closed:'تاريخ الترحيل داخل فترة مقفولة. راجع مالك الشركة.',
  invalid_account_name:'راجع اسم الحساب. الحد الأقصى ٨٠ حرف.',
  ledger_account_changed:'اسم الحساب اتغيّر من جلسة تانية. حدّث الصفحة قبل الحفظ.',
  ledger_account_not_found:'الحساب غير متاح في الدليل.',
  company_activation_pending:'الشركة بانتظار ربط قاعدة البيانات.',
  session_revocation_confirmation_required:'يجب تأكيد إنهاء الجلسات.',
  multi_company_session_revocation_unavailable:'هذا الحساب مشترك بين شركات؛ لا يمكن إنهاء جلساته من هذه الشركة.',
  invalid_company_fields:'راجع حقول تأسيس الشركة.',
  invalid_appearance:'راجع اختيارات مظهر الواجهة.',
  appearance_changed:'تفضيلات المظهر اتغيّرت من جلسة تانية. أعد تحميل الصفحة.',
  branding_changed:'هوية الشركة اتعدّلت. افتح الإعدادات من جديد قبل الحفظ.',
  invalid_receivables_filter:'راجع فلاتر أرصدة العملاء.',
  invalid_statement_period:'اختار فترة صحيحة لكشف الحساب.',
  invalid_report_filter:'راجع تاريخ البداية والنهاية ونوع الحركة.',
  invalid_note:'سجّل بيان المصروف.',
  invalid_reason:'سجّل سبب رد المبلغ.',
  invalid_sellable_qty:'حدّد كمية صالحة للبيع في حدود الكمية المستلمة.',
  invalid_return_stage:'الإجراء غير متاح في المرحلة الحالية للمرتجع.',
  return_requires_invoice:'يمكن تسجيل مرتجع بعد إصدار فاتورة البيع.',
  return_quantity_exceeded:'الكمية أكبر من المتاح للإرجاع على الفاتورة.',
  idempotency_conflict:'الطلب اتسجل قبل كده بمعلومات مختلفة.',
  forbidden:'الإجراء خارج صلاحياتك.',
  module_disabled:'الوحدة غير مفعلة لهذه الشركة.',
  profile_write_denied:'دورك المخصص لا يسمح بهذا الإجراء.',
  profile_read_denied:'دورك المخصص لا يسمح بعرض هذه البيانات.',
  invalid_restricted_filter:'راجع خيارات البحث والصفحة.',
  access_changed:'تم تغيير الإعدادات، أعد فتح الشاشة.',
  required_customer_contact:'يجب استكمال بيانات التواصل الإلزامية حسب سياسة الشركة.',
  invalid_access_config:'راجع أسماء الأدوار وتعيينها.',
  network:'الاتصال انقطع. لإعادة المحاولة بأمان، أرسل نفس البيانات.'
};
const money = new Intl.NumberFormat(luxePreview?'ar-EG-u-nu-latn':'ar-EG', {style:'currency', currency:'EGP'});
const piastreDigits = new Intl.NumberFormat(luxePreview?'ar-EG-u-nu-latn':'ar-EG',{minimumIntegerDigits:2,useGrouping:false});
let user;
let company;
const selectedCustomers = new Map();
const customerViews = new Map();
const customerStatementPeriods = new Map();
const orderFilters = new Map();
const reportFilters = new Map();
const itemFilters = new Map();
const fieldWeeks = new Map();
const followupFilters = new Map();
const receivableFilters = new Map();
const companyPages = new Map();
const stockTransferFilters = new Map();
const dispatchIncidentFilters = new Map();
const selectedStockTransfers = new Map();
let notificationTimer;
let viewVersion = 0;

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value !== undefined) node[key] = value;
  }
  node.append(...children.flat());
  if(luxePreview&&tag==='dialog')node.classList.add('luxe-popup');
  return node;
}

// MADAR Unity touch feedback: progressive enhancement, no native bridge or
// success state is inferred from a tap. Financial success follows the API.
function madarHaptic(kind='selection') {
  if(!operatingPreview||!navigator.maxTouchPoints||typeof navigator.vibrate!=='function')return;
  try{navigator.vibrate(kind==='confirmed'?[12,35,12]:8);}catch{/* Unsupported or disabled hardware: visual feedback remains. */}
}
function madarSkeleton(message,shape='rows'){
  const indicator=el('div',{className:'madar-skeleton',role:'status'});
  indicator.setAttribute('aria-busy','true');
  indicator.append(el('span',{className:'madar-loading-label'},message));
  const placeholders=el('div',{className:'madar-skeleton-'+shape});
  placeholders.setAttribute('aria-hidden','true');
  for(let i=0;i<(shape==='cards'?4:3);i++){
    if(shape==='cards')placeholders.append(el('div',{className:'madar-skeleton-card'},el('span'),el('span'),el('span')));
    else placeholders.append(el('div',{className:'madar-skeleton-row'},el('span'),el('span')));
  }
  indicator.append(placeholders);return indicator;
}
async function madarRead(region,message,read,isCurrent=()=>true,shape='rows'){
  if(!operatingPreview)return read();
  region.replaceChildren(madarSkeleton(message,shape));
  try{return await read();}
  catch(error){
    if(isCurrent()&&region.isConnected)region.replaceChildren(el('p',{className:'error',role:'alert'},errorMessage(error)));
    throw error;
  }
}
function madarContentControl(node){
  return !!node?.closest('.operating-page,dialog.madar-content-sheet,dialog.sale-review,dialog.luxe-operation-popup');
}
if(operatingPreview){
  document.addEventListener('click',event=>{
    const control=event.target.closest?.('button,summary');
    if(event.isTrusted&&control&&!control.disabled&&(madarContentControl(control)||control.matches('.operating-nav-button,.operating-task-tab,.operating-task-trigger,.operating-task-option,.operating-sidebar-task,.operating-sidebar-collapse,.operating-sidebar-task-toggle,.operating-action')))madarHaptic();
  },true);
  document.addEventListener('change',event=>{
    const control=event.target;
    if(event.isTrusted&&control.matches?.('select,input[type=checkbox],input[type=radio]')&&madarContentControl(control))madarHaptic();
  });
}
function status(message = '', error = false) {
  notice.textContent = message;
  notice.className = error ? 'error' : '';
  const topDialog=[...document.querySelectorAll('dialog[open]')].reverse().find(d=>d.contains(document.activeElement))||[...document.querySelectorAll('dialog[open]')].at(-1);
  const modalNotice=topDialog?.querySelector('.luxe-popup-notice,.crm-dialog-notice')||document.querySelector('.crm-dialog[open] .crm-dialog-notice');
  if(modalNotice){modalNotice.textContent=message;modalNotice.classList.toggle('error',error);}
}

async function api(path, body, retryable = false, intent = body) {
  const headers = {};
  const feedbackVersion=viewVersion;
  const request = {headers};
  let pendingKey;
  if (body !== undefined) {
    request.method = 'POST';
    request.body = JSON.stringify(body);
    headers['Content-Type'] = 'application/json';
    if (retryable) {
      pendingKey = JSON.stringify([user.email, path, intent]);
      const key = sessionStorage.getItem(pendingKey) || crypto.randomUUID();
      sessionStorage.setItem(pendingKey, key);
      headers['Idempotency-Key'] = key;
    }
  }
  let result;
  try {
    result = await fetch('/api/v1' + path, request);
  } catch {
    throw new Error('network');
  }
  if (pendingKey && !result.ok && result.status < 500 && ![401, 403].includes(result.status)) {
    sessionStorage.removeItem(pendingKey);
  }
  const data = await result.json();
  if (!result.ok) throw new Error(data.error);
  if(body!==undefined&&/^\/companies\//.test(path)&&feedbackVersion===viewVersion)madarHaptic('confirmed');
  return data;
}

function errorMessage(error) {
  return errors[error.message] || 'تعذّر تنفيذ الإجراء. راجع البيانات وحاول مرة تانية.';
}

function input(name, type = 'text', props = {}) {
  return el('input', {name,type,required:true,...props});
}

function select(name, choices, value) {
  const control = el('select', {name}, choices.map(([id, title]) => el('option', {value:id}, title)));
  if (value !== undefined) control.value = value;
  return control;
}

function label(title, control) {
  return el('label', {}, title, control);
}

function form(controls, buttonText, submit) {
  const button = el('button', {type:'submit'}, buttonText);
  const feedback=operatingPreview?el('p',{className:'madar-form-feedback',role:'status',hidden:true}):null;
  return el('form', {onsubmit: async event => {
    event.preventDefault();
    if(operatingPreview&&button.disabled)return;
    const data = Object.fromEntries(new FormData(event.currentTarget));
    button.disabled = true;
    if(operatingPreview){button.setAttribute('aria-busy','true');button.dataset.pending='true';feedback.hidden=false;feedback.classList.remove('error');feedback.textContent='جارٍ التنفيذ…';}
    status();
    try {
      await submit(data);
      if(feedback){feedback.hidden=true;feedback.textContent='';}
    } catch (error) {
      if(feedback){feedback.hidden=false;feedback.classList.add('error');feedback.textContent=errorMessage(error);}
      status(errorMessage(error), true);
    } finally {
      button.disabled = false;
      if(operatingPreview){button.removeAttribute('aria-busy');delete button.dataset.pending;}
    }
  }}, controls, button,...(feedback?[feedback]:[]));
}

function panel(title, ...contents) {
  return el('section', {}, el('h2', {}, title), contents);
}

function madarRecordActions(cell,heading,context){
  if(!cell.querySelector('button,form,details,a,input,select,textarea'))return;
  const body=el('div',{className:'madar-record-actions-body'},...cell.childNodes);
  const trigger=el('button',{type:'button',className:'secondary madar-record-actions-trigger'},uiIcon('menu'),'فتح '+heading);
  trigger.setAttribute('aria-haspopup','dialog');
  trigger.setAttribute('aria-label','فتح '+heading+(context?' · '+context:''));
  trigger.onclick=()=>{
    if(!body.isConnected||trigger.disabled)return;
    const popup=el('dialog',{className:'madar-content-sheet madar-bottom-sheet'});
    popup.setAttribute('aria-label',heading+(context?' · '+context:''));
    const close=el('button',{type:'button',className:'secondary madar-content-close'},'إغلاق');
    const localNotice=el('p',{className:'luxe-popup-notice',role:'status'});
    const inFlight=()=>!!body.querySelector('[data-pending=true],[aria-busy=true]');
    close.onclick=()=>{if(!inFlight())popup.close();};
    popup.addEventListener('cancel',e=>{if(inFlight())e.preventDefault();});
    popup.append(el('div',{className:'madar-content-sheet-head'},el('div',{},el('h2',{},heading),...(context?[el('p',{},context)]:[])),close),localNotice,body);
    popup.addEventListener('close',()=>{
      if(cell.isConnected){cell.insertBefore(body,trigger);popup.remove();trigger.focus({preventScroll:true});}
    },{once:true});
    cell.append(popup);popup.showModal();close.focus({preventScroll:true});
  };
  cell.classList.add('madar-record-actions-cell');cell.append(body,trigger);
}
function table(headers, records) {
  if (!records.length) return el('p', {className:'empty'}, 'مفيش سجلات لسه.');
  const grid=el('table', {},
    el('thead', {}, el('tr', {}, headers.map(title => el('th', {scope:'col'}, title)))),
    el('tbody', {}, records.map(record => el('tr', {}, record.map(value => el('td', {}, value))))));
  const shell=el('div',{className:'scroll'},grid);
  if(!operatingPreview)return shell;
  shell.classList.add('madar-record-table');shell.dataset.recordLayout='cards';
  grid.setAttribute('role','table');
  for(const group of grid.querySelectorAll('thead,tbody'))group.setAttribute('role','rowgroup');
  for(const row of grid.rows){
    row.setAttribute('role','row');
    const context=row.parentElement.tagName==='TBODY'?row.cells[0]?.textContent.trim().slice(0,100):'';
    for(const [i,cell] of Array.from(row.cells).entries()){
      cell.setAttribute('role',cell.tagName==='TH'?'columnheader':'cell');
      if(cell.tagName!=='TD')continue;
      const heading=String(headers[i]||'');cell.dataset.label=heading;
      if(i===0)cell.classList.add('madar-record-lead');
      if(/^(الإجراء|الإجراءات|المراجعة|القرار)$/.test(heading))madarRecordActions(cell,heading,context);
    }
  }
  if(headers.length>=5){
    const toggle=el('button',{type:'button',className:'secondary madar-table-toggle'},uiIcon('layers'),'عرض كجدول');
    toggle.onclick=()=>{
      const asTable=shell.dataset.recordLayout==='cards';shell.dataset.recordLayout=asTable?'table':'cards';
      toggle.replaceChildren(uiIcon(asTable?'box':'layers'),asTable?'عرض كبطاقات':'عرض كجدول');
    };
    shell.prepend(toggle);
  }
  return shell;
}

function password() {
  return input('password', 'password', {minLength:12,maxLength:256,autocomplete:'new-password',dir:'ltr'});
}

function cents(value) {
  const [whole, fraction = ''] = value.split('.');
  return Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
}

function amount(name, value) {
  return input(name, 'text', {inputMode:'decimal',pattern:'[0-9]{1,8}(\\.[0-9]{1,2})?',dir:'ltr',value});
}

const modes = [['direct','بدون اعتماد'], ['approval','اعتماد قبل الفوترة']];
const fulfillmentModes = [['invoice','فوترة بدون شحن'], ['ship','تجهيز وشحن وتسليم']];

function workflowFields(flow = {}) {
  return [
    label('الاعتماد', select('approval', modes, modes[flow.approval || 0][0])),
    label('تنفيذ الطلب', select('fulfillment', fulfillmentModes, fulfillmentModes[flow.fulfillment || 0][0]))
  ];
}

function workflowSettings(fields) {
  return {approval:fields.approval === 'approval', fulfillment:fields.fulfillment === 'ship'};
}

function flowSteps(flow) {
  const steps = ['تسجيل الطلب'];
  if (flow.approval) steps.push('اعتماد');
  if (flow.fulfillment) steps.push('تجهيز', 'شحن', 'تسليم');
  steps.push('فوترة', 'تحصيل');
  return el('ol', {className:'steps'}, steps.map(step => el('li', {}, step)));
}

async function editWorkflow(item) {
  if(luxePreview&&user.mode!=='postgres_staging')return editWorkflowStudio(item);
  const version = ++viewVersion;
  const path = '/master/companies/' + item.id + '/workflow';
  const data = await api(path);
  if (version !== viewVersion) return;
  const {active,draft,history} = data;
  const save = async fields => {
    await api(path + '/draft', {expected_version:active.version,expected_draft:draft?.id ?? null,...fields});
    await editWorkflow(item);
    status('المسودة محفوظة وجاهزة للمعاينة.');
  };
  const preview = draft ? panel('معاينة المسودة', flowSteps(draft),
    el('p', {}, 'تطبق الدورة على الطلبات الجديدة. الطلبات المفتوحة (' + data.open_orders + ') تحتفظ بإصدارها.'),
    form([], 'نشر إصدار جديد', async () => {
      await api(path + '/publish', {draft_id:draft.id});
      await editWorkflow(item);
      status('تم نشر الإصدار للطلبات الجديدة.');
    })) : null;
  workspace.replaceChildren(
    el('button', {className:'secondary', onclick:() => (user.mode==='postgres_staging'?showStagingAutomationCompanies():masterCompany(item)).catch(error => status(errorMessage(error),true))},
      'رجوع لإعدادات الشركة'),
    el('h1', {}, 'دورة البيع · ' + item.name),
    panel('الدورة المنشورة · إصدار ' + active.version, flowSteps(active)),
    el('div', {className:'grid'},
      panel('تعديل المسودة', form(workflowFields(draft || active), 'حفظ للمعاينة',
        fields => save(workflowSettings(fields)))),
      ...(preview ? [preview] : [])),
    panel('سجل الإصدارات', table(['الإصدار','الاعتماد','تنفيذ الطلب','الإجراء'], history.map(record => [
      String(record.version), modes[record.approval][1], fulfillmentModes[record.fulfillment][1],
      record.version === active.version ? 'منشور' : form([], 'استرجاع كمسودة', () => save({from_version:record.version}))
    ])))
  );
}

// Candidate 13: versioned sales workflow and actual missed-visit policy.
function studioFlow(flow, caption) {
  const steps=[['bag','إنشاء الطلب','حسب صلاحية البيع']];
  if(flow.approval)steps.push(['check','اعتماد الطلب','المالك أو المحاسب']);
  if(flow.fulfillment)steps.push(['box','التجهيز وحجز المخزون','عند بدء التنفيذ'],['check','جاهز للشحن','المالك'],['truck','الشحن','المالك'],['truck','التسليم والفوترة','المالك أو المندوب المسموح']);
  else steps.push(['check','الفوترة المباشرة','عند بدء التنفيذ']);
  return el('div',{className:'workflow-diagram'},el('div',{className:'workflow-diagram-title'},caption),el('ol',{className:'workflow-nodes'},...steps.map(([icon,title,desc],i)=>el('li',{},el('span',{className:'workflow-node-icon'},uiIcon(icon)),el('div',{},el('strong',{},title),el('small',{},desc)),el('span',{className:'workflow-number'},String(i+1))))),el('div',{className:'workflow-independent'},uiIcon('wallet'),el('div',{},el('strong',{},'التحصيل على حساب العميل'),el('small',{},'إجراء مستقل عن تسلسل الطلب، حسب الصلاحيات.'))));
}
async function editWorkflowStudio(item){
  const ticket=++viewVersion,path='/master/companies/'+item.id+'/workflow';
  const info=await api(path);if(ticket!==viewVersion)return;
  const {active,draft,history}=info,baseline=draft||active;
  const approval=select('approval',modes,baseline.approval?'approval':'direct');
  const fulfillment=select('fulfillment',fulfillmentModes,baseline.fulfillment?'ship':'invoice');
  const values=()=>workflowSettings({approval:approval.value,fulfillment:fulfillment.value});
  const dirty=()=>{const v=values();return v.approval!==Boolean(baseline.approval)||v.fulfillment!==Boolean(baseline.fulfillment);};
  const preview=el('div',{className:'workflow-live-preview'}),hint=el('p',{className:'workflow-hint',role:'status'});
  const confirm=input('confirm_workflow','checkbox',{required:false});
  const render=()=>{preview.replaceChildren(studioFlow(values(),'معاينة المسار المقترح'));hint.textContent=dirty()?'تعديلات غير محفوظة · احفظ المسودة قبل النشر.':draft?'مسودة محفوظة · جاهزة للمراجعة والنشر.':'لا توجد مسودة · اختر الإعدادات واحفظها.';confirm.checked=false;};
  approval.onchange=render;fulfillment.onchange=render;
  const save=async fields=>{await api(path+'/draft',{expected_version:active.version,expected_draft:draft?.id??null,...fields});if(ticket!==viewVersion)return;await editWorkflowStudio(item);status('تم حفظ المسودة؛ الدورة المنشورة لم تتغير.');};
  const publish=async()=>{if(dirty()||!confirm.checked){status('احفظ التعديلات الحالية وأكد النشر أولًا.',true);return;}await api(path+'/publish',{draft_id:draft.id});if(ticket!==viewVersion)return;await editWorkflowStudio(item);status('تم نشر دورة البيع للطلبات الجديدة.');};
  const configForm=form([label('اعتماد الطلب',approval),label('تنفيذ الطلب',fulfillment)],'حفظ مسودة الدورة',()=>save(values()));
  // form() keeps the DOM controls and their live preview intact.
  const release=draft?form([el('label',{className:'workflow-confirm'},confirm,'أؤكد نشر المسودة للطلبات الجديدة فقط')],'نشر دورة البيع',publish):el('p',{className:'empty'},'لا توجد مسودة للنشر.');
  const versions=el('div',{className:'workflow-history'},...history.map(record=>el('div',{className:'workflow-history-row'},el('div',{},el('strong',{},'إصدار '+record.version),el('small',{},modes[record.approval][1]+' · '+fulfillmentModes[record.fulfillment][1]),el('small',{},record.created||'')),record.version===active.version?el('span',{className:'control-state'},'منشور'):form([],'استرجاع كمسودة',async()=>{if(dirty()){status('احفظ التعديلات الحالية قبل استرجاع إصدار.',true);return;}await save({from_version:record.version});}))));
  workspace.replaceChildren(masterBack(()=>masterCompany(item),'رجوع لإعدادات الشركة'),masterHeading('Workflow Studio · '+item.name,'تكوين دورة البيع، معاينة حية، وإصدارات محفوظة دون تغيير الطلبات المفتوحة.'),el('div',{className:'v2-metrics'},v2Metric('الإصدار المنشور',String(active.version),'settings'),v2Metric('الطلبات المفتوحة',String(info.open_orders),'bag'),v2Metric('المسودة',draft?'محفوظة':'لا توجد','clock')),el('div',{className:'master-editor-grid workflow-studio-grid'},panel('تكوين المسار',configForm,hint,el('div',{className:'workflow-publish'},el('h3',{},'اعتماد ونشر'),el('p',{},'الطلبات المفتوحة تحتفظ بإصدارها الأصلي. النشر لا يعكس أي قيد مالي أو حركة مخزون.'),release)),panel('المعاينة الحية',preview)),panel('الدورة المنشورة',studioFlow(active,'الإصدار '+active.version)),panel('سجل الإصدارات',versions));render();
}
async function editAutomationStudio(item){
  const ticket=++viewVersion,endpoint='/master/companies/'+item.id;
  // Read the server's current configuration, not a possibly stale directory object.
  const current=(await api('/master/companies')).find(x=>x.id===item.id);
  if(ticket!==viewVersion)return;if(!current)throw new Error('company_not_found');
  item.automatic_followups=current.automatic_followups;
  const picker=select('automation_enabled',[['off','متوقفة'],['on','مفعّلة']],current.automatic_followups?'on':'off');
  const confirm=input('confirm_automation','checkbox',{required:false});
  const preview=el('p',{className:'workflow-hint',role:'status'});
  const render=()=>{preview.textContent=picker.value==='on'?'المعاينة: الزيارات المعتمدة الفائتة بدون زيارة فعلية تظهر في قائمة المتابعات المفتوحة.':'المعاينة: إخفاء المتابعات المستنتجة من الزيارات الفائتة؛ السجل المكتمل والمتابعات اليدوية يبقيان.';confirm.checked=false;};picker.onchange=render;
  const config=form([label('سياسة المتابعة التلقائية',picker),preview,el('label',{className:'workflow-confirm'},confirm,'أؤكد تطبيق السياسة على هذه الشركة')],'تطبيق سياسة المتابعة',async()=>{if(!confirm.checked){status('أكد تطبيق سياسة المتابعة أولًا.',true);return;}await api(endpoint+'/automatic-followups',{enabled:picker.value==='on'});if(ticket!==viewVersion)return;await editAutomationStudio(item);status('تم تطبيق سياسة المتابعة.');});
  const rule=el('ol',{className:'workflow-nodes'},...['زيارة ضمن خطة معتمدة فات موعدها','لا توجد زيارة فعلية لنفس المندوب والعميل واليوم','متابعة مستنتجة تظهر في القائمة المفتوحة','إغلاق المتابعة يحفظ النتيجة مرة واحدة'].map((x,i)=>el('li',{},el('span',{className:'workflow-node-icon'},uiIcon(['calendar','search','bell','check'][i])),el('strong',{},x))));
  const gaps=el('div',{className:'workflow-history'},...['جدولة عامة وإعادة محاولات مستقلة','WhatsApp والبريد والويب هوك'].map(x=>el('div',{className:'workflow-history-row'},el('strong',{},x),el('span',{className:'control-state'},'غير متاح في هذه النسخة'))));
  workspace.replaceChildren(masterBack(()=>masterCompany(item),'رجوع لإعدادات الشركة'),masterHeading('Automation Studio · '+item.name,'إدارة الأتمتة المدعومة فعليًا في المحرك الحالي.'),el('div',{className:'v2-metrics'},v2Metric('المتابعة التلقائية',current.automatic_followups?'مفعّلة':'متوقفة','bell'),v2Metric('طريقة التشغيل','عند قراءة المتابعات','clock')),el('div',{className:'master-editor-grid workflow-studio-grid'},panel('سياسة الزيارات الفائتة',config,el('p',{className:'empty'},'هذا ليس عامل جدولة في الخلفية ولا يرسل رسائل خارجية. تظهر المتابعة حسب صلاحيات المندوب ونطاق العميل.')),panel('منطق القاعدة',rule)),panel('محرك الأحداث',el('p',{},'قواعد متابعة مرتبطة بالفواتير والتحصيل والزيارات المسجلة.'),el('button',{type:'button',onclick:masterCatch(()=>editEventAutomation(item))},'فتح محرك الأحداث')),panel('قدرات مستقبلية غير مفعّلة',gaps));render();
}

// Typed events and explicit, bounded drain on the active runtime.
async function showStagingAutomationCompanies(){
  const ticket=++viewVersion,companies=await api('/master/automation-companies');
  if(ticket!==viewVersion)return;
  const creation=form([label('اسم الشركة',input('name')),...workflowFields(),label('بريد المالك',input('email','email',{dir:'ltr'})),label('كلمة مرور المالك',password())],'تأسيس شركة',async fields=>{
    await api('/master/companies',{...fields,...workflowSettings(fields)});
    await showStagingAutomationCompanies();
    status('تم تأسيس الشركة. تنتظر ربط مستخدم PostgreSQL المخصص وإعادة تشغيل بيئة الاختبار.');
  });
  const activationText={PENDING_WRITER:'بانتظار ربط قاعدة البيانات',WRITER_CONFIGURED:'ربط كاتب قاعدة البيانات محمّل في الاختبار',LEGACY_STAGING:'شركة اختبار مرحّلة'};
  workspace.replaceChildren(masterHeading('إدارة الشركات','قبول PostgreSQL معزول · إعدادات التشغيل المدعومة فقط'),panel('تأسيس شركة جديدة',el('p',{},'التأسيس لا يفعّل عمليات الشركة قبل ربط مستخدم قاعدة البيانات المخصص لها.'),creation),panel('الشركات',...companies.map(item=>panel(item.name,
    el('p',{className:'stock-hint'},activationText[item.activation_state]||'حالة الربط غير متاحة'),
    form([label('موقع الزيارة',select('required',[['off','اختياري'],['on','إلزامي · 100 متر']],item.location_required?'on':'off'))],'حفظ سياسة الزيارة',async f=>{await api('/master/companies/'+item.id+'/visit-location',{required:f.required==='on'});status('تم حفظ سياسة الموقع.');}),
    form([label('متابعة الزيارات الفائتة',select('enabled',[['off','متوقفة'],['on','مفعّلة']],item.automatic_followups?'on':'off'))],'حفظ سياسة المتابعة',async f=>{await api('/master/companies/'+item.id+'/automatic-followups',{enabled:f.enabled==='on'});status('تم حفظ سياسة المتابعة.');}),
    trackingPolicyPanel(item),el('button',{type:'button',className:'secondary',onclick:masterCatch(()=>editWorkflow(item))},'دورة البيع'),el('button',{type:'button',className:'secondary',onclick:masterCatch(()=>editBranding(item))},'هوية الشركة'),el('button',{type:'button',className:'secondary',onclick:masterCatch(()=>editWorkspaceConfig(item))},'حقول العملاء والمطبوعات'),el('button',{type:'button',className:'secondary',onclick:()=>editAccessConfig(item)},'الوحدات والأدوار'),el('button',{type:'button',className:'secondary',onclick:()=>editEventAutomation(item)},item.name)))));
}
async function editEventAutomation(item){
  const ticket=++viewVersion,path='/master/companies/'+item.id+'/event-automation';
  const data=await api(path);if(ticket!==viewVersion)return;
  const eventLabels={'invoice.posted':'إصدار فاتورة','receipt.posted':'تسجيل تحصيل','visit.recorded':'تسجيل زيارة'};
  const details={followup_created:'تم إنشاء متابعة',automation_unassigned_customer:'عميل غير معين',profile_write_denied:'الصلاحية غير متاحة',customer_not_found:'العميل خارج نطاق المستخدم',company_not_found:'عضوية غير متاحة',automation_source_missing:'المصدر غير موجود'};
  const event=select('event',Object.entries(eventLabels)),condition=select('condition',[['all','كل العملاء ضمن صلاحيات المنفذ'],['assigned','العملاء المعينون لمندوب فقط']]);
  const days=input('due_days','number',{min:0,max:30,value:1,step:1}),reason=select('reason',[['general','متابعة عامة'],['collection','متابعة تحصيل'],['visit','متابعة زيارة']]);
  const note=input('note','text',{maxLength:200,placeholder:'مثال: مراجعة رضا العميل'}),confirm=input('confirm_rule','checkbox',{required:false});
  const hint=el('p',{className:'workflow-hint',role:'status'});
  const preview=()=>{hint.textContent='عند '+eventLabels[event.value]+'، '+condition.options[condition.selectedIndex].text+'، تنشأ متابعة تستحق بعد '+days.value+' يوم من المعالجة.';confirm.checked=false;};
  for(const control of [event,condition,days,reason,note])control.addEventListener('input',preview);
  const refresh=async(message)=>{if(ticket!==viewVersion)return;await editEventAutomation(item);status(message);};
  const editor=form([label('الحدث',event),label('الشرط',condition),label('أيام حتى موعد المتابعة',days),label('نوع المتابعة',reason),label('نص المتابعة',note),hint,el('label',{className:'workflow-confirm'},confirm,'أؤكد تفعيل القاعدة للأحداث الجديدة فقط')],'تفعيل القاعدة',async()=>{if(!confirm.checked){status('أكد تفعيل القاعدة أولًا.',true);return;}await api(path+'/rules',{event:event.value,assigned_only:condition.value==='assigned',due_days:Number(days.value),reason:reason.value,note:note.value});await refresh('تم تفعيل القاعدة.');});
  const runConfirm=input('confirm_drain','checkbox',{required:false});
  const runner=form([el('label',{className:'workflow-confirm'},runConfirm,'أؤكد معالجة الأحداث المعلقة (20 كحد أقصى)')],'معالجة الأحداث',async()=>{if(!runConfirm.checked){status('أكد المعالجة أولًا.',true);return;}const r=await api(path+'/run',{confirm:true});await refresh('تم إنشاء '+r.created+' متابعة وتجاوز '+r.skipped+' حدث.');});
  const rules=el('div',{className:'workflow-history'},...data.rules.map(r=>el('div',{className:'workflow-history-row'},el('div',{},el('strong',{},eventLabels[r.event]),el('small',{},r.note),el('small',{},'موعد بعد '+r.due_days+' يوم · '+(r.assigned_only?'عملاء معينون':'كل العملاء المسموحين'))),r.enabled?form([el('label',{},input('confirm_disable','checkbox',{required:true}),'تأكيد الإيقاف')],'إيقاف القاعدة',async()=>{await api(path+'/rules/'+r.id+'/disable',{confirm:true});await refresh('تم إيقاف القاعدة.');}):el('span',{className:'control-state'},'متوقفة'))));
  workspace.replaceChildren(masterBack(()=>user.mode==='postgres_staging'?showStagingAutomationCompanies():editAutomationStudio(item),'رجوع للأتمتة'),masterHeading('Event Engine · '+item.name,'حدث ← شرط ← متابعة. المعالجة من سجل العمليات الملتزمة، بدون إرسال خارجي أو قيود مالية.'),el('div',{className:'v2-metrics'},v2Metric('القواعد النشطة',String(data.rules.filter(x=>x.enabled).length),'settings'),v2Metric('الأحداث المعلقة',String(data.pending),'clock'),v2Metric('السجل المعروض',String(data.runs.length),'check')),el('div',{className:'master-editor-grid workflow-studio-grid'},panel('قاعدة جديدة',editor),panel('تشغيل المحرك',el('p',{},'يعاد التحقق من عضوية منفذ الحدث وصلاحياته ونطاق العميل عند المعالجة. إيقاف القاعدة يلغي معالجة ما تبقى لها؛ لا يحذف المتابعات المنشأة.'),runner,el('p',{className:'empty'},(user.mode==='postgres_staging'?'PostgreSQL اختبار معزول · تشغيل يدوي مؤكد، بدون جدولة مستقلة.':'SQLite · تشغيل مؤكد يدويًا، بدون جدولة مستقلة.')))),panel('القواعد',rules),panel('آخر 100 نتيجة',table(['الحدث','النتيجة','السبب','التاريخ'],data.runs.map(r=>[eventLabels[r.event],r.result==='created'?'متابعة منشأة':'تم التجاوز',details[r.detail]||r.detail,r.created]))));preview();
}

const brandAccents = [['teal','كحلي وتركواز'],['blue','أزرق'],['slate','رمادي داكن']];

function setIdentity(identity) {
  if (!identity) {
    delete document.body.dataset.accent;
    brand.href=operatingPreview?'/?ui=operating':'/';
    if(operatingPreview)brand.replaceChildren(el('span',{className:'operating-brand-lockup',role:'img',ariaLabel:'هوية مدار الرسمية'}));
    else brand.replaceChildren('مدار ',el('span',{},'MADAR'));
    document.title = 'مدار';
    return;
  }
  document.body.dataset.accent = identity.accent;
  if(operatingPreview){
    brand.href='/?ui=operating';
    brand.replaceChildren(el('span',{className:'operating-brand-lockup',role:'img',ariaLabel:'هوية مدار الرسمية'}),
      el('span',{className:'operating-company-identity'},...(identity.logo_url?[el('img',{src:identity.logo_url,alt:'',className:'company-logo'})]:[]),el('span',{},identity.public_name)));
    document.title=identity.public_name+' · مدار';return;
  }
  const logo = identity.logo_url ? [el('img',{src:identity.logo_url,alt:'',className:'company-logo'})] : [];
  brand.replaceChildren(...logo,el('strong',{},identity.public_name),...(luxePreview?[el('span',{className:'luxe-brand-lockup'},luxeMark(),el('span',{className:'luxe-brand-signature'},'MADAR',el('small',{className:'experience-name'},experienceName())))]:[]));
  document.title = identity.public_name + ' · مدار';
}

function fileBase64(file) {
  if (file.size > 512 * 1024 || !['image/png','image/jpeg'].includes(file.type)) {
    return Promise.reject(new Error('invalid_company_logo'));
  }
  return new Promise((resolve,reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('invalid_company_logo'));
    reader.onload = () => resolve(String(reader.result).split(',',2)[1]);
    reader.readAsDataURL(file);
  });
}

async function editBranding(company) {
  const version = ++viewVersion;
  const endpoint = '/master/companies/' + company.id + '/branding';
  const identity = await api(endpoint);
  if (version !== viewVersion) return;
  const options = [
    label('الاسم الظاهر',input('display_name','text',{required:false,maxLength:120,value:identity.display_name,placeholder:identity.name})),
    label('تذييل المطبوعات',input('footer','text',{required:false,maxLength:200,value:identity.footer})),
    label('لون الهوية',select('accent',brandAccents,identity.accent)),
    label('شعار الشركة',input('logo','file',{required:false,accept:'image/png,image/jpeg'}))
  ];
  if (identity.logo_url) {
    options.push(label('إزالة الشعار الحالي',input('remove','checkbox',{required:false})));
  }
  const edit = form(options,'حفظ الهوية',async fields => {
    const {display_name,footer,accent,logo,remove} = fields;
    const data = {display_name,footer,accent,revision:identity.revision};
    if (logo?.size && remove) throw new Error('invalid_company_logo');
    if (logo?.size) data.logo = await fileBase64(logo);
    else if (remove) data.logo = null;
    await api(endpoint,data);
    await editBranding(company);
    status('تم حفظ هوية الشركة.');
  });
  const mark = identity.logo_url ? [el('img',{src:identity.logo_url,alt:'',className:'company-logo'})] : [];
  const preview = el('div',{className:'branding-sample'},
    el('div',{className:'print-brand'},...mark,el('strong',{},identity.public_name)),
    identity.footer ? el('p',{className:'document-footer'},identity.footer) : '');
  preview.dataset.accent = identity.accent;
  workspace.replaceChildren(el('button',{className:'secondary',onclick:() =>
    (user.mode==='postgres_staging'?showStagingAutomationCompanies():masterCompany(company)).catch(error => status(errorMessage(error),true))},'رجوع لإعدادات الشركة'),
    el('h1',{},'هوية الشركة'),el('div',{className:'grid'},panel('الإعدادات',edit),panel('الهوية المحفوظة',preview)));
}

function trackingPolicyPanel(item) {
  const endpoint = '/master/companies/' + item.id + '/location-policy';
  const container = el('div', {});
  const dayLabels = ['الاتنين','التلات','الأربع','الخميس','الجمعة','السبت','الأحد'];
  const numerical = [
    ['moving_seconds','تحديث أثناء الحركة (ثواني)'],
    ['near_customer_seconds','تحديث قرب العميل (ثواني)'],
    ['target_accuracy','الدقة المستهدفة (متر)'],
    ['entry_radius','نطاق الدخول (متر)'],
    ['exit_radius','نطاق الخروج (متر)'],
    ['stop_seconds','تأكيد التوقف (ثواني)'],
    ['departure_seconds','تأكيد المغادرة (ثواني)'],
    ['minimum_visit_seconds','الحد الأدنى للزيارة (ثواني)'],
    ['extended_visit_seconds','مراجعة الزيارة بعد (ثواني)'],
    ['offline_hours','مهلة رفع القراءة (ساعات)'],
    ['raw_retention_days','مدة الاحتفاظ المستهدفة (أيام)']
  ];
  const clock = minutes => [Math.floor(minutes / 60), minutes % 60].map(n => String(n).padStart(2,'0')).join(':');
  const asMinutes = value => {
    const [hour,minute] = value.split(':').map(Number);
    return hour * 60 + minute;
  };
  async function load() {
    const policy = await api(endpoint);
    const weekdays = dayLabels.map((day,i) => label(day,
      input('day'+i,'checkbox',{required:false,checked:policy.work_days.includes(i)})));
    container.replaceChildren(form([
      label('جلسات التتبع',select('enabled',[['off','متوقفة'],['on','مفعلة']],policy.enabled ? 'on' : 'off')),
      label('بداية الدوام بتوقيت القاهرة',input('start','time',{value:clock(policy.work_start_minute)})),
      label('نهاية الدوام بتوقيت القاهرة',input('end','time',{value:policy.work_end_minute === 1440 ? '00:00' : clock(policy.work_end_minute)})),
      el('fieldset',{},el('legend',{},'أيام الدوام'),weekdays),
      ...numerical.map(([key,title]) => label(title,input(key,'number',{value:policy[key],min:1})))
    ],'حفظ إعدادات التتبع', async fields => {
      await api(endpoint,{
        enabled:fields.enabled === 'on',
        version:policy.version,
        work_days:dayLabels.map((_,i) => i).filter(i => fields['day'+i] === 'on'),
        work_start_minute:asMinutes(fields.start),
        work_end_minute:asMinutes(fields.end) || 1440,
        ...Object.fromEntries(numerical.map(([key]) => [key,Number(fields[key])]))
      });
      await load();
      status('تم حفظ إعدادات التتبع.');
    }));
  }
  const details = el('details',{ontoggle:event => {
    if (event.currentTarget.open && !container.childElementCount) {
      load().catch(error => status(errorMessage(error),true));
    }
  }},el('summary',{},'إعدادات التتبع الميداني'),container);
  return details;
}

const masterModuleTitles={today:'التشغيل اليومي',reports:'التقارير والتحليلات',customers:'العملاء',sales:'المبيعات',field:'الزيارات والمتابعات',finance:'الحسابات والأواجل',notifications:'الإشعارات',inventory:'المخزون والعهد',procurement:'الموردون والاستلام',settings:'إدارة الشركة'};
const masterRoleTitles={owner:'المالك',accountant:'المحاسب',rep:'المندوب'};
const masterCatch=fn=>()=>fn().catch(error=>status(errorMessage(error),true));
function masterBack(fn,title='رجوع للشركات'){return el('button',{type:'button',className:'secondary',onclick:masterCatch(fn)},uiIcon('arrow'),title);}
function masterHeading(title,description){return el('div',{className:'v2-master-head'},el('span',{className:'v2-kicker'},'MADAR MASTER / CONTROL CENTER'),el('h1',{},title),el('p',{className:'empty'},description));}
async function editWorkspaceConfig(item){
  const ticket=++viewVersion,path='/master/companies/'+item.id+'/workspace';
  const info=await api(path);if(ticket!==viewVersion)return;
  let config=JSON.parse(JSON.stringify((info.draft||info.active).config)),role='owner';
  const settings=config._settings??={required_contact:[],invoice_title:'',quote_title:'',statement_title:''};
  const initialConfig=JSON.stringify(config);
  const stage=el('div',{className:'master-config-stage'}),preview=el('div',{className:'master-preview'});
  const rolePicker=select('preview_role',Object.entries(masterRoleTitles),role);
  rolePicker.onchange=()=>{role=rolePicker.value;render();};
  function render(){
    const entry=config[role];
    const home=select('home',entry.order.map(k=>[k,masterModuleTitles[k]]),entry.home);
    const mobile=luxePreview?(entry.mobile??['today','customers','sales','inventory']):(entry.mobile??=['today','customers','sales','inventory']);
    const mobileChoices=el('div',{className:'master-mobile-config'},...Array.from({length:4},(_,i)=>{
      const pick=select('mobile_'+i,[['','بدون اختصار'],...entry.order.map(k=>[k,masterModuleTitles[k]])],mobile[i]||'');
      pick.onchange=()=>{const values=Array.from(mobileChoices.querySelectorAll('select')).map(x=>x.value).filter(Boolean);if(!values.length||new Set(values).size!==values.length){status('اختر من 1 إلى 4 أقسام مختلفة.',true);render();return;}entry.mobile=values;render();};
      return label('اختصار '+(i+1),pick);
    }));
    home.onchange=()=>{entry.home=home.value;render();};
    stage.replaceChildren(label('صفحة البداية',home),el('small',{},'ترتيب القائمة الجانبية؛ جميع الأقسام المتاحة للدور تظل موجودة.'),...entry.order.map((key,i)=>el('div',{className:'master-order-row'},uiIcon(navIcons[key]),el('span',{},masterModuleTitles[key]),el('button',{type:'button',className:'secondary',disabled:i===0,ariaLabel:'رفع '+masterModuleTitles[key],onclick:()=>{[entry.order[i-1],entry.order[i]]=[entry.order[i],entry.order[i-1]];render();}},'↑'),el('button',{type:'button',className:'secondary',disabled:i===entry.order.length-1,ariaLabel:'خفض '+masterModuleTitles[key],onclick:()=>{[entry.order[i+1],entry.order[i]]=[entry.order[i],entry.order[i+1]];render();}},'↓'))));
    stage.append(el('h3',{},'التنقل السفلي للموبايل'),mobileChoices);
    preview.replaceChildren(el('div',{className:'master-preview-brand'},el('span',{className:'v2-mark'},'M'),el('strong',{},item.name),el('small',{},masterRoleTitles[role])),...entry.order.map(k=>el('div',{className:'master-preview-row'+(k===entry.home?' selected':'')},uiIcon(navIcons[k]),masterModuleTitles[k],k===entry.home?el('small',{},'البداية'):'')));
    preview.append(el('h3',{},'معاينة الاختصارات'),el('div',{className:'master-role-modules'},...mobile.map(k=>el('span',{},masterModuleTitles[k])),el('span',{},'المزيد')));
    if(luxePreview)preview.replaceChildren(controlWorkspacePreview(item,role,entry,mobile));
  }
  const save=async extra=>{await api(path+'/draft',{expected_version:info.active.version,expected_draft:info.draft?.id??null,...extra});await editWorkspaceConfig(item);status('تم حفظ المسودة. لم تتغير مساحة عمل الشركة بعد.');};
  const publish=async fields=>{if(!fields.confirm){status('أكد نشر المسودة أولاً.',true);return;}if(luxePreview&&JSON.stringify(config)!==initialConfig){status('احفظ التعديلات الحالية قبل النشر.',true);return;}await api(path+'/publish',{draft_id:info.draft.id});await editWorkspaceConfig(item);status('تم نشر ترتيب مساحة العمل.');};
  const release=info.draft?panel('مسودة محفوظة',el('p',{},'النشر يطبق المسودة المحفوظة فقط، وليس التعديلات غير المحفوظة في المعاينة.'),form([label('أؤكد نشر المسودة للشركة',input('confirm','checkbox'))],'نشر المسودة المحفوظة',publish)):panel('لا توجد مسودة',el('p',{className:'empty'},'احفظ التعديلات أولاً ثم انشرها.'));
  const fieldSettings=panel('حقول العميل الإلزامية',el('p',{className:'empty'},'تسري عند إنشاء العميل أو تعديل التواصل أو تحويل عميل محتمل. لا تغير السجلات القديمة تلقائيًا.'),...Object.entries({phone:'رقم الهاتف',address:'العنوان'}).map(([k,title])=>{const c=input(k,'checkbox',{required:false,checked:settings.required_contact.includes(k)});c.onchange=()=>{settings.required_contact=Object.keys({phone:1,address:1}).filter(x=>x===k?c.checked:settings.required_contact.includes(x));};return el('label',{className:'master-contact-toggle'},el('span',{},title),c);}));
  const docs=panel('عناوين المستندات المطبوعة',el('p',{className:'empty'},'تطبق على الطباعة بعد النشر. تظل المراجع والقيم المالية ثابتة.'),...Object.entries({invoice_title:'عنوان الفاتورة',quote_title:'عنوان عرض السعر',statement_title:'عنوان كشف الحساب'}).map(([k,title])=>{const c=input(k,'text',{required:false,maxLength:80,value:settings[k],placeholder:'العنوان الافتراضي'});c.oninput=()=>settings[k]=c.value;return label(title,c);}));
  workspace.replaceChildren(masterBack(()=>user.mode==='postgres_staging'?showStagingAutomationCompanies():masterCompany(item)),masterHeading((user.mode==='postgres_staging'?'حقول العملاء والمطبوعات · ':'تخصيص مساحة العمل · ')+item.name,user.mode==='postgres_staging'?'إعدادات حقول العملاء والطباعة فقط؛ تخصيص التنقل غير متاح في هذه المساحة.':'ترتيب الواجهة حسب الدور من دون تغيير صلاحياته أو قواعد التشغيل.'),el('div',{className:'v2-metrics'},v2Metric('الإصدار المنشور',String(info.active.version),'settings'),v2Metric('المسودة',info.draft?'محفوظة':'لا توجد','clock')),
    ...(user.mode==='postgres_staging'?[]:[el('div',{className:'master-editor-grid control-studio-grid'},panel('تخصيص التنقل',label('الدور',rolePicker),stage,form([],'حفظ مسودة',()=>save({config}))),panel('معاينة القائمة',preview,el('p',{className:'empty'},'معاينة ترتيب التنقل فقط، لا تعرض بيانات الشركة أو تحاكي صلاحياتها.')))]),fieldSettings,docs,form([],'حفظ مسودة جميع الإعدادات',()=>save({config})),release,panel('سجل إصدارات مساحة العمل',table(['الإصدار','تاريخ النشر','الإجراء'],[...info.history,{version:0,created:'الإعداد الأصلي'}].map(r=>[String(r.version),r.created,r.version===info.active.version?'منشور':form([],'استرجاع كمسودة',()=>save({from_version:r.version}))]))));if(user.mode!=='postgres_staging')render();
}
const accessGroupTitles={sales:'البيع والطلبات والمرتجعات',collections:'التحصيل والرد النقدي',field:'الزيارات والمتابعات والمواقع',inventory:'المخزون والأصناف',finance:'الخزينة والمصروفات',procurement:'المشتريات والموردون',customers:'بيانات العملاء',notifications:'الإشعارات'};
const restrictedViewTitles={customers:'دليل العملاء (بيانات التواصل)',catalog:'دليل الأصناف وأسعارها',orders:'بنود الطلبات وحالتها',receivables:'أرصدة العملاء فقط',warehouse:'أرصدة المخزن وتحويلات العهدة'};
// Control Studio: visual preview only. The server remains the authority for every action.
function controlWorkspacePreview(item,role,entry,mobile){
  const groups=luxeWorkspaces.map(([key,title,icon,ids])=>[key,title,icon,entry.order.filter(k=>ids.includes(k))]).filter(x=>x[3].length);
  const area=groups.find(x=>x[3].includes(entry.home))||groups[0];
  const rail=el('div',{className:'control-preview-rail'},...groups.map(([k,title,icon])=>el('div',{className:k===area?.[0]?'selected':''},uiIcon(icon),el('small',{},title))));
  return el('div',{className:'control-workspace-preview'},el('div',{className:'master-preview-brand'},el('span',{className:'v2-mark'},'M'),el('div',{},el('strong',{},item.name),el('small',{},masterRoleTitles[role]))),el('div',{className:'control-preview-shell'},rail,el('div',{className:'control-preview-sub'},el('strong',{},area?.[1]||'—'),...(area?.[3]||[]).map(k=>el('div',{className:k===entry.home?'selected':''},uiIcon(navIcons[k]),masterModuleTitles[k]))),el('div',{className:'control-preview-canvas'},el('small',{},'صفحة البداية'),el('strong',{},masterModuleTitles[entry.home]),el('span',{},'معاينة التنقل فقط'))),el('h3',{},'اختصارات الموبايل'),el('div',{className:'control-preview-dock'},...mobile.map(k=>el('div',{},uiIcon(navIcons[k]),el('small',{},masterModuleTitles[k]))),el('div',{},uiIcon('menu'),el('small',{},'المزيد'))));
}
// Registry describes existing restriction groups, not independent grants or backend endpoints.
const controlActionGroups={sales:['bag','بيع / طلب / مرتجع'],collections:['wallet','تحصيل / رد نقدي'],field:['pin','زيارة / متابعة'],inventory:['box','أصناف / مخزون'],finance:['wallet','مصروف / عهدة / خزينة'],procurement:['truck','شراء / مورد'],customers:['users','بيانات العميل'],notifications:['bell','إشعارات']};
function controlAccessPreview(member,config,published){
  function state(c){const key=c.assignments[member.id],p=c.profiles[key];if(key&&(!p||p.base!==member.role))return {p:{name:'تعيين غير صالح',read:[]},mode:'restricted'};return {p,mode:p?.read!=null?'restricted':p?'overlay':'base'};}
  const now=state(config),before=state(published);
  function action(c,st,k){if(st.p?.read?.includes('warehouse')&&st.p.write?.includes('inventory')&&k==='inventory')return 'warehouse';if(st.mode==='restricted'||(k==='procurement'&&!c.modules.procurement))return 'blocked';if(st.mode==='overlay'&&!st.p.write.includes(k))return 'blocked';return 'base';}
  const text={blocked:'محجوب',base:'حسب الدور الأساسي',warehouse:'تحويلات العهدة فقط'};
  return el('div',{className:'control-access-preview'},el('div',{className:'control-person'},uiIcon('users'),el('div',{},el('strong',{},member.email),el('small',{},masterRoleTitles[member.role]+' · '+(now.p?.name||'الدور الأساسي')))),el('p',{className:'control-preview-note'},'محاكاة القيود فقط؛ السماح داخل المجموعة لا يمنح صلاحية جديدة ولا يتجاوز حالة العملية.'),now.mode==='restricted'?el('div',{className:'control-read-list'},el('strong',{},'واجهات القراءة المسموحة'),...Object.entries(restrictedViewTitles).map(([k,v])=>el('div',{},el('span',{},v),el('small',{},now.p.read.includes(k)?'مسموح ضمن النطاق':'محجوب')))):el('p',{className:'empty'},'القراءة حسب الدور الأساسي.'),el('div',{className:'control-action-list'},...Object.entries(controlActionGroups).map(([k,[icon,title]])=>{const n=action(config,now,k),b=action(published,before,k);return el('div',{className:'control-action-row'},uiIcon(icon),el('div',{},el('strong',{},title),el('small',{},n===b?'دون تغيير':'المنشور: '+text[b])),el('span',{className:'control-state '+n},text[n]));})),el('p',{className:'empty'},'المشتريات: '+(config.modules.procurement?'مفعلة':'متوقفة')+' · ذكاء الأعمال: '+(config.modules.analytics?'مفعل':'متوقف')));
}
async function editAccessConfig(item){
  const ticket=++viewVersion,path='/master/companies/'+item.id+'/access', info=await api(path);if(ticket!==viewVersion)return;
  const config=JSON.parse(JSON.stringify(info.draft?.config||info.active.config));const initialConfig=JSON.stringify(config);
  const stage=el('div',{className:'master-access-stage'}),preview=el('div',{});
  const moduleTitles={procurement:'المشتريات والموردون',analytics:'مركز ذكاء الأعمال المتقدم'};
  const memberPicker=select('control_member',info.members.map(m=>[m.id,m.email+' · '+masterRoleTitles[m.role]]));memberPicker.onchange=()=>renderPreview();
  const previewBody=el('div');
  function check(checked,change){const c=el('input',{type:'checkbox'});c.checked=checked;c.onchange=()=>{change(c.checked);renderPreview();};return c;}
  function renderPreview(){if(luxePreview){const m=info.members.find(x=>x.id===memberPicker.value);previewBody.replaceChildren(m?controlAccessPreview(m,config,info.active.config):el('p',{className:'empty'},'لا يوجد محاسب أو مندوب لمعاينته.'));preview.replaceChildren(label('معاينة مستخدم',memberPicker),previewBody);return;}preview.replaceChildren(el('p',{},'الوحدات: '+Object.keys(moduleTitles).map(k=>moduleTitles[k]+': '+(config.modules[k]?'مفعلة':'متوقفة')).join(' · ')),...info.members.map(m=>{const p=config.profiles[config.assignments[m.id]];return el('div',{className:'master-preview-row'},el('div',{},el('strong',{},m.email),el('p',{},p?p.name+' · '+(p.read!=null?'قراءة مقيدة: '+(p.read.map(k=>restrictedViewTitles[k]).join('، ')||'لا بيانات مسموحة'):(p.write.map(k=>accessGroupTitles[k]).join('، ')||'قراءة فقط بالنطاق الأساسي')):'الدور الأساسي دون تقييد إضافي')));}));}
  function render(){
    const profiles=Object.entries(config.profiles).map(([key,p])=>{
      const name=input('profile_name','text',{value:p.name,maxLength:80});name.oninput=()=>{p.name=name.value;renderPreview();};
      if(p.read?.includes('warehouse'))return el('div',{className:'access-profile'},label('اسم الدور',name),el('p',{},'أمين مخزن · أرصدة الكميات وتحويلات العهدة دون أسعار أو حسابات أو بيانات العملاء.'),label('إنشاء تحويل للصرف واعتماد أو رفض التحويلات المعلقة',check(p.write.includes('inventory'),on=>{p.write=on?['inventory']:[];})),el('button',{type:'button',className:'secondary',onclick:()=>{delete config.profiles[key];for(const id of Object.keys(config.assignments))if(config.assignments[id]===key)delete config.assignments[id];render();}},'حذف الدور من المسودة'));
      const restricted=p.read!=null;
      const mode=check(restricted,on=>{p.write=[];p.read=on?[]:null;render();});
      return el('div',{className:'access-profile'},label('اسم الدور',name),el('p',{},'الدور الأساسي: '+masterRoleTitles[p.base]),label('مساحة قراءة مقيدة (بدون تنفيذ عمليات)',mode),el('p',{className:'empty'},restricted?'تُمنع كل العمليات والتقارير والطباعة غير المصرح بها. اختر البيانات المسموح بعرضها أدناه.':'القراءة تظل حسب الدور الأساسي. يمكنك تقييد تنفيذ العمليات أدناه.'),el('div',{className:'access-checks'},restricted?Object.entries(restrictedViewTitles).filter(([g])=>g!=='warehouse').map(([g,t])=>label(t,check(p.read.includes(g),on=>{p.read=on?[...p.read,g]:p.read.filter(x=>x!==g);}))):Object.entries(accessGroupTitles).map(([g,t])=>label(t,check(p.write.includes(g),on=>{p.write=on?[...p.write,g]:p.write.filter(x=>x!==g);})))),el('button',{type:'button',className:'secondary',onclick:()=>{delete config.profiles[key];for(const id of Object.keys(config.assignments))if(config.assignments[id]===key)delete config.assignments[id];render();}},'حذف الدور من المسودة'));
    });
    const base=select('base',[['rep','مندوب'],['accountant','محاسب']]);
    const assignments=info.members.map(m=>{const picker=select('profile',[['','الدور الأساسي'],...Object.entries(config.profiles).filter(([,p])=>p.base===m.role).map(([k,p])=>[k,p.name])],config.assignments[m.id]||'');picker.onchange=()=>{if(picker.value)config.assignments[m.id]=picker.value;else delete config.assignments[m.id];renderPreview();};return label(m.email+' · '+masterRoleTitles[m.role],picker);});
    stage.replaceChildren(panel('الوحدات الاختيارية',...Object.entries(moduleTitles).map(([k,t])=>label(t,check(config.modules[k],v=>config.modules[k]=v))),el('p',{className:'empty'},'التعطيل يمنع واجهات API المتخصصة؛ تبقى البيانات المشتركة والتقارير الأساسية متاحة وفق الصلاحيات الأصلية.')),panel('أدوار مخصصة مقيدة',...profiles,label('الدور الأساسي للقالب الجديد',base),el('button',{type:'button',onclick:()=>{let n=1;while(config.profiles['role_'+n])n++;config.profiles['role_'+n]={name:'دور جديد',base:base.value,write:[]};render();}},'إضافة قالب دور'),el('button',{type:'button',className:'secondary',onclick:()=>{let n=1;while(config.profiles['warehouse_'+n])n++;config.profiles['warehouse_'+n]={name:'أمين مخزن',base:'accountant',read:['warehouse'],write:['inventory']};render();}},'إضافة قالب أمين مخزن')),panel('تعيين الأدوار للمستخدمين',...assignments));renderPreview();
  }
  const save=form([],'حفظ مسودة الصلاحيات',async()=>{await api(path+'/draft',{expected_version:info.active.version,expected_draft:info.draft?.id??null,config});await editAccessConfig(item);status('تم حفظ المسودة دون تفعيل.');});
  const release=info.draft?form(luxePreview?[label('أؤكد نشر الصلاحيات للشركة',input('confirm_access','checkbox'))]:[],'نشر المسودة المحفوظة',async fields=>{if(luxePreview&&(!fields.confirm_access||JSON.stringify(config)!==initialConfig)){status('احفظ التعديلات الحالية وأكد النشر أولًا.',true);return;}await api(path+'/publish',{draft_id:info.draft.id});await editAccessConfig(item);status('تم نشر إعدادات الوصول.');}):el('p',{},'لا توجد مسودة للنشر.');
  workspace.replaceChildren(masterBack(()=>user.mode==='postgres_staging'?showStagingAutomationCompanies():masterCompany(item)),masterHeading((luxePreview?'Control Studio | ':'')+'الوحدات والأدوار · '+item.name,'قوالب تقييد الكتابة أو مساحات قراءة مقيدة دون توسيع نطاق الدور الأساسي.'),el('div',{className:'v2-metrics'},v2Metric('الإصدار المنشور',String(info.active.version),'settings')),el('div',{className:'master-editor-grid control-studio-grid'},stage,panel('معاينة الصلاحيات المقترحة',preview)),panel('اعتماد الإعدادات',save,release),panel('سجل النشر',table(['الإصدار','التاريخ'],info.history.map(x=>[String(x.version),x.created]))));render();
}

async function masterCompany(item){
  const ticket=++viewVersion;const info=await api('/master/companies/'+item.id+'/overview');if(ticket!==viewVersion)return;
  const action=(title,desc,icon,fn)=>el('button',{type:'button',className:'secondary master-action',onclick:masterCatch(fn)},uiIcon(icon),el('span',{},el('strong',{},title),el('small',{},desc)),uiIcon('arrow'));
  const endpoint='/master/companies/'+item.id;
  const rolesPanel=panel('الأدوار والوحدات المتاحة',...Object.entries(masterRoleTitles).map(([r,title])=>{
    const modules=Object.entries(masterModuleTitles).filter(([k])=>r!=='rep'||!['settings','procurement'].includes(k)).map(([k,t])=>el('span',{},t));
    return el('details',{},el('summary',{},title+' · '+info.roles[r]+' حساب'),el('p',{},'الأدوار الحالية ثابتة. تخصيص التنقل لا يمنح صلاحيات إضافية.'),el('div',{className:'master-role-modules'},modules));
  }));
  const health=await api(endpoint+'/configuration-status');if(ticket!==viewVersion)return;
  const monitor=panel('حالة التكوين',el('p',{className:'empty'},'بيانات التكوين الحالية فقط، وليست مراقبة لحظية للخوادم.'),table(['المؤشر','القيمة'],[['إصدار التطبيق',health.application_version],['مخطط SQLite',String(health.sqlite_schema)],['مساحة العمل',String(health.workspace_version)],['الصلاحيات',String(health.access_version)],['مسودة مساحة العمل',health.workspace_draft?'موجودة':'لا توجد'],['مسودة الصلاحيات',health.access_draft?'موجودة':'لا توجد']]));
  const controls=panel('إدارة التكوين',action('دورة البيع','مسودة، معاينة، نشر وسجل إصدارات','bag',()=>editWorkflow(item)),...(luxePreview?[action('الأتمتة','سياسة المتابعات التلقائية للزيارات الفائتة','bell',()=>editAutomationStudio(item))]:[]),action('الهوية والمطبوعات','الشعار والاسم واللون والتذييل','settings',()=>editBranding(item)),action('مساحة العمل','ترتيب الأقسام وصفحة البداية لكل دور','dashboard',()=>editWorkspaceConfig(item)),action('الوحدات والأدوار','تفعيل الوحدات وقوالب تقييد الكتابة','settings',()=>editAccessConfig(item)));
  const policies=panel('سياسات العمل الميداني',form([label('موقع الزيارة',select('required',[['off','اختياري'],['on','إلزامي · ١٠٠ متر']],item.location_required?'on':'off'))],'حفظ سياسة الزيارة',async fields=>{await api(endpoint+'/visit-location',{required:fields.required==='on'});item.location_required=fields.required==='on';status('تم حفظ إعداد الموقع.');}),form([label('المتابعات التلقائية',select('enabled',[['off','متوقفة'],['on','مفعّلة']],item.automatic_followups?'on':'off'))],'حفظ سياسة المتابعة',async fields=>{await api(endpoint+'/automatic-followups',{enabled:fields.enabled==='on'});item.automatic_followups=fields.enabled==='on';status('تم حفظ إعداد المتابعة.');}),trackingPolicyPanel(item));
  const metrics=el('div',{className:'v2-metrics'},v2Metric('إصدار دورة البيع',String(info.workflow.active.version),'settings'),v2Metric('إصدار مساحة العمل',String(info.workspace_version),'dashboard'),v2Metric('المندوبون',String(info.roles.rep),'users'),v2Metric('المحاسبون',String(info.roles.accountant),'users'));
  const configuration=el('div',{className:'master-editor-grid'},controls,rolesPanel),audit=panel('آخر تغييرات التكوين',table(['الإجراء','المرجع','التاريخ'],info.audit.map(a=>[a.action,a.subject,a.created])));
  if(!luxePreview){workspace.replaceChildren(masterBack(showMaster),masterHeading(info.branding.public_name,'مركز إعدادات الشركة وإصداراتها'),metrics,configuration,monitor,policies,audit);return;}
  const sections=[['config','التكوين والصلاحيات',configuration],['field','الميدان والمتابعات',policies],['health','الإصدارات وسجل التغييرات',el('div',{className:'company43-master-health'},monitor,audit)]];
  const tabs=el('div',{className:'stock-tabs company43-tabs'}),content=el('div',{className:'company43-master-body'}),buttons=new Map();
  function activate(key){for(const [id,,node] of sections){node.hidden=id!==key;buttons.get(id).setAttribute('aria-pressed',String(id===key));}}
  for(const [key,title,node] of sections){const b=el('button',{type:'button',className:'secondary',onclick:()=>activate(key)},title);buttons.set(key,b);tabs.append(b);content.append(node);}
  workspace.replaceChildren(masterBack(showMaster),masterHeading(info.branding.public_name,'مركز إعدادات الشركة وإصداراتها'),metrics,tabs,content);activate('config');
}
async function showMaster() {
  window.MadarLive?.setScope(null);
  document.body.dataset.workspace='master';setIdentity(null);const ticket=++viewVersion;
  const companies=await api('/master/companies');if(ticket!==viewVersion)return;
  const create=form([label('اسم الشركة',input('name')),...workflowFields(),label('بريد المالك',input('email','email',{dir:'ltr'})),label('كلمة مرور المالك',password())],'إنشاء الشركة',async data=>{await api('/master/companies',{...data,...workflowSettings(data)});await showMaster();status('تم إنشاء الشركة. المالك يقدر يدخل بحسابه.');});
  const search=input('company_search','search',{required:false,placeholder:'ابحث باسم الشركة…'}),list=el('div',{className:'master-company-list'});
  function render(){const q=search.value.trim().toLowerCase();const matches=companies.filter(c=>c.name.toLowerCase().includes(q));list.replaceChildren(...matches.map(item=>el('article',{className:'master-company-card'},el('div',{className:'master-company-title'},el('span',{className:'v2-mark'},'M'),el('div',{},el('strong',{},item.name),el('small',{},'إصدار دورة البيع '+item.version))),el('div',{className:'master-company-meta'},el('span',{},modes[item.approval][1]),el('span',{},fulfillmentModes[item.fulfillment][1]),el('span',{},item.location_required?'موقع إلزامي':'موقع اختياري')),el('button',{type:'button',onclick:masterCatch(()=>masterCompany(item))},'إدارة الشركة',uiIcon('arrow')))));if(!matches.length)list.append(el('p',{className:'empty'},'لا توجد شركات مطابقة.'));}
  search.oninput=render;render();
  workspace.replaceChildren(masterHeading('الإدارة المركزية','تأسيس الشركات وإدارة التكوين من سورس واحد، دون الدخول إلى بيانات العمليات.'),el('div',{className:'v2-metrics'},v2Metric('الشركات',String(companies.length),'box'),v2Metric('اعتماد قبل الفوترة',String(companies.filter(x=>x.approval).length),'settings'),v2Metric('تجهيز وشحن وتسليم',String(companies.filter(x=>x.fulfillment).length),'truck'),v2Metric('موقع زيارة إلزامي',String(companies.filter(x=>x.location_required).length),'pin')),el('div',{className:'master-directory-grid'},panel('دليل الشركات',search,list),panel('تأسيس شركة جديدة',create)));
}

function balanceText(value) {
  const amount = money.format(Math.abs(value) / 100);
  if (value < 0) return amount + ' لصالح العميل';
  if (value > 0) return amount + ' على العميل';
  return amount;
}

function saveCustomerReceipt(customer, value, refresh) {
  return refresh('/customers/'+customer.id+'/receipts',{amount:cents(value)},
    'تم تسجيل التحصيل على حساب '+customer.name+'.',true);
}

function salesReceiptPanel(customers, refresh, path=null) {
  if (!customers.length) {
    return {section:panel('تحصيل على حساب عميل',el('p',{className:'empty'},'مفيش عملاء متاحين.'))};
  }
  const available = new Map(customers.map(customer => [customer.id, customer]));
  const customer = select('customer',[['','اختار العميل'],...customers.map(item=>[item.id,item.name])]);
  customer.required = true;
  const payment = amount('amount');
  const enhanced=operatingPreview&&path;
  const search=input('receipt_customer_search','search',{required:false,placeholder:customers.some(c=>c.phone||c.code)?'الاسم، الهاتف أو الكود':'اسم العميل أو المعرّف'});
  search.setAttribute('aria-label','بحث عميل التحصيل');
  const identity=el('div',{className:'madar-transaction-customer',role:'status'});
  const snapshot=el('div',{className:'madar-receipt-snapshot',role:'status'});
  const projected=el('div',{className:'madar-receipt-projection',role:'status'});
  const hint=el('p',{className:'madar-transaction-hint',role:'status',hidden:true});
  let selected='',account=null,ticket=0;
  function renderProjection(){
    const n=payment.value&&payment.checkValidity()?cents(payment.value):null;
    const after=n>0&&Number.isSafeInteger(account?.balance)?account.balance-n:null;
    projected.replaceChildren(el('div',{},el('small',{},'الرصيد المتوقع بعد التحصيل'),el('strong',{},after===null?'—':balanceText(after))),el('small',{},'تقديري · لا يتغير الرصيد إلا بعد تأكيد السيرفر.'));
    if(after!==null)projected.dataset.amountMinor=String(after);else delete projected.dataset.amountMinor;
  }
  async function loadAccount(){
    const id=customer.value,request=++ticket;account=null;delete snapshot.dataset.amountMinor;renderProjection();
    if(!id){snapshot.replaceChildren(el('p',{className:'empty'},'اختار العميل لعرض حسابه.'));return;}
    snapshot.replaceChildren(madarSkeleton('جارٍ تحميل حساب العميل…'));
    try {
      const data=await api(path+'/customers/'+id+'/statement');
      if(request!==ticket||customer.value!==id)return;
      account=data;
      snapshot.replaceChildren(el('div',{className:'madar-receipt-current'},el('small',{},'الرصيد الحالي حسب آخر قراءة'),el('strong',{},Number.isSafeInteger(data.balance)?balanceText(data.balance):'غير متاح')),madarDailyAccountCard(data,cairoDate.format(new Date()),'حساب اليوم'));
      if(Number.isSafeInteger(data.balance))snapshot.dataset.amountMinor=String(data.balance);else delete snapshot.dataset.amountMinor;
      renderProjection();
    } catch(e){
      if(request!==ticket||customer.value!==id)return;
      snapshot.replaceChildren(el('p',{className:'error'},'تعذر تحميل الحساب: '+errorMessage(e)),el('button',{type:'button',className:'secondary',onclick:loadAccount},'إعادة المحاولة'));
      delete snapshot.dataset.amountMinor;
    }
  }
  function updateIdentity(){
    const c=available.get(customer.value);
    identity.replaceChildren(...(c?[el('span',{className:'madar-customer-avatar'},uiIcon('users')),el('div',{},el('strong',{},c.name),el('small',{},[c.phone,c.address].filter(Boolean).join(' · ')||'لا توجد بيانات اتصال'))]:[el('small',{},'لم يتم اختيار عميل')]));
  }
  customer.onchange = () => {
    if(enhanced){
      if(payment.value.trim()&&selected&&selected!==customer.value){customer.value=selected;hint.hidden=false;hint.textContent='امسح مبلغ المسودة قبل تغيير العميل.';return;}
      selected=customer.value;hint.hidden=true;updateIdentity();delete snapshot.dataset.amountMinor;loadAccount();
    }else payment.value='';
  };
  if(enhanced){
    search.oninput=()=>{
      const matches=customers.filter(c=>madarTransactionCustomerMatches(c,search.value));
      const options=customers.filter(c=>c.id===selected||matches.includes(c));
      customer.replaceChildren(el('option',{value:''},'اختار العميل'),...options.map(c=>el('option',{value:c.id},c.name)));
      customer.value=selected;hint.hidden=matches.length>0;hint.textContent=matches.length?'':'لا توجد نتائج مطابقة.';
    };
    payment.oninput=()=>{payment.value=madarArabicAmount(payment.value);renderProjection();};
    updateIdentity();renderProjection();snapshot.replaceChildren(el('p',{className:'empty'},'اختار العميل لعرض حسابه.'));
  }
  const fields=enhanced?[el('div',{className:'madar-transaction-setup'},label('بحث عن العميل',search),label('العميل',customer),hint,identity),snapshot,el('div',{className:'madar-payment-entry'},label('مبلغ التحصيل (ج.م)',payment),projected)]:[label('العميل',customer),label('المبلغ بالجنيه',payment)];
  const controls = form(fields,'تسجيل تحصيل',fields => {
    const account = available.get(fields.customer);
    if (!account) throw new Error('customer_not_found');
    return saveCustomerReceipt(account,fields.amount,refresh);
  });
  const section = panel('تحصيل على حساب عميل',controls);
  if(enhanced)section.classList.add('madar-receipt-workspace');
  section.luxeChooseCustomer=cid=>{if(!available.has(cid))return false;if(customer.value===cid)return true;if(payment.value.trim())return false;if(enhanced){search.value='';search.oninput();}customer.value=cid;customer.onchange();return true;};
  return {section, open(customerId) {
    if (customer.value !== customerId) {
      if(enhanced){if(!section.luxeChooseCustomer(customerId))return;}
      else { customer.value = customerId; customer.onchange(); }
    }
    section.scrollIntoView({block:'start'});
    payment.focus({preventScroll:true});
  }};
}

// Candidate 12: one action descriptor / ordering / rendering contract for LUXE.
// Client visibility is never an authorization grant. Existing server checks and forms remain authoritative.
const luxeActionOrders=new Map();
function luxeActionAllowed(access,group){
  return (!group || ((group!=='procurement'||access?.modules?.procurement!==false) &&
    (access?.write==null||access.write.includes(group)))) && access?.read==null;
}
function luxeActionKey(path,scope){return JSON.stringify(['madar-luxe-actions-v1',user?.email||'',path,scope]);}
function luxeActionOrder(path,scope,descriptors){
  const key=luxeActionKey(path,scope);let saved=luxeActionOrders.get(key);
  if(!saved)try{const v=JSON.parse(localStorage.getItem(key)||'[]');saved=Array.isArray(v)?v.filter(x=>typeof x==='string'):[];}catch{saved=[];}
  const allowed=descriptors.filter(a=>a.allowed!==false&&typeof a.run==='function');
  const rank=id=>{const i=saved.indexOf(id);return i<0?Number.MAX_SAFE_INTEGER:i;};
  return [...new Map(allowed.map(a=>[a.id,a])).values()].sort((a,b)=>rank(a.id)-rank(b.id));
}
function luxeSaveActionOrder(path,scope,ids){const key=luxeActionKey(path,scope);luxeActionOrders.set(key,ids);try{localStorage.setItem(key,JSON.stringify(ids));}catch{/* private mode or disabled storage */}}
function luxeActionButton(a,cls='secondary crm-action'){
  const b=el('button',{type:'button',className:cls,onclick:()=>{if(a.allowed===false)return;return a.run();}},el('span',{className:'luxe-action-glyph'},uiIcon(a.icon)),el('span',{className:'luxe-action-label'},a.title));
  b.dataset.action=a.id;return b;
}
function luxeActionSurface(path,scope,descriptors,{className='crm-actions',buttonClass='secondary crm-action',extras=[],editable=true}={}){
  const grid=el('div',{className}), editor=el('div',{className:'luxe-action-editor',hidden:true});
  const toggle=el('button',{type:'button',className:'secondary luxe-action-customize',onclick:()=>{editor.hidden=!editor.hidden;toggle.setAttribute('aria-expanded',String(!editor.hidden));if(!editor.hidden)drawEditor();}},uiIcon('settings'),'ترتيب الإجراءات');
  toggle.setAttribute('aria-expanded','false');
  function draw(){grid.replaceChildren(...luxeActionOrder(path,scope,descriptors).map(a=>luxeActionButton(a,buttonClass)),...extras);}
  function drawEditor(focusId, direction){const items=luxeActionOrder(path,scope,descriptors);editor.replaceChildren(el('p',{className:'stock-hint'},'ترتيب شخصي على هذا الجهاز، لا يغيّر الصلاحيات.'),...items.map((a,i)=>{
    const move=(offset)=>{const next=[...items];[next[i],next[i+offset]]=[next[i+offset],next[i]];luxeSaveActionOrder(path,scope,next.map(x=>x.id));draw();drawEditor(a.id,offset);};
    const up=el('button',{type:'button',className:'secondary',disabled:i===0,onclick:()=>move(-1)},'↑'),down=el('button',{type:'button',className:'secondary',disabled:i===items.length-1,onclick:()=>move(1)},'↓');up.setAttribute('aria-label','تقديم '+a.title);down.setAttribute('aria-label','تأخير '+a.title);
    if(a.id===focusId)queueMicrotask(()=>{const target=direction===-1?up:down;if(!target.disabled)target.focus();else toggle.focus();});
    return el('div',{className:'luxe-action-editor-row'},el('span',{},a.title),up,down);
  }),el('button',{type:'button',className:'secondary',onclick:()=>{luxeSaveActionOrder(path,scope,[]);draw();drawEditor();}},'استعادة الترتيب الافتراضي'));}
  draw();return el('div',{className:'luxe-action-surface'},grid,...(editable&&luxeActionOrder(path,scope,descriptors).length>1?[toggle,editor]:[]));
}
// C24: one native modal shell for existing operations. No duplicate business logic.
function luxeOperationPopup(){
  const title=el('h2',{id:'luxe-operation-popup-title'}),message=el('p',{className:'luxe-popup-notice'}),body=el('div',{className:'luxe-popup-body'});
  message.setAttribute('role','status');
  const close=el('button',{type:'button',className:'secondary luxe-popup-close',onclick:()=>dismiss()},uiIcon('close'));close.setAttribute('aria-label','إغلاق العملية');
  const dialog=el('dialog',{className:'luxe-operation-popup'},el('header',{className:'luxe-popup-head'},title,close),message,body);
  dialog.setAttribute('aria-labelledby',title.id);
  let current=null,anchor=null,opener=null,unlock=[],afterDismiss=null;
  function busy(){return !!current?.querySelector('form button[type=submit]:disabled')||!!current?.querySelector('dialog[open]');}
  function restore(){
    if(!current)return;
    if(anchor?.parentNode)anchor.replaceWith(current);
    for(const [node,wasInert] of unlock)node.inert=wasInert;unlock=[];
    current.classList.remove('luxe-popup-mounted');current=null;anchor=null;
    const callback=afterDismiss;afterDismiss=null;callback?.();
    if(opener?.isConnected&&!opener.closest('dialog:not([open])'))opener.focus({preventScroll:true});
    opener=null;
  }
  function dismiss(){if(busy())return;dialog.close();restore();}
  dialog.addEventListener('cancel',e=>{e.preventDefault();dismiss();});
  dialog.addEventListener('close',()=>{if(!dialog.open)restore();});
  function open(section,label,cid,{lockCustomer=false,onDismiss=null}={}){
    if(!section||!section.isConnected)return false;
    if(dialog.open){if(busy())return false;dismiss();}
    if(current)restore();
    title.textContent=label;message.textContent='';message.classList.remove('error');body.inert=false;afterDismiss=onDismiss;
    if(cid&&section.luxeChooseCustomer&&!section.luxeChooseCustomer(cid)){
      message.classList.add('error');
      message.append(el('span',{},lockCustomer?'فيه مسودة لعميل مختلف. ارجع وأكملها خارج الزيارة؛ لن يتم تغيير عميل الزيارة.':'فيه مسودة لعميل مختلف. لم يتم تغيير العميل. '));
      if(!lockCustomer)message.append(el('button',{type:'button',className:'secondary',onclick:()=>{body.inert=false;message.replaceChildren();message.classList.remove('error');}},'استكمال المسودة السابقة'));
      // Do not permit interaction with a conflicting draft until explicitly resumed.
      body.inert=true;title.textContent=label+' · مسودة سابقة';
    }
    if(lockCustomer&&!body.inert){for(const field of section.querySelectorAll('select[name=customer],input[name=customer_search]')){const node=field.closest('label')||field;unlock.push([node,node.inert]);node.inert=true;}message.textContent='العميل مثبت على الزيارة الحالية.';}
    opener=document.activeElement;anchor=document.createComment('madar-popup-origin');section.before(anchor);current=section;body.append(section);section.classList.add('luxe-popup-mounted');dialog.showModal();body.scrollTop=0;close.focus({preventScroll:true});return true;
  }
  return {dialog,open};
}
function luxeActionPalette(path,role,descriptors){
  const dialog=el('dialog',{className:'luxe-command luxe-action-palette'});dialog.setAttribute('aria-label','مركز الإجراءات');
  const query=input('action_search','search',{required:false,placeholder:'ابحث عن إجراء…'});query.setAttribute('aria-label','بحث الإجراءات');
  const list=el('div',{className:'luxe-action-results'}), scope='global:'+role;
  const close=el('button',{type:'button',className:'secondary',onclick:()=>dialog.close()},'إغلاق');
  const button=el('button',{type:'button',className:'secondary luxe-global-action',onclick:()=>{query.value='';draw();dialog.showModal();query.focus();}},uiIcon('plus'),el('span',{},'إجراء جديد'));button.setAttribute('aria-label','مركز الإجراءات');
  const branches=[['sales','البيع','bag'],['collection','التحصيل','wallet'],['returns','المرتجعات','return'],['followup','المتابعة','clock'],['visit','الزيارة','pin'],['other','عمليات أخرى','layers']];
  const expanded=new Map();
  function branch(a){return a.branch||({'customer.order':'sales','customer.quote':'sales','customer.collection':'collection','customer.return':'returns','customer.followups':'followup','customer.visit':'visit'}[a.id]||'other');}
  function draw(){const term=query.value.trim().toLowerCase();const found=luxeActionOrder(path,scope,descriptors).filter(a=>[a.title,a.hint||'',branches.find(x=>x[0]===branch(a))?.[1]||''].some(x=>x.toLowerCase().includes(term)));const orderedBranches=branches.filter(([key])=>found.some(a=>branch(a)===key)).sort((a,b)=>found.findIndex(x=>branch(x)===a[0])-found.findIndex(x=>branch(x)===b[0]));list.replaceChildren(...orderedBranches.flatMap(([key,label,icon])=>{const matches=found.filter(a=>branch(a)===key);if(!matches.length)return [];const group=el('details',{className:'luxe-operation-branch',open:!!term||expanded.get(key)!==false},el('summary',{},uiIcon(icon),el('strong',{},label),el('small',{},String(matches.length))),el('div',{className:'luxe-operation-branch-items'},...matches.map(a=>{const b=luxeActionButton({...a,run:()=>{dialog.close();a.run();}},'secondary luxe-action-result');b.replaceChildren(uiIcon(a.icon),el('span',{className:'luxe-action-result-copy'},el('strong',{},a.title),el('small',{},a.hint||'')),uiIcon('arrow'));return b;})));group.dataset.branch=key;group.addEventListener('toggle',()=>{if(!query.value.trim()&&group.isConnected)expanded.set(key,group.open);});return [group];}),...(!found.length?[el('p',{className:'empty'},'لا توجد إجراءات متاحة مطابقة.')]:[]));}
  query.oninput=draw;
  const preferences=luxeActionSurface(path,scope,descriptors.map(a=>({...a,run:()=>{dialog.close();a.run();}})),{className:'luxe-action-pref-grid',editable:true});
  const editor=el('details',{className:'luxe-action-preferences'},el('summary',{},'تخصيص الترتيب الشخصي'),preferences);editor.addEventListener('toggle',draw);preferences.addEventListener('click',()=>queueMicrotask(draw));
  dialog.append(el('div',{className:'luxe-action-palette-title'},el('h2',{},'مركز الإجراءات'),el('small',{},'الإجراءات المتاحة لدورك وحالة البيانات الحالية')),el('div',{className:'luxe-command-head'},query,close),list,editor);return {dialog,button};
}

// C29: role-scoped chooser for contextual operations entered without a selected customer.
function luxeOperationCustomerPicker(customers){
  const title=el('h2',{},'اختيار العميل'),query=input('operation_customer_search','search',{required:false,placeholder:'ابحث بالاسم أو الهاتف أو العنوان'}),rows=el('div',{className:'luxe-operation-customers'});
  query.setAttribute('aria-label','بحث عن عميل للعملية');
  const close=el('button',{type:'button',className:'secondary',onclick:()=>dialog.close()},'إلغاء');
  const dialog=el('dialog',{className:'luxe-operation-customer-picker'},el('header',{className:'luxe-popup-head'},title,close),query,rows);dialog.setAttribute('aria-label','اختيار عميل للعملية');
  let eligible=[],run=null;
  function draw(){const term=query.value.trim().toLowerCase();const found=eligible.filter(c=>[c.name,c.phone,c.address].some(x=>String(x||'').toLowerCase().includes(term)));rows.replaceChildren(...found.map(c=>{const b=el('button',{type:'button',className:'secondary luxe-operation-customer',onclick:()=>{const action=run;dialog.close();action?.(c.id);}},uiIcon('users'),el('span',{},el('strong',{},c.name),el('small',{},[c.phone,c.address].filter(Boolean).join(' · '))),uiIcon('arrow'));b.dataset.customerId=c.id;return b;}),...(!found.length?[el('p',{className:'empty'},'لا يوجد عميل مطابق متاح لهذه العملية.')]:[]));}
  query.oninput=draw;
  return {dialog,open(label,action,filter=()=>true){eligible=customers.filter(filter);run=action;title.textContent=label+' · اختيار العميل';query.value='';draw();dialog.showModal();query.focus();}};
}

// C27: shared customer context. Null means not supplied, never zero or a guessed location.
function luxeCustomerContext({id,name,phone,address,rep,team,balance,last,followup,order}){
  return {id,name,phone,address,rep,team,balance,last,followup,order};
}
function luxeCustomerPriority(context,descriptors,day=cairoDate.format(new Date())){
  const allowed=new Map(descriptors.filter(a=>a.allowed!==false&&typeof a.run==='function').map(a=>[a.id,a]));
  const choose=(id,reason)=>allowed.has(id)?{...allowed.get(id),reason}:null;
  const due=context.followup&&(context.taskMode||context.followup.due_date<=day);
  return (due&&choose('customer.followups','متابعة '+(context.followup.due_date<day?'متأخرة':context.followup.due_date===day?'مستحقة اليوم':'قادمة')))||
    (context.order&&choose('customer.open-order','طلب مفتوح يحتاج متابعة'))||
    (context.balance>0&&choose('customer.collection','رصيد مستحق على العميل'))||
    (context.followup?.reason==='visit'&&choose('customer.visit','متابعة زيارة مجدولة'))||
    choose('customer.order','إجراء بيع جديد')||choose('customer.statement','مراجعة الحساب')||[...allowed.values()][0]||null;
}
function luxeCustomerDate(value){if(!value)return '—';if(value.length===10)return value;const d=new Date(value.replace(' ','T')+(value.endsWith('Z')?'':'Z'));return Number.isNaN(d.getTime())?value:cairoTime.format(d);}
function luxeCustomerContextCard(context,{open,compact=false}={}){
  const {name,phone,address,rep,team,balance,last,followup}=context;
  const title=open?el('button',{type:'button',className:'secondary luxe-context-name',onclick:open},name,uiIcon('arrow')):el('strong',{className:'luxe-context-name'},name);
  const known=balance!==null&&balance!==undefined;
  const chip=(label,value)=>el('div',{},el('small',{},label),el('strong',{},value||'—'));
  return el('div',{className:'luxe-customer-context'+(compact?' compact':'')},
    el('div',{className:'luxe-context-identity'},title,el('small',{},[team,rep].filter(Boolean).join(' · ')||'المندوب غير متاح'),el('small',{},address||'العنوان غير متاح'),phone?el('bdi',{className:'luxe-context-phone'},phone):el('small',{},'الهاتف غير متاح')),
    el('div',{className:'luxe-context-facts'},chip(known?(balance>0?'مستحق على العميل':balance<0?'رصيد لصالح العميل':'رصيد العميل'):'رصيد العميل',known?money.format(Math.abs(balance)/100):'غير متاح'),chip('آخر تعامل مسجل',luxeCustomerDate(last))),
    followup?el('div',{className:'luxe-context-followup'},el('strong',{},followup.note||'متابعة العميل'),el('small',{},followup.due_date||'—')):'');
}
function luxeDynamicCustomerActions(path,scope,context,descriptors,{extras=[]}={}){
  const surface=el('div',{className:'luxe-context-actions'}),items=luxeActionOrder(path,scope,descriptors),primary=luxeCustomerPriority(context,items);
  const core=['customer.order','customer.collection','customer.followups','customer.visit'];
  if(primary){const button=luxeActionButton(primary,'luxe-context-primary');surface.append(el('div',{className:'luxe-context-priority'},el('small',{},primary.reason||'الإجراء المتاح'),button));}
  const rest=items.filter(a=>a.id!==primary?.id),quick=rest.filter(a=>core.includes(a.id)).slice(0,3),more=rest.filter(a=>!quick.includes(a));
  surface.append(el('div',{className:'luxe-context-quick'},...quick.map(a=>luxeActionButton(a)),...extras));
  if(more.length)surface.append(el('details',{className:'luxe-context-more'},el('summary',{},'إجراءات سريعة أخرى'),el('div',{className:'luxe-context-quick'},...more.map(a=>luxeActionButton(a)))));
  if(items.length>1){const prefs=el('details',{className:'luxe-context-more'},el('summary',{},'ترتيب الإجراءات'));const rows=el('div',{className:'luxe-action-editor'});prefs.append(rows);function reorder(){rows.replaceChildren(el('p',{className:'stock-hint'},'الأولوية المقترحة ثابتة حسب حالة العميل. باقي الإجراءات حسب ترتيبك.'),...luxeActionOrder(path,scope,descriptors).map((a,i,arr)=>{const move=d=>{const next=[...arr];[next[i],next[i+d]]=[next[i+d],next[i]];luxeSaveActionOrder(path,scope,next.map(x=>x.id));const replacement=luxeDynamicCustomerActions(path,scope,context,descriptors,{extras});surface.replaceWith(replacement);replacement.querySelector('.luxe-context-more:last-child').open=true;};const up=el('button',{type:'button',className:'secondary',disabled:i===0,onclick:()=>move(-1)},'↑'),down=el('button',{type:'button',className:'secondary',disabled:i===arr.length-1,onclick:()=>move(1)},'↓');up.setAttribute('aria-label','تقديم '+a.title);down.setAttribute('aria-label','تأخير '+a.title);return el('div',{className:'luxe-action-editor-row'},el('span',{},a.title),up,down);}),el('button',{type:'button',className:'secondary',onclick:()=>{luxeSaveActionOrder(path,scope,[]);surface.replaceWith(luxeDynamicCustomerActions(path,scope,context,descriptors,{extras}));}},'استعادة الترتيب الافتراضي'));}prefs.addEventListener('toggle',()=>{if(prefs.open)reorder();});surface.append(prefs);}
  return surface;
}
function accountsPanel(path, customers, role, cash, refresh, shortcuts, access) {
  const can=k=>luxePreview?luxeActionAllowed(access,k):(access?.write==null||access.write.includes(k));
  const heading=el('h2',{},'ملف العميل');
  const account=el('div',{className:'crm-profile-content'});
  const message=el('div',{className:'crm-dialog-notice'}); message.setAttribute('role','status');
  const close=el('button',{type:'button',className:'secondary crm-close',onclick:()=>dialog.close()},uiIcon('close'));
  close.setAttribute('aria-label','إغلاق ملف العميل');
  const dialog=el('dialog',{className:'crm-dialog'+(luxePreview?' luxe-customer360':'')},el('div',{className:'crm-dialog-head'},heading,close),message,account);
  dialog.setAttribute('aria-label','ملف العميل الشامل');
  let requestNumber=0;
  dialog.onclose=()=>{requestNumber++; if(dialog.isConnected) {selectedCustomers.delete(path); customerViews.delete(path);} };
  const action=(title,icon,fn)=>el('button',{type:'button',className:'secondary crm-action',onclick:fn},uiIcon(icon),title);
  function switchTo(fn){dialog.close();selectedCustomers.delete(path);customerViews.delete(path);fn();}
  async function load(customerId,initialView,taskId,visitMode=false,operation=null) {
    const ticket=++requestNumber;
    account.replaceChildren(el('p',{className:'empty'},'جارٍ تحميل ملف العميل…'));
    message.textContent=notice.className==='error'?'':notice.textContent;
    heading.textContent=customers.find(c=>c.id===customerId)?.name || 'ملف العميل';
    try {
      const endpoint=path+'/customers/'+customerId;
      const profile=await api(endpoint+'/profile');
      if(ticket!==requestNumber || !dialog.open || !dialog.isConnected) return;
      const data=profile.account, contact=profile.contact;
      const record=form([label('المبلغ بالجنيه',amount('amount'))],'تسجيل تحصيل',fields=>saveCustomerReceipt(data.customer,fields.amount,refresh));
      const documents=luxePreview?(shortcuts.documents?.(customerId)||[]):[];
      const invoiceFor=ref=>documents.find(d=>d.kind==='orders'&&d.status==='invoiced'&&d.lines.some(l=>l.id===ref));
      const statementSection=el('div',{},customerStatementPanel(endpoint,data,luxePreview?{invoiceFor,path}:null));
      const receipt=el('div',{},el('h3',{},'تحصيل على حساب العميل'),record);
      if(can('collections') && role!=='rep' && data.balance<0){
        const limit=Math.min(-data.balance,cash);
        receipt.append(panel('رد رصيد للعميل',el('p',{},'المتاح للصرف '+money.format(Math.max(0,limit)/100)),
          limit>0?customerCashRefundForm(customerId,refresh):el('p',{className:'empty'},'الخزينة لا تحتوي على رصيد متاح.')));
      }
      if(luxePreview&&can('collections')&&role!=='rep'&&data.balance<0)statementSection.append(el('details',{className:'luxe-context-more'},el('summary',{},'رد رصيد للعميل'),receipt.lastChild));
      const [overview,sales,visits]=customerOverview(path,profile,role,customerId,refresh,can,documents);
      const day=cairoDate.format(new Date());
      const followup=form([label('موعد المتابعة',input('date','date',{min:day,value:day})),label('السبب',select('reason',[['general','متابعة عامة'],['collection','تحصيل'],['visit','زيارة']])),label('البيان',input('note','text',{maxLength:250}))],'إضافة متابعة',fields=>refresh('/followups',{...fields,customer:customerId},'تم حفظ المتابعة.',true));
      const tasks=profile.followups.map(item=>{
        const endpoint=(item.source==='missed_visit'?'/missed-visit-followups/':'/followups/')+item.id;
        const done=form([label('نتيجة المتابعة',input('outcome','text',{maxLength:250}))],'إغلاق المتابعة',fields=>refresh(endpoint+'/complete',fields,'تم إغلاق المتابعة.',true));
        const reschedule=item.source==='manual'?form([label('الموعد الجديد',input('date','date',{min:day}))],'تأجيل',fields=>refresh(endpoint+'/reschedule',fields,'تم تأجيل المتابعة.',true)):'';
        const detail=el('details',{className:'crm-task-detail'},el('summary',{},el('strong',{},item.note),el('small',{},item.due_date+' · '+(item.due_date<day?'متأخرة':item.due_date===day?'اليوم':'قادمة'))),done,reschedule);detail.dataset.followupId=item.id;return detail;
      });
      const taskSection=el('div',{},panel('إضافة متابعة',followup),panel('أقرب المتابعات المفتوحة'+(profile.open_followup_count>tasks.length?' ('+tasks.length+' من '+profile.open_followup_count+')':''),...tasks.length?tasks:[el('p',{className:'empty'},'لا توجد متابعات مفتوحة.')]),visits);
      const activityRows=luxePreview?[...data.entries.map(e=>({date:e.posted_at||'',title:({invoice:'فاتورة بيع',receipt:'تحصيل',sale_return:'مرتجع بيع',customer_refund:'رد للعميل'})[e.kind]||e.kind,amount:e.debit||e.credit,icon:e.kind==='receipt'?'wallet':'bag',view:'statement',ref:e.ref,kind:e.kind})),...profile.visits.map(v=>({date:v.visit_date||'',title:'زيارة ميدانية',note:v.notes||'زيارة مسجلة',icon:'pin',view:'tasks'}))].sort((a,b)=>b.date.localeCompare(a.date)).slice(0,12):[];
      const activity=el('div',{className:'luxe-activity-feed'},el('h3',{},'آخر النشاط'),...(activityRows.length?activityRows.map(e=>{const doc=e.kind==='invoice'?invoiceFor(e.ref):null;const row=el('div',{className:'luxe-360-event'},el('span',{className:'luxe-feed-icon'},uiIcon(e.icon)),el('span',{className:'luxe-feed-text'},el('strong',{},e.title),el('small',{},[luxeCustomerDate(e.date),e.note||''].filter(Boolean).join(' · '))),e.amount!=null?el('bdi',{className:e.icon==='wallet'?'luxe-positive':''},money.format(e.amount/100)):'',doc?luxeSavedInvoice(path,doc):e.kind==='invoice'?documentLink(path,'orders',e.ref,'عرض الفاتورة'):el('button',{type:'button',className:'secondary',onclick:()=>selectView(e.view)},'عرض'));return row;}):[el('p',{className:'empty'},'لا يوجد نشاط مسجل بعد.')]),el('p',{className:'stock-hint'},'آخر 12 حركة من الحساب والزيارات المتاحة. كشف الحساب يعرض كل الحركات المالية.'));
      const returnOrders=luxePreview&&can('sales')&&shortcuts.returnOrders?shortcuts.returnOrders(customerId):[];
      const returnView=el('div',{className:'luxe-return-view'},el('h3',{},'مرتجع على حساب العميل'),el('p',{className:'stock-hint'},'اختار فاتورة وكمية من المتاح للرد. يتم إنشاء طلب مرتجع وفق مسار الاعتماد الحالي.'),...returnOrders.map(o=>el('details',{className:'crm-task-detail'},el('summary',{},o.product+' · '+o.id.slice(0,8)+' · متاح '+o.remaining),form([label('الكمية',input('qty','number',{min:1,max:o.remaining,step:1,value:'1'}))],'طلب مرتجع',fields=>refresh('/orders/'+o.id+'/returns',{qty:Number(fields.qty)},'تم تسجيل طلب المرتجع.',true)))));
      const choices=[...(luxePreview?[['activity','النشاط',activity]]:[]),['overview',luxePreview?'البيانات':'نظرة عامة',overview],['sales',luxePreview?'الطلبات':'المبيعات',sales],['statement','الحساب',statementSection],['tasks','المتابعات والزيارات',can('field')?taskSection:el('div',{},panel('المتابعات',...profile.followups.map(x=>el('p',{},x.note+' · '+x.due_date))),visits)],...(can('collections')?[['receipt','تحصيل',receipt]]:[]),...(returnOrders.length?[['returns','المرتجعات',returnView]]:[])];
      const nav=el('div',{className:'crm-tabs'}); const view=el('div',{className:'crm-tab-content'});
      function selectView(key){const choice=choices.find(c=>c[0]===key)||choices[0];customerViews.set(path,choice[0]);for(const btn of nav.children)btn.setAttribute('aria-pressed',String(btn.dataset.view===choice[0]));view.replaceChildren(choice[2]);if(luxePreview)luxeMotion(view,'tab');}
      const visibleChoices=luxePreview?['activity','statement','sales','tasks'].map(k=>choices.find(c=>c[0]===k)):choices;
      for(const [key,title] of visibleChoices){const btn=el('button',{type:'button',className:'secondary',onclick:()=>selectView(key)},title);btn.dataset.view=key;nav.append(btn);}
      const openTask=()=>{selectView('tasks');const target=tasks.find(t=>t.dataset.followupId===(taskId||profile.followups[0]?.id));if(taskId&&!target){status('هذه المتابعة لم تعد مفتوحة.',true);return;}if(target)target.open=true;if(luxePreview&&can('field')&&shortcuts.popup)shortcuts.popup(taskId?target:taskSection,taskId?'تسجيل نتيجة المتابعة':'متابعات العميل',visitMode?{onDismiss:()=>{if(dialog.open)dialog.close();}}:undefined);};
      const openReturn=()=>{selectView('returns');if(luxePreview&&shortcuts.popup)shortcuts.popup(returnView,'مرتجع عميل');};
      const activeOrder=profile.orders.find(o=>o.status==='waiting'||['preparing','ready','shipped'].includes(o.stage));
      const customerActions=[
        ['customer.collection','تحصيل','wallet',can('collections'),()=>luxePreview&&shortcuts.receipt?shortcuts.receipt(customerId):selectView('receipt')],
        ['customer.statement','كشف حساب',luxePreview?'statement':'chart',true,()=>selectView('statement')],
        ['customer.followups','متابعة',luxePreview?'calendar':'clock',true,()=>luxePreview?openTask():selectView('tasks')],
        ['customer.order','طلب جديد','bag',can('sales')&&shortcuts.order,()=>luxePreview?shortcuts.order(customerId):switchTo(()=>shortcuts.order(customerId))],
        ['customer.quote','عرض سعر','bag',can('sales')&&shortcuts.quote,()=>luxePreview?shortcuts.quote(customerId):switchTo(()=>shortcuts.quote(customerId))],
        ['customer.visit','زيارة','pin',can('field')&&shortcuts.visit,()=>switchTo(()=>shortcuts.visit(customerId))],
        ['customer.return','مرتجع',luxePreview?'return':'refresh',returnOrders.length>0,()=>luxePreview?openReturn():selectView('returns')],
        ...(luxePreview&&activeOrder&&shortcuts.openOrder?[['customer.open-order','فتح الطلب الحالي','bag',true,()=>switchTo(()=>shortcuts.openOrder(activeOrder.id))]]:[])
      ];
      if(luxePreview){const order=['customer.order','customer.collection','customer.return','customer.visit','customer.statement','customer.followups','customer.quote'];customerActions.sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]));}
      const descriptors=customerActions.map(([id,title,icon,allowed,run])=>({id,title,icon,allowed:!!allowed,run}));
      const extras=/^\+?[0-9]{7,15}$/.test(contact.phone)?[el('a',{className:'crm-action crm-call',href:'tel:'+contact.phone},uiIcon('users'),'اتصال')]:[];
      const latest=[...data.entries.map(e=>e.posted_at),...profile.visits.map(v=>v.visit_date)].filter(Boolean).sort().at(-1);
      const latestSale=[...data.entries].reverse().find(e=>e.kind==='invoice');
      const context=luxeCustomerContext({id:customerId,name:data.customer.name,phone:contact.phone,address:contact.address,rep:contact.rep_email,team:contact.team,balance:data.balance,last:latest?.slice(0,16),followup:profile.followups[0],order:activeOrder});
      const actions=luxePreview?luxeDynamicCustomerActions(path,'customer:'+role,context,descriptors,{extras}):el('div',{className:'crm-actions'},...descriptors.filter(a=>a.allowed).map(a=>{const b=action(a.title,a.icon,a.run);b.dataset.action=a.id;return b;}),...extras);
      const dock=luxePreview&&shortcuts.navigate?el('nav',{className:'luxe-profile-dock','aria-label':'تنقل ملف العميل'},...[
        ['يومي','home',()=>switchTo(()=>shortcuts.navigate('today'))],['العملاء','users',()=>dialog.close()],
        ...(can('sales')&&shortcuts.order?[['إضافة','plus',()=>switchTo(()=>shortcuts.order(customerId))]]:[]),
        ['الطلبات','bag',()=>selectView('sales')],['الحساب','wallet',()=>selectView('statement')]
      ].map(([title,icon,fn])=>el('button',{type:'button',className:'secondary luxe-dock-action'+(icon==='plus'?' luxe-dock-primary':''),onclick:fn},uiIcon(icon),el('span',{},title)))):'';
      if(luxePreview){
        const hero=luxeCustomerContextCard(context);const facts=hero.querySelector('.luxe-context-facts');
        const metric=(key,title,entry,amount)=>{const box=el('div',{},el('small',{},title),el('strong',{},entry?money.format(amount/100):'—'),el('small',{},entry?luxeCustomerDate(entry.posted_at):'لا توجد حركة مسجلة'));box.dataset.profileField=key;return box;};
        const balance=el('div',{className:'luxe-360-balance'},el('small',{},'الرصيد الحالي للعميل'),el('strong',{},balanceText(data.balance)));balance.dataset.profileField='balance';
        facts.replaceChildren(balance,metric('sale','آخر حركة بيع',latestSale,latestSale?.debit),metric('receipt','آخر تحصيل',profile.latest_receipt,profile.latest_receipt?.credit));
        const info=el('details',{className:'luxe-context-more luxe-360-details'},el('summary',{},'بيانات العميل والموقع والتسعير'),el('div',{className:'luxe-360-meta'},el('span',{},'نوع التسعير: '+({standard:'افتراضي',wholesale:'جملة',retail:'تجزئة'}[profile.price_tier]||'غير متاح')),el('span',{},'آخر زيارة: '+(profile.visits[0]?.visit_date||'—')),el('span',{},'متابعات مفتوحة: '+profile.open_followup_count)),el('button',{type:'button',className:'secondary',onclick:()=>selectView('overview')},'عرض / تعديل البيانات'));
        const top=el('div',{className:'luxe-360-top'},hero,actions);
        account.replaceChildren(top,nav,view,info,dock);
      }else account.replaceChildren(customerProfileHeader(profile),actions,nav,view,dock);
      selectView(initialView);if(luxePreview&&(taskId||visitMode||operation==='followup'))openTask();else if(luxePreview&&operation==='return'&&returnOrders.length)openReturn();
    } catch(error){if(ticket===requestNumber && dialog.isConnected)account.replaceChildren(el('p',{className:'empty'},errorMessage(error)),action('إعادة المحاولة','refresh',()=>load(customerId,initialView)));}
  }
  function open(customerId,view=luxePreview?'activity':'overview',taskId,visitMode=false,operation=null){
    if(!customers.some(c=>c.id===customerId))return;
    selectedCustomers.set(path,customerId);customerViews.set(path,view);
    if(!dialog.open)dialog.showModal();
    load(customerId,view,taskId,visitMode,operation);
  }
  const previous=selectedCustomers.get(path);
  if(previous && companyPages.get(path)==='customers')queueMicrotask(()=>{if(dialog.isConnected)open(previous,customerViews.get(path)||'overview');});
  else if(luxePreview&&previous){selectedCustomers.delete(path);customerViews.delete(path);}
  return {section:dialog,open};
}

function customerStatementPanel(endpoint, full, operational=null) {
  const labels = {invoice:'فاتورة بيع',receipt:'تحصيل',sale_return:'مرتجع بيع',customer_refund:'رد نقدي للعميل',opening_balance:'رصيد افتتاحي / تصحيح'};
  const saved = customerStatementPeriods.get(endpoint);
  const from = input('from','date',{value:saved?.from || ''});
  const to = input('to','date',{value:saved?.to || ''});
  const results = el('div');
  const version = viewVersion;
  let ticket = 0;
  const formatBalance = value => value === null ? '—' : balanceText(value);

  function render(data) {
    const period = data.period;
    const suffix = period ? '?' + new URLSearchParams({from:period.from,to:period.to}) : '';
    const print = el('a',{href:endpoint+'/print'+suffix,target:'_blank',rel:'noopener',className:'quote-link'},
      'طباعة كشف الحساب');
    const opening = period ? el('p',{className:'account-balance'},'رصيد أول الفترة ',
      el('strong',{},formatBalance(period.opening))) : '';
    const undated = period?.undated ? el('p',{},'فيه حركات من غير تاريخ ترحيل. أرصدة الفترة مش متاحة.') : '';
    const statement = table(['الوقت','الحركة','المرجع','مدين','دائن','الرصيد بعد الحركة'],data.entries.map(entry => [
      entry.posted_at ? cairoTime.format(new Date(entry.posted_at.includes('T') ? entry.posted_at : entry.posted_at.replace(' ','T')+'Z')) : '—',
      labels[entry.kind],el('bdi',{title:entry.ref},entry.ref.slice(0,8)),
      entry.debit ? money.format(entry.debit/100) : '—',
      entry.credit ? money.format(entry.credit/100) : '—',
      formatBalance(entry.balance)
    ]));
    const summary=el('p',{className:'account-balance'},period ? 'رصيد آخر الفترة ' : 'رصيد العميل الحالي ',el('strong',{},formatBalance(data.balance)));
    if(operational){
      const list=el('div',{className:'luxe-360-ledger'},...data.entries.slice().reverse().map(e=>{const doc=e.kind==='invoice'?operational.invoiceFor(e.ref):null;const r=el('div',{className:'luxe-360-ledger-row'},el('div',{},el('strong',{},labels[e.kind]||e.kind),el('small',{},luxeCustomerDate(e.posted_at)),el('small',{},'مرجع '+e.ref.slice(0,8))),el('div',{},el('strong',{},(e.debit?'+':'−')+money.format((e.debit||e.credit)/100)),el('small',{},'الرصيد بعد الحركة: '+formatBalance(e.balance))),doc?luxeSavedInvoice(operational.path,doc):e.kind==='invoice'?documentLink(operational.path,'orders',e.ref,'عرض الفاتورة'):'');r.dataset.entryRef=e.ref;return r;}));
      results.replaceChildren(summary,el('div',{className:'toolbar'},print),opening,undated,data.entries.length?list:el('p',{className:'empty'},'لا توجد حركات في الفترة.'),el('details',{className:'luxe-context-more'},el('summary',{},'الجدول المحاسبي التفصيلي'),statement));
    }else results.replaceChildren(el('div',{className:'toolbar'},print),opening,undated,statement,summary);
  }

  async function apply(period) {
    const request = ++ticket;
    const data = await madarRead(results,'جارٍ تحميل كشف الفترة…',()=>api(endpoint+'/statement?'+new URLSearchParams(period)),()=>request===ticket&&version===viewVersion);
    if (request !== ticket || version !== viewVersion) return;
    customerStatementPeriods.set(endpoint,{from:data.period.from,to:data.period.to});
    render(data);
  }

  const controls = form([label('من تاريخ',from),label('إلى تاريخ',to)],'عرض الفترة',apply);
  controls.className = 'report-filters';
  const reset = el('button',{type:'button',className:'secondary',onclick:() => {
    ticket++;
    customerStatementPeriods.delete(endpoint);
    from.value = '';
    to.value = '';
    render(full);
    status();
  }},'عرض كل الحركات');
  render(full);
  if (saved) queueMicrotask(() => apply(saved).catch(error => {
    if (version === viewVersion) status(errorMessage(error),true);
  }));
  return el('div',{},operational?el('details',{className:'luxe-context-more'},el('summary',{},'تصفية كشف الحساب بالفترة'),controls,reset):el('div',{className:'toolbar'},controls,reset),results);
}

function customerProfileHeader(profile) {
  const {account,contact,latest_receipt:receipt,visits}=profile;
  const metric=(title,value,detail='')=>el('div',{},el('small',{},title),el('strong',{},value),detail?el('small',{},detail):'');
  const missing=[!contact.phone?'الهاتف':null,!contact.address?'العنوان':null].filter(Boolean);
  return el('div',{className:'crm-profile-hero'},el('div',{className:'crm-profile-identity'},el('span',{className:'crm-avatar'},luxePreview?uiIcon('users'):account.customer.name.trim().slice(0,2)),el('div',{},el('strong',{},account.customer.name),el('small',{},[contact.team,contact.rep_email||'بدون تعيين'].filter(Boolean).join(' · ')),el('small',{},contact.phone||'لا يوجد هاتف'),luxePreview&&contact.address?el('small',{},contact.address):'')),
    missing.length?el('p',{className:'crm-missing'},'بيانات تحتاج استكمال: '+missing.join('، ')):'',
    el('div',{className:'crm-profile-metrics'},metric('الرصيد الحالي',luxePreview?el('span',{className:'luxe-balance-money'},el('bdi',{},new Intl.NumberFormat('en-US',{minimumFractionDigits:2,maximumFractionDigits:2}).format(Math.abs(account.balance)/100)),el('small',{className:'luxe-balance-currency'},'ج.م')):balanceText(account.balance),luxePreview?(account.balance>0?'مستحق على العميل':account.balance<0?'لصالح العميل':'لا يوجد رصيد مستحق'):''),metric('آخر تحصيل',receipt?money.format(receipt.credit/100):'—',receipt?.posted_at?cairoTime.format(new Date(receipt.posted_at.replace(' ','T')+'Z')):''),metric('آخر زيارة',visits[0]?.visit_date||'—'),metric('متابعات مفتوحة',String(profile.open_followup_count))));
}

function customerTrackingSites(path, customerId) {
  const endpoint = path + '/customers/' + customerId + '/tracking-sites';
  const content = el('div', {});
  async function load() {
    const data = await api(endpoint);
    const history = table(['الموقع','المراجعة','التاريخ','خط العرض','خط الطول','الحالة','السبب'],
      data.history.map(site => [site.label,String(site.version),new Date(site.changed_at).toLocaleString('ar-EG'),
        String(site.latitude),String(site.longitude),site.active ? 'نشط' : 'متوقف',site.reason]));
    content.replaceChildren(
      ...(data.manual_visit_reference ? [el('p',{},'مرجع الزيارات اليدوية ',
        el('bdi',{},data.manual_visit_reference.latitude + ', ' + data.manual_visit_reference.longitude))] : []),
      ...data.sites.map(site => el('details',{},el('summary',{},site.label),edit(site))),
      edit({id:crypto.randomUUID(),version:0,active:true}),
      el('details',{},el('summary',{},'سجل التعديلات'),history),
      ...(data.truncated ? [el('p',{},'بتظهر أول ١٠٠ نتيجة في كل قائمة.')] : [])
    );
  }
  function edit(site) {
    return form([
      label('اسم الفرع',input('label','text',{value:site.label || '',maxLength:120})),
      label('خط العرض',input('latitude','number',{dir:'ltr',step:'any',min:-90,max:90,value:site.latitude ?? ''})),
      label('خط الطول',input('longitude','number',{dir:'ltr',step:'any',min:-180,max:180,value:site.longitude ?? ''})),
      label('الحالة',select('active',[['on','نشط'],['off','متوقف']],site.active ? 'on' : 'off')),
      label('سبب التعديل',input('reason','text',{maxLength:250}))
    ],site.version ? 'حفظ مراجعة الموقع' : 'إضافة موقع', async fields => {
      const result = await api(endpoint,{
        id:site.id,version:site.version,label:fields.label,latitude:Number(fields.latitude),
        longitude:Number(fields.longitude),active:fields.active === 'on',reason:fields.reason
      });
      await load();
      status(result.overlaps.length ? 'تم حفظ الموقع. رصدنا تداخل نطاقه مع مواقع أخرى.' : 'تم حفظ الموقع.');
    });
  }
  return el('details',{ontoggle:event => {
    if (event.currentTarget.open && !content.childElementCount) {
      load().catch(error => status(errorMessage(error),true));
    }
  }},el('summary',{},'مواقع التتبع وفروع العميل'),content);
}

function customerContactControls(profile,role,customerId,refresh,can) {
  const endpoint = '/customers/' + customerId + '/profile';
  const contact = profile.contact;
  const pricing=role==='owner'&&can('customers')?[form([label('نوع تسعير العميل',select('price_tier',[['standard','افتراضي'],['wholesale','جملة'],['retail','تجزئة']],profile.price_tier||'standard'))],'حفظ التسعير',f=>refresh('/customers/'+customerId+'/commercial',f,'تم حفظ نوع التسعير.',true))]:[];
  const details = el('dl',{className:'customer-contact'},
    el('dt',{},'التليفون'),el('dd',{},el('bdi',{},contact.phone || '—')),
    el('dt',{},'العنوان'),el('dd',{},contact.address || '—'));
  const contactForm = role === 'rep' || !can('customers') ? [] : [el('details',{},el('summary',{},'تعديل بيانات التواصل'),
    form([label('رقم التليفون',input('phone','tel',{required:profile.required_contact?.includes('phone')||false,value:contact.phone,maxLength:40,dir:'ltr'})),
      label('العنوان',input('address','text',{required:profile.required_contact?.includes('address')||false,value:contact.address,maxLength:250}))],
    'حفظ', fields => refresh(endpoint,{...fields,revision:contact.revision},'تم حفظ بيانات التواصل.',true)))];
  return {details,contactForm,pricing};
}

function customerOverview(path, profile, role, customerId, refresh, can=()=>true, documents=[]) {
  const {details,contactForm,pricing}=customerContactControls(profile,role,customerId,refresh,can);
  const orders = table(['المرجع','الصنف','الكمية','الإجمالي','الحالة'],profile.orders.map(order => [
    order.status === 'invoiced' ? documentLink(path,'orders',order.id,order.id.slice(0,8)) :
      el('bdi',{title:order.id},order.id.slice(0,8)),
    order.product,String(order.qty),money.format(order.total/100),
    states[order.stage] || states[order.status]
  ]));
  const visits = table(['التاريخ','المستخدم','الملاحظات'],profile.visits.map(visit => [
    visit.visit_date,visit.email,visit.notes || '—'
  ]));
  const quotations = table(['العرض','الصنف','القيمة','الحالة'],profile.quotations.map(quote => [
    quotationLink(path,quote),quote.product_name,money.format(quote.total / 100),quotationStates[quote.status]
  ]));
  const overview=el('div',{className:'customer-overview'},panel('بيانات التواصل',details,...contactForm,...pricing,...(role==='owner'?[customerTrackingSites(path,customerId)]:[])));
  const legacy=el('div',{},panel('آخر '+profile.feed_limit+' بنود طلبات',orders),panel('آخر عروض الأسعار',quotations));
  const docCard=(d)=>el('div',{className:'luxe-360-event'},el('span',{className:'luxe-feed-icon'},uiIcon('bag')),el('span',{className:'luxe-feed-text'},el('strong',{},(d.kind==='quotations'?'بيان سعر':d.status==='invoiced'?'فاتورة بيع':'طلب بيع')+' · M-'+d.number),el('small',{},(d.lines||[]).map(l=>l.name).join(' · ')),el('small',{},(states[d.status]||quotationStates[d.status]||d.status)+' · '+(luxeInvoiceStamp(d.created)||'—'))),el('bdi',{},money.format(d.total/100)),luxeSavedInvoice(path,d));
  const sales=luxePreview?el('div',{className:'luxe-360-documents'},el('h3',{},'المستندات الموحدة'),...(documents.length?documents.map(docCard):[el('p',{className:'empty'},'لا توجد مستندات موحدة متاحة.')]),el('details',{className:'luxe-context-more'},el('summary',{},'الطلبات وعروض الأسعار الأصلية'),legacy),el('p',{className:'stock-hint'},'السجلات الأصلية تعرض آخر '+profile.feed_limit+' نتائج لكل نوع.')):legacy;
  return [overview,sales,panel('آخر '+profile.feed_limit+' زيارات',visits)];
}

// V2 finance workspace. The existing write endpoints remain authoritative.
function financialWalletsPanel(path,data,refresh) {
  const section=el('div',{className:'finance-pane'}), content=el('div'), notice=el('p',{className:'stock-hint',role:'status'});
  const entity=luxePreview?luxeEntityWorkspace(path,'wallet','wallet'):null;
  const canFinance=data.access_config?.write==null||data.access_config.write.includes('finance');
  const canCollect=data.access_config?.write==null||data.access_config.write.includes('collections');
  const fmt=n=>formatPiastres(n);
  let ticket=0;
  async function load(){const t=++ticket;notice.textContent='جارٍ تحميل الحسابات…';try{
    const r=await api(path+'/financial-wallets');if(t!==ticket||!section.isConnected)return;
    const choices=r.wallets.map(w=>[w.id,w.name+' · '+fmt(w.balance)]), names=new Map(r.wallets.map(w=>[w.id,w.name]));
    const kinds={cash:'خزينة',bank:'حساب بنكي',wallet:'محفظة إلكترونية'};
    const actions=[];
    const post=(route,body)=>refresh(route,body,'تم الحفظ',true);
    const walletRefundForm=wallet=>form([
      label('العميل',select('customer',data.customers.map(c=>[c.id,c.name]))),
      ...(wallet?[]:[label('حساب الصرف',select('wallet',choices))]),
      label('المبلغ بالجنيه',amount('amount')),
      label('سبب الرد',input('reason','text',{maxLength:250}))
    ],'رد رصيد للعميل',fields=>post('/financial-wallets/refunds',{
      ...fields,wallet:wallet||fields.wallet,amount:cents(fields.amount)
    }));
    if(canFinance&&data.role==='owner')actions.push(panel('إضافة حساب مالي',form([label('اسم الحساب',input('name','text',{maxLength:80})),label('النوع',select('kind',Object.entries(kinds)))],'إضافة حساب',f=>post('/financial-wallets',f))));
    if(canFinance&&choices.length>1)actions.push(panel('تحويل بين الحسابات',form([label('من',select('source',choices)),label('إلى',select('destination',choices,choices[1][0])),label('المبلغ بالجنيه',amount('amount')),label('السبب',input('reason','text',{maxLength:250}))],'تأكيد التحويل',f=>post('/financial-wallets/transfers',{...f,amount:cents(f.amount)}))));
    if(canFinance&&canCollect&&data.customers.length)actions.push(panel('تحصيل إلى حساب محدد',form([label('العميل',select('customer',data.customers.map(c=>[c.id,c.name]))),label('حساب الاستلام',select('wallet',choices)),label('المبلغ بالجنيه',amount('amount'))],'تسجيل التحصيل',f=>post('/financial-wallets/receipts',{...f,amount:cents(f.amount)}))));
    if(canFinance&&canCollect&&data.customers.length)actions.push(panel('رد رصيد من حساب محدد',walletRefundForm()));
    const pending=data.treasury.handovers.filter(h=>h.status==='pending');
    if(canFinance&&pending.length)actions.push(panel('اعتماد تسليم عهدة إلى حساب',form([label('التسليم',select('handover',pending.map(h=>[h.id,h.email+' · '+fmt(h.amount)]))),label('حساب الاستلام',select('wallet',choices))],'اعتماد الاستلام',f=>post('/financial-wallets/handovers',f))));
    function openWallet(w,initial='overview'){
      const other=choices.filter(([id])=>id!==w.id);
      const views=[['overview','نظرة عامة','wallet',area=>area.append(el('dl',{className:'luxe-entity-facts'},el('dt',{},'نوع الحساب'),el('dd',{},kinds[w.kind]),el('dt',{},'الرصيد الحالي'),el('dd',{},fmt(w.balance))),el('p',{className:'stock-hint'},'هذا حساب فرعي ضمن CASH، وليس كشفًا بنكيًا مستقلًا.'))],
        ['movements','الحركات','chart',area=>{
          const filter=select('wallet_direction',[['all','كل الحركات'],['in','وارد'],['out','صادر']]),result=el('div'),msg=el('p',{className:'stock-hint',role:'status'});let seq=0;
          async function load(page=1){const n=++seq;msg.textContent='جارٍ تحميل الحركات…';result.replaceChildren();try{const v=await api(path+'/financial-wallets/'+w.id+'/movements?'+new URLSearchParams({page:String(page),direction:filter.value}));if(!area.isConnected||!result.isConnected||seq!==n)return;msg.textContent=v.count+' حركة تخصيص';const rows=v.items.map(x=>[x.destination===w.id?'وارد':'صادر',names.get(x.destination===w.id?x.source:x.destination)||'—',fmt(x.amount),x.reason,x.email,x.created]);const max=Math.max(1,Math.ceil(v.count/v.page_size));result.replaceChildren(el('div',{className:'stock-metrics'},stockMetric('إجمالي الوارد المفلتر',fmt(v.summary.incoming)),stockMetric('إجمالي الصادر المفلتر',fmt(v.summary.outgoing))),stockResponsiveTable(['الاتجاه','الحساب المقابل','المبلغ','السبب','المستخدم','التاريخ'],rows,'حركات تخصيص الحساب'),el('div',{className:'crm-pagination'},el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>load(page-1)},'السابق'),el('span',{},page+' / '+max),el('button',{type:'button',className:'secondary',disabled:page>=max,onclick:()=>load(page+1)},'التالي')));}catch(e){if(result.isConnected&&seq===n)msg.textContent=errorMessage(e);}}
          filter.onchange=()=>load();area.append(el('p',{className:'stock-hint'},'سجل تخصيص الحساب بالكامل، ولا يشمل جميع قيود CASH أو كشف البنك.'),label('اتجاه الحركة',filter),msg,result);load();
        }]];
      if(canFinance&&other.length)views.push(['transfer','تحويل صادر','arrow',area=>area.append(form([label('إلى حساب',select('destination',other)),label('المبلغ بالجنيه',amount('amount')),label('سبب التحويل',input('reason','text',{maxLength:250}))],'تأكيد التحويل',f=>post('/financial-wallets/transfers',{source:w.id,...f,amount:cents(f.amount)})))]);
      if(canFinance&&canCollect&&data.customers.length)views.push(['receipt','تحصيل عميل','bag',area=>area.append(form([label('العميل',select('customer',data.customers.map(c=>[c.id,c.name]))),label('المبلغ بالجنيه',amount('amount'))],'تسجيل التحصيل',f=>post('/financial-wallets/receipts',{wallet:w.id,...f,amount:cents(f.amount)})))]);
      if(canFinance&&canCollect&&data.customers.length)views.push(['refund','رد رصيد للعميل','wallet',area=>area.append(walletRefundForm(w.id))]);
      if(canFinance&&pending.length)views.push(['handover','استلام عهدة','check',area=>area.append(form([label('التسليم',select('handover',pending.map(h=>[h.id,h.email+' · '+fmt(h.amount)])))],'اعتماد الاستلام',f=>post('/financial-wallets/handovers',{wallet:w.id,...f})))]);
      entity.open(w,[['الرصيد الحالي',fmt(w.balance)],['النوع',kinds[w.kind]]],views,initial);
    }
    if(entity){const directory=el('div',{className:'luxe-finance-directory'},r.wallets.map(w=>{const b=el('button',{type:'button',className:'luxe-finance-row',onclick:()=>openWallet(w)},el('span',{className:'luxe-entity-icon'},uiIcon('wallet')),el('span',{className:'luxe-finance-row-label'},el('strong',{},w.name),el('small',{},kinds[w.kind])),el('strong',{className:'luxe-figure'},el('bdi',{},fmt(w.balance))),uiIcon('arrow'));b.dataset.walletId=w.id;return b;}));
      content.replaceChildren(el('div',{className:'stock-metrics'},stockMetric('إجمالي الحسابات المالية',fmt(r.total),'يطابق CASH العام')),directory,...(canFinance&&data.role==='owner'?actions.slice(0,1):[]),entity.dialog);
      const previous=entity.previous();if(previous&&!entity.dialog.open){const w=r.wallets.find(x=>x.id===previous.id);if(w)openWallet(w,previous.view);else entity.forget();}notice.textContent='الأرصدة الحالية · التحويلات الداخلية لا تغير إجمالي الأموال.';return;
    }
    content.replaceChildren(el('div',{className:'stock-metrics'},stockMetric('إجمالي الأموال الموزعة وغير الموزعة',fmt(r.total),'يطابق حساب CASH العام')),
      stockResponsiveTable(['الحساب','النوع','الرصيد'],r.wallets.map(w=>[w.name,kinds[w.kind],fmt(w.balance)]),'الحسابات المالية'),...actions,
      el('h3',{},'آخر 100 حركة توزيع وتحويل'),stockResponsiveTable(['من','إلى','المبلغ','السبب','المستخدم','التاريخ'],r.transfers.map(x=>[names.get(x.source)||x.source,names.get(x.destination)||x.destination,fmt(x.amount),x.reason,x.email,x.created]),'سجل التحويلات'));
    notice.textContent='الأرصدة الحالية · التحويلات الداخلية لا تغير إجمالي الأموال.';
  }catch(e){if(t===ticket&&section.isConnected)notice.textContent=errorMessage(e);}}
  section.append(el('h3',{},'الخزائن والمحافظ والحسابات'),el('p',{className:'stock-hint'},'الحسابات الفرعية لتوزيع الرصيد النقدي المسجل. المصروفات والتسليمات القديمة تستخدم الخزينة الرئيسية؛ انقل الرصيد إليها قبل الصرف. الجرد الإجمالي موقوف عند وجود أرصدة موزعة لحين دعم جرد كل حساب.'),notice,content);return [section,load];
}
const financeTabs = new Map();
function financeWorkspace(path,data,refresh,accounts,go,panels) {
  const fmt = n => money.format(n/100), admin=data.role!=='rep';
  const section=el('section',{className:'finance-workspace'+(luxePreview?' financial-center':'')},el('h2',{},luxePreview?'مركز الإدارة المالية':'مركز الحسابات والأواجل'),el('p',{className:'stock-hint'},'الأرصدة الحالية منفصلة عن حركات الفترة.'));
  const canFinance=luxeActionAllowed(data.access_config,'finance'),canCollect=luxeActionAllowed(data.access_config,'collections');
  const supplierEnabled=admin&&data.access_config?.modules?.procurement!==false;
  const supplierSummary=el('div',{className:'stock-metrics'}),walletSummary=el('div',{className:'stock-metrics'}),work=el('div',{className:'sales-center-stages'}),workNote=el('p',{className:'stock-hint',role:'status'});
  const handovers=data.treasury.handovers.filter(x=>x.status==='pending'),pendingExpenses=data.expenses.items.filter(x=>x.status==='pending');
  const sumAmount=rows=>rows.reduce((n,x)=>n+BigInt(x.amount),0n);
  const metric=(key,title,value)=>{const m=stockMetric(title,formatPiastres(value));m.dataset.metric=key;m.dataset.amount=String(value);return m;};
  const nav=el('div',{className:'stock-tabs finance-tabs'}), body=el('div',{className:'finance-body'});
  const overview=el('div',{className:'finance-pane'}), debts=el('div',{className:'finance-pane'}), receipts=el('div',{className:'finance-pane'});
  const period=select('finance_period',[['today','اليوم'],['week','آخر 7 أيام'],['month','الشهر الحالي']]);
  const summary=el('div',{className:'stock-metrics'}), current=el('div',{className:'stock-metrics'}), age=el('div',{className:'finance-age'}), follow=el('div',{className:'stock-metrics'}), team=el('div',{className:'finance-team'});
  const notice=el('p',{className:'stock-hint',role:'status'});
  function range(){const end=cairoDate.format(new Date()), d=new Date(end+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-6);return {from:period.value==='month'?end.slice(0,7)+'-01':period.value==='week'?d.toISOString().slice(0,10):end,to:end};}
  let stamp=0;
  async function loadOverview(){const ticket=++stamp;notice.textContent='جارٍ تحميل الملخص…';summary.replaceChildren();current.replaceChildren();try{const report=await api(path+'/reports?'+new URLSearchParams(range()));if(ticket!==stamp||!section.isConnected)return;const t=report.totals,s=report.snapshot;
    summary.replaceChildren(stockMetric('صافي المبيعات',fmt(report.net_sales),t.invoice.count+' مستند بيع'),stockMetric('التحصيل الفعلي',fmt(t.receipt.amount),t.receipt.count+' حركة تحصيل'),stockMetric('المصروفات المعتمدة',fmt(t.expense.amount)),stockMetric('المرتجعات',fmt(t.sale_return.amount)));
    current.replaceChildren(stockMetric('مستحق على العملاء',fmt(s.due),'الرصيد الحالي'),stockMetric('رصيد لصالح العملاء',fmt(s.credit)),stockMetric(admin?'عهد المناديب':'عهدتي النقدية',fmt(s.custody)),...(admin&&s.cash!==undefined?[stockMetric('إجمالي CASH (يشمل الحسابات الموزعة)',fmt(s.cash))]:[]));notice.textContent=report.from+' — '+report.to;
  }catch(e){if(ticket===stamp&&section.isConnected)notice.textContent=errorMessage(e);}}
  let centerTicket=0;
  async function loadCenter(){const ticket=++centerTicket;loadOverview();if(!luxePreview)return;
    const stage=(key,title,rows,run)=>{const b=el('button',{type:'button',className:'secondary sales-center-stage',onclick:run},uiIcon('wallet'),el('span',{},title,el('small',{},formatPiastres(sumAmount(rows)))),el('strong',{},String(rows.length)));b.dataset.stage=key;b.dataset.count=String(rows.length);return b;};
    work.replaceChildren(stage('handovers',admin?'تسليمات أموال للمراجعة':'طلبات تسليمي المعلقة',handovers,()=>activate('cash')),stage('expenses','مصروفات معلقة',pendingExpenses,()=>activate('expense')));
    walletSummary.replaceChildren();supplierSummary.replaceChildren();workNote.textContent='جارٍ تحميل الأرصدة…';
    const requests=await Promise.allSettled([admin?api(path+'/financial-wallets'):null,supplierEnabled?api(path+'/supplier-balances'):null,api(path+'/finance-receivables')]);if(ticket!==centerTicket||!section.isConnected)return;
    const [wallet,supplier,ar]=requests;
    if(wallet.status==='fulfilled'&&wallet.value){const r=wallet.value;walletSummary.append(metric('cash', 'إجمالي الخزائن والحسابات',r.total),metric('main','الخزينة غير الموزعة',r.wallets[0].balance),metric('allocated','الرصيد الموزع',BigInt(r.total)-BigInt(r.wallets[0].balance)));}else if(wallet.status==='rejected')walletSummary.append(el('p',{className:'error'},errorMessage(wallet.reason)));
    if(supplier.status==='fulfilled'&&supplier.value){const r=supplier.value.totals;supplierSummary.append(metric('supplier_due','مستحقات الموردين المفوترة',r.due),metric('supplier_credit','رصيد لصالحنا عند الموردين',r.supplier_credit),metric('uninvoiced','استلامات غير مفوترة (تكلفة)',r.uninvoiced_value));}else if(supplier.status==='rejected')supplierSummary.append(el('p',{className:'error'},errorMessage(supplier.reason)));
    if(ar.status==='fulfilled'){const r=ar.value;const b=el('button',{type:'button',className:'secondary sales-center-stage',onclick:()=>{activate('debts');followFilter.value='overdue';loadDebtors();}},uiIcon('clock'),el('span',{},'متابعات تحصيل متأخرة'),el('strong',{},String(r.followups.overdue)));b.dataset.stage='overdue';b.dataset.count=String(r.followups.overdue);work.append(b);}else work.append(el('p',{className:'error'},errorMessage(ar.reason)));
    workNote.textContent='الأرصدة الحالية؛ لا تجمع مستحقات الموردين غير المفوترة مع النقدية.';
  }
  period.onchange=loadOverview;
  overview.append(el('div',{className:'finance-heading'},el('h3',{},'حركات الفترة'),period),notice,summary,el('h3',{},'الأرصدة الحالية'),current,el('h3',{},'إجراءات تحتاج مراجعة'),el('div',{className:'finance-quick'},
    el('button',{type:'button',className:'secondary',onclick:()=>activate('cash')},'تسليمات أموال · '+data.treasury.handovers.filter(x=>x.status==='pending').length),el('button',{type:'button',className:'secondary',onclick:()=>activate('expense')},'مصروفات معلقة · '+data.expenses.items.filter(x=>x.status==='pending').length),el('button',{type:'button',className:'secondary',onclick:()=>activate('debts')},'متابعة التحصيل')));
  if(luxePreview){
    const quick=el('div',{className:'sales-center-quick'}),button=(title,fn)=>el('button',{type:'button',className:'secondary',onclick:fn},title);
    if(canCollect&&data.customers.length)quick.append(button('+ تحصيل',()=>panels.openReceipt()));
    if(canFinance&&data.expenses.categories.length)quick.append(button('+ مصروف',()=>{activate('expense');panels.openPopup?.(panels.expense,'تسجيل مصروف');}));
    if(canFinance&&!admin&&data.treasury.balances.some(b=>b.custody>b.pending))quick.append(button('تسليم عهدة',()=>{activate('cash');panels.openPopup?.(panels.cash,'تسليم عهدة');}));
    if(admin)quick.append(button('الخزائن والمحافظ',()=>activate('wallets')));
    overview.replaceChildren(el('div',{className:'sales-center-head'},el('div',{},el('small',{},'FINANCIAL OPERATIONS / V38'),el('h3',{},admin?'المركز المالي':'حساباتي وعهدتي')),quick),el('h3',{},'قائمة العمل المالي'),work,workNote,el('h3',{},'الأرصدة الحالية'),current,...(admin?[el('h3',{},'توزيع النقدية'),walletSummary]:[]),...(supplierEnabled?[el('div',{className:'finance-heading'},el('h3',{},'حسابات الموردين'),button('عرض المستحقات',()=>activate('suppliers'))),supplierSummary]:[]),el('div',{className:'finance-heading'},el('h3',{},'حركات الفترة'),period),notice,summary);
  }
  const ageLabels={'0_30':'0–30 يوم','31_60':'31–60 يوم','61_90':'61–90 يوم','over_90':'أكثر من 90 يوم','unknown':'تاريخ غير محدد'};
  const debtSummary=el('div',{className:'stock-metrics'}), debtNotice=el('p',{className:'stock-hint',role:'status'});
  async function loadAge(){debtNotice.textContent='جارٍ تحميل الأرصدة…';try{const r=await api(path+'/finance-receivables');if(!section.isConnected)return;
    debtSummary.replaceChildren(stockMetric('إجمالي الأواجل',fmt(r.due)),stockMetric('العملاء المدينون',r.due_count),stockMetric('رصيد لصالح العملاء',fmt(r.credit)));
    follow.replaceChildren(...[['overdue','متابعات متأخرة'],['today','متابعات اليوم'],['future','متابعات قادمة'],['unscheduled','بدون موعد']].map(([k,label])=>stockMetric(label,r.followups[k])));
    age.replaceChildren(...Object.entries(ageLabels).map(([key,label])=>{const val=r.ageing[key];const bar=el('div',{className:'finance-bar'},el('span',{}));bar.firstChild.style.width=(r.due?val/r.due*100:0)+'%';return el('div',{className:'finance-age-row'},el('div',{className:'finance-heading'},el('span',{},label),el('strong',{},fmt(val))),bar); }));
    if(admin)team.replaceChildren(stockResponsiveTable(['المندوب','الأواجل','العملاء'],r.reps.map(x=>[x.email||'غير موزع',fmt(x.due),String(x.count)]),'الأواجل حسب المندوب'));
    debtNotice.textContent='الأرصدة الحالية · '+r.as_of;
  }catch(e){if(section.isConnected)debtNotice.textContent=errorMessage(e);}}
  const search=input('finance_search','search',{required:false,placeholder:'بحث باسم العميل أو الهاتف'}), rep=select('finance_rep',[['','كل المناديب']]), followFilter=select('finance_followup',[['all','كل المواعيد'],['overdue','متأخرة'],['today','اليوم'],['future','قادمة'],['unscheduled','بدون موعد']]);
  const rows=el('div'), pages=el('div',{className:'crm-pagination'}), listNotice=el('p',{className:'stock-hint',role:'status'});let listTicket=0,timer;
  async function loadDebtors(page=1){const ticket=++listTicket;const q=new URLSearchParams({status:'due',search:search.value,page:String(page),followup:followFilter.value});if(admin&&rep.value)q.set('rep',rep.value);listNotice.textContent='جارٍ تحميل العملاء…';rows.replaceChildren();pages.replaceChildren();try{const r=await api(path+'/receivables?'+q);if(ticket!==listTicket||!section.isConnected)return;
    if(admin){const selected=rep.value;rep.replaceChildren(el('option',{value:''},'كل المناديب'),...r.reps.map(x=>el('option',{value:x.id},x.email)));rep.value=selected;}
    listNotice.textContent=r.count+' عميل مطابق · '+fmt(r.summary.due);
    rows.replaceChildren(stockResponsiveTable(['العميل','المستحق','متابعة التحصيل','الإجراءات'],r.items.map(x=>[el('div',{className:'stock-item-name'},el('strong',{},x.name),el('small',{},x.rep_email||'غير موزع')),fmt(x.balance),x.next_followup||'بدون موعد',el('div',{className:'finance-quick'},... [...(canCollect?[['تحصيل','receipt']]:[]),['كشف حساب','statement'],['متابعة','tasks']].map(([title,view])=>el('button',{type:'button',className:'secondary',onclick:()=>{go('customers');accounts.open(x.id,view);}},title))) ]),'العملاء المدينون'));
    const max=Math.max(1,Math.ceil(r.count/r.page_size));pages.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>loadDebtors(page-1)},'السابق'),el('span',{},page+' / '+max),el('button',{type:'button',className:'secondary',disabled:page>=max,onclick:()=>loadDebtors(page+1)},'التالي'));
  }catch(e){if(ticket===listTicket&&section.isConnected)listNotice.textContent=errorMessage(e);}}
  search.oninput=()=>{clearTimeout(timer);++listTicket;timer=setTimeout(()=>loadDebtors(),300);};rep.onchange=followFilter.onchange=()=>loadDebtors();
  debts.append(debtNotice,debtSummary,el('h3',{},'مواعيد متابعة التحصيل'),follow,el('h3',{},'أعمار الأرصدة (تقديري)'),el('p',{className:'stock-hint'},'حسب تاريخ الترحيل، بفرض تسوية الأقدم أولًا لأغراض التحليل فقط؛ ليست أعمار استحقاق تعاقدية.'),age,...(admin?[el('h3',{},'الأواجل حسب المندوب'),team]:[]),el('h3',{},'العملاء المدينون'),el('div',{className:'stock-filters'},label('بحث',search),label('موعد التحصيل',followFilter),...(admin?[label('المندوب',rep)]:[])),listNotice,rows,pages);
  const receiptPeriod=select('receipt_period',[['today','اليوم'],['week','آخر 7 أيام'],['month','الشهر الحالي']]);const receiptRows=el('div'), receiptPages=el('div',{className:'crm-pagination'}), receiptNotice=el('p',{className:'stock-hint',role:'status'});let receiptTicket=0;
  async function loadReceipts(page=1){const ticket=++receiptTicket;const end=cairoDate.format(new Date()),d=new Date(end+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-6);const start=receiptPeriod.value==='month'?end.slice(0,7)+'-01':receiptPeriod.value==='week'?d.toISOString().slice(0,10):end;receiptRows.replaceChildren();receiptPages.replaceChildren();receiptNotice.textContent='جارٍ التحميل…';try{const r=await api(path+'/reports?'+new URLSearchParams({from:start,to:end,kind:'receipt',page:String(page)}));if(ticket!==receiptTicket||!section.isConnected)return;receiptNotice.textContent=r.count+' تحصيل · '+fmt(r.totals.receipt.amount);receiptRows.replaceChildren(stockResponsiveTable(['العميل','المبلغ','وقت الترحيل','المستخدم'],r.operations.map(x=>[x.customer||'—',fmt(x.amount),cairoTime.format(new Date(x.posted_at.replace(' ','T')+'Z')),x.email]),'سجل التحصيلات'));const max=Math.max(1,Math.ceil(r.count/r.page_size));receiptPages.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>loadReceipts(page-1)},'السابق'),el('span',{},page+' / '+max),el('button',{type:'button',className:'secondary',disabled:page>=max,onclick:()=>loadReceipts(page+1)},'التالي'));}catch(e){if(ticket===receiptTicket&&section.isConnected)receiptNotice.textContent=errorMessage(e);}}
  receiptPeriod.onchange=()=>loadReceipts();receipts.append(el('div',{className:'finance-heading'},el('h3',{},'التحصيلات'),receiptPeriod),...(canCollect?[el('button',{type:'button',onclick:()=>luxePreview?panels.openReceipt():go('sales',panels.receipt)},'تسجيل تحصيل مستقل')]:[]),receiptNotice,receiptRows,receiptPages);
  const wallets=admin?financialWalletsPanel(path,data,refresh):null;
  const supplierStatement=luxePreview&&supplierEnabled?supplierStatementPanel(path,refresh,luxeActionAllowed(data.access_config,'procurement')):null;
  const supplierBalances=supplierStatement?supplierBalancesPanel(path,supplierStatement):null;
  const supplierPane=supplierBalances?el('div',{className:'finance-pane'},supplierBalances,supplierStatement.section):null;
  const tabs=[['overview','الملخص',overview,luxePreview?loadCenter:loadOverview],['debts','الأواجل',debts,()=>{loadAge();loadDebtors();}],['receipts','التحصيلات',receipts,()=>loadReceipts()],['cash','الخزينة والعهد',panels.cash],...(wallets?[['wallets','الخزائن والمحافظ',...wallets]]:[]),['expense','المصروفات',panels.expense],...(supplierPane?[['suppliers','الموردون',supplierPane,supplierBalances.load]]:[]),...panels.admin];
  const buttons=new Map();let active;
  function activate(key){const tab=tabs.find(x=>x[0]===key)||tabs[0];active=tab[0];financeTabs.set(path,active);for(const [k,b] of buttons)b.setAttribute('aria-pressed',String(k===active));for(const t of tabs)t[2].hidden=t!==tab;if(section.isConnected)tab[3]?.();}
  for(const [key,title,node] of tabs){const btn=el('button',{type:'button',className:'secondary',onclick:()=>activate(key)},title);buttons.set(key,btn);nav.append(btn);node.financeActivate=()=>activate(key);}
  body.append(...tabs.map(t=>t[2]));section.append(nav,body);activate(financeTabs.get(path)||'overview');
  if(luxePreview)section.luxeActivate=()=>tabs.find(t=>t[0]===active)?.[3]?.();
  queueMicrotask(()=>{if(section.isConnected)tabs.find(t=>t[0]===active)?.[3]?.();});
  return section;
}

function noticeRows(node,records){node.querySelectorAll('tbody tr').forEach((row,i)=>{if(records[i])row.dataset.noticeSubject=records[i].id;});return node;}
function focusNoticeRow(node,id){const row=[...node.querySelectorAll('[data-notice-subject]')].find(r=>r.dataset.noticeSubject===id);if(!row){status('السجل غير موجود في البيانات المحملة. حدّث مساحة الشركة.',true);return false;}row.tabIndex=-1;row.focus({preventScroll:true});row.scrollIntoView({block:'center'});row.classList.add('notice-focused');return true;}
function treasuryPanel(treasury, role, refresh, canWrite=true) {
  const isRep = role === 'rep';
  const balance = treasury.balances[0];
  const cash = value => money.format(value / 100);
  const totals = isRep
    ? el('p', {className:'account-balance'}, 'عهدتك الحالية ', el('strong', {}, cash(balance.custody)),
         ' · المتاح للتسليم ', el('strong', {}, cash(balance.custody - balance.pending)))
    : el('p', {className:'account-balance'}, 'رصيد الخزينة ', el('strong', {}, cash(treasury.cash)));
  const balances = isRep ? [] : [stockResponsiveTable(['المندوب','العهدة الحالية','مبلغ محجوز للمراجعة','المتاح للتسليم'],
    treasury.balances.map(item => [item.email,cash(item.custody),cash(item.pending),cash(item.custody-item.pending)]))];
  const request = canWrite && isRep && balance.custody > balance.pending
    ? [form([label('مبلغ التسليم بالجنيه', amount('amount'))], 'طلب تسليم',
        data => refresh('/handovers', {amount:cents(data.amount)}, 'تم تسجيل طلب تسليم العهدة.', true))]
    : [];
  const decisions = {pending:'قيد المراجعة', approved:'معتمد', rejected:'مرفوض'};
  const headers = isRep ? ['المبلغ','الحالة','راجع الطلب'] : ['المندوب','المبلغ','الحالة','راجع الطلب','الإجراء'];
  const records = treasury.handovers.map(item => {
    const details = [cash(item.amount), el('span', {className:'badge'}, decisions[item.status]), item.reviewer || '—'];
    if (isRep) return details;
    let actions = '—';
    if (canWrite && item.status === 'pending') {
      const endpoint = '/handovers/' + item.id;
      actions = el('div', {className:'toolbar'},
        form([], 'اعتماد الاستلام', () => refresh(endpoint + '/approve', {}, 'تم استلام المبلغ في الخزينة.', true)),
        form([], 'رفض', () => refresh(endpoint + '/reject', {}, 'تم رفض طلب التسليم.', true)));
    }
    return [item.email, ...details, actions];
  });
  return panel(isRep ? 'عهدة التحصيل' : 'الخزينة وعهد المناديب', totals,
    ...balances, ...request, el('h3', {}, 'طلبات تسليم العهدة'), noticeRows(stockResponsiveTable(headers, records,'طلبات تسليم العهدة'),treasury.handovers));
}

function customerCashRefundForm(customer, refresh) {
  return form([
    label('مبلغ الرد بالجنيه',amount('amount')),label('سبب رد المبلغ',input('reason','text',{maxLength:250}))
  ],'تسجيل رد نقدي من الخزينة',fields=>refresh('/customers/'+customer+'/refunds',
    {amount:cents(fields.amount),reason:fields.reason},'تم تسجيل الرد النقدي.',true));
}

function returnRequestForm(line, remaining, refresh) {
  const qty = input('qty','number',{min:1,max:remaining,step:1,value:'1'});
  return form([label('كمية مرتجع '+line.product,qty)],'طلب مرتجع',fields=>
    refresh('/orders/'+line.id+'/returns',{qty:Number(fields.qty)},'تم تسجيل طلب المرتجع.',true));
}

function returnsPanel(path, records, role, locations, refresh, canWrite=true) {
  const states = {pending:'بانتظار الاعتماد', approved:'بانتظار الاستلام', rejected:'مرفوض', received:'تم الاستلام'};
  return panel('مرتجعات البيع', noticeRows(table(['مرجع البيع','العميل','الصنف','الكمية','صالح للبيع','تالف','مكان الاستلام','القيمة','الحالة','الإجراء'],
    records.map(record => {
      const actions = [];
      const endpoint = '/returns/' + record.id;
      if (record.status === 'received') actions.push(documentLink(path,'returns',record.id,'طباعة المرتجع'));
      const act = (action, label, message) => form([], label, () => refresh(endpoint + '/' + action, {}, message, true));
      if (canWrite && role !== 'rep') {
        if (record.status === 'pending') {
          actions.push(act('approve', 'اعتماد', 'تم الاعتماد. الأثر يظهر عند استلام البضاعة.'));
        }
        if (record.status === 'approved') {
          const qty = input('sellable_qty','number',{min:0,max:record.qty,step:1,value:String(record.qty)});
          const allowedLocations = record.custody_source === false ? locations.filter(([id]) => id === 'main') : locations;
          const destination = select('stock_destination',allowedLocations,record.stock_rep);
          actions.push(form([label('الكمية الصالحة للبيع', qty),label('مكان الاستلام',destination)], 'تأكيد الاستلام', fields =>
            refresh(endpoint + '/receive', {...fields,sellable_qty:Number(fields.sellable_qty)},
              'تم استلام المرتجع وتحديث المخزون وحساب العميل.', true)));
        }
        if (['pending','approved'].includes(record.status)) {
          actions.push(act('reject', 'رفض المرتجع', 'تم رفض المرتجع.'));
        }
      }
      return [el('bdi', {title:record.order_id}, record.order_id.slice(0,8)),
        record.customer,record.product,String(record.qty),
        record.sellable_qty === null ? '—' : String(record.sellable_qty),
        record.sellable_qty === null ? '—' : String(record.qty - record.sellable_qty),
        record.status === 'received' ? new Map(locations).get(record.stock_rep) || '—' : '—',
        money.format(record.amount / 100),
        el('span', {className:'badge'}, states[record.status]),
        actions.length ? el('div', {className:'toolbar'}, actions) : '—'];
    })),records));
}

function expensesPanel(data, role, refresh, canWrite=true) {
  const {categories, items} = data;
  const options = categories.map(category => [category.id,category.path]);
  const categoryNames = new Map(options);
  const admin = role !== 'rep';
  const statuses = {pending:'بانتظار المراجعة', approved:'معتمد', rejected:'مرفوض'};
  const blocks = [];
  if (canWrite && role === 'owner') {
    const controls = [
      label('اسم التصنيف', input('name','text',{maxLength:100})),
      label('التصنيف الأعلى', select('parent', [['','تصنيف رئيسي'], ...options]))
    ];
    blocks.push(panel('إضافة تصنيف مصروف', form(controls, 'حفظ التصنيف', fields =>
      refresh('/expense-categories',{name:fields.name,parent:fields.parent || null},'تم حفظ التصنيف.',true))));
  }
  if (canWrite && options.length) {
    const controls = [
      label('التصنيف', select('category', options)),
      label('المبلغ بالجنيه', amount('amount')),
      label('البيان', input('note','text',{maxLength:250}))
    ];
    blocks.push(panel(admin ? 'مصروف من الخزينة' : 'مصروف من العهدة',
      form(controls, admin ? 'تسجيل الصرف' : 'إرسال للمراجعة', fields =>
        refresh('/expenses',{category:fields.category,amount:cents(fields.amount),note:fields.note},
          admin ? 'تم تسجيل المصروف من الخزينة.' : 'تم إرسال المصروف للمراجعة.',true))));
  } else if(canWrite) {
    blocks.push(el('p', {className:'empty'}, 'إضافة مصروف تتطلب تصنيفًا متاحًا.'));
  }
  const headers = ['التصنيف','البيان','المبلغ','المصدر','الحالة'];
  if (admin) headers.push('سجّله','الإجراء');
  const rows = items.map(item => {
    const values = [categoryNames.get(item.category),item.note,money.format(item.amount / 100),
      item.source === 'cash' ? 'الخزينة' : 'عهدة المندوب', el('span', {className:'badge'}, statuses[item.status])];
    if (admin) {
      const endpoint = '/expenses/' + item.id;
      const action = canWrite && item.status === 'pending' ? el('div', {className:'toolbar'},
        form([], 'اعتماد', () => refresh(endpoint + '/approve', {}, 'تم اعتماد المصروف وخصمه من العهدة.',true)),
        form([], 'رفض', () => refresh(endpoint + '/reject', {}, 'تم رفض المصروف.',true))) : '—';
      values.push(item.email,action);
    }
    return values;
  });
  return panel('المصروفات', el('div', {className:'grid'}, blocks), noticeRows(stockResponsiveTable(headers,rows,'سجل المصروفات'),items));
}

const reportKinds = {
  invoice:'المبيعات', sale_return:'المرتجعات', receipt:'التحصيلات',
  customer_refund:'الرد النقدي للعملاء', expense:'المصروفات', handover:'تسليم العهد', visit:'زيارة',
  cash_shortage:'تسوية عجز الخزينة', cash_surplus:'تسوية زيادة الخزينة',supplier_invoice:'فاتورة مورد',supplier_payment:'دفعة لمورد',supplier_return:'مرتجع لمورد',supplier_refund:'استرداد من مورد'
};
const cairoDate = new Intl.DateTimeFormat('en-CA', {timeZone:'Africa/Cairo',year:'numeric',month:'2-digit',day:'2-digit'});
const cairoTime = new Intl.DateTimeFormat('ar-EG', {timeZone:'Africa/Cairo',dateStyle:'short',timeStyle:'short'});

function luxeDailyChart(r,drill,fmt,cumulative=false){
  const rows=new Map(r.groups.map(x=>[x.id,x])); const days=[];
  for(let t=Date.parse(r.from_date+'T00:00:00Z'),last=Date.parse(r.to_date+'T00:00:00Z');t<=last&&days.length<366;t+=86400000){const id=new Date(t).toISOString().slice(0,10);days.push(rows.get(id)||{id,net_sales:0,collections:0});}
  if(!r.groups.length)return el('div',{className:'luxe-chart'},el('h3',{},'حركة المبيعات والتحصيل'),el('p',{className:'empty'},'لا توجد حركات في الفترة المحددة.'));
  if(cumulative){let sales=0,cash=0;for(let i=0;i<days.length;i++){const d=days[i];sales+=d.net_sales;cash+=d.collections;days[i]={...d,net_sales:sales,collections:cash};}}
  const W=800,H=220,left=62,right=18,top=16,bottom=30;
  const min=Math.min(0,...days.map(x=>x.net_sales)),max=Math.max(1,...days.flatMap(x=>[x.net_sales,x.collections]));
  const X=i=>left+(W-left-right)*(days.length===1?.5:i/(days.length-1));const Y=v=>top+(max-v)/(max-min)*(H-top-bottom);
  const ns='http://www.w3.org/2000/svg';const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox',`0 0 ${W} ${H}`);svg.setAttribute('role','img');svg.setAttribute('aria-label','منحنى صافي المبيعات والتحصيل بالجنيه حسب اليوم');
  const add=(tag,attrs,text)=>{const n=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;svg.append(n);return n;};
  for(let i=0;i<=4;i++){const v=min+(max-min)*i/4,y=Y(v);add('line',{x1:left,x2:W-right,y1:y,y2:y,class:'luxe-chart-grid'});add('text',{x:left-8,y:y+4,'text-anchor':'end',class:'luxe-chart-tick'},new Intl.NumberFormat('en-US',{maximumFractionDigits:0}).format(v/100));}
  for(let i=0;i<days.length;i++){if(i===0||i===days.length-1||i%Math.ceil(days.length/10)===0)add('line',{x1:X(i),x2:X(i),y1:top,y2:H-bottom,class:'luxe-chart-grid luxe-chart-grid-vertical'});}
  if(min<0)add('line',{x1:left,x2:W-right,y1:Y(0),y2:Y(0),class:'luxe-chart-zero'});
  const path=key=>days.map((d,i)=>{if(!i)return `M${X(i)} ${Y(d[key])}`;const mid=(X(i-1)+X(i))/2;return `C${mid} ${Y(days[i-1][key])} ${mid} ${Y(d[key])} ${X(i)} ${Y(d[key])}`;}).join(' ');
  const defs=document.createElementNS(ns,'defs');svg.append(defs);
  const gradientId='luxe-fill-'+Math.random().toString(36).slice(2);
  for(const [key,color] of [['net_sales','var(--luxe-metal)'],['collections','var(--luxe-chart-cash)']]){const g=document.createElementNS(ns,'linearGradient');g.setAttribute('id',gradientId+'-'+key);g.setAttribute('x2','0');g.setAttribute('y2','1');for(const [offset,opacity] of [['0%','.32'],['100%','.015']]){const stop=document.createElementNS(ns,'stop');stop.setAttribute('offset',offset);stop.setAttribute('stop-color',color);stop.setAttribute('stop-opacity',opacity);g.append(stop);}defs.append(g);}
  for(const key of ['net_sales','collections'])add('path',{d:path(key)+` L${X(days.length-1)} ${Y(0)} L${X(0)} ${Y(0)} Z`,class:'luxe-chart-area '+key,style:`fill:url(#${gradientId}-${key});opacity:1`});
  for(const key of ['collections','net_sales'])add('path',{d:path(key),class:'luxe-chart-line '+key});
  const detail=el('p',{className:'luxe-chart-detail',role:'status'},cumulative?'القيم تراكمية · اضغط على اليوم لعرض حركاته الأصلية.':'اختار يومًا لعرض الحركات الأصلية.');
  const buttons=el('div',{className:'luxe-chart-days'});
  days.forEach((d,i)=>{if(days.length===1||i===0||i===days.length-1||i%Math.ceil(days.length/10)===0)add('text',{x:X(i),y:H-8,'text-anchor':'middle',class:'luxe-chart-tick'},d.id.slice(5));if(rows.has(d.id)){const point=add('circle',{cx:X(i),cy:Y(d.net_sales),r:days.length>40?2:4,class:'luxe-chart-point'});point.addEventListener('click',()=>drill(d.id,null));const title=document.createElementNS(ns,'title');title.textContent=d.id+' · '+fmt(d.net_sales);point.append(title);const b=el('button',{type:'button',className:'secondary',onclick:()=>drill(d.id,null)},d.id.slice(5));b.setAttribute('aria-label',d.id+' · صافي المبيعات '+fmt(d.net_sales)+' · التحصيل '+fmt(d.collections));b.onfocus=b.onmouseenter=()=>{detail.textContent=b.getAttribute('aria-label');};buttons.append(b);}});
  const stage=el('div',{className:'luxe-chart-stage'},svg);
  const tooltip=el('div',{className:'luxe-chart-tooltip',hidden:true},el('strong',{}),el('span',{}),el('span',{}));stage.append(tooltip);
  const cross=add('line',{x1:0,x2:0,y1:top,y2:H-bottom,class:'luxe-crosshair',visibility:'hidden'});
  const marker=add('circle',{cx:0,cy:0,r:4,class:'luxe-hover-point',visibility:'hidden'});
  const markerCash=add('circle',{cx:0,cy:0,r:4,class:'luxe-hover-point cash',visibility:'hidden'});
  let selected=days.length-1;
  const activate=i=>{selected=Math.max(0,Math.min(days.length-1,i));const d=days[selected];const x=X(selected);cross.setAttribute('x1',x);cross.setAttribute('x2',x);for(const [node,key] of [[marker,'net_sales'],[markerCash,'collections']]){node.setAttribute('cx',x);node.setAttribute('cy',Y(d[key]));node.setAttribute('visibility','visible');}cross.setAttribute('visibility','visible');tooltip.hidden=false;tooltip.style.left=`${Math.max(20,Math.min(80,x/W*100))}%`;tooltip.children[0].textContent=d.id+(cumulative?' · تراكمي':'');tooltip.children[1].textContent='المبيعات · '+fmt(d.net_sales);tooltip.children[2].textContent='التحصيل · '+fmt(d.collections);detail.textContent=d.id+' · المبيعات '+fmt(d.net_sales)+' · التحصيل '+fmt(d.collections);};
  const hide=()=>{tooltip.hidden=true;for(const n of [cross,marker,markerCash])n.setAttribute('visibility','hidden');};
  const pick=e=>{const point=svg.createSVGPoint();point.x=e.clientX;point.y=e.clientY;const m=svg.getScreenCTM();if(!m)return;const x=point.matrixTransform(m.inverse()).x;activate(Math.round((x-left)/(W-left-right)*(days.length-1)));};
  svg.setAttribute('tabindex','0');svg.setAttribute('role','group');svg.setAttribute('aria-label','المبيعات والتحصيل. استخدم الأسهم لاختيار اليوم واضغط Enter لعرض الحركات.');
  svg.addEventListener('pointermove',pick);svg.addEventListener('pointerleave',hide);svg.addEventListener('focus',()=>activate(selected));svg.addEventListener('blur',hide);svg.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();activate(selected+(e.key==='ArrowRight'?1:-1));}else if(e.key==='Enter'){e.preventDefault();drill(days[selected].id,null);}else if(e.key==='Escape')hide();});svg.addEventListener('click',e=>{if(e.target.classList.contains('luxe-chart-point'))return;pick(e);drill(days[selected].id,null);});
  return el('div',{className:'luxe-chart'},el('div',{className:'luxe-chart-head'},el('div',{},el('small',{},'صافي المبيعات · الفترة المحددة'),el('strong',{},fmt(r.current.net_sales))),el('div',{className:'luxe-legend'},el('span',{},'صافي المبيعات'),el('span',{},'التحصيل'))),stage,detail,buttons);
}

function businessIntelligencePanel(path,role,legacy,openCustomer) {
  const today=cairoDate.format(new Date()), admin=role!=='rep';
  const shift=(d,n)=>{const t=new Date(d+'T12:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10);};
  const from=input('from','date',{value:shift(today,-6)}),to=input('to','date',{value:today});
  const dim=select('dimension',[['day','الأيام'],['actor','المستخدمون'],['team','فرق البيع'],['product','الأصناف'],['customer','العملاء'],['territory','المناطق']]);
  const notice=el('p',{className:'bi-notice',role:'status'}), output=el('div',{className:'bi-output'});
  const details=el('div',{className:'bi-details'}), legacyBody=el('div',{className:'bi-legacy',hidden:true},legacy);
  const section=el('section',{className:'bi-workspace'});
  const presets=el('div',{className:'bi-presets'});
  let selected=null,kind=null,page=1,ticket=0,tab='overview',opportunityMode='dormant';
  const fmt=n=>n===null||n===undefined?'—':money.format(n/100);
  const integer=n=>String(n);
  const name={invoice:'فاتورة بيع',sale_return:'مرتجع بيع',receipt:'تحصيل',expense:'مصروف',equity:'حقوق ملكية'};
  const dimensions={day:'اليوم',actor:'المستخدم',team:'الفريق',product:'الصنف',customer:'العميل',territory:'المنطقة'};
  function reset(){selected=null;kind=null;page=1;return load();}
  for(const [title,start,end] of [['اليوم',today,today],['أمس',shift(today,-1),shift(today,-1)],['آخر 7 أيام',shift(today,-6),today],['آخر 30 يومًا',shift(today,-29),today],['هذا الشهر',today.slice(0,7)+'-01',today]]) presets.append(el('button',{type:'button',className:'secondary',onclick:()=>{from.value=start;to.value=end;reset();}},title));
  const controls=el('div',{className:'bi-controls'},label('من',from),label('إلى',to),label('التحليل حسب',dim),el('button',{type:'button',onclick:reset},'تطبيق'));
  dim.onchange=reset;
  const content=el('div',{className:'bi-content'},presets,controls,notice,output,details);
  const tabs=el('div',{className:'crm-tabs'});
  for(const [key,title] of [['overview','مركز التحليلات'],['legacy','التقارير التفصيلية والرقابية']]){const b=el('button',{type:'button',className:'secondary',onclick:()=>{tab=key;content.hidden=key!=='overview';legacyBody.hidden=key!=='legacy';Array.from(tabs.children).forEach(x=>x.setAttribute('aria-pressed',String(x===b)));}} ,title);b.setAttribute('aria-pressed',String(key===tab));tabs.append(b);}
  section.append(el('div',{className:'v2-section-head'},el('div',{},el('h2',{},'مركز ذكاء الأعمال'),el('small',{},'BUSINESS INTELLIGENCE · الحركات المرحلة بتوقيت القاهرة'))),tabs,content,legacyBody);
  function drill(id,k){selected=id;kind=k;page=1;load(true);}
  function metric(title,key,icon,r,filter=null){const v=r.current[key],p=r.previous[key];let note=p===null||p===undefined?'لا توجد مقارنة':p===0?'الفترة السابقة: '+fmt(p)+' · لا أساس لنسبة النمو':'الفترة السابقة: '+fmt(p)+' · '+((v-p)/Math.abs(p)*100).toFixed(1)+'%';if(v===null||v===undefined)note='لا توجد تكلفة مرجعية';return v2Metric(title,fmt(v),icon,filter===false?null:()=>drill(null,filter),note);}
  function opportunitiesPanel(data){
    const panel=el('section',{className:'bi-block bi42-opportunities'}), list=el('div',{className:'bi42-opportunity-list'}), buttons=el('div',{className:'crm-tabs'});
    const modes=[['dormant','متوقفون عن الشراء',data.dormant_count],['never','بلا فاتورة سابقة',data.never_count]];
    function draw(){
      Array.from(buttons.children).forEach((b,i)=>b.setAttribute('aria-pressed',String(modes[i][0]===opportunityMode)));
      const items=data[opportunityMode], total=data[opportunityMode+'_count'];
      list.replaceChildren(items.length?stockResponsiveTable(opportunityMode==='dormant'?['العميل','آخر فاتورة','أيام التوقف','إجمالي الفواتير التاريخي','الإجراء']:['العميل','الإجراء'],items.map(x=>[x.name,...(opportunityMode==='dormant'?[x.last_purchase,String(x.days),fmt(x.historical_sales)]:[]),el('button',{type:'button',className:'secondary',onclick:()=>openCustomer?openCustomer(x.id):null,disabled:!openCustomer},'ملف العميل')]),'فرص المتابعة'):el('p',{className:'empty'},'لا توجد نتائج في هذه الفئة.'),total>items.length?el('p',{className:'bi-note'},'عرض أول '+items.length+' من '+total+' عميل.'):'' );
    }
    for(const [key,title,count] of modes)buttons.append(el('button',{type:'button',className:'secondary',onclick:()=>{opportunityMode=key;draw();}},title+' · '+count));
    panel.append(el('div',{className:'v2-section-head'},el('div',{},el('h3',{},'فرص النمو والمتابعة'),el('p',{className:'bi-note'},'آخر فاتورة حتى '+data.as_of+' · عملاء النطاق الحالي · توقف '+data.threshold_days+' يومًا فأكثر')),el('strong',{className:'bi42-active'},data.active_count+' نشط حديثًا')),buttons,list);draw();return panel;
  }
  function render(r){
    const c=r.current;
    const metrics=[metric('صافي المبيعات','net_sales','chart',r,false),metric('إجمالي الفواتير','sales','bag',r,'invoice'),metric('المرتجعات','returns','box',r,'sale_return'),metric('التحصيلات','collections','wallet',r,'receipt'),metric('المصروفات','expenses','wallet',r,'expense'),v2Metric('عدد الفواتير',integer(c.invoices),'bag',()=>drill(null,'invoice'),'مستندات موحدة + فواتير قديمة')];
    if(admin)metrics.push(metric('هامش مرجعي (تقديري)','margin','chart',r,false));
    const cards=el('div',{className:'v2-metrics bi-metrics'},metrics);
    const caveat=admin?el('p',{className:'bi-note'},c.missing_cost?'الهامش يغطي الحركات ذات التكلفة فقط؛ '+c.missing_cost+' بندًا بلا تكلفة مرجعية.':'الهامش مرجعي وليس صافي الربح المحاسبي.'):'';
    const rows=r.groups, max=Math.max(1,...rows.flatMap(x=>[Math.abs(x.net_sales),x.collections]));
    const ranking=el('div',{className:'bi-ranking'},rows.slice(0,12).map(x=>el('button',{type:'button',className:'bi-rank',onclick:()=>drill(x.id,null)},el('div',{className:'bi-rank-label'},el('strong',{},x.label),el('bdi',{},fmt(x.net_sales))),el('div',{className:'bi-track'},el('span',{className:x.net_sales<0?'bi-negative':'',style:'width:'+Math.abs(x.net_sales)/max*100+'%'})),!['team','product'].includes(r.dimension)?el('div',{className:'bi-rank-label'},el('small',{},'تحصيل'),el('small',{},fmt(x.collections))):'',!['team','product'].includes(r.dimension)?el('div',{className:'bi-track bi-collection'},el('span',{style:'width:'+x.collections/max*100+'%'})):'',)));
    const grouped=stockResponsiveTable([dimensions[r.dimension],'صافي المبيعات',...(r.dimension!=='day'?['الفترة السابقة','فرق المبيعات']:[]),'الفواتير',...(r.dimension==='product'?['صافي القطع']:[]),...(!['team','product'].includes(r.dimension)?['التحصيل']:[]),...(admin?['الهامش المرجعي']:[]),'التفاصيل'],rows.map(x=>[x.label,fmt(x.net_sales),...(r.dimension!=='day'?[fmt(x.previous?.net_sales),fmt(x.net_sales-(x.previous?.net_sales||0))]:[]),integer(x.invoices),...(r.dimension==='product'?[integer(x.qty)]:[]),...(!['team','product'].includes(r.dimension)?[fmt(x.collections)]:[]),...(admin?[fmt(x.margin)]:[]),el('button',{type:'button',className:'secondary',onclick:()=>drill(x.id,null)},'عرض')]),'تفاصيل المقارنة');
    output.replaceChildren(el('p',{className:'bi-period'},r.from_date+' — '+r.to_date+' · مقارنة مع '+r.previous_from+' — '+r.previous_to),cards,caveat,...(luxePreview&&r.dimension==='day'?[luxeDailyChart(r,drill,fmt)]:[]),opportunitiesPanel(r.opportunities),el('div',{className:'bi-analysis'},el('div',{className:'bi-block'},el('h3',{},'مقارنة '+dimensions[r.dimension]),el('p',{className:'bi-note'},r.dimension==='territory'?'المنطقة حسب بيانات العميل الحالية والتطابق التام للاسم؛ المصروفات غير موزعة جغرافيًا.':r.dimension==='team'?'الفريق المثبت وقت إنشاء الطلب، للمبيعات والمرتجعات فقط.':r.dimension==='actor'?'البيع والمرتجع لصاحب الطلب الأصلي، والتحصيل والمصروف لمسجل الحركة.':r.dimension==='product'?'صافي الكمية يشمل البونص والمرتجعات. الفاتورة متعددة الأصناف تظهر في كل صنف معني؛ لا تجمع أعدادها.':'المؤشرات حسب نطاق صلاحيات الحساب.'),rows.length?ranking:el('p',{className:'empty'},'لا توجد حركات في الفترة.'),rows.length>12?el('small',{},'أول 12 مجموعة من '+r.group_count):''),el('div',{className:'bi-block'},el('h3',{},'جدول التحليل'),rows.length?grouped:el('p',{className:'empty'},'لا توجد نتائج.'),r.group_count>rows.length?el('p',{className:'bi-note'},'عرض أول '+rows.length+' مجموعة فقط؛ استخدم التقارير التفصيلية للباقي.'):'')));
    const source=x=>x.kind==='invoice'?documentLink(path,x.document?'sales-documents':'orders',x.document||x.ref,x.document?'M-'+x.number:'فتح الفاتورة'):x.kind==='sale_return'?documentLink(path,'returns',x.ref,'فتح المرتجع'):x.customer_id?documentLink(path,'customers',x.customer_id,'كشف الحساب'):'—';
    const title=(selected?r.groups.find(x=>x.id===selected)?.label||'المجموعة المختارة':'كل الحركات')+(kind?' · '+name[kind]:'');
    const detailRows=r.items.map(x=>[cairoTime.format(new Date(x.posted_at.replace(' ','T')+'Z')),name[x.kind],x.customer||'—',x.product_name||'—',x.email,fmt(x.amount),el('bdi',{title:x.ref},x.ref.slice(0,8)),source(x)]);
    details.replaceChildren(el('div',{className:'v2-section-head'},el('h3',{},'الحركات الأصلية · '+title),el('button',{type:'button',className:'secondary',onclick:reset},'إلغاء التصفية')),el('p',{className:'bi-note'},r.count+' بند حركة مرحل · قد تتكرر الفاتورة الموحدة حسب أصنافها.'),detailRows.length?stockResponsiveTable(['الوقت','الحركة','العميل','الصنف','المستخدم','القيمة','المرجع','المصدر'],detailRows,'الحركات الأصلية'):el('p',{className:'empty'},'لا توجد حركات مطابقة.'),el('div',{className:'crm-pagination'},el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>{page--;load(true);}},'السابق'),el('span',{},page+' / '+Math.max(1,Math.ceil(r.count/r.page_size))),el('button',{type:'button',className:'secondary',disabled:page*r.page_size>=r.count,onclick:()=>{page++;load(true);}},'التالي')));
  }
  async function load(scroll=false){const t=++ticket;notice.textContent='جارٍ تحميل التحليلات…';output.setAttribute('aria-busy','true');try{const q=new URLSearchParams({from:from.value,to:to.value,dimension:dim.value,page:String(page)});if(selected!==null)q.set('group',selected);if(kind)q.set('kind',kind);const r=await madarRead(output,'جارٍ تحميل التحليلات…',()=>api(path+'/business-intelligence?'+q),()=>t===ticket,'cards');if(t!==ticket||!section.isConnected)return;render(r);notice.textContent='';if(scroll)details.scrollIntoView({block:'start'});}catch(e){if(t===ticket&&section.isConnected){notice.textContent=errorMessage(e);output.replaceChildren();details.replaceChildren();}}finally{if(t===ticket)output.removeAttribute('aria-busy');}}
  section.luxeDrill=filters=>{if(tab!=='overview')tabs.firstElementChild.click();from.value=filters.from;to.value=filters.to;dim.value=filters.dimension||'day';selected=filters.group??null;kind=filters.kind??null;page=1;return load(true);};
  queueMicrotask(()=>load());return section;
}

function reportPanel(path, role) {
  const today = cairoDate.format(new Date());
  let filter = reportFilters.get(path) || {from:today,to:today,kind:''};
  const result = el('div', {});
  let requestNumber = 0;

  async function load(page = 1) {
    const ticket = ++requestNumber;
    const query = new URLSearchParams({from:filter.from,to:filter.to,page:String(page)});
    if (filter.kind) query.set('kind', filter.kind);
    const report = await madarRead(result,'جارٍ تحميل التقرير…',()=>api(path + '/reports?' + query),()=>ticket===requestNumber,'cards');
    if (ticket !== requestNumber || !result.isConnected) return;
    const metric = (title, value) => el('div', {}, el('span', {}, title), el('strong', {}, money.format(value / 100)));
    const period = Object.entries(report.totals).filter(([kind]) => kind !== 'visit')
      .filter(([kind, value]) => value.count || !['cash_shortage','cash_surplus','supplier_invoice','supplier_payment','supplier_return','supplier_refund'].includes(kind))
      .map(([kind, value]) => metric(reportKinds[kind], value.amount));
    period.splice(2, 0, metric('صافي المبيعات', report.net_sales));
    const snap = report.snapshot;
    const current = [
      metric('مستحق على العملاء', snap.due), metric('أرصدة لصالح العملاء', snap.credit),
      metric(role === 'rep' ? 'عهدتك' : 'عهد المناديب', snap.custody)
    ];
    if (snap.cash !== undefined) current.push(metric('رصيد الخزينة', snap.cash));
    const rows = report.operations.map(entry => [
      cairoTime.format(new Date(entry.posted_at.replace(' ', 'T') + 'Z')),
      reportKinds[entry.kind], entry.customer || '—', entry.email,
      el('bdi', {title:entry.ref}, entry.ref.slice(0,8)), entry.kind === 'visit' ? '—' : money.format(entry.amount / 100)
    ]);
    const previous = el('button', {className:'secondary',disabled:page === 1,onclick:() => refreshPage(page-1)}, 'السابق');
    const next = el('button', {className:'secondary',disabled:page*report.page_size >= report.count,
      onclick:() => refreshPage(page+1)}, 'التالي');
    const pager = report.count > report.page_size
      ? el('div', {className:'toolbar report-pager'}, previous, el('span', {}, 'صفحة ' + String(page)), next)
      : '';
    result.replaceChildren(el('h3', {}, 'إجماليات الفترة'), el('div', {className:'report-metrics'}, period),
      el('h3', {}, 'الأرصدة الحالية'), el('div', {className:'report-metrics'}, current),
      el('h3', {}, 'شغل اليوم والفترة'), table(['الوقت','الحركة','العميل أو المورد','المستخدم','المرجع','المبلغ'], rows), pager);
  }

  function refreshPage(page) {
    load(page).catch(error => {
      if (result.isConnected) status(errorMessage(error), true);
    });
  }

  const kinds = Object.entries(reportKinds).filter(([kind]) => role !== 'rep' || !['customer_refund','cash_shortage','cash_surplus','supplier_invoice','supplier_payment','supplier_return','supplier_refund'].includes(kind));
  const controls = form([
    label('من تاريخ', input('from','date',{value:filter.from})),
    label('إلى تاريخ', input('to','date',{value:filter.to})),
    label('نوع الحركة في الجدول', select('kind',[['','كل الحركات'], ...kinds],filter.kind))
  ], 'عرض التقرير', async fields => {
    filter = fields;
    await load();
    reportFilters.set(path, fields);
  });
  controls.className = 'report-filters';
  queueMicrotask(() => refreshPage(1));
  return panel('الملخص المالي', controls, result);
}

function deliveryPerformancePanel(path) {
  const today = cairoDate.format(new Date());
  const result = el('div');
  const details = el('section',{id:'delivery-performance-orders',hidden:true,tabIndex:-1});
  const percent = new Intl.NumberFormat('ar-EG',{style:'percent',maximumFractionDigits:1});
  const number = new Intl.NumberFormat('ar-EG');
  const kinds = {on_time:'في الميعاد أو قبله',late:'اتسلّم متأخر',unscheduled:'اتسلّم بدون ميعاد'};
  let requestNumber = 0;
  let detailsRequest = 0;

  function hideDetails() {
    detailsRequest++;
    details.hidden = true;
    details.replaceChildren();
  }

  async function showOrders(report, item, kind, origin, page = 1) {
    const ticket = ++detailsRequest;
    const heading = el('h3',{},kinds[kind],' · ',el('bdi',{},item.email || 'بدون مندوب'));
    const close = el('button',{type:'button',className:'secondary',onclick:() => {
      hideDetails();
      origin.focus();
    }},'رجوع للتقرير');
    const content = el('div',{},el('p',{},'جاري تحميل الطلبات…'));
    content.setAttribute('aria-live','polite');
    details.replaceChildren(heading,close,content);
    details.hidden = false;
    details.scrollIntoView({block:'start'});
    details.focus({preventScroll:true});

    const query = new URLSearchParams({from:report.from,to:report.to,rep:item.rep || 'unassigned',
      kind,page:String(page)});
    try {
      const orders = await api(path+'/delivery-performance/orders?'+query);
      if (ticket !== detailsRequest || !details.isConnected) return;
      const rows = orders.items.map(order => {
        const timestamp = order.delivered_at.replace(' ','T')+'Z';
        return [el('bdi',{title:order.id},order.id.slice(0,8)),order.customer,
          order.expected_delivery_on ? el('bdi',{},order.expected_delivery_on) : '—',
          el('time',{dateTime:timestamp},cairoTime.format(new Date(timestamp))),
          documentLink(path,'orders',order.id,'فتح الفاتورة')];
      });
      const previous = el('button',{type:'button',className:'secondary',disabled:page === 1,
        onclick:() => showOrders(report,item,kind,origin,page-1)},'السابق');
      const next = el('button',{type:'button',className:'secondary',disabled:page*orders.page_size >= orders.count,
        onclick:() => showOrders(report,item,kind,origin,page+1)},'التالي');
      const pager = orders.count > orders.page_size
        ? el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+number.format(page)),next) : '';
      content.replaceChildren(rows.length ? table(['الطلب','العميل','ميعاد التسليم','وقت التسليم الفعلي','الفاتورة'],rows)
        : el('p',{className:'empty'},'مفيش طلبات في النتيجة دي.'),pager);
    } catch (error) {
      if (ticket === detailsRequest && details.isConnected) {
        content.replaceChildren(el('p',{className:'error'},errorMessage(error)),
          el('button',{type:'button',className:'secondary',onclick:() => showOrders(report,item,kind,origin,page)},
            'حاول تاني'));
      }
    }
  }

  async function load(fields) {
    const ticket = ++requestNumber;
    const report = await api(path+'/delivery-performance?'+new URLSearchParams(fields));
    if (ticket !== requestNumber || !result.isConnected) return;
    hideDetails();
    function countButton(item, kind) {
      if (!item[kind]) return number.format(0);
      const button = el('button',{type:'button',className:'secondary',
        onclick:() => showOrders(report,item,kind,button)},number.format(item[kind]));
      button.setAttribute('aria-controls',details.id);
      button.setAttribute('aria-label',number.format(item[kind])+' طلب · '+kinds[kind]+' · '+(item.email || 'بدون مندوب'));
      return button;
    }
    const rows = report.items.map(item => {
      const scheduled = item.on_time+item.late;
      return [item.email ? el('bdi',{},item.email) : 'بدون مندوب',countButton(item,'on_time'),
        countButton(item,'late'),countButton(item,'unscheduled'),
        scheduled ? percent.format(item.on_time/scheduled) : '—'];
    });
    result.replaceChildren(el('p',{},'من ',el('bdi',{},report.from),' إلى ',el('bdi',{},report.to)),
      rows.length ? table(['المندوب المعيّن للعميل','في الميعاد أو قبله','اتسلّم متأخر',
        'اتسلّم بدون ميعاد','نسبة الالتزام'],rows)
        : el('p',{className:'empty'},'مفيش طلبات اتسلّمت في الفترة دي.'));
  }

  const controls = form([
    label('من تاريخ',input('from','date',{value:today})),
    label('إلى تاريخ',input('to','date',{value:today}))
  ],'عرض التقرير',load);
  controls.className = 'report-filters';
  queueMicrotask(() => load({from:today,to:today}).catch(error => {
    if (result.isConnected) status(errorMessage(error),true);
  }));
  return panel('الالتزام بمواعيد التسليم',controls,result,details);
}

function cashCountsPanel(path, role, refresh, canWrite=true) {
  const route = '/cash-counts';
  const history = el('div');
  const snapshot = el('p',{className:'account-balance'});
  snapshot.setAttribute('role','status');
  const counted = amount('counted');
  const note = input('note','text',{required:false,maxLength:250});
  let position;
  let ticket = 0;
  const format = value => money.format(value/100);
  const difference = value => value ? (value < 0 ? 'عجز ' : 'زيادة ')+format(Math.abs(value)) : 'مطابق';
  const entry = form([label('النقدية المعدودة بالجنيه',counted),label('ملاحظة',note)],'حفظ نتيجة الجرد',
    async fields => {
      if (!position) return;
      await refresh(route,{counted:cents(fields.counted),note:fields.note,journal_revision:position.journal_revision},
        'تم حفظ نتيجة الجرد.',true);
    });
  entry.hidden = true;

  function reviewCell(item) {
    if (!item.difference) return 'مطابق';
    if (item.decision) {
      const reviewedAt = cairoTime.format(new Date(item.reviewed_at.replace(' ','T')+'Z'));
      const decision = item.decision === 'adjust' ? 'تم ترحيل التسوية' : 'اتقفل من غير تسوية';
      return el('div',{},el('strong',{},decision),el('div',{},item.review_reason),
        el('small',{},item.reviewer+' · '+reviewedAt));
    }
    if (!canWrite || role !== 'owner') return 'بانتظار المراجعة';
    const steps = item.can_adjust
      ? [['adjust','اعتماد قيد التسوية','تم ترحيل قيد التسوية.'],['close','إغلاق من غير تسوية','تم إغلاق مراجعة فرق الجرد.']]
      : [['close','إغلاق من غير تسوية','تم إغلاق مراجعة فرق الجرد.']];
    const decisions = steps.map(([action,title,message]) =>
      el('details',{},el('summary',{},title),
        form([label('سبب القرار',input('reason','text',{maxLength:250}))],title,
          fields=>refresh(route+'/'+item.id+'/'+action,fields,message,true))));
    return el('div',{},item.can_adjust ? '' : el('small',{},'التسوية تحتاج جرد حديث.'),decisions);
  }

  async function load(page = 1, capture = false) {
    const request = ++ticket;
    try {
      const report = await madarRead(history,'جارٍ تحميل سجل الجرد…',()=>api(path+route+'?page='+page),()=>request===ticket);
      if (!history.isConnected || request !== ticket) return;
      if (capture) {
        position = report.position;
        snapshot.replaceChildren('رصيد الجرد حسب السيستم ',el('strong',{},format(position.expected)));
        entry.hidden = false;
        reload.textContent = 'تحديث رصيد الجرد';
      }
      const rows = report.items.map(item => [
        cairoTime.format(new Date(item.created.replace(' ','T')+'Z')),item.email,
        format(item.expected),format(item.counted),difference(item.difference),item.note || '—',reviewCell(item)
      ]);
      history.replaceChildren(table(['وقت التسجيل','المستخدم','رصيد السيستم','النقدية المعدودة','نتيجة الجرد','ملاحظة','المراجعة'],rows));
      if (report.count > report.page_size) {
        const previous = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>load(page+1)},'التالي');
        history.append(el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+page),next));
      }
    } catch (error) {
      if (history.isConnected && request === ticket) status(errorMessage(error),true);
    }
  }
  const reload = el('button',{type:'button',className:'secondary'},'بدء الجرد');
  reload.onclick = async () => {
    reload.disabled = true;
    position = null;
    entry.reset();
    entry.hidden = true;
    snapshot.textContent = 'جارٍ تحديث رصيد الجرد…';
    history.replaceChildren();
    await load(1,true);
    if (!position) snapshot.textContent = '';
    reload.disabled = false;
  };
  queueMicrotask(() => load());
  return panel('جرد الخزينة',snapshot,...(canWrite?[reload,entry]:[]),el('h3',{},'سجل الجرد'),history);
}

function postingPeriodPanel(path, role, refresh, canWrite=true) {
  const result = el('div');
  queueMicrotask(async () => {
    try {
      const state = await api(path+'/posting-period');
      if (!result.isConnected) return;
      const elements = [el('p',{},state.closed_through
        ? 'الترحيل مقفول حتى '+state.closed_through+' بتوقيت القاهرة.'
        : 'الترحيل مفتوح.')];
      if (state.revision) {
        const changed = cairoTime.format(new Date(state.changed_at.replace(' ','T')+'Z'));
        elements.push(el('p',{}, state.changed_by+' · '+changed+' · '+state.reason));
      }
      if (canWrite && role === 'owner') {
        const reason = () => label('السبب',input('reason','text',{maxLength:250}));
        if (state.closed_through !== state.today) {
          elements.push(el('details',{},el('summary',{},'إقفال حتى تاريخ'),
            el('p',{},'لو اخترت تاريخ النهارده، أي ترحيل جديد هيتوقف لحد بداية بكرة أو إعادة الفتح.'),
            form([label('آخر يوم مقفول',input('through','date',{max:state.today,value:state.today})),reason()],
              'تأكيد الإقفال',fields=>refresh('/posting-period/close',
                {...fields,revision:state.revision},'تم إقفال الترحيل لغاية التاريخ المحدد.',true))));
        }
        if (state.closed_through) {
          elements.push(el('details',{},el('summary',{},'رفع الإقفال'),
            el('p',{},'إعادة الفتح ترفع الإقفال الحالي عن كل الأيام اللي بيغطيها.'),
            form([reason()],'تأكيد إعادة الفتح',fields=>refresh('/posting-period/reopen',
              {...fields,revision:state.revision},'تم فتح الترحيل.',true))));
        }
      }
      result.replaceChildren(...elements);
    } catch (error) {
      if (result.isConnected) status(errorMessage(error),true);
    }
  });
  return panel('إقفال الفترات التشغيلية',result);
}

function chartAccountsPanel(path, role, refresh, canWrite=true) {
  const result = el('div');
  const editable = canWrite && role === 'owner';
  const categories = {asset:'أصل',liability:'التزام',revenue:'إيراد',contra_revenue:'حساب مقابل للإيراد',expense:'مصروف',equity:'حقوق ملكية'};
  queueMicrotask(async () => {
    try {
      const chart = await api(path+'/chart-of-accounts');
      if (!result.isConnected) return;
      const headings = ['كود الحساب','اسم الحساب','التصنيف','طبيعة الحساب'];
      if (editable) headings.push('الإجراء');
      const rows = chart.accounts.map(account => {
        const values = [
          el('bdi',{},account.code),account.name,categories[account.category],
          account.normal_side === 'debit' ? 'مدين' : 'دائن'
        ];
        if (editable) {
          const edit = form([
            label('اسم الحساب',input('display_name','text',{
              required:false,maxLength:80,value:account.display_name || '',placeholder:account.standard_name
            })),
            el('small',{},'سيب الاسم فاضي للرجوع للاسم الأساسي.')
          ],'حفظ الاسم',fields => refresh('/chart-of-accounts/'+account.code,
            {...fields,revision:account.revision},'تم حفظ اسم الحساب.',true));
          values.push(el('details',{},el('summary',{},'تعديل الاسم'),edit));
        }
        return values;
      });
      result.replaceChildren(table(headings,rows));
    } catch (error) {
      if (result.isConnected) status(errorMessage(error),true);
    }
  });
  return panel('دليل الحسابات التشغيلية',result);
}

function salesMarginPanel(path) {
  const today = cairoDate.format(new Date());
  const result = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  let ticket = 0;

  async function load(fields, page = 1) {
    const request = ++ticket;
    const query = new URLSearchParams({...fields,page:String(page)});
    const report = await api(path+'/sales-margin?'+query);
    if (!result.isConnected || request !== ticket) return;
    const metric = (title,value) => el('div',{},el('span',{},title),el('strong',{},formatPiastres(value)));
    const blocks = [el('div',{className:'report-metrics'},
      metric('صافي المبيعات',report.net_sales),metric('صافي المبيعات ذات التكلفة',report.covered_sales),
      metric('صافي التكلفة المرجعية المسجّلة',report.reference_cost),
      metric('الهامش التقديري للحركات ذات التكلفة',report.margin))];
    if (report.missing) {
      blocks.push(el('p',{},'فيه '+number.format(report.missing)+' حركة من غير تكلفة وقت إصدار فاتورتها.'));
    }
    const rows = report.items.map(item => [
      cairoTime.format(new Date(item.posted_at.replace(' ','T')+'Z')),
      reportKinds[item.kind],item.product,el('bdi',{title:item.ref},item.ref.slice(0,8)),
      number.format(item.qty),item.damaged ? number.format(item.damaged) : '—',
      formatPiastres(item.revenue),formatPiastres(item.cost),formatPiastres(item.margin)
    ]);
    blocks.push(table(['وقت الترحيل','الحركة','الصنف','المرجع','الكمية','تالف من المرتجع',
      'أثر المبيعات','أثر التكلفة','أثر الهامش'],rows));
    if (report.count > report.page_size) {
      const go = pageNo => load(fields,pageNo).catch(error=>status(errorMessage(error),true));
      const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>go(page-1)},'السابق');
      const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
        onclick:()=>go(page+1)},'التالي');
      blocks.push(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
    }
    result.replaceChildren(...blocks);
  }
  const controls = form([label('من تاريخ',input('from','date',{value:today})),
    label('إلى تاريخ',input('to','date',{value:today}))],'عرض الهامش',fields=>load(fields));
  controls.className = 'report-filters';
  return panel('هامش المبيعات بالتكلفة المرجعية',controls,result);
}

function stockReconciliationPanel(path) {
  const result = el('div');
  const run = el('button',{type:'button',className:'secondary'},'فحص سلامة المخزون');
  const labels = {opening_unknown:'رصيد تأسيسي غير موثق',total_stock:'فرق إجمالي الصنف',
    location_stock:'فرق رصيد المكان',reservation:'فرق الحجز',invalid_position:'رصيد أو حجز غير صالح',
    sale_movement:'فرق حركة البيع',dispatch_overdraw:'تجاوز كمية الشحنة'};
  const locations = {all:'إجمالي الشركة',main:'المخزن الرئيسي',transit:'في الطريق'};
  async function load(page) {
    run.disabled = true;
    result.replaceChildren(el('p',{},'جارٍ الفحص…'));
    try {
      const report = await api(path+'/stock-reconciliation?page='+page);
      if (!result.isConnected) return;
      const blocks = [el('div',{className:'report-metrics'},[
        ['الأصناف المفحوصة',report.checked_products],['الفروق المكتشفة',report.difference_count],
        ['أرصدة تأسيسية غير موثقة',report.unknown_openings]].map(([name,value])=>
          el('div',{},el('span',{},name),el('strong',{},String(value)))))];
      if (!report.count) blocks.push(el('p',{},report.checked_products ?
        'لم تظهر فروق في نطاق الفحص.' : 'لا توجد أصناف للفحص.'));
      else {
        blocks.push(table(['الصنف','المكان','نوع الفرق','المتوقع','المسجل','المرجع'],report.issues.map(row=>
          [row.product_name,locations[row.location] || row.location_name || row.location,labels[row.kind],
           row.expected === null ? 'غير متاح' : String(row.expected),String(row.actual),el('bdi',{},row.ref)])));
        if (report.count > report.page_size) blocks.push(el('div',{className:'toolbar report-pager'},
          el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),
          el('span',{},'صفحة '+page),el('button',{type:'button',className:'secondary',
            disabled:page*report.page_size>=report.count,onclick:()=>load(page+1)},'التالي')));
      }
      result.replaceChildren(...blocks);
    } catch (error) {
      if (result.isConnected) result.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    } finally { run.disabled = false; }
  }
  run.onclick = () => load(1);
  return panel('مطابقة أرصدة وحجوزات المخزون',el('p',{},'فحص للقراءة فقط؛ لا يعدّل الأرصدة ولا يثبت تكلفة المخزون.'),run,result);
}

function reconciliationPanel(path) {
  const result = el('div');
  const run = el('button',{type:'button',className:'secondary'},'فحص المطابقة');
  const labels = {
    missing:'مستند مرحّل بدون قيد',
    orphan:'قيد بدون مستند',
    premature:'قيد لمستند لم يكتمل ترحيله',
    mismatch:'اختلاف بين المستند والقيد'
  };
  const format = value => value === null ? '—' : money.format(value/100);

  async function load(page) {
    run.disabled = true;
    result.replaceChildren(el('p',{},'جارٍ فحص المطابقة…'));
    try {
      const report = await api(path+'/reconciliation?page='+page);
      if (!result.isConnected) return;
      const metrics = [['المستندات المرحّلة',report.checked_documents],...Object.entries(report.counts)
        .map(([issue,count])=>[labels[issue],count])];
      const summary = el('div',{className:'report-metrics'},metrics.map(([label,count])=>
        el('div',{},el('span',{},label),el('strong',{},new Intl.NumberFormat('ar-EG').format(count)))));
      const blocks = [summary];
      if (!report.count) {
        blocks.push(el('p',{},report.checked_documents ? 'مفيش فروق في المستندات والقيود اللي اتفحصت.' : 'مفيش مستندات مرحّلة للفحص.'));
      } else {
        const accounts = (debit,credit) => el('bdi',{},debit || '—',' / ',credit || '—');
        const rows = report.issues.map(row => {
          const mismatch = [row.wrong_amount ? 'المبلغ' : '',row.wrong_accounts ? 'الحسابات' : ''].filter(Boolean);
          return [(row.kind==='opening_balance'?'رصيد افتتاحي / تصحيح':reportKinds[row.kind]),el('bdi',{},row.ref),
            row.issue === 'mismatch' ? mismatch.join(' و') : labels[row.issue],
            format(row.document_amount),format(row.journal_amount),
            accounts(row.kind === 'receipt' && row.expected_credit ? 'CASH | REP_CUSTODY' : row.expected_debit,
              row.expected_credit),accounts(row.debit,row.credit)];
        });
        blocks.push(table(['نوع المستند','المرجع','سبب الفرق','مبلغ المستند','مبلغ القيد',
          'الحسابات المتوقعة (مدين / دائن)','حسابات القيد (مدين / دائن)'],rows));
        if (report.count > report.page_size) {
          const previous = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق');
          const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
            onclick:()=>load(page+1)},'التالي');
          blocks.push(el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+page),next));
        }
      }
      result.replaceChildren(...blocks);
    } catch (error) {
      if (result.isConnected) result.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    } finally {
      run.disabled = false;
    }
  }

  run.onclick = () => load(1);
  return panel('مطابقة القيود مع المستندات',run,result);
}

function accountLedgerPanel(path) {
  const heading = el('h3',{tabIndex:-1});
  const details = el('div');
  const close = el('button',{type:'button',className:'secondary'},'إغلاق كشف الحركة');
  const section = el('div',{hidden:true},heading,close,details);
  let ticket = 0;
  let trigger;
  const format = amount => money.format(amount/100);
  const balance = value => value ? format(Math.abs(value))+' '+(value > 0 ? 'مدين' : 'دائن') : format(0);

  function hide() {
    ticket++;
    section.hidden = true;
  }
  close.onclick = () => {
    hide();
    trigger?.focus();
  };

  async function load(account, period, page = 1) {
    const request = ++ticket;
    details.replaceChildren(el('p',{},'جارٍ تحميل حركة الحساب…'));
    try {
      const query = new URLSearchParams({...period,account:account.account,page:String(page)});
      const ledger = await madarRead(details,'جارٍ تحميل حركة الحساب…',()=>api(path+'/account-ledger?'+query),()=>request===ticket);
      if (!section.isConnected || request !== ticket) return;
      const metric = (label,value) => el('div',{},el('span',{},label),el('strong',{},value));
      const summary = el('div',{className:'report-metrics'},
        metric('رصيد أول الفترة',balance(ledger.opening)),
        metric('حركة مدين',format(ledger.debit)),metric('حركة دائن',format(ledger.credit)),
        metric('رصيد آخر الفترة',balance(ledger.closing)));
      const rows = ledger.entries.map(entry => [
        cairoTime.format(new Date(entry.posted_at.replace(' ','T')+'Z')),
        (entry.kind==='opening_balance'?'رصيد افتتاحي / تصحيح':reportKinds[entry.kind]),entry.customer || '—',entry.other_name,
        el('bdi',{title:entry.ref},entry.ref.slice(0,8)),
        entry.debit_amount ? format(entry.debit_amount) : '—',
        entry.credit_amount ? format(entry.credit_amount) : '—',balance(entry.balance)
      ]);
      const blocks = [summary];
      if (ledger.undated_entries) {
        const count = new Intl.NumberFormat('ar-EG').format(ledger.undated_entries);
        blocks.push(el('p',{className:'error'},'قيود خارج الكشف لعدم توفر تاريخ ترحيل ('+count+').'));
      }
      blocks.push(table(['وقت الترحيل','الحركة','العميل أو المورد','الحساب المقابل','المرجع','مدين','دائن','الرصيد بعد الحركة'],rows));
      if (ledger.count > ledger.page_size) {
        const previous = el('button',{type:'button',className:'secondary',disabled:page===1,
          onclick:()=>load(account,period,page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*ledger.page_size>=ledger.count,
          onclick:()=>load(account,period,page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+page),next));
      }
      details.replaceChildren(...blocks);
    } catch (error) {
      if (section.isConnected && request === ticket) details.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }

  return {section,hide,open(account,period,button) {
    trigger = button;
    heading.replaceChildren('كشف حركة '+account.name+' · ',el('bdi',{},account.account));
    section.hidden = false;
    heading.focus();
    load(account,period);
  }};
}

function trialBalancePanel(path) {
  const today = cairoDate.format(new Date());
  const result = el('div');
  const ledger = accountLedgerPanel(path);
  let ticket = 0;
  async function load(fields) {
    const request = ++ticket;
    const query = new URLSearchParams(fields);
    const balance = await madarRead(result,'جارٍ تحميل ميزان المراجعة…',()=>api(path+'/trial-balance?'+query),()=>request===ticket);
    if (!result.isConnected || request !== ticket) return;
    const columns = ['opening_debit','opening_credit','debit','credit','closing_debit','closing_credit'];
    const amounts = row => columns.map(column => row[column] ? money.format(row[column]/100) : '—');
    const period = {from:balance.from,to:balance.to};
    ledger.hide();
    const rows = balance.accounts.map(row => {
      const button = el('button',{type:'button',className:'secondary'},row.name);
      button.onclick = () => ledger.open(row,period,button);
      return [el('div',{},button,el('div',{},el('small',{},el('bdi',{},row.account)))), ...amounts(row)];
    });
    rows.push([el('strong',{},'الإجمالي'), ...amounts(balance.totals)]);
    result.replaceChildren(table([
      'الحساب','أول الفترة مدين','أول الفترة دائن','حركة مدين','حركة دائن','آخر الفترة مدين','آخر الفترة دائن'
    ],rows));
    if (balance.undated_entries) {
      const count = new Intl.NumberFormat('ar-EG').format(balance.undated_entries);
      result.prepend(el('p',{className:'error'},'قيود خارج الحساب لعدم توفر تاريخ ترحيل ('+count+').'));
    }
  }
  const controls = form([
    label('من تاريخ',input('from','date',{value:today})),
    label('إلى تاريخ',input('to','date',{value:today}))
  ],'عرض ميزان المراجعة',load);
  controls.className = 'report-filters';
  queueMicrotask(() => load({from:today,to:today}).catch(error => {
    if (result.isConnected) status(errorMessage(error),true);
  }));
  return panel('ميزان مراجعة القيود التشغيلية',controls,result,ledger.section);
}

function itemMovementPanel(path, teams) {
  const today = cairoDate.format(new Date());
  let filter = itemFilters.get(path) || {from:today,to:today,first:'',second:''};
  const result = el('div', {});
  let requestNumber = 0;

  async function load(fields) {
    const ticket = ++requestNumber;
    const query = new URLSearchParams({from:fields.from,to:fields.to});
    if (fields.first) query.set('first', fields.first);
    if (fields.second) query.set('second', fields.second);
    const report = await api(path + '/item-report?' + query);
    if (ticket !== requestNumber || !result.isConnected) return;
    const headings = ['الصنف', ...report.groups.flatMap(group => {
      const prefix = group.name ? group.name + ' · ' : '';
      return ['مبيعات','مرتجع','صالح','تالف','صافي الكمية'].map(label => prefix + label);
    })];
    result.replaceChildren(table(headings, report.products.map(product => [
      product.name, ...product.quantities.flatMap(item =>
        [item.sold,item.returned,item.sellable,item.damaged,item.sold-item.returned].map(String))
    ])));
  }

  const controls = [
    label('من تاريخ', input('from','date',{value:filter.from})),
    label('إلى تاريخ', input('to','date',{value:filter.to}))
  ];
  if (teams.length) {
    const options = teams.map(team => [team.id,team.name]);
    controls.push(label('الفريق الأول', select('first',[['','كل الفرق'],...options],filter.first)));
    if (teams.length > 1) {
      controls.push(label('الفريق الثاني للمقارنة', select('second',[['','بدون مقارنة'],...options],filter.second)));
    }
  }
  const filters = form(controls, 'عرض حركة الأصناف', async fields => {
    await load(fields);
    filter = fields;
    itemFilters.set(path, fields);
  });
  filters.className = 'report-filters';
  queueMicrotask(() => load(filter).catch(error => {
    if (result.isConnected) status(errorMessage(error),true);
  }));
  return panel('حركة الأصناف', filters, result);
}

function teamsPanel(teams, members, role, refresh) {
  const content = [];
  if (role === 'owner') {
    content.push(form([label('اسم الفريق',input('name','text',{maxLength:100}))], 'إضافة فريق',
      fields => refresh('/sales-teams',fields,'تم إضافة الفريق.',true)));
    const teamChoices = [['','بدون فريق'], ...teams.items.map(team => [team.id,team.name])];
    const assignment = new Map(teams.members.map(item => [item.rep,item.team]));
    const reps = members.filter(member => member.role === 'rep');
    if (reps.length && teams.items.length) {
      content.push(table(['المندوب','الفريق الحالي'], reps.map(rep => [
        rep.email, form([label('الفريق',select('team',teamChoices,assignment.get(rep.id) || ''))],
          'حفظ', fields => refresh('/sales-team-members',{rep:rep.id,team:fields.team || null},
            'تم تحديث فريق المندوب للطلبات الجديدة.',true))
      ])));
    }
  }
  content.push(table(['الفريق','المناديب','العملاء المعيّنون حاليًا'],
    teams.items.map(team => [team.name,String(team.reps),String(team.customers)])));
  return panel('فرق المبيعات وتوزيع العملاء', ...content);
}

function captureVisitLocation() {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error('visit_location_unavailable'));
      return;
    }
    navigator.geolocation.getCurrentPosition(position => {
      const {latitude,longitude,accuracy} = position.coords;
      resolve({latitude,longitude,accuracy,captured_at:position.timestamp});
    }, error => reject(new Error(error.code === 1 ? 'visit_location_denied' : 'visit_location_unavailable')),
    {enableHighAccuracy:true, maximumAge:0, timeout:15000});
  });
}

const trackingFixStates = {
  recent:'قراءة حديثة', stale:'آخر قراءة قديمة', waiting:'في انتظار قراءة موقع',
  closed:'انتهى التتبع', interrupted:'انقطاع الإذن أو GPS', low_confidence:'القراءة تحتاج مراجعة'
};
const trackingVisitStates = {
  automatically_verified:'حضور جغرافي متحقق', pending_review:'تحتاج مراجعة',
  unverified:'أدلة غير كافية', incomplete:'غير مكتملة'
};
const trackingActivity = {
  in_visit:'داخل الزيارة', moving:'حركة', idle:'سكون', tracking_interrupted:'فترات بلا دليل كافٍ'
};
const trackingIncidents = {
  short_stop:'توقف قصير', unconfirmed_stop:'توقف غير مؤكد', short_visit:'زيارة قصيرة',
  extended_visit:'زيارة ممتدة', rapid_repeat_visit:'زيارة متكررة خلال مدة قصيرة',
  gps_disabled:'GPS متوقف', permission_lost:'صلاحية الموقع اتسحبت',
  tracking_resumed:'استئناف التتبع', restarted:'إعادة تشغيل',
  mock_location:'مؤشر موقع وهمي', low_accuracy:'دقة ضعيفة', tracking_gap:'انقطاع القراءات',
  clock_discontinuity:'عدم اتساق التوقيت', implausible_movement:'انتقال غير منطقي',
  overlapping_sites:'تداخل نطاقات العملاء'
};

function trackingDuration(milliseconds) {
  let remaining = Math.floor(milliseconds / 1000);
  const hours = Math.floor(remaining / 3600);
  remaining %= 3600;
  const minutes = Math.floor(remaining / 60);
  const seconds = remaining % 60;
  const digits = new Intl.NumberFormat('ar-EG');
  return [[hours,'س'],[minutes,'د'],[seconds,'ث']].filter(([value]) => value)
    .map(([value, unit]) => digits.format(value) + ' ' + unit).join(' ') || '٠ ث';
}

const trackingTimestamp = new Intl.DateTimeFormat('ar-EG', {
  timeZone:'Africa/Cairo',dateStyle:'short',timeStyle:'medium'
});

function trackingTime(value) {
  return value == null ? '—' : trackingTimestamp.format(new Date(value));
}

function trackingAnalysisView(data, customers) {
  const number = new Intl.NumberFormat('ar-EG');
  const metrics = el('div',{className:'report-metrics'},Object.entries(trackingActivity)
    .map(([key,title]) => el('div',{},el('span',{},title),el('strong',{},trackingDuration(data.activity_ms[key] || 0)))));
  const visits = table(['العميل','الفرع','الوصول','المغادرة','المدة المدعومة','النتيجة'],data.visits.map(visit => [
    customers.get(visit.customer) || 'عميل', visit.site_label, trackingTime(visit.arrival_at),
    trackingTime(visit.departure_at), trackingDuration(visit.duration_ms), trackingVisitStates[visit.status] || visit.status
  ]));
  const counts = Object.entries(data.incidents).map(([key,count]) => [trackingIncidents[key] || key,number.format(count)]);
  const samples = data.incident_examples.map(item => [trackingTime(item.captured_at),trackingIncidents[item.reason] || item.reason]);
  const activity = table(['من','إلى','النشاط'],data.activity.map(item =>
    [trackingTime(item.start_at),trackingTime(item.end_at),trackingActivity[item.state] || item.state]));
  return [
    ...(data.late_data_possible ? [el('p',{},'النتيجة ممكن تتحدّث بعد وصول قراءات محفوظة أوفلاين.')] : []),
    metrics, panel('الزيارات المستخرجة',visits),
    el('details',{},el('summary',{},'فترات الحركة والزيارات'),activity),
    panel('مؤشرات للمراجعة',table(['المؤشر','العدد'],counts),
      ...(samples.length ? [el('details',{},el('summary',{},'أوقات رصد المؤشرات'),table(['الوقت','المؤشر'],samples))] : []))
  ];
}

function trackingRouteProjection(segments) {
  const points = segments.flat();
  const meanLatitude = points.reduce((sum, point) => sum + point.latitude, 0) / points.length;
  const longitudeScale = Math.max(1e-8, Math.cos(meanLatitude * Math.PI / 180));
  let lastLongitude = points[0].longitude;
  return segments.map(segment => segment.map(point => {
    const delta = ((point.longitude - lastLongitude + 180) % 360 + 360) % 360 - 180;
    lastLongitude += delta;
    return {x:lastLongitude * longitudeScale,y:-point.latitude};
  }));
}

function trackingRouteMap(rawSegments) {
  const width = 760, height = 420;
  const paths = trackingRouteProjection(rawSegments);
  const points = paths.flat();
  const canvas = el('canvas',{width,height,className:'tracking-route-canvas'});
  canvas.setAttribute('role','img');
  canvas.setAttribute('aria-label','المسار المسجل. الأخضر أول قراءة والأحمر آخر قراءة. الخطوط منفصلة عند الانقطاع.');
  const ink = canvas.getContext('2d');
  if (!ink) return el('p',{},'عرض المسار غير متاح في المتصفح الحالي.');
  const x = points.map(point => point.x), y = points.map(point => point.y);
  const left = Math.min(...x), right = Math.max(...x), top = Math.min(...y), bottom = Math.max(...y);
  const center = {x:(left + right) / 2,y:(top + bottom) / 2};
  const scale = Math.min((width - 88) / Math.max(right - left,0.00015),
    (height - 88) / Math.max(bottom - top,0.00015));
  let zoom = 1, offsetX = 0, offsetY = 0;

  function draw() {
    const px = point => width / 2 + (point.x - center.x) * scale * zoom + offsetX;
    const py = point => height / 2 + (point.y - center.y) * scale * zoom + offsetY;
    function dot(point, color, size) {
      ink.fillStyle = color;
      ink.beginPath();
      ink.arc(px(point),py(point),size,0,Math.PI * 2);
      ink.fill();
    }
    ink.fillStyle = '#f2f7fb';
    ink.fillRect(0,0,width,height);
    ink.strokeStyle = '#d8e4ec';
    ink.lineWidth = 1;
    ink.beginPath();
    for (let line = 20; line < width; line += 36) {
      ink.moveTo(line,0);
      ink.lineTo(line,height);
    }
    for (let line = 20; line < height; line += 36) {
      ink.moveTo(0,line);
      ink.lineTo(width,line);
    }
    ink.stroke();
    ink.strokeStyle = '#075985';
    ink.lineWidth = 3;
    ink.lineJoin = 'round';
    for (const segment of paths) {
      if (segment.length === 1) {
        dot(segment[0],'#075985',2.5);
      } else {
        ink.beginPath();
        ink.moveTo(px(segment[0]),py(segment[0]));
        for (const point of segment.slice(1)) ink.lineTo(px(point),py(point));
        ink.stroke();
      }
    }
    const first = points[0], last = points.at(-1);
    dot(first,'#047857',6.5);
    if (points.length > 1) dot(last,'#b91c1c',4.5);
    ink.fillStyle = '#24354b';
    ink.font = 'bold 16px sans-serif';
    ink.textAlign = 'left';
    ink.fillText('↑ N',17,29);
  }

  function button(title, change) {
    return el('button',{type:'button',className:'secondary',onclick:() => {
      change();
      draw();
    }},title);
  }
  draw();
  return el('div',{},
    canvas,
    el('div',{className:'toolbar'},
      button('تكبير',() => { zoom = Math.min(16,zoom * 1.5); }),
      button('تصغير',() => { zoom = Math.max(0.5,zoom / 1.5); }),
      button('أعلى',() => { offsetY += 45; }),button('أسفل',() => { offsetY -= 45; }),
      button('يمين',() => { offsetX -= 45; }),button('يسار',() => { offsetX += 45; }),
      button('عرض المسار بالكامل',() => { zoom = 1; offsetX = offsetY = 0; })));
}

function trackingRoutePanel(endpoint) {
  const result = el('div');
  const message = el('p',{hidden:true});
  message.setAttribute('role','status');
  let loaded = false;
  let request = 0;
  const refresh = el('button',{type:'button',className:'secondary',onclick:load},'تحديث المسار');
  const details = el('details',{},el('summary',{},'عرض المسار المسجل'),refresh,message,result);

  async function load() {
    const ticket = ++request;
    refresh.disabled = true;
    message.hidden = false;
    message.textContent = 'جارٍ تحميل المسار…';
    try {
      const data = await api(endpoint);
      if (ticket !== request || !result.isConnected) return;
      loaded = true;
      message.textContent = 'آخر تحديث ' + trackingTime(data.as_of);
      if (!data.segments.length) {
        result.replaceChildren(el('p',{className:'empty'},'مفيش قراءات موقع كفاية لعرض المسار.'));
        return;
      }
      const first = data.segments[0][0], last = data.segments.at(-1).at(-1);
      const counts = new Intl.NumberFormat('ar-EG');
      result.replaceChildren(
        el('p',{},'عرض جغرافي للمسار المسجل بدون خلفية شوارع. الفواصل بين الخطوط تعني انقطاع الأدلة.'),
        trackingRouteMap(data.segments),
        el('p',{},'أول قراءة ' + trackingTime(first.captured_at) + ' · آخر قراءة ' + trackingTime(last.captured_at)),
        el('p',{},'مقاطع المسار ' + counts.format(data.source_segments)
          + ' · القراءات المعروضة ' + counts.format(data.displayed_points) + ' من ' + counts.format(data.source_points)),
        ...(data.segments.length < data.source_segments ? [el('p',{},'تم اختصار عدد المقاطع بسبب حجم الجلسة.')] : []));
    } catch (error) {
      if (ticket === request && result.isConnected) message.textContent = errorMessage(error);
    } finally {
      if (ticket === request) refresh.disabled = false;
    }
  }

  details.ontoggle = () => {
    if (details.open && !loaded && !refresh.disabled) load();
  };
  return details;
}

function trackingDashboard(path, members, customers) {
  const enhanced=typeof operatingPreview!=='undefined'&&operatingPreview;
  const endpoint = path + '/location/sessions';
  const today = cairoDate.format(new Date());
  const names = new Map(customers.map(item => [item.id,item.name]));
  const choices = [['','كل المناديب'],...members.filter(member => member.role === 'rep')
    .map(member => [member.id,member.email])];
  let filters = {from:today,to:today,rep:'',state:''};
  let listingRequest = 0;
  let analysisRequest = 0;
  let loaded = false;
  const listing = el('div');
  const analysis = el('div',{tabIndex:-1});
  const message = el('p',{hidden:true});
  message.setAttribute('role','status');

  async function openAnalysis(item) {
    const ticket = ++analysisRequest;
    analysis.replaceChildren(enhanced?madarSkeleton('جارٍ تحميل تحليل الجلسة…'):el('p',{},'جارٍ تحميل التحليل…'));
    try {
      const data = await api(endpoint + '/' + item.id + '/analysis');
      if (ticket !== analysisRequest || !analysis.isConnected) return;
      const routePanel=trackingRoutePanel(endpoint + '/' + item.id + '/route');
      analysis.replaceChildren(panel('تحليل جلسة العمل',
        el('p',{},el('bdi',{},item.rep_email),' · ',trackingTime(item.started_at)),
        el('p',{},'آخر التقاط: '+trackingTime(item.last_event_at)+' · '+(trackingFixStates[item.fix_state]||item.fix_state)),
        routePanel, ...trackingAnalysisView(data,names)));
      if(enhanced)routePanel.open=true;
      analysis.focus();
    } catch (error) {
      if (ticket === analysisRequest && analysis.isConnected) {
        analysis.replaceChildren(el('p',{className:'error'},errorMessage(error)));
      }
    }
  }

  async function load(page = 1) {
    const ticket = ++listingRequest;
    ++analysisRequest;
    analysis.replaceChildren();
    listing.replaceChildren(...(enhanced?[madarSkeleton('جارٍ قراءة جلسات العمل…','rows')]:[]));
    message.hidden = false;
    message.textContent = 'جارٍ تحميل الجلسات…';
    try {
      const query = new URLSearchParams({...filters,page:String(page)});
      const data = await api(endpoint + '?' + query);
      if (ticket !== listingRequest || !listing.isConnected) return;
      loaded = true;
      message.textContent = 'آخر تحديث للقائمة ' + trackingTime(data.as_of);
      const records = data.items.map(item => [
        el('bdi',{},item.rep_email),trackingTime(item.started_at),trackingTime(item.ended_at),
        item.active ? 'مفتوحة' : 'منتهية',trackingFixStates[item.fix_state] || item.fix_state,
        trackingTime(item.last_event_at),trackingTime(item.last_event_received_at),
        el('button',{type:'button',className:'secondary',onclick:() => openAnalysis(item)},'عرض التحليل')
      ]);
      const pages = el('div',{className:'toolbar'},
        el('button',{type:'button',className:'secondary',disabled:data.page <= 1,onclick:() => load(data.page - 1)},'السابق'),
        el('span',{},'صفحة ' + new Intl.NumberFormat('ar-EG').format(data.page)),
        el('button',{type:'button',className:'secondary',disabled:!data.has_next,onclick:() => load(data.page + 1)},'التالي'));
      const summary=el('div',{className:'madar-tracking-kpis'},
        ...[['الجلسات بالصفحة',data.items.length],['جلسات مفتوحة',data.items.filter(i=>i.active).length],
           ['قراءة حديثة',data.items.filter(i=>i.active&&i.fix_state==='recent').length],
           ['تحتاج مراجعة',data.items.filter(i=>i.active&&['stale','interrupted','low_confidence','waiting'].includes(i.fix_state)).length]]
        .map(([title,value])=>el('div',{className:'madar-tracking-metric'},el('small',{},title),el('strong',{},String(value)))));
      listing.replaceChildren(...(enhanced?[summary,el('p',{className:'stock-hint'},'العدد للصفحة المعروضة؛ اختر جلسة لقراءة المسار الجغرافي المسجل.' )]:[]),
        (typeof stockResponsiveTable==='function'?stockResponsiveTable:table)(['المندوب','بدأت','انتهت','الجلسة','حالة التتبع','آخر التقاط','استلام آخر حدث','الإجراء'],records),
        ...(records.length || data.page > 1 ? [pages] : []));
    } catch (error) {
      if (ticket === listingRequest && listing.isConnected){message.textContent=errorMessage(error);if(enhanced)listing.replaceChildren(el('button',{type:'button',className:'secondary',onclick:()=>load(page)},'إعادة المحاولة'));}
    }
  }

  const filter = form([
    label('من تاريخ',input('from','date',{value:today})),
    label('إلى تاريخ',input('to','date',{value:today})),
    label('المندوب',select('rep',choices)),
    label('حالة الجلسة',select('state',[['','كل الحالات'],['active','مفتوحة'],['closed','منتهية']]))
  ],'عرض الجلسات',async values => {
    filters = values;
    await load();
  });
  filter.className = 'report-filters';
  const details = el('details',enhanced?{className:'madar-tracking-dashboard'}:{},
    el('summary',{},enhanced?el('h2',{},'مركز التتبع الميداني'):'متابعة الجلسات الميدانية'),
    ...(enhanced?[el('p',{className:'stock-hint'},'جلسات العمل المسجلة؛ لا يُعد الموقع القديم موقعًا لحظيًا. عرض المسار الجغرافي دون إرسال بيانات إلى مزود خرائط خارجي.')]:[]),filter,message,listing,analysis);
  if(enhanced)details.luxeActivate=()=>{details.open=true;};
  details.ontoggle = () => {
    if (details.open && !loaded) load();
  };
  return details;
}

// Manual visit counts and GPS-derived observations are intentionally separate.
function fieldProgress(data, reps) {
  const rows = new Map(reps.map(rep=>[rep.id,{id:rep.id,email:rep.email,planned:0,completed:0,actual:0,located:0,unplanned:0,review:0}]));
  const row = (id,email) => {if(!rows.has(id))rows.set(id,{id,email,planned:0,completed:0,actual:0,located:0,unplanned:0,review:0});return rows.get(id);};
  for(const plan of data.plans){const r=row(plan.rep,plan.email);if(plan.status==='approved'){r.planned+=plan.items.length;r.completed+=plan.completed;}if(plan.status==='submitted')r.review++;}
  for(const visit of data.visits){const r=row(visit.rep,visit.email);r.actual++;if(visit.location_distance!=null)r.located++;if(!visit.plan_item)r.unplanned++;}
  const days=Array.from({length:7},(_,i)=>{const day=new Date(data.week+'T12:00:00Z');day.setUTCDate(day.getUTCDate()+i);return {date:day.toISOString().slice(0,10),planned:0,completed:0,actual:0};});
  const byDay=new Map(days.map(d=>[d.date,d]));
  for(const plan of data.plans.filter(p=>p.status==='approved'))for(const item of plan.items){const d=byDay.get(item.visit_date);if(d){d.planned++;if(item.visit_id)d.completed++;}}
  for(const visit of data.visits){const d=byDay.get(visit.visit_date);if(d)d.actual++;}
  for(const r of rows.values())r.target=data.targets?.find(t=>t.id===r.id)?.target??data.target;
  return {rows:[...rows.values()],days,target:[...rows.values()].reduce((n,r)=>n+r.target,0),actual:data.visits.length,planned:[...rows.values()].reduce((n,r)=>n+r.planned,0),completed:[...rows.values()].reduce((n,r)=>n+r.completed,0)};
}
const fieldTabs = new Map();
const performanceWeeks=new Map(), teamPeriods=new Map();
function performancePanel(path,role,members,refresh,allowWrite=role==='owner'){
  const result=el('div',{}), choose=input('week','date',{value:performanceWeeks.get(path)||cairoDate.format(new Date())});
  const labels={visits:'الزيارات',sales:'صافي المبيعات',collections:'التحصيلات',customers:'عملاء تم اكتسابهم'};
  let requestNumber=0;
  const digits=new Intl.NumberFormat(document.documentElement.lang==='ar'?'ar-EG':'en-US');
  const fmt=(k,v)=>k==='sales'||k==='collections'?formatPiastres(v):digits.format(v);
  function render(data){
    const editable=allowWrite&&data.end>=data.today;
    const reps=data.reps;
    const total=(key,group)=>reps.reduce((s,r)=>s+r[group][key],0);
    const metrics=el('div',{className:'stock-metrics'},...Object.keys(labels).map(k=>stockMetric(labels[k],fmt(k,total(k,'actual')),total(k,'targets')?'مستهدف '+fmt(k,total(k,'targets')):'بدون مستهدف')));
    const cards=el('div',{className:'performance-grid'},...reps.map(r=>{
      const lines=Object.keys(labels).map(k=>{const target=r.targets[k],actual=r.actual[k],pct=target?Math.round(actual/target*100):null;return el('div',{className:'performance-line'},el('div',{className:'performance-line-head'},el('span',{},labels[k]),el('strong',{},fmt(k,actual)+(target?' / '+fmt(k,target):''))),el('div',{className:'performance-track'},el('span',{style:'width:'+Math.max(0,Math.min(100,pct||0))+'%'})),el('small',{},pct===null?'بدون مستهدف':pct+'%'));});
      return el('article',{className:'performance-card'},el('h3',{},r.email),el('small',{},r.override_policy?'سياسة خاصة بالمندوب':'سياسة الشركة'),...lines,el('div',{className:'performance-pay'},stockMetric('عمولة تقديرية',formatPiastres(r.commission),(r.policy.commission_bps/100)+'% من التحصيل'),stockMetric('حافز المستهدف',formatPiastres(r.bonus),r.qualifies?'المستهدفات محققة':'غير مستحق وفق المؤشرات الحالية')),el('strong',{},'إجمالي تقديري: '+formatPiastres(r.total)));
    }));
    let config='';
    if(editable){
      const scope=select('rep',[['','افتراضي الشركة'],...reps.map(r=>[r.id,r.email])]);
      const inherit=el('input',{type:'checkbox',name:'inherit'});
      const controls={sales:amount('sales','0'),collections:amount('collections','0'),customers:input('customers','number',{min:0,max:10000,step:1}),commission_bps:input('commission','number',{min:0,max:100,step:.01}),bonus:amount('bonus','0')};
      function enable(){for(const c of Object.values(controls))c.disabled=inherit.checked;}
      function sync(){const r=reps.find(r=>r.id===scope.value),p=r?.policy||data.default_policy;inherit.disabled=!scope.value;inherit.checked=!!scope.value&&!r?.override_policy;for(const k of Object.keys(controls))controls[k].value=k==='customers'?p[k]:k==='commission_bps'?p[k]/100:(p[k]/100).toFixed(2);enable();}
      scope.onchange=sync;inherit.onchange=enable;sync();
      config=el('details',{className:'stock-action-box'},el('summary',{},'تخصيص المستهدفات والحوافز'),el('p',{className:'stock-hint'},'يسري من الأسبوع المحدد. صفر يعطل المستهدف. الحافز الثابت عند تحقيق كل المستهدفات المفعلة بما فيها الزيارات.'),form([label('النطاق',scope),label('استخدام سياسة الشركة',inherit),label('مستهدف المبيعات أسبوعياً (ج.م)',controls.sales),label('مستهدف التحصيل أسبوعياً (ج.م)',controls.collections),label('عملاء جدد أسبوعياً',controls.customers),label('عمولة التحصيل %',controls.commission_bps),label('حافز تحقيق المستهدف (ج.م)',controls.bonus)],'حفظ سياسة الأداء',f=>{performanceWeeks.set(path,data.week);return refresh('/field-performance-policy',{week:data.week,rep:f.rep||null,policy:f.inherit?null:{sales:cents(f.sales),collections:cents(f.collections),customers:Number(f.customers),commission_bps:Math.round(Number(f.commission)*100),bonus:cents(f.bonus)}},'تم حفظ سياسة الأداء.',true);}));
    }
    const regions=panel('المناطق وتوزيع المسؤولية',el('p',{className:'stock-hint'},'مناطق مسماة وليست حدوداً على الخريطة. العدد يطابق اسم المنطقة في سجل العملاء المحتملين؛ التوزيع لا يغير ملكية العملاء تلقائياً.'),...(allowWrite?[el('details',{className:'stock-action-box'},el('summary',{},'تعيين منطقة لمندوب'),form([label('اسم المنطقة',input('name','text',{maxLength:100})),label('المندوب المسؤول',select('rep',[['','غير موزع'],...reps.map(r=>[r.id,r.email])]))],'حفظ المنطقة',f=>{performanceWeeks.set(path,data.week);return refresh('/field-territories',{name:f.name,rep:f.rep||null},'تم حفظ المنطقة.',true);}))]:[]),stockResponsiveTable(['المنطقة','المسؤول','العملاء المحتملون'],data.territories.map(t=>[t.name,t.email||'غير موزع',t.prospects]),'توزيع المناطق'));
    result.replaceChildren(el('div',{className:'field-period'},el('strong',{},data.week+' — '+data.end),el('small',{},'تقديرات للمراجعة وليست مستحقات مالية معتمدة')),metrics,config,el('p',{className:'stock-hint'},'المبيعات الصافية تنسب لمن أنشأ الطلب وتخصم المرتجعات في تاريخ ترحيلها. التحصيل ينسب لمن سجل الإيصال. الزيارات المسجلة لا تشمل GPS التلقائي.'),cards,regions);
  }
  async function load(week){const ticket=++requestNumber;const data=await api(path+'/field-performance?'+new URLSearchParams({week}));if(ticket===requestNumber&&result.isConnected)render(data);}
  queueMicrotask(()=>load(choose.value).catch(e=>{result.replaceChildren(el('p',{className:'error'},errorMessage(e)));}));
  return panel('الأداء والمستهدفات',form([label('الأسبوع',choose)],'عرض الأداء',f=>{performanceWeeks.set(path,f.week);return load(f.week);}),result);
}

// Candidate 08: same API contracts, separate presentation for field management.
function luxePerformanceWorkspace(path,company,refresh){
  const role=company.role, canWrite=role==='owner'&&(company.access_config?.write==null||company.access_config.write.includes('field'));
  const output=el('div',{className:'luxe-team-results'}), date=input('week','date',{value:performanceWeeks.get(path)||cairoDate.format(new Date())});
  const employee=luxeEntityWorkspace(path,'employee','users'), territory=luxeEntityWorkspace(path,'territory','pin');
  const labels={visits:'الزيارات المسجلة',sales:'صافي المبيعات',collections:'التحصيلات',customers:'عملاء مكتسبون'};
  const fmt=(k,v)=>['sales','collections'].includes(k)?formatPiastres(v):new Intl.NumberFormat('en-US').format(v);
  const stages={new:'جديد',contacted:'تم التواصل',qualified:'مؤهل',visited:'تمت الزيارة',negotiating:'قيد التفاوض',ready:'جاهز للتعاقد',lost:'غير مستمر',converted:'تم التحويل',acquired:'تم الاكتساب التجاري'};
  let snapshot=null,serial=0;
  const period=select('period',[['week','أسبوعي'],['day','يومي'],['month','شهري']],teamPeriods.get(path)||'week');
  const state=select('achievement',[['','كل حالات المستهدف'],['done','حقق كل المستهدفات'],['pending','لم يحقق المستهدفات'],['none','بدون مستهدف']]);
  const search=input('q','search',{required:false,placeholder:'بحث بالمندوب أو المنطقة'});
  const sort=select('sort',[['visits','الزيارات'],['sales','المبيعات'],['collections','التحصيلات'],['customers','العملاء الجدد']]);
  const teamNames=new Map(company.teams.items.map(t=>[t.id,t.name]));
  const assignment=new Map(company.teams.members.map(t=>[t.rep,t.team]));
  const teamFilter=select('team',[['','كل الفرق'],['none','بدون فريق'],...teamNames]);
  const hasTeams=role==='owner'&&teamNames.size>0;
  const active=r=>Object.values(r.targets).some(v=>v>0);
  const achievement=r=>!active(r)?'none':r.qualifies?'done':'pending';
  const currentCustomers=r=>company.customers.filter(c=>c.rep===r.id);
  const currentStock=r=>company.stock_custody.positions.filter(p=>p.rep===r.id&&p.stock>0);
  const cash=r=>company.treasury.balances.find(b=>b.rep===r.id);
  const productNames=new Map(company.products.map(p=>[p.id,p.name]));
  function matches(r){return (!hasTeams||!teamFilter.value||(assignment.get(r.id)||'none')===teamFilter.value)&&(!state.value||achievement(r)===state.value)&&[r.email,teamNames.get(assignment.get(r.id))||'',...snapshot.territories.filter(t=>t.rep===r.id).map(t=>t.name)].some(v=>v.toLowerCase().includes(search.value.trim().toLowerCase()));}
  function actionForm(area,controls,title,suffix,make,notice){
    area.append(form(controls,title,async fields=>{performanceWeeks.set(path,date.value);await refresh(suffix,make(fields),notice,true);}));
  }
  function lines(r){return el('div',{className:'luxe-target-lines'},...Object.keys(labels).map(k=>{
    const v=r.actual[k],t=r.targets[k],pct=t?Math.round(v/t*100):null;
    return el('div',{className:'performance-line'},el('div',{className:'performance-line-head'},el('span',{},labels[k]),el('strong',{},el('bdi',{dir:'ltr'},fmt(k,v)+(t?' / '+fmt(k,t):'')))),el('div',{className:'performance-track'},el('span',{style:'width:'+Math.max(0,Math.min(100,pct||0))+'%'})),el('small',{},pct===null?'بدون مستهدف':pct+'% من المستهدف'));
  }));}
  function facts(rows){return el('dl',{className:'luxe-entity-facts'},rows.flatMap(([a,b])=>[el('dt',{},a),el('dd',{},b)]));}
  async function loadScoped(area,endpoint,render){area.replaceChildren(el('p',{},'جارٍ التحميل…'));try{const d=await api(path+endpoint);if(area.isConnected)area.replaceChildren(render(d));}catch(e){if(area.isConnected)area.replaceChildren(el('p',{className:'error'},errorMessage(e)));}}
  function visitView(area,r){return loadScoped(area,'/fieldwork?'+new URLSearchParams({week:snapshot.week}),d=>{
    const plans=d.plans.filter(p=>p.rep===r.id),visits=d.visits.filter(v=>v.rep===r.id);
    return el('div',{},el('h3',{},'خطة الأسبوع والزيارات المسجلة'),el('p',{className:'stock-hint'},'الزيارات اليدوية لا تعني حضوراً تلقائياً مؤكداً بواسطة GPS.'),...plans.map(p=>panel('خطة · '+({approved:'معتمدة',submitted:'بانتظار الاعتماد',draft:'مسودة',rejected:'مرفوضة'}[p.status]||p.status),stockResponsiveTable(['العميل','الموعد','الحالة'],p.items.map(i=>[i.customer,i.visit_date,i.visit_id?'تمت':'لم تسجل']),'خطة المندوب'))),stockResponsiveTable(['العميل','التاريخ','الموقع','الملاحظات'],visits.map(v=>[v.customer,v.visit_date,v.location_distance==null?'لا توجد مطابقة':Math.round(v.location_distance)+' متر',v.notes||'—']),'زيارات المندوب'));
  });}
  function prospectView(area,predicate){return loadScoped(area,'/field-prospects',d=>stockResponsiveTable(['العميل المحتمل','المنطقة','المرحلة'],d.prospects.filter(predicate).map(p=>[p.name,p.region,stages[p.status]||p.status]),'العملاء المحتملون'));}
  function routeView(area,r){
    const list=el('div'),detail=el('div');let request=0;
    async function load(page=1){const n=++request;list.replaceChildren(el('p',{},'جارٍ تحميل الجلسات…'));detail.replaceChildren();try{const d=await api(path+'/location/sessions?'+new URLSearchParams({from:snapshot.week,to:snapshot.end,rep:r.id,page:String(page)}));if(n!==request||!list.isConnected)return;list.replaceChildren(stockResponsiveTable(['بداية الجلسة','الحالة','آخر قراءة','المسار'],d.items.map(i=>[trackingTime(i.started_at),trackingFixStates[i.fix_state]||i.fix_state,trackingTime(i.last_event_at),el('button',{type:'button',className:'secondary',onclick:()=>{const view=trackingRoutePanel(path+'/location/sessions/'+i.id+'/route');detail.replaceChildren(view);view.open=true;}},'فتح المسار')]),'جلسات المندوب'),el('div',{className:'toolbar'},el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>load(page-1)},'السابق'),el('button',{type:'button',className:'secondary',disabled:!d.has_next,onclick:()=>load(page+1)},'التالي')));}catch(e){if(n===request&&list.isConnected)list.replaceChildren(el('p',{className:'error'},errorMessage(e)));}}
    area.append(el('h3',{},'مسارات GPS المسجلة'),el('p',{className:'stock-hint'},'مسارات من قراءات محفوظة وليست خريطة شوارع أو خطة ملاحة.'),list,detail);load();
  }
  function openRep(id,view='overview'){
    const r=snapshot?.reps.find(x=>x.id===id);if(!r)return;
    const editable=canWrite&&snapshot.end>=snapshot.today;
    const views=[['overview','الأداء','chart',a=>a.append(el('h3',{},'نتائج الفترة المختارة'),el('p',{className:'stock-hint'},snapshot.period_from+' — '+snapshot.period_to),el('div',{className:'luxe-team-metrics'},...Object.keys(labels).map(k=>stockMetric(labels[k],fmt(k,r.period_actual[k])))),el('h3',{},'تحقيق المستهدفات'),el('p',{className:'stock-hint'},'أسبوع '+snapshot.week+' — '+snapshot.end),lines(r),facts([['عمولة تقديرية',formatPiastres(r.commission)],['حافز تقديري',formatPiastres(r.bonus)],['الإجمالي التقديري',formatPiastres(r.total)],...(role==='owner'?[['الفريق',teamNames.get(assignment.get(r.id))||'غير موزع']]:[])]),el('p',{className:'stock-hint'},'الأرقام تقديرية وليست مستحقات مالية معتمدة. المبيعات صافية من المرتجعات والتحصيل ينسب لمسجل الإيصال.'))],['visits','الزيارات','calendar',a=>visitView(a,r)],['growth','فرص النمو','users',a=>prospectView(a,p=>p.rep===r.id)],['territories','المناطق','pin',a=>a.append(stockResponsiveTable(['المنطقة','العملاء المحتملون'],snapshot.territories.filter(t=>t.rep===r.id).map(t=>[t.name,t.prospects]),'مناطق المندوب'))]];
    views.push(['customers','العملاء','users',a=>a.append(el('h3',{},'العملاء المعينون حالياً · '+currentCustomers(r).length),stockResponsiveTable(['العميل','فئة السعر'],currentCustomers(r).map(c=>[c.name,c.price_tier==='wholesale'?'جملة':c.price_tier==='retail'?'قطاعي':'قياسي']),'عملاء المندوب'))]);
    views.push(['custody','العهد','wallet',a=>{const b=cash(r),p=currentStock(r);a.append(el('h3',{},'العهد الحالية'),el('p',{className:'stock-hint'},'لقطة حالية وليست رصيداً تاريخياً للفترة المختارة.'),facts([['العهدة النقدية',b?formatPiastres(b.custody):'—'],['مبالغ قيد المراجعة',b?formatPiastres(b.pending):'—'],['أصناف في العهدة',String(p.length)]]),stockResponsiveTable(['الصنف','الرصيد','المحجوز','المتاح'],p.map(i=>[productNames.get(i.product)||i.product,i.stock,i.reserved,i.stock-i.reserved]),'عهدة المندوب'));}]);
    if(role==='owner')views.push(['routes','خطوط السير','pin',a=>routeView(a,r)]);
    if(editable){views.push(['targets','المستهدفات','target',a=>{
      a.append(el('h3',{},'مستهدف الزيارات الأسبوعي'));
      actionForm(a,[label('عدد الزيارات أسبوعياً',input('target','number',{min:0,max:10000,step:1,value:r.target,required:true})),label('استخدام مستهدف الشركة',el('input',{type:'checkbox',name:'inherit',checked:r.override==null}))],'حفظ مستهدف الزيارات','/field-targets',f=>({week:snapshot.week,rep:r.id,target:f.inherit?null:Number(f.target)}),'تم حفظ مستهدف الزيارات.');
      a.append(el('h3',{},'مستهدفات المبيعات والتحصيل والحوافز'),el('p',{className:'stock-hint'},'صفر يعطّل المستهدف. يسري من الأسبوع المختار، ولا يغير الأسابيع السابقة.'));
      actionForm(a,[label('مبيعات أسبوعياً (ج.م)',amount('sales',(r.policy.sales/100).toFixed(2))),label('تحصيل أسبوعياً (ج.م)',amount('collections',(r.policy.collections/100).toFixed(2))),label('عملاء جدد أسبوعياً',input('customers','number',{min:0,max:10000,step:1,value:r.policy.customers})),label('عمولة التحصيل %',input('commission','number',{min:0,max:100,step:.01,value:r.policy.commission_bps/100})),label('حافز المستهدف (ج.م)',amount('bonus',(r.policy.bonus/100).toFixed(2))),label('استخدام سياسة الشركة',el('input',{type:'checkbox',name:'inherit',checked:!r.override_policy}))],'حفظ سياسة الأداء','/field-performance-policy',f=>({week:snapshot.week,rep:r.id,policy:f.inherit?null:{sales:cents(f.sales),collections:cents(f.collections),customers:Number(f.customers),commission_bps:Math.round(Number(f.commission)*100),bonus:cents(f.bonus)}}),'تم حفظ سياسة الأداء.');
    }]);}
    employee.open({id:r.id,name:r.email},[['صافي المبيعات',fmt('sales',r.period_actual.sales)],['الزيارات',String(r.period_actual.visits)],['التحصيل',fmt('collections',r.period_actual.collections)]],views,view);
  }
  function openTerritory(id,view='overview'){
    const t=snapshot?.territories.find(x=>x.id===id);if(!t)return;
    const views=[['overview','المنطقة','pin',a=>a.append(facts([['المسؤول',t.email||'غير موزع'],['العملاء المحتملون',String(t.prospects)]]),el('p',{className:'stock-hint'},'منطقة مسماة وليست حدوداً جغرافية. تغيير المسؤول لا يعيد تعيين العملاء أو العملاء المحتملين.'))],['prospects','فرص النمو','users',a=>prospectView(a,p=>p.region.toLowerCase()===t.name.toLowerCase())]];
    if(canWrite)views.push(['assign','تعيين المسؤول','settings',a=>actionForm(a,[label('المندوب المسؤول',select('rep',[['','غير موزع'],...snapshot.reps.map(r=>[r.id,r.email])],t.rep||''))],'حفظ مسؤول المنطقة','/field-territories',f=>({name:t.name,rep:f.rep||null}),'تم حفظ مسؤول المنطقة.')]);
    territory.open(t,[['العملاء المحتملون',String(t.prospects)],['المسؤول',t.email||'غير موزع']],views,view);
  }
  function draw(){if(!snapshot)return;const d=snapshot,rs=d.reps.filter(matches).sort((a,b)=>b.period_actual[sort.value]-a.period_actual[sort.value]||a.email.localeCompare(b.email));const total=k=>rs.reduce((n,r)=>n+r.period_actual[k],0);
    const metrics=el('div',{className:'luxe-team-metrics'},Object.keys(labels).map(k=>stockMetric(labels[k],fmt(k,total(k)),'الفترة المختارة')));
    const summary=el('div',{className:'team39-summary'},stockMetric('المناديب',rs.length),stockMetric('حققوا المستهدف الأسبوعي',rs.filter(r=>r.qualifies).length),stockMetric('العمولة والحافز الأسبوعي · تقديري',formatPiastres(rs.reduce((n,r)=>n+r.total,0))),stockMetric('العملاء المعينون حالياً',rs.reduce((n,r)=>n+currentCustomers(r).length,0)));
    const ranking=el('div',{className:'luxe-team-ranking'},el('h3',{},'مقارنة أداء الفريق · '+labels[sort.value]),stockResponsiveTable(['المندوب','صافي المبيعات','التحصيل','الزيارات','الاكتساب','المستهدف الأسبوعي','الإجراء'],rs.map(r=>[el('button',{type:'button',className:'secondary luxe-team-row team39-person',onclick:()=>openRep(r.id)},el('bdi',{},r.email)),fmt('sales',r.period_actual.sales),fmt('collections',r.period_actual.collections),fmt('visits',r.period_actual.visits),fmt('customers',r.period_actual.customers),el('div',{className:'team39-achievement'},el('strong',{},achievement(r)==='done'?'محقق':achievement(r)==='none'?'بدون مستهدف':'غير محقق'),el('small',{},r.targets[sort.value]?labels[sort.value]+' '+Math.round(r.actual[sort.value]/r.targets[sort.value]*100)+'%':'بدون مستهدف للمؤشر')),el('div',{className:'team39-actions'},el('button',{type:'button',className:'secondary',onclick:()=>openRep(r.id)},'ملف المندوب'),...(canWrite&&d.end>=d.today?[el('button',{type:'button',className:'secondary',onclick:()=>openRep(r.id,'targets')},'المستهدفات')]:[]))]),'مقارنة المناديب'),...(!rs.length?[el('p',{className:'empty'},'لا توجد نتائج.')]:[]));
    const regions=el('div',{className:'luxe-team-ranking'},el('h3',{},'المناطق والمسؤولية'),...d.territories.filter(t=>[t.name,t.email||''].some(x=>x.toLowerCase().includes(search.value.trim().toLowerCase()))).map(t=>el('button',{type:'button',className:'secondary luxe-team-row',onclick:()=>openTerritory(t.id)},el('span',{className:'luxe-team-person'},uiIcon('pin'),el('span',{},el('strong',{},t.name),el('small',{},t.email||'غير موزع'))),el('span',{},t.prospects+' محتمل'),uiIcon('arrow'))),...(!d.territories.length?[el('p',{className:'empty'},'لا توجد مناطق مسجلة.')]:[]));
    output.replaceChildren(el('div',{className:'field-period'},el('strong',{},d.period_from+' — '+d.period_to),el('small',{},'نتائج الفترة · المستهدفات والحوافز تخص أسبوع '+d.week+' — '+d.end)),metrics,summary,ranking,regions);
  }
  async function load(week){const n=++serial;try{const d=await api(path+'/field-performance?'+new URLSearchParams({week,period:period.value}));if(n!==serial||!output.isConnected)return;snapshot=d;draw();const e=employee.previous(),t=territory.previous();if(e&&snapshot.reps.some(r=>r.id===e.id))openRep(e.id,e.view);else if(t&&snapshot.territories.some(r=>r.id===t.id))openTerritory(t.id,t.view);}catch(e){if(n===serial&&output.isConnected)output.replaceChildren(el('p',{className:'error'},errorMessage(e)));}}
  search.oninput=draw;sort.onchange=draw;teamFilter.onchange=draw;state.onchange=draw;period.onchange=()=>{teamPeriods.set(path,period.value);performanceWeeks.set(path,date.value);return load(date.value);};
  const section=panel('مركز إدارة الفريق',el('div',{className:'luxe-team-filters'},form([label('التاريخ المرجعي',date)],'عرض الأداء',f=>{performanceWeeks.set(path,f.week);return load(f.week);}),label('الفترة',period),label('بحث',search),label('الترتيب حسب',sort),label('حالة المستهدف الأسبوعي',state),...(hasTeams?[label('الفريق',teamFilter)]:[])),output,el('details',{className:'luxe-team-advanced'},el('summary',{},'الإعدادات العامة والتقارير التفصيلية'),performancePanel(path,role,company.members,refresh,canWrite)),employee.dialog,territory.dialog);
  section.classList.add('team39-center');
  section.openRep=async id=>{if(!snapshot)await load(date.value);if(territory.dialog.open)territory.dialog.close();openRep(id);};
  queueMicrotask(()=>load(date.value));return section;
}
function luxeFieldCenter(path,data,refresh,actions){
  const role=data.role, canWrite=role==='owner'&&luxeActionAllowed(data.access_config,'field');
  const territory=luxeEntityWorkspace(path+'::field-center','territory','pin');
  const date=input('week','date',{value:fieldWeeks.get(path)||cairoDate.format(new Date())});
  const rep=select('rep',[['','كل المناديب'],...data.members.filter(m=>m.role==='rep').map(m=>[m.id,m.email]),...(role==='rep'?[]:[['none','غير معين']])]);
  const region=select('territory',[['','كل المناطق'],['none','غير مطابق لمنطقة']]);
  const search=input('field_query','search',{required:false,placeholder:'اسم العميل أو المنطقة'});
  const statusFilter=select('visit_state',[['','كل الزيارات'],['due','مستحقة اليوم'],['late','متأخرة'],['done','منفذة'],['future','قادمة'],['review','غير معتمدة']]);
  const output=el('div',{className:'field40-content'}),notice=el('p',{className:'stock-hint',role:'status'}),route=el('div',{className:'field40-route'});
  let snapshot,serial=0,loading=false,tab='plans';
  const emails=new Map(data.members.map(m=>[m.id,m.email]));
  const who=id=>emails.get(id)||'غير معين';
  const names=new Map();
  const matchesRep=id=>!rep.value||(rep.value==='none'?!id:id===rep.value);
  const stateOf=(i,d)=>i.visit_id?'done':i.status!=='approved'?'review':i.visit_date<d.today?'late':i.visit_date===d.today?'due':'future';
  const stateText={done:'منفذة',review:'غير معتمدة',late:'متأخرة',due:'مستحقة اليوم',future:'قادمة'};
  const buttons=new Map();
  const tabs=el('div',{className:'stock-tabs field40-tabs'});
  for(const [key,title] of [['plans','خطة الزيارات'],['visits','الزيارات المسجلة'],['customers','توزيع العملاء'],['territories','المناطق']]){
    const b=el('button',{type:'button',className:'secondary',onclick:()=>{tab=key;draw();}},title);buttons.set(key,b);tabs.append(b);
  }
  const section=panel('مركز العمل الميداني',el('div',{className:'field40-filters'},label('الأسبوع المرجعي',date),...(role==='rep'?[]:[label('المندوب',rep)]),label('المنطقة',region),label('بحث',search),el('button',{type:'button',className:'secondary',onclick:()=>load()},'تحديث الآن')),notice,output,route,territory.dialog);
  section.classList.add('field40-center');
  function map(points){
    if(!points.length)return el('p',{className:'empty'},'لا توجد مواقع قابلة للعرض للفلاتر الحالية.');
    const canvas=el('canvas',{width:760,height:320,className:'field40-map'});canvas.setAttribute('role','img');canvas.setAttribute('aria-label','مخطط إحداثيات المواقع المسجلة دون خريطة طرق');
    const ctx=canvas.getContext('2d');if(!ctx)return el('p',{},'المخطط غير متاح.');
    const xs=points.map(p=>p.longitude),ys=points.map(p=>p.latitude);const xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys);
    const aspect=Math.max(.1,Math.cos((ymin+ymax)/2*Math.PI/180)),scale=Math.min(680/Math.max((xmax-xmin)*aspect,.0002),240/Math.max(ymax-ymin,.0002));
    ctx.fillStyle='#edf2f5';ctx.fillRect(0,0,760,320);ctx.strokeStyle='#d3dde2';ctx.lineWidth=1;for(let i=20;i<760;i+=40){ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i,320);ctx.stroke();}for(let i=20;i<320;i+=40){ctx.beginPath();ctx.moveTo(0,i);ctx.lineTo(760,i);ctx.stroke();}
    const dot=p=>{const x=380+(p.longitude-(xmin+xmax)/2)*aspect*scale,y=160-(p.latitude-(ymin+ymax)/2)*scale;ctx.fillStyle=p.source==='rep'?'#b45309':p.source==='manual'?'#0369a1':'#047857';ctx.beginPath();ctx.arc(x,y,p.source==='rep'?7:4,0,Math.PI*2);ctx.fill();ctx.strokeStyle='#fff';ctx.stroke();};points.filter(p=>p.source!=='rep').forEach(dot);points.filter(p=>p.source==='rep').forEach(dot);ctx.fillStyle='#334155';ctx.font='14px sans-serif';ctx.fillText('↑ N',12,20);
    return el('div',{},canvas,el('p',{className:'stock-hint'},'أزرق: مرجع زيارة · أخضر: موقع عميل معتمد · برتقالي: قراءة مندوب حديثة. مخطط إحداثيات وليس خريطة طرق أو ملاحة.'));
  }
  function openRoute(id){route.replaceChildren();const detail=trackingRoutePanel(path+'/location/sessions/'+id+'/route');route.append(el('button',{type:'button',className:'secondary',onclick:()=>route.replaceChildren()},'إغلاق المسار'),detail);detail.open=true;route.scrollIntoView({block:'start'});}
  const customerButton=c=>el('button',{type:'button',className:'secondary',onclick:()=>actions.customer(c.id)},c.name);
  function openTerritory(t){const d=snapshot,cs=d.customers.filter(c=>c.territory===t.id),ids=new Set(cs.map(c=>c.id)),ps=d.prospects.filter(p=>p.region.trim().toLowerCase()===t.name.trim().toLowerCase()),vs=d.visits.filter(v=>ids.has(v.customer_id)),plans=d.plans.filter(i=>ids.has(i.customer_id)&&i.status==='approved');
    const views=[['overview','التغطية','pin',a=>a.append(el('p',{className:'stock-hint'},'مطابقة اسم المنطقة فقط، من منطقة الفرصة المحولة أو عنوان العميل المطابق حرفياً. لا تمثل حدوداً جغرافية.'),el('div',{className:'luxe-team-metrics'},stockMetric('العملاء',cs.length),stockMetric('لهم موقع مسجل',cs.filter(c=>c.located).length),stockMetric('عملاء تمت زيارتهم',new Set(vs.map(v=>v.customer_id)).size),stockMetric('زيارات الخطة المعتمدة',plans.length)),map(d.points.filter(p=>ids.has(p.customer_id))))],['customers','العملاء','users',a=>a.append(stockResponsiveTable(['العميل','المندوب','الموقع'],cs.map(c=>[customerButton(c),who(c.rep),c.located?'مسجل':'غير مسجل']),'عملاء المنطقة'))],['visits','الزيارات','calendar',a=>a.append(stockResponsiveTable(['العميل','المندوب','التاريخ'],vs.map(v=>[v.customer,who(v.rep),v.visit_date]),'زيارات المنطقة'))],['prospects','فرص النمو','users',a=>a.append(stockResponsiveTable(['الفرصة','المندوب','الحالة'],ps.map(p=>[p.name,who(p.rep),({new:'جديد',contacted:'تم التواصل',qualified:'مؤهل',converted:'تم التحويل',lost:'مفقود'})[p.status]||p.status]),'فرص المنطقة'))]];
    if(canWrite)views.push(['assign','تعيين المسؤول','settings',a=>a.append(el('p',{className:'stock-hint'},'تغيير المسؤول لا ينقل العملاء أو العهد تلقائياً.'),form([label('المندوب المسؤول',select('rep',[['','غير موزع'],...d.reps.map(r=>[r.id,r.email])],t.rep||''))],'حفظ مسؤول المنطقة',async f=>{await refresh('/field-territories',{name:t.name,rep:f.rep||null},'تم حفظ مسؤول المنطقة.',true);} ))]);
    territory.open(t,[['المسؤول',who(t.rep)],['العملاء',cs.length],['العملاء المزورون',new Set(vs.map(v=>v.customer_id)).size]],views);
  }
  function draw(){if(!snapshot)return;const d=snapshot,q=search.value.trim().toLowerCase(),regionMatches=c=>!region.value||(region.value==='none'?!c.territory:c.territory===region.value),cs=d.customers.filter(c=>matchesRep(c.rep)&&regionMatches(c)&&[c.name,c.address,names.get(c.territory)||''].some(x=>x.toLowerCase().includes(q))),ids=new Set(cs.map(c=>c.id)),ps=d.plans.filter(i=>ids.has(i.customer_id)&&matchesRep(i.rep)),vs=d.visits.filter(v=>ids.has(v.customer_id)&&matchesRep(v.rep)),approved=ps.filter(p=>p.status==='approved'),done=approved.filter(p=>p.visit_id),late=approved.filter(p=>stateOf(p,d)==='late'),due=approved.filter(p=>stateOf(p,d)==='due'),located=cs.filter(c=>c.located).length;
    const filteredSessions=d.sessions.filter(s=>matchesRep(s.rep)); // tracking is a current snapshot, not a territory geofence
    const metrics=el('div',{className:'luxe-team-metrics field40-metrics'},stockMetric('الزيارات المخططة المعتمدة',approved.length),stockMetric('تنفيذ الخطة',approved.length?Math.round(done.length/approved.length*100)+'%':'—',done.length+' منفذة'),stockMetric('المتأخرة',late.length),stockMetric('المستحقة اليوم',due.length),stockMetric('العملاء ذوو موقع مسجل',located+' من '+cs.length),stockMetric('العملاء المزورون في الأسبوع',new Set(vs.map(v=>v.customer_id)).size));
    const loc=role==='accountant'?el('p',{className:'stock-hint'},'إحداثيات GPS متاحة فقط وفق صلاحيات الموقع الحالية.'):el('div',{className:'field40-map-panel'},el('h3',{},'المواقع المسجلة'),map([...d.points.filter(p=>ids.has(p.customer_id)),...filteredSessions.filter(s=>s.latitude!==null).map(s=>({...s,source:'rep'}))]),el('p',{className:'stock-hint'},'قراءات المناديب تتبع فلتر المندوب فقط، ولا يتم استنتاج منطقة المندوب من الإحداثيات.'));
    const body=el('div',{className:'field40-table'});for(const [k,b] of buttons)b.setAttribute('aria-pressed',String(k===tab));
    if(tab==='plans'){body.append(label('حالة الزيارة',statusFilter),stockResponsiveTable(['العميل','المندوب','الموعد','الحالة','الإجراء'],ps.filter(i=>!statusFilter.value||stateOf(i,d)===statusFilter.value).map(i=>[i.customer,who(i.rep),i.visit_date,stateText[stateOf(i,d)],el('button',{type:'button',className:'secondary',onclick:()=>actions.plan(d.week)},'فتح خطة الزيارات')]),'خطة الزيارات'));}
    if(tab==='visits')body.append(stockResponsiveTable(['العميل','المندوب','التاريخ','النوع'],vs.map(v=>[v.customer,who(v.rep),v.visit_date,v.plan_item?'ضمن الخطة':'خارج الخطة']),'الزيارات المسجلة'));
    if(tab==='customers')body.append(stockResponsiveTable(['العميل','المندوب','المنطقة','الموقع'],cs.map(c=>[customerButton(c),who(c.rep),names.get(c.territory)||'غير مطابق',c.located?'مسجل':'غير مسجل']),'توزيع العملاء'));
    if(tab==='territories')body.append(...(canWrite?[form([label('اسم المنطقة',input('name')),label('المسؤول',select('rep',[['','غير موزع'],...d.reps.map(r=>[r.id,r.email])]))],'إضافة / تحديث منطقة',async f=>refresh('/field-territories',{name:f.name,rep:f.rep||null},'تم حفظ المنطقة.',true))]:[]),stockResponsiveTable(['المنطقة','المسؤول','العملاء المطابقون','التغطية','الإجراء'],d.territories.filter(t=>(!region.value||region.value===t.id)&&matchesRep(t.rep)&&t.name.toLowerCase().includes(q)).map(t=>{const tc=d.customers.filter(c=>c.territory===t.id);return [t.name,who(t.rep),tc.length,tc.filter(c=>c.located).length+' من '+tc.length,el('button',{type:'button',className:'secondary field40-territory',onclick:()=>openTerritory(t)},'ملف المنطقة')];}),'المناطق'));
    const live=d.tracking_visible?el('div',{className:'field40-live'},el('h3',{},'حالة التتبع الآن'),el('p',{className:'stock-hint'},'تحديث كل 30 ثانية أثناء عرض المركز. عدم وجود جلسة مفتوحة لا يعني غياب المندوب. القراءة الحديثة لا تعني زيارة مؤكدة.'),stockResponsiveTable(['المندوب','حالة الجلسة','آخر قراءة','الإجراء'],d.reps.filter(r=>matchesRep(r.id)).map(r=>{const s=filteredSessions.find(s=>s.rep===r.id);return [who(r.id),s?trackingFixStates[s.fix_state]:'لا توجد جلسة مفتوحة',s?trackingTime(s.last_event_at):'—',s?el('button',{type:'button',className:'secondary',onclick:()=>openRoute(s.id)},'فتح المسار'):'—'];}),'حالة التتبع'),el('button',{type:'button',className:'secondary',onclick:actions.gps},'سجل الجلسات والتحليل')):null;
    output.replaceChildren(el('div',{className:'field-period'},el('strong',{},d.week+' — '+d.end),el('small',{},'المواقع والتوزيع وحالة التتبع لقطات حالية؛ الزيارات للأسبوع المختار.')),metrics,...(live?[live]:[]),tabs,body,loc);
  }
  async function load(){const ticket=++serial;loading=true;try{const d=await api(path+'/field-center?'+new URLSearchParams({week:date.value}));if(ticket!==serial||!section.isConnected)return;snapshot=d;names.clear();d.territories.forEach(t=>names.set(t.id,t.name));const r=region.value;region.replaceChildren(...[['','كل المناطق'],['none','غير مطابق لمنطقة'],...d.territories.map(t=>[t.id,t.name])].map(([value,text])=>el('option',{value},text)));region.value=[...region.options].some(o=>o.value===r)?r:'';draw();notice.textContent='آخر تحديث '+trackingTime(d.as_of);fieldWeeks.set(path,date.value);}catch(e){if(ticket===serial&&section.isConnected)notice.textContent='تعذر التحديث: '+errorMessage(e);}finally{if(ticket===serial)loading=false;}}
  date.onchange=()=>load();rep.onchange=region.onchange=search.oninput=statusFilter.onchange=()=>draw();
  const timer=setInterval(()=>{if(!section.isConnected){clearInterval(timer);return;}if(!loading&&!section.closest('[hidden]')&&!document.hidden&&!territory.dialog.open&&!route.children.length)load();},30000);
  queueMicrotask(()=>load());return section;
}

function fieldWorkspace(path, field, followup, tracking, growth, performance, center=null) {
  const section=el('section',{className:'field-workspace'}), tabs=el('div',{className:'stock-tabs field-tabs'}), body=el('div',{className:'field-body'});
  const entries=[...(center?[['center','مركز العمل الميداني',center]]:[]),['plan','الزيارات والخطط',field.section],['followups','المتابعات',followup],['growth','اكتساب العملاء',growth],['performance','الأداء والمستهدفات',performance],...(tracking?[['gps','جلسات GPS',tracking]]:[])];
  const buttons=new Map();
  function activate(key){if(!entries.some(e=>e[0]===key))key='plan';fieldTabs.set(path,key);for(const [id,title,node] of entries){node.hidden=id!==key;buttons.get(id).setAttribute('aria-pressed',String(id===key));}if(key==='gps'&&tracking)tracking.open=true;}
  for(const [key,title,node] of entries){const button=el('button',{type:'button',className:'secondary',onclick:()=>activate(key)},title);buttons.set(key,button);tabs.append(button);body.append(node);node.fieldActivate=()=>activate(key);}
  section.append(tabs,body);activate(fieldTabs.get(path)||(center?'center':'plan'));return section;
}
function growthPanel(path,role,members,refresh,actions={}){
  const result=el('div',{className:'acq-content'}), filter=input('q','search',{placeholder:'الاسم أو المنطقة أو الهاتف',required:false});
  const labels={new:'جديد',contacted:'تم التواصل',visited:'تمت الزيارة',negotiating:'قيد التفاوض',ready:'جاهز للتعاقد',converted:'تم التحويل · بانتظار أول بيع',acquired:'تم الاكتساب التجاري',lost:'فرصة مفقودة'};
  const steps=['new','contacted','visited','negotiating','ready','converted','acquired'];
  const state=select('stage',[['','كل المراحل'],...Object.entries(labels)]), rep=select('rep',[['','كل المناديب'],...members.filter(m=>m.role==='rep').map(m=>[m.id,m.email])]);
  const due=el('input',{type:'checkbox'}), writable=(role==='rep'||role==='owner')&&actions.canWrite!==false;
  let records=[];
  const actionLabels={contacted:'تسجيل التواصل',visited:'تسجيل نتيجة الزيارة',negotiating:'بدء التفاوض',ready:'جاهز للتعاقد',converted:'تحويل إلى عميل'};
  const next={new:'contacted',contacted:'visited',visited:'negotiating',negotiating:'ready',ready:'converted'};
  const endpoint=r=>'/field-prospects/'+r.id;
  function popup(title,controls,submit,fn){const d=el('dialog',{className:'acq-dialog'},el('div',{className:'acq-dialog-head'},el('h3',{},title),el('button',{type:'button',className:'secondary',onclick:()=>d.close()},'إغلاق')),el('p',{className:'luxe-popup-notice'}),form(controls,submit,fn));d.addEventListener('close',()=>d.remove());document.body.append(d);d.showModal();}
  const date=v=>input('next_followup','date',{required:false,value:v||''});
  const note=(name,v='',limit=250)=>el('textarea',{name,required:false,value:v,maxLength:limit,rows:2});
  const gps=()=>el('input',{type:'checkbox',name:'gps'});
  async function save(suffix,fields,message){const {gps,...body}=fields;if(gps)body.location=await captureVisitLocation();await refresh(suffix,body,message,true,fields);document.querySelector('.acq-dialog[open]')?.close();}
  function advance(r,k){popup(actionLabels[k]||'تسجيل سبب الخسارة',[...(k==='lost'?[label('سبب عدم التعاقد',input('loss_reason','text',{maxLength:250}))]:[label('نتيجة الإجراء',note('note')),...(k==='converted'?[]:[label('المتابعة القادمة',date(r.next_followup))])])],k==='lost'?'تأكيد خسارة الفرصة':actionLabels[k],f=>save(endpoint(r)+'/advance',{...f,status:k},'تم تحديث مرحلة العميل.'));}
  function follow(r){popup('متابعة '+r.name,[label('المتابعة القادمة',date(r.next_followup)),label('ملاحظات المتابعة',note('followup_note',r.followup_note)),label('تفاصيل العرض المبدئي (غير معتمد)',note('proposal',r.proposal,1000)),label('تسجيل الموقع الحالي',gps())],'حفظ المتابعة',f=>save(endpoint(r)+'/followup',f,'تم حفظ المتابعة.'));}
  function create(){const controls=[label('اسم العميل المحتمل',input('name')),label('المنطقة',input('region')),label('الهاتف',input('phone','tel',{required:false,maxLength:16})),label('ملاحظات',note('note')),label('المتابعة القادمة',date('')),label('تسجيل الموقع الحالي',gps())];if(role==='owner')controls.push(label('المندوب',select('rep',members.filter(m=>m.role==='rep').map(m=>[m.id,m.email]))));popup('إضافة عميل محتمل',controls,'حفظ العميل المحتمل',f=>save('/field-prospects',f,'تم إضافة العميل المحتمل.'));}
  function history(r){const histLabels={created:'إضافة',followup:'متابعة',qualified:'تأهيل',...labels};return el('details',{className:'acq-history'},el('summary',{},'السجل الزمني والتفاصيل'),el('p',{},'الهاتف: '+(r.phone||'—')),el('p',{},'الملاحظات: '+(r.note||'—')),el('p',{},'الموقع: '+(r.latitude==null?'غير مسجل':`${r.latitude.toFixed(5)}, ${r.longitude.toFixed(5)} · ±${r.accuracy}م`)),...(r.proposal?[el('p',{},'العرض المبدئي: '+r.proposal)]:[]),...(r.loss_reason?[el('p',{},'سبب الخسارة: '+r.loss_reason)]:[]),...(r.customer?[el('p',{},'عروض السعر المسجلة: '+r.quotation_count)]:[]),...(r.acquired_at?[el('p',{},'أول فاتورة معتمدة: '+r.acquired_at+' UTC')]:[]),...(r.history||[]).map(h=>el('div',{className:'acq-event'},el('strong',{},histLabels[h.action.split('.')[1]]||h.action),el('small',{},h.created+' UTC · '+h.email),h.note?el('span',{},h.note):'',h.next_followup?el('small',{},'المتابعة: '+h.next_followup):'')));}
  function record(r){const k=next[r.stage],open=!['lost','converted','acquired'].includes(r.stage);const ops=[];if(writable&&k&&(k!=='converted'||role==='owner'))ops.push(el('button',{type:'button',onclick:()=>advance(r,k)},actionLabels[k]));if(writable&&open){ops.push(el('button',{type:'button',className:'secondary',onclick:()=>follow(r)},'متابعة / عرض مبدئي'),el('button',{type:'button',className:'secondary',onclick:()=>advance(r,'lost')},'عدم التعاقد'));}if(r.customer&&actions.quote)ops.push(el('button',{type:'button',className:'secondary',onclick:()=>actions.quote(r.customer)},'بيان سعر'));if(r.customer&&actions.order)ops.push(el('button',{type:'button',className:'secondary',onclick:()=>actions.order(r.customer)},'طلب بيع'));return el('article',{className:'acq-row'},el('div',{className:'acq-identity'},el('span',{className:'acq-icon'},uiIcon('users')),el('div',{},el('strong',{},r.name),el('small',{},r.region+' · '+r.email))),el('div',{className:'acq-state'},el('span',{className:'badge'},labels[r.stage]),r.due?el('strong',{className:'acq-due'},'متابعة مستحقة'):'',r.next_followup?el('small',{},r.next_followup):'',r.followup_note?el('small',{},r.followup_note):'',r.stage==='ready'&&role==='rep'?el('small',{},'بانتظار تحويل المالك'):''),el('div',{className:'acq-ops'},...ops),history(r));}
  function grouped(list,key){const groups=new Map();for(const r of list){const name=r[key];if(!groups.has(name))groups.set(name,{total:0,converted:0,acquired:0});const g=groups.get(name);g.total++;if(r.customer)g.converted++;if(r.acquired_at)g.acquired++;}return [...groups].sort((a,b)=>b[1].total-a[1].total).map(([name,g])=>[name,g.total,g.converted,g.acquired,Math.round(g.acquired/g.total*100)+'%']);}
  function draw(){const scoped=records.filter(r=>!rep.value||r.rep===rep.value),total=scoped.length,acquired=scoped.filter(r=>r.acquired_at).length;const q=filter.value.trim().toLowerCase();const visible=scoped.filter(r=>(!state.value||r.stage===state.value)&&(!due.checked||r.due)&&[r.name,r.region,r.phone,r.email].some(v=>(v||'').toLowerCase().includes(q))).sort((a,b)=>Number(b.due)-Number(a.due)||(a.next_followup||'9999').localeCompare(b.next_followup||'9999'));
    const distribution=el('div',{className:'acq-funnel'},el('h3',{},'توزيع الفرص حسب المرحلة الحالية'),el('small',{},'كل فرصة محسوبة في مرحلة واحدة؛ الأعداد ليست تراكمية.'),...[...steps,'lost'].map(k=>{const n=scoped.filter(r=>r.stage===k).length;return el('div',{className:'acq-bar'},el('div',{},el('span',{},labels[k]),el('strong',{},String(n))),el('progress',{max:total||1,value:n,className:k==='acquired'?'acq-won':''}));}));
    result.replaceChildren(el('div',{className:'acq-metrics'},stockMetric('إجمالي الفرص',total),stockMetric('تم التحويل',scoped.filter(r=>r.customer).length),stockMetric('اكتساب تجاري',acquired),stockMetric('معدل الاكتساب',total?Math.round(acquired/total*100)+'%':'—'),stockMetric('متابعات مستحقة',scoped.filter(r=>r.due).length)),distribution,el('h3',{},'فرص العملاء · '+visible.length),el('div',{className:'acq-list'},...visible.map(record),...(!visible.length?[el('p',{className:'empty'},'لا توجد فرص مطابقة.')]:[])),el('details',{},el('summary',{},'التوزيع الجغرافي'),stockResponsiveTable(['المنطقة','الفرص','التحويل','الاكتساب','النسبة'],grouped(scoped,'region'),'التوزيع الجغرافي')),...(role==='rep'?[]:[el('details',{},el('summary',{},'أداء المناديب'),stockResponsiveTable(['المندوب','الفرص','التحويل','الاكتساب','النسبة'],grouped(scoped,'email'),'أداء المناديب'))]));}
  filter.oninput=draw;state.onchange=draw;rep.onchange=draw;due.onchange=draw;
  const section=el('section',{className:'acq-center'},el('div',{className:'acq-header'},el('div',{},el('small',{},'CUSTOMER ACQUISITION CENTER'),el('h2',{},'اكتساب العملاء'),el('p',{},'من الفرصة الأولى إلى أول فاتورة معتمدة.')),writable?el('button',{type:'button',onclick:create},'+ عميل محتمل'):''),el('div',{className:'acq-filters'},label('بحث',filter),label('المرحلة',state),...(role==='rep'?[]:[label('المندوب',rep)]),label('المستحقة فقط',due)),result);
  queueMicrotask(async()=>{try{records=(await api(path+'/field-prospects')).prospects;draw();}catch(e){result.replaceChildren(el('p',{className:'error'},errorMessage(e)));}});return section;
}
function fieldworkPanel(path, role, customers, refresh, members=[], canWrite=true) {
  const week = fieldWeeks.get(path) || cairoDate.format(new Date());
  const choose = input('week','date',{value:week});
  const result = el('div', {className:'field-results'});
  const notesField = () => label('ملاحظات الزيارة',input('notes','text',{required:false,maxLength:250}));
  const isRep = role === 'rep';
  const statuses = {draft:'مسودة',submitted:'بانتظار الاعتماد',approved:'معتمدة'};
  let requestNumber = 0, cached, selectedRep='';
  const reps=members.filter(m=>m.role==='rep');
  const repFilter=select('field_rep',[['','كل المناديب'],...reps.map(m=>[m.id,m.email])]);
  repFilter.onchange=()=>{selectedRep=repFilter.value;if(cached)render(cached);};
  function picker(title){const search=input('field_customer_search','search',{required:false,placeholder:'بحث بالاسم'});const pick=select('customer',customers.map(c=>[c.id,c.name]));search.oninput=()=>{const value=pick.value;const matches=customers.filter(c=>c.name.toLowerCase().includes(search.value.trim().toLowerCase()));pick.replaceChildren(...matches.map(c=>el('option',{value:c.id},c.name)));if(matches.some(c=>c.id===value))pick.value=value;};return el('div',{className:'field-picker'},label('بحث العميل',search),label(title,pick));}
  function clean(fields){const {field_customer_search,...body}=fields;return body;}
  async function recordVisit(fields, requiresLocation, message) {
    fields=clean(fields);
    const body = requiresLocation ? {...fields, location:await captureVisitLocation()} : fields;
    await refresh('/visits',body,message,true,fields);
  }
  function renderPlan(plan, data) {
    const controls = [];
    const endpoint = '/weekly-plans/' + plan.id;
    if (plan.review_note) controls.push(el('p', {}, 'ملاحظة المراجعة: ' + plan.review_note));
    if (canWrite && isRep && plan.status === 'draft' && plan.items.length) controls.push(form([], 'إرسال الخطة للاعتماد', () => refresh(endpoint + '/submit',{},'تم إرسال الخطة للاعتماد.',true)));
    if (canWrite && !isRep && plan.status === 'submitted') controls.push(el('div', {className:'toolbar'},form([], 'اعتماد الخطة', () => refresh(endpoint + '/approve',{},'تم اعتماد الخطة.',true)),form([label('التعديل المطلوب',input('note','text',{maxLength:250}))], 'إرجاع للتعديل', fields => refresh(endpoint + '/revise',fields,'تم إرجاع الخطة للمندوب.',true))));
    const items = stockResponsiveTable(['العميل','التاريخ','الزيارة','الإجراء'], plan.items.map(item => {
      let action = '—';
      if (canWrite && isRep && plan.status === 'draft') action = form([], 'حذف من المسودة', () => refresh('/weekly-plan-items/' + item.id + '/remove',{},'تم حذف الموعد من المسودة.',true));
      else if (canWrite && isRep && plan.status === 'approved' && item.visit_date === data.today && !item.visit_id) action = el('details',{className:'stock-action-box'},el('summary',{},'تسجيل الزيارة المخططة'),form([notesField()], 'تأكيد الزيارة', fields => recordVisit({plan_item:item.id,notes:fields.notes},data.location_required,'تم تسجيل الزيارة على الخطة.')));
      const state=item.visit_id?'تمت':plan.status!=='approved'?'غير معتمدة':item.visit_date<data.today?'فات موعدها':item.visit_date===data.today?'اليوم':'قادمة';
      return [item.customer,item.visit_date,state,action];
    }),'بنود الخطة');
    const article=el('article',{className:'field-plan'},el('div',{className:'v2-section-head'},el('strong',{},isRep?'خطتك الأسبوعية':plan.email),el('span',{className:'badge'},statuses[plan.status])),el('small',{},'مخطط '+plan.items.length+' · منفذ '+plan.completed),...controls,items);article.dataset.noticeSubject=plan.id;return article;
  }
  function render(raw){
    const data=selectedRep?{...raw,plans:raw.plans.filter(p=>p.rep===selectedRep),visits:raw.visits.filter(v=>v.rep===selectedRep)}:raw;
    const relevant=isRep?[]:reps.filter(r=>!selectedRep||r.id===selectedRep);
    const progress=fieldProgress(data,relevant);
    const target=isRep?data.target:progress.target;
    const pct=target?Math.round(progress.actual/target*100):null;
    const controls=[]; const plan=data.plans[0];
    if(canWrite&&isRep&&customers.length&&(!plan||plan.status==='draft')&&data.end>=data.today){const first=data.today>data.week?data.today:data.week;controls.push(el('details',{className:'stock-action-box'},el('summary',{},'إضافة زيارة للخطة'),form([picker('العميل'),label('تاريخ الزيارة',input('date','date',{value:first,min:first,max:data.end}))],'إضافة للخطة',fields=>refresh('/weekly-plan-items',clean(fields),'تمت إضافة الزيارة للخطة.',true))));}
    if(canWrite&&isRep&&customers.length&&data.today>=data.week&&data.today<=data.end)controls.push(el('details',{className:'stock-action-box'},el('summary',{},'تسجيل زيارة خارج الخطة'),form([picker('العميل'),notesField()],'تسجيل زيارة خارج الخطة',fields=>recordVisit(fields,data.location_required,'تم تسجيل الزيارة.'))));
    if(canWrite&&role==='owner'&&data.end>=data.today){
      const targetRep=select('rep',[['','افتراضي الشركة'],...reps.map(r=>[r.id,r.email])],selectedRep);
      const number=input('target','number',{min:0,max:10000,step:1,value:data.default_target,required:true});
      const inherit=el('input',{type:'checkbox',name:'inherit'});
      function sync(){const t=data.targets?.find(t=>t.id===targetRep.value);number.value=t?.target??data.default_target;inherit.disabled=!targetRep.value;inherit.checked=!!targetRep.value&&t?.override==null;number.disabled=inherit.checked;}
      targetRep.onchange=sync;inherit.onchange=()=>number.disabled=inherit.checked;sync();
      controls.unshift(el('details',{className:'stock-action-box'},el('summary',{},'تخصيص مستهدف الزيارات'),el('p',{className:'stock-hint'},'يسري من الأسبوع المعروض وحتى تغييره. صفر = بدون مستهدف. الأسابيع السابقة لا تتغير.'),form([label('نطاق المستهدف',targetRep),label('عدد الزيارات أسبوعياً',number),label('استخدام مستهدف الشركة',inherit)],'حفظ المستهدف',async fields=>{await refresh('/field-targets',{week:data.week,rep:fields.rep||null,target:fields.inherit?null:Number(fields.target)},'تم حفظ المستهدف.',true);}))); 
    }
    const metrics=el('div',{className:'stock-metrics'},stockMetric('زيارات مسجلة',progress.actual,'يدوية، لا تشمل استنتاجات GPS'),stockMetric('المستهدف الأسبوعي',target,pct==null?'بدون مستهدف':pct+'% من المستهدف'),stockMetric('الخطة المعتمدة',progress.planned,'موعد زيارة'),stockMetric('تم من الخطة',progress.completed,'زيارة مرتبطة بالخطة'));
    const max=Math.max(1,...progress.days.flatMap(d=>[d.planned,d.actual]));
    const days=el('div',{className:'field-week-grid'},progress.days.map(d=>el('div',{className:'field-day'+(d.date===data.today?' is-today':'')},el('strong',{},new Intl.DateTimeFormat('ar-EG',{weekday:'short',timeZone:'UTC'}).format(new Date(d.date+'T12:00:00Z'))),el('small',{},d.date.slice(5)),el('div',{className:'field-day-bars'},el('span',{style:'height:'+Math.round(d.planned/max*100)+'%;background:var(--line)',title:'مخطط '+d.planned}),el('span',{style:'height:'+Math.round(d.actual/max*100)+'%;background:var(--teal)',title:'مسجل '+d.actual})),el('small',{},d.actual+' / '+d.planned))));
    const team=!isRep?panel('أداء المناديب',stockResponsiveTable(['المندوب','المسجل / المستهدف','الخطة المنفذة','خارج الخطة','بمطابقة موقع','بانتظار الاعتماد'],progress.rows.map(r=>[r.email,r.actual+' / '+r.target,r.completed+' / '+r.planned,r.unplanned,r.located,r.review]),'أداء المناديب')):'';
    const actual=stockResponsiveTable(['العميل','التاريخ','المندوب','المصدر','مطابقة الموقع','الملاحظات'],data.visits.map(v=>[v.customer,v.visit_date,v.email,v.plan_item?'من الخطة':'خارج الخطة',v.location_distance==null?'لم تسجل مطابقة':Math.round(v.location_distance)+' متر',v.notes||'—']),'الزيارات المسجلة');
    result.replaceChildren(el('div',{className:'field-period'},el('strong',{},data.week+' — '+data.end),el('small',{},data.location_required?'مطابقة الموقع مطلوبة عند التسجيل':'مطابقة الموقع غير إلزامية حسب سياسة الشركة')),metrics,el('small',{className:'stock-hint'},'المستهدف الافتراضي للشركة: '+data.default_target+' زيارة. يمكن تخصيصه لكل مندوب. الزيارات المسجلة ليست دليل حضور تلقائي.'),...controls,panel('توزيع الأسبوع',el('small',{},'المسجل / المخطط المعتمد'),days),team,panel('الخطط الأسبوعية',...(data.plans.length?data.plans.map(p=>renderPlan(p,data)):[el('p',{className:'empty'},'لا توجد خطط لهذا الأسبوع.')])),panel('الزيارات الفعلية · '+data.visits.length,actual));
  }
  async function load(selected){const ticket=++requestNumber;const data=await madarRead(result,'جارٍ تحميل خطة الزيارات…',()=>api(path+'/fieldwork?'+new URLSearchParams({week:selected})),()=>ticket===requestNumber);if(ticket!==requestNumber||!result.isConnected)return;cached=data;render(data);}
  const filterForm=form([label('الأسبوع',choose)],'عرض الأسبوع',async fields=>{await load(fields.week);fieldWeeks.set(path,fields.week);});filterForm.className='report-filters';
  queueMicrotask(()=>load(week).catch(error=>{if(result.isConnected)result.replaceChildren(el('p',{className:'error'},errorMessage(error)));}));
  return {section:panel('مركز الزيارات',el('div',{className:'field-filter'},filterForm,...(!isRep?[label('المندوب',repFilter)]:[])),result),async openPlan(id,week){choose.value=week;selectedRep='';repFilter.value='';await load(week);fieldWeeks.set(path,week);return focusNoticeRow(result,id);},async openWeek(week){choose.value=week;await load(week);fieldWeeks.set(path,week);},async openToday(){const day=cairoDate.format(new Date());choose.value=day;await load(day);fieldWeeks.set(path,day);},async openCustomer(customerId){await this.openToday();const box=Array.from(result.querySelectorAll('details')).find(d=>d.querySelector('summary')?.textContent==='تسجيل زيارة خارج الخطة');const picker=box?.querySelector('select[name=customer]');if(!picker||!Array.from(picker.options).some(o=>o.value===customerId))throw new Error('planned_visit_unavailable');box.open=true;picker.value=customerId;picker.dispatchEvent(new Event('change'));box.scrollIntoView({block:'center'});picker.focus({preventScroll:true});}};
}

function followupsPanel(path, customers, refresh, customerContext=null,canWrite=true) {
  const today = cairoDate.format(new Date());
  const reasons = {general:'متابعة عامة',collection:'تحصيل',visit:'زيارة'};
  const types = [['open','مفتوحة'],['completed','مكتملة']];
  const initial = followupFilters.get(path) || 'open';
  const result = el('div', {});
  let requestNumber = 0;

  function row(item, data) {
    const due = item.completed_at ? 'مكتملة' :
      item.due_date < data.today ? 'فات موعدها' : item.due_date === data.today ? 'مستحقة اليوم' : 'قادمة';
    let actions = '—';
    if (canWrite && !item.completed_at) {
      const source = item.source === 'missed_visit' ? '/missed-visit-followups/' : '/followups/';
      const endpoint = source + item.id;
      const forms = [form([label('نتيجة المتابعة',input('outcome','text',{maxLength:250}))], 'إغلاق المتابعة',
        fields => refresh(endpoint + '/complete',fields,'تم إغلاق المتابعة.',true))];
      if (item.source === 'manual') {
        forms.push(form([label('الموعد الجديد',input('date','date',{min:data.today}))], 'تأجيل',
          fields => refresh(endpoint + '/reschedule',fields,'تم تحديث موعد المتابعة.',true)));
      }
      actions = el('div', {className:'toolbar'}, forms);
    }
    return [item.customer_name,item.due_date,reasons[item.reason],item.note,item.source === 'manual' ? 'يدوية' : 'تلقائية',
      el('span', {className:'badge'}, due),item.outcome || '—',actions];
  }

  async function load(filter) {
    const ticket = ++requestNumber;
    const data = await madarRead(result,'جارٍ تحميل المتابعات…',()=>api(path + '/followups?' + new URLSearchParams({status:filter})),()=>ticket===requestNumber);
    if (ticket !== requestNumber || !result.isConnected) return;
    if(luxePreview&&customerContext&&filter==='open'){result.replaceChildren(...(data.items.length?data.items.map(item=>customerContext(item)): [el('p',{className:'empty'},'لا توجد متابعات مفتوحة.')]));}
    else result.replaceChildren(stockResponsiveTable(['العميل','الموعد','السبب','البيان','المصدر','الحالة','النتيجة','الإجراء'],data.items.map(item => row(item,data))));
  }

  const controls = canWrite && customers.length ? [form([
    label('عميل للمتابعة',select('customer',customers.map(customer => [customer.id,customer.name]))),
    label('موعد المتابعة',input('date','date',{min:today,value:today})),
    label('السبب',select('reason',Object.entries(reasons))),
    label('البيان',input('note','text',{maxLength:250}))
  ], 'إضافة متابعة', fields => refresh('/followups',fields,'تم حفظ المتابعة.',true))] : [];
  const filterForm = form([label('حالة المتابعات',select('status',types,initial))], 'عرض', async fields => {
    await load(fields.status);
    followupFilters.set(path,fields.status);
  });
  filterForm.className = 'report-filters';
  queueMicrotask(() => load(initial).catch(error => {
    if (result.isConnected) status(errorMessage(error),true);
  }));
  return panel('متابعات العملاء', ...controls, filterForm, result);
}

function customerManagementControls(path,role,refresh,members,required) {
  const create=role==='owner'?el('details',{className:'crm-create'},el('summary',{},uiIcon('plus'),'إضافة عميل'),form([label('اسم العميل',input('name')),label('رقم الهاتف',input('phone','tel',{required:required.includes('phone'),maxLength:40})),label('العنوان',input('address','text',{required:required.includes('address'),maxLength:250})),label('المندوب',select('rep',[['','بدون تعيين'],...members.filter(m=>m.role==='rep').map(m=>[m.id,m.email])]))],'حفظ العميل',fields=>refresh('/customers',fields,'تم تسجيل العميل.',true))):'';
  const importBox=role==='owner'?(()=>{
    const text=el('textarea',{rows:4,placeholder:'اسم العميل\tالهاتف\tالعنوان',maxLength:8000});
    const file=input('workbook','file',{accept:'.xlsx',required:false});
    const workbookOptions=el('div',{className:'toolbar'});
    const rep=select('import_rep',[['','بدون تعيين'],...members.filter(m=>m.role==='rep').map(m=>[m.id,m.email])]);
    const preview=el('div',{}),msg=el('small',{className:'stock-hint',role:'status'});
    let items=[],parsed=null,columnInputs=[],change=0;
    const submit=el('button',{type:'button',disabled:true,onclick:async()=>{
      const revision=change;
      submit.disabled=true;
      try{await refresh('/customers/import',{items,rep:rep.value||null},'تم استيراد العملاء.',true);}
      catch(e){if(revision===change){msg.textContent=errorMessage(e);submit.disabled=false;}}
    }},'اعتماد الاستيراد');
    const invalidate=()=>{change++;items=[];preview.replaceChildren();submit.disabled=true;msg.textContent='';};
    const loadWorkbook=async(sheet,keepSheet=false)=>{
      invalidate();
      if(!keepSheet) workbookOptions.replaceChildren();
      parsed=null;
      const revision=change;
      const chosen=file.files[0];
      if(!chosen)return;
      if(chosen.size>512*1024){msg.textContent='الحد الأقصى لملف Excel هو 512 كيلوبايت.';return;}
      const reader=new FileReader();
      try{
        const base64=await new Promise((resolve,reject)=>{
          reader.onload=()=>resolve(String(reader.result).split(',',2)[1]);
          reader.onerror=()=>reject(reader.error);
          reader.readAsDataURL(chosen);
        });
        const data=await api(path+'/customers/import/workbook',{file:base64,sheet});
        if(revision!==change)return;
        parsed=data;
        const worksheets=select('import_sheet',data.sheets.map((name,index)=>[String(index),name]),String(sheet));
        worksheets.onchange=()=>loadWorkbook(Number(worksheets.value),true);
        const headers=data.headers.map((name,index)=>[String(index),name||('عمود '+(index+1))]);
        columnInputs=['name','phone','address'].map((field,index)=>{
          const values=index?[['','بدون عمود'],...headers]:headers;
          const control=select('column_'+field,values,values[0][0]);
          control.onchange=invalidate;
          return control;
        });
        workbookOptions.replaceChildren(label('ورقة العمل',worksheets),...['الاسم','الهاتف','العنوان'].map((name,index)=>label(name,columnInputs[index])));
        msg.textContent='اختار الأعمدة المطابقة ثم اعرض المعاينة.';
      }catch(e){if(revision===change)msg.textContent=errorMessage(e);}
    };
    text.oninput=invalidate;
    rep.onchange=invalidate;
    file.onchange=()=>loadWorkbook(0);
    const prepare=el('button',{type:'button',className:'secondary',onclick:async()=>{
      invalidate();
      const revision=change;
      let candidates, rowNumbers;
      if(file.files[0]){
        if(!parsed){msg.textContent='اقرأ ملف Excel قبل المعاينة.';return;}
        const columns=columnInputs.map(control=>control.value);
        const mapped=columns.filter(value=>value!=='');
        if(new Set(mapped).size!==mapped.length){msg.textContent='اختار عمودًا مختلفًا لكل حقل.';return;}
        candidates=parsed.rows.map(row=>Object.fromEntries(['name','phone','address'].map((field,index)=>
          [field,columns[index]===''?'':row.cells[Number(columns[index])]])));
        rowNumbers=parsed.rows.map(row=>row.row);
      }else{
        const rows=text.value.replace(/\r/g,'').split('\n').filter(x=>x.trim());
        const data=rows.map(x=>x.split('\t').map(c=>c.trim()));
        if(!data.length||data.length>20||data.some(x=>x.length!==3||!x[0])){msg.textContent=errors.invalid_customer_import;return;}
        candidates=data.map(([name,phone,address])=>({name,phone,address}));
        rowNumbers=candidates.map((_,index)=>index+1);
      }
      try{
        const report=await api(path+'/customers/import/preview',{items:candidates,rep:rep.value||null});
        if(revision!==change)return;
        const issues=new Map(report.errors.map(({index,error})=>[index,errors[error]||errors.invalid_customer_import]));
        preview.replaceChildren(stockResponsiveTable(['الصف','الاسم','الهاتف','العنوان','التحقق'],candidates.map((row,index)=>
          [rowNumbers[index],row.name||'—',row.phone||'—',row.address||'—',issues.get(index)||'صالح']),'معاينة العملاء'));
        msg.textContent=report.valid_count+' من '+report.count+' صالح للاستيراد.';
        if(!report.errors.length){items=candidates;submit.disabled=false;}
      }catch(e){if(revision===change)msg.textContent=errorMessage(e);}
    }},'معاينة قبل الحفظ');
    return el('details',{className:'crm-create'},el('summary',{},'استيراد عملاء من Excel'),
      label('ملف Excel',file),workbookOptions,
      el('p',{className:'stock-hint'},'يمكنك لصق 20 صفًا دون رؤوس الأعمدة بترتيب الاسم والهاتف والعنوان.'),
      label('البيانات المنسوخة',text),label('المندوب',rep),el('div',{className:'toolbar'},prepare,submit),msg,preview);
  })():'';
  return {create,importBox};
}

function receivablesPanel(path, role, accounts, refresh, members, config, access, direct={}) {
  const canCollect=access?.write==null||access.write.includes('collections');
  const required=config?.settings?.required_contact||[];
  const saved=receivableFilters.get(path)||{status:'all',search:'',rep:'',contact:'all'};
  const query=input('search','search',{required:false,value:saved.search||'',maxLength:120,placeholder:'الاسم، الهاتف، العنوان أو الكود'});query.setAttribute('aria-label','بحث العملاء');
  const balance=select('status',[['all','كل الأرصدة'],['due','مستحق عليهم'],['credit','لصالحهم'],['zero','رصيد صفر']],saved.status);
  const contact=select('contact',[['all','كل البيانات'],['missing','بيانات ناقصة'],['complete','هاتف وعنوان مكتملان']],saved.contact||'all');
  const activity=select('activity',[['all','كل العملاء'],['inactive','لم يشتروا منذ الفترة'],['recent','اشتروا خلال الفترة'],['never','بدون فاتورة بيع سابقة']],saved.activity||'all');
  const days=select('days',[['30','30 يومًا'],['60','60 يومًا'],['90','90 يومًا'],['180','180 يومًا']],saved.days||'30');
  const reps=select('rep',[['','كل المناديب']]);
  const address=input('address','search',{required:false,value:saved.address||'',maxLength:120,placeholder:'المحافظة / المدينة / المنطقة في العنوان'});
  const focus=select('focus',[['all','كل الحالات'],['visit','زيارة مستحقة'],['order','طلب مفتوح']],saved.focus||'all');
  const quickFilters=el('div',{className:'luxe-directory-quickfilters'});
  const metrics=el('div',{className:'crm-metrics'}), result=el('div',{className:'crm-results'}), footer=el('div',{className:'crm-pagination'});
  const peek=el('aside',{className:'luxe-customer-peek','aria-label':'معاينة العميل'});const split=el('div',{className:'luxe-directory-split'},result,peek);let peekId=null;
  const count=el('p',{className:'crm-count'}); count.setAttribute('role','status');
  let requestNumber=0,timer,page=1,repValue=saved.rep||'';
  const section=el('section',{className:'crm-directory'+(luxePreview?' luxe-operational-directory':'')});
  const quick=(title,icon,fn)=>el('button',{type:'button',className:'secondary crm-action',onclick:fn},uiIcon(icon),title);
  const refreshButton=quick('تحديث','refresh',()=>load(page));
  const {create,importBox}=customerManagementControls(path,role,refresh,members,required);
  function render(data){
    const summary=data.summary;
    const metric=(title,value,status,detail)=>el('button',{type:'button',className:'crm-metric',onclick:()=>{balance.value=status;if(luxePreview){focus.value='all';activity.value='all';}load(1);}},el('small',{},title),el('strong',{},value),el('small',{},detail));
    if(luxePreview){
      const active=el('button',{type:'button',className:'crm-metric',onclick:()=>{activity.value='recent';balance.value='all';focus.value='all';load(1);}},el('small',{},'نشط بالشراء'),el('strong',{},summary.active_count==null?'—':String(summary.active_count)),el('small',{},'آخر '+days.value+' يومًا'));
      metrics.replaceChildren(metric('إجمالي العملاء',String(summary.all_count),'all','ضمن البحث والفلاتر'),active,metric('عملاء عليهم رصيد',String(summary.due_count),'due',money.format(summary.due/100)));
      quickFilters.replaceChildren(...[['all','الكل'],['due','مديون'],['visit','زيارة مستحقة'],['order','طلب مفتوح']].map(([id,title])=>{const b=el('button',{type:'button',className:'secondary',onclick:()=>{balance.value=id==='due'?'due':'all';focus.value=['visit','order'].includes(id)?id:'all';load(1);}},title);b.dataset.directoryFilter=id;b.setAttribute('aria-pressed',String((id==='due'?balance.value==='due':id==='all'?balance.value==='all'&&focus.value==='all':focus.value===id)));return b;}));
    }else metrics.replaceChildren(metric('العملاء',String(summary.all_count),'all','ضمن البحث والفلاتر'),metric('مستحق على العملاء',money.format(summary.due/100),'due',summary.due_count+' عميل'),metric('رصيد لصالح العملاء',money.format(summary.credit/100),'credit',summary.credit_count+' عميل'),metric('بلا رصيد',String(summary.zero_count),'zero','عميل'));
    count.textContent=data.count+' نتيجة · '+(data.count?((data.page-1)*data.page_size+1)+'–'+Math.min(data.page*data.page_size,data.count):'0');
    function rowContext(item){return luxeCustomerContext({id:item.id,name:item.name,phone:item.phone,address:item.address,rep:item.rep_email,balance:item.balance,last:[item.last_purchase,item.last_receipt_at,item.last_visit].filter(Boolean).sort().at(-1)?.slice(0,16),followup:item.task_id?{id:item.task_id,due_date:item.task_date,note:item.task_note,reason:item.task_reason}:item.next_followup?{due_date:item.next_followup,note:'متابعة تحصيل',reason:'collection'}:null,order:item.open_order_id?{id:item.open_order_id}:null});}
    function rowActions(item,context){return [
      {id:'customer.order',title:'طلب بيع',icon:'bag',allowed:!!direct.order,run:()=>direct.order(item.id)},
      {id:'customer.collection',title:'تحصيل',icon:'wallet',allowed:canCollect&&!!direct.receipt,run:()=>direct.receipt(item.id)},
      {id:'customer.followups',title:context.followup?.id?'تسجيل النتيجة':'متابعة',icon:'clock',allowed:!!direct.followup,run:()=>direct.followup(item.id,context.followup?.id)},
      {id:'customer.statement',title:'كشف حساب',icon:'statement',run:()=>accounts.open(item.id,'statement')},
      {id:'customer.visit',title:'زيارة',icon:'pin',allowed:!!direct.visit,run:()=>direct.visit(item.id)},
      {id:'customer.open-order',title:'فتح الطلب',icon:'bag',allowed:!!context.order&&!!direct.openOrder,run:()=>direct.openOrder(context.order.id)},
      {id:'customer.quote',title:'بيان سعر',icon:'bag',allowed:!!direct.quote,run:()=>direct.quote(item.id)},
      {id:'customer.return',title:'مرتجع',icon:'return',allowed:!!direct.canReturn?.(item.id),run:()=>direct.returnOrder(item.id)},
      {id:'customer.edit',title:'تعديل البيانات',icon:'settings',allowed:!!direct.edit,run:()=>accounts.open(item.id,'overview')}
    ];}
    function showPeek(item){if(!luxePreview)return;peekId=item?.id||null;for(const row of result.querySelectorAll('.crm-customer-row'))row.classList.toggle('luxe-selected',row.dataset.customerId===peekId);if(!item){peek.replaceChildren(el('p',{className:'empty'},'اختر عميلًا للمعاينة'));return;}
      const context=rowContext(item),ds=rowActions(item,context);
      peek.replaceChildren(luxeCustomerContextCard(context,{open:()=>accounts.open(item.id),compact:true}),luxeDynamicCustomerActions(path,'customer:'+role,context,ds),el('button',{type:'button',className:'luxe-peek-open',onclick:()=>accounts.open(item.id)},'فتح ملف العميل',uiIcon('arrow')));
    }
    result.replaceChildren(...(data.items.length?data.items.map(item=>{
      if(luxePreview){
        const context=rowContext(item),ds=rowActions(item,context),allowed=luxeActionOrder(path,'customer:'+role,ds),primary=focus.value==='visit'&&direct.visit&&item.visit_due?{...allowed.find(a=>a.id==='customer.visit'),reason:'زيارة مستحقة'}:luxeCustomerPriority(context,allowed);
        const ident=el('div',{className:'crm-ident'},el('span',{className:'crm-avatar'},item.name.trim().slice(0,2)),el('div',{},el('button',{type:'button',className:'crm-name',onclick:()=>accounts.open(item.id)},item.name,uiIcon('arrow')),el('small',{},item.address||'العنوان غير مسجل'),el('small',{},item.rep_email||'بدون تعيين')));
        const info=el('div',{className:'crm-row-info'},el('bdi',{},item.phone||'الهاتف غير مسجل'),el('small',{},'آخر تعامل: '+luxeCustomerDate(context.last)),context.followup?el('small',{},'متابعة: '+context.followup.due_date):'');
        const debt=el('div',{className:'crm-debt'},el('small',{},item.balance>0?'مستحق عليه':item.balance<0?'رصيد لصالحه':'الرصيد'),el('strong',{className:item.balance>0?'crm-due':''},money.format(Math.abs(item.balance)/100)));
        const more=el('details',{className:'luxe-directory-more'},el('summary',{},'إجراءات'),el('div',{className:'luxe-directory-more-list'},...allowed.filter(a=>a.id!==primary?.id).map(a=>luxeActionButton(a))));
        const actions=el('div',{className:'crm-row-actions'},...(primary?[luxeActionButton(primary,'luxe-directory-primary'),el('small',{className:'luxe-directory-reason'},primary.reason)]:[]),more,quick('معاينة','arrow',()=>showPeek(item)));
        actions.lastChild.classList.add('luxe-peek-button');const row=el('article',{className:'crm-customer-row'},ident,info,debt,actions);row.dataset.customerId=item.id;
        row.addEventListener('click',e=>{if(!e.target.closest('button,a,summary,details'))showPeek(item);});return row;
      }
      const missing=[!item.phone?'الهاتف':null,!item.address?'العنوان':null].filter(Boolean);
      const name=el('button',{type:'button',className:'crm-name',onclick:()=>accounts.open(item.id)},item.name,uiIcon('arrow'));
      const ident=el('div',{className:'crm-ident'},el('span',{className:'crm-avatar'},item.name.trim().slice(0,2)),el('div',{},name,el('small',{},item.rep_email||'بدون تعيين'),el('small',{},item.address||'العنوان غير مسجل')));
      const info=el('div',{className:'crm-row-info'},el('small',{},'الهاتف'),el('bdi',{},item.phone||'—'),el('small',{},'آخر زيارة: '+(item.last_visit||'—')),el('small',{},'آخر بيع: '+(item.last_purchase?cairoDate.format(new Date(item.last_purchase.replace(' ','T')+'Z')):'لا توجد فاتورة')) ,item.last_receipt_at?el('small',{},'آخر تحصيل: '+money.format(item.last_receipt_amount/100)+' · '+cairoDate.format(new Date(item.last_receipt_at.replace(' ','T')+'Z'))):'',missing.length?el('small',{className:'crm-missing'},'ناقص: '+missing.join('، ')):'');
      const debt=el('div',{className:'crm-debt'},el('small',{},item.balance>0?'مستحق عليه':item.balance<0?'رصيد لصالحه':'الرصيد'),el('strong',{className:item.balance>0?'crm-due':''},money.format(Math.abs(item.balance)/100)),el('small',{},'متابعة تحصيل: '+(item.next_followup||'—')));
      const row=el('article',{className:'crm-customer-row'},ident,info,debt,el('div',{className:'crm-row-actions'},quick('الملف','users',()=>accounts.open(item.id)),...(canCollect?[quick('تحصيل','wallet',()=>luxePreview&&direct.receipt?direct.receipt(item.id):accounts.open(item.id,'receipt'))]:[]),quick('كشف حساب','chart',()=>accounts.open(item.id,'statement'))));
      if(luxePreview){row.dataset.customerId=item.id;row.addEventListener('click',e=>{if(!e.target.closest('button,a'))showPeek(item);});row.addEventListener('focusin',()=>showPeek(item));const preview=quick('معاينة','arrow',()=>showPeek(item));preview.classList.add('luxe-peek-button');row.querySelector('.crm-row-actions').prepend(preview);}return row;
    }):[el('div',{className:'crm-empty'},uiIcon('users'),el('strong',{},'لا توجد نتائج مطابقة'),el('small',{},'غيّر البحث أو الفلاتر.'),quick('مسح الفلاتر','refresh',reset))]));
    if(luxePreview){if(data.items.length){const header=el('div',{className:'luxe-directory-columns'},...['العميل','التواصل والنشاط','الرصيد','الإجراءات'].map(t=>el('span',{},t)));result.prepend(header);}for(const button of result.querySelectorAll('.crm-row-actions button')){button.title=button.textContent.trim();button.setAttribute('aria-label',button.textContent.trim());}showPeek(data.items.find(x=>x.id===peekId)||data.items[0]);}
    const pages=Math.max(1,Math.ceil(data.count/data.page_size));
    footer.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>load(page-1)},'السابق'),el('span',{},'صفحة '+page+' من '+pages),el('button',{type:'button',className:'secondary',disabled:page>=pages,onclick:()=>load(page+1)},'التالي'));
  }
  function reset(){query.value='';address.value='';focus.value='all';balance.value='all';contact.value='all';activity.value='all';days.value='30';repValue='';reps.value='';load(1);}
  async function load(destination=1){
    clearTimeout(timer);const ticket=++requestNumber;
    const fields={status:balance.value,search:query.value,contact:contact.value,rep:repValue,activity:activity.value,days:days.value,address:address.value,focus:focus.value};
    const params=new URLSearchParams({status:fields.status,search:fields.search,contact:fields.contact,activity:fields.activity,days:fields.days,page:String(destination)});if(role!=='rep'&&fields.rep)params.set('rep',fields.rep);if(luxePreview)params.set('operational','1');if(luxePreview&&fields.address)params.set('address',fields.address);if(luxePreview&&fields.focus!=='all')params.set('focus',fields.focus);
    count.textContent='جارٍ تحميل العملاء…';result.setAttribute('aria-busy','true');footer.replaceChildren();
    try{const data=await api(path+'/receivables?'+params);if(ticket!==requestNumber||!section.isConnected)return;page=data.page;reps.replaceChildren(el('option',{value:''},'كل المناديب'),...data.reps.map(rep=>el('option',{value:rep.id},rep.email)));reps.value=repValue;receivableFilters.set(path,fields);filterDetails.querySelector('summary').textContent='الفلاتر'+((fields.status!=='all'||fields.contact!=='all'||fields.activity!=='all'||fields.rep||fields.address||fields.focus!=='all')?' • نشطة':'');render(data);}
    catch(error){if(ticket===requestNumber&&section.isConnected){count.textContent=errorMessage(error);metrics.replaceChildren();result.replaceChildren(quick('إعادة المحاولة','refresh',()=>load(destination)));}}
    finally{if(ticket===requestNumber)result.removeAttribute('aria-busy');}
  }
  query.oninput=()=>{clearTimeout(timer);requestNumber++;timer=setTimeout(()=>load(1),300);};balance.onchange=contact.onchange=activity.onchange=days.onchange=focus.onchange=()=>load(1);address.oninput=()=>{clearTimeout(timer);requestNumber++;timer=setTimeout(()=>load(1),300);};reps.onchange=()=>{repValue=reps.value;load(1);};
  const filterDetails=el('details',{className:'crm-filter-details',open:!!(saved.status!=='all'||saved.contact&&saved.contact!=='all'||saved.activity&&saved.activity!=='all'||saved.rep)},el('summary',{},'الفلاتر'),el('div',{className:'crm-filters'},...(luxePreview?[]:[label('الرصيد',balance)]),...(luxePreview?[label('العنوان / المنطقة',address),label('حالة التشغيل',focus)]:[]),label('اكتمال التواصل',contact),label('نشاط الشراء',activity),label('فترة نشاط الشراء',days),...(role!=='rep'?[label('المندوب',reps)]:[]),quick('مسح','close',reset)));
  if(luxePreview){const tools=el('div',{className:'luxe-directory-tools'},label('بحث العملاء',query),label('الرصيد',balance),filterDetails,refreshButton);section.append(el('div',{className:'crm-title'},el('div',{},el('h2',{},'العملاء'),el('small',{},'دليل العملاء وإدارة العلاقات')),role==='owner'?el('div',{className:'crm-create-actions'},create,importBox):''),metrics,tools,quickFilters,count,split,footer,accounts.section);}
  else section.append(el('div',{className:'crm-title'},el('div',{},el('h2',{},'دليل العملاء'),el('small',{},'العملاء والأرصدة والمتابعات في مكان واحد')),refreshButton),el('div',{className:'crm-searchbar'},label('بحث العملاء',query),filterDetails),role==='owner'?el('div',{className:'crm-create-actions'},create,importBox):'',metrics,count,result,footer,accounts.section);
  queueMicrotask(()=>load());return section;
}

const quotationStates = {issued:'ساري',converted:'تحوّل لطلب',void:'ملغى',expired:'منتهي'};

function documentLink(path, kind, id, title, action = 'print') {
  return el('a',{href:path + '/' + kind + '/' + id + '/' + action,target:'_blank',rel:'noopener',
    className:'quote-link'},title);
}

function quotationLink(path, quote) {
  return documentLink(path,'quotations',quote.id,'عرض ' + quote.number);
}

// One catalog navigator, scoped to the caller's actual permitted product list.
function luxeProductTree(products,categories,renderItem){
  const names=new Map(categories.map(c=>[String(c.id),c.name]));
  const group=p=>p.category?String(p.category):'none';
  const counts=new Map();for(const p of products){const id=group(p);counts.set(id,(counts.get(id)||0)+1);}
  const groups=[...counts.keys()].map(id=>[id,names.get(id)||(id==='none'?'بدون تصنيف':'تصنيف غير متاح')]);
  const root=el('div',{className:'luxe-product-tree'}), search=input('product_tree_search','search',{required:false,placeholder:'بحث بالاسم أو الكود'});
  search.setAttribute('aria-label','بحث في شجرة المنتجات');search.removeAttribute('name');
  const nav=el('div',{className:'luxe-tree-folders'}), trail=el('div',{className:'luxe-tree-trail'}), list=el('div',{className:'luxe-tree-results'}), info=el('small',{className:'luxe-tree-info'});
  info.setAttribute('role','status');let selected='all',page=1;
  function draw(reset=false){
    if(reset)page=1;
    const q=orderSearchText(search.value),matching=products.filter(p=>(q||selected==='all'||group(p)===selected)&&(!q||orderSearchText([p.name,p.id,p.code||'',p.sku||'',names.get(group(p))||''].join(' ')).includes(q)));
    const catButton=(id,name)=>{const b=el('button',{type:'button',className:'secondary luxe-tree-folder',onclick:()=>{selected=id;search.value='';draw(true);}},uiIcon(id==='all'?'box':'folder'),el('span',{},name),el('small',{},String(id==='all'?products.length:counts.get(id))));b.dataset.treeCategory=id;b.setAttribute('aria-pressed',String(!q&&selected===id));return b;};
    nav.replaceChildren(catButton('all','كل التصنيفات'),...groups.map(([id,name])=>catButton(id,name)));
    trail.replaceChildren(el('button',{type:'button',className:'secondary luxe-tree-root',onclick:()=>{selected='all';search.value='';draw(true);}},'التصنيفات'),el('span',{},'‹'),el('strong',{},q?'نتائج البحث':selected==='all'?'كل المنتجات':groups.find(g=>g[0]===selected)?.[1]||'المنتجات'));
    const size=30,max=Math.max(1,Math.ceil(matching.length/size));page=Math.max(1,Math.min(page,max));
    info.textContent=matching.length+' صنف'+(max>1?' · صفحة '+page+' من '+max:'');
    list.replaceChildren(...(matching.length?matching.slice((page-1)*size,page*size).map(renderItem):[el('p',{className:'empty'},'لا توجد أصناف مطابقة')]),...(max>1?[el('div',{className:'luxe-tree-pager'},el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>{page--;draw();list.scrollTop=0;}},'السابق'),el('button',{type:'button',className:'secondary',disabled:page===max,onclick:()=>{page++;draw();list.scrollTop=0;}},'التالي'))]:[]));
  }
  search.oninput=()=>draw(true);search.onkeydown=e=>{if(e.key==='Enter')e.preventDefault();};root.append(el('div',{className:'luxe-tree-title'},el('strong',{},'شجرة المنتجات'),info),search,nav,trail,list);draw();return {root,draw};
}
// The original select remains the single source for FormData, values, units and onchange.
function luxeProductField(title,control,products,categories){
  if(!luxePreview)return label(title,control);
  const options=new Map([...control.options].map(o=>[o.value,o.textContent]));
  const permitted=products.filter(p=>options.has(String(p.id)));
  const details=el('details',{className:'luxe-product-field'}), current=el('span',{className:'luxe-tree-current'});
  const update=()=>{current.textContent=options.get(control.value)||'اختيار الصنف';};
  const tree=luxeProductTree(permitted,categories,p=>el('div',{className:'luxe-tree-choice'},el('span',{},p.name),el('button',{type:'button',className:'secondary',onclick:()=>{control.value=p.id;control.dispatchEvent(new Event('change',{bubbles:true}));details.open=false;update();tree.draw();}},control.value===String(p.id)?'مختار ✓':'اختيار')));
  control.addEventListener('change',update);update();control.hidden=true;
  details.append(el('summary',{},uiIcon('box'),current),tree.root);
  return el('div',{className:'luxe-product-field-wrap'},el('span',{className:'luxe-product-field-label'},title),control,details);
}

// C26: one invoice summary, integer cents, explicit distinction between draft and posted account values.
function luxeInvoiceDay(raw){
  if(!raw)return null;const text=String(raw).replace(' ','T');const date=new Date(/Z$|[+-]\d\d:\d\d$/.test(text)?text:text+'Z');return Number.isNaN(date.valueOf())?null:cairoDate.format(date);
}
function luxeInvoiceStamp(raw){if(!raw)return null;const text=String(raw).replace(' ','T');const date=new Date(/Z$|[+-]\d\d:\d\d$/.test(text)?text:text+'Z');return Number.isNaN(date.valueOf())?null:cairoTime.format(date);}
// Full, scoped account statement only. Never assume undated or incomplete entries are zero.
function madarDailyAccount(account,day){
  if(!day||!Number.isSafeInteger(account?.balance)||!Array.isArray(account?.entries)||account.period)return null;
  const result={opening:0,invoices:0,receipts:0,returns:0,other:0,closing:0};
  let total=0;
  for(const e of account.entries){
    const date=luxeInvoiceDay(e.posted_at);
    if(!date||!Number.isSafeInteger(e.debit)||!Number.isSafeInteger(e.credit)||e.debit<0||e.credit<0)return null;
    const net=e.debit-e.credit;total+=net;
    if(!Number.isSafeInteger(total))return null;
    if(date<day)result.opening+=net;
    else if(date===day){
      if(e.kind==='invoice')result.invoices+=net;
      else if(e.kind==='receipt')result.receipts-=net;
      else if(e.kind==='sale_return'||e.kind==='return'||e.kind==='sales_return')result.returns-=net;
      else result.other+=net;
    }
  }
  result.closing=result.opening+result.invoices-result.receipts-result.returns+result.other;
  return total===account.balance&&Object.values(result).every(Number.isSafeInteger)?result:null;
}
function madarTransactionCustomerMatches(customer,query){
  const q=orderSearchText(String(query||''));
  return [customer.name,customer.phone,customer.code,customer.address,customer.id].some(value=>orderSearchText(String(value||'')).includes(q));
}
function madarArabicAmount(value){
  return String(value).replace(/[٠-٩۰-۹]/g,digit=>String('٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹'.indexOf(digit)%10)).replace(/٫/g,'.');
}
function madarDailyAccountCard(account,day,title){
  const d=madarDailyAccount(account,day);
  const value=(n,signed=false)=>Number.isSafeInteger(n)?(signed?balanceText(n):money.format(n/100)):'غير متاح';
  const items=[['opening','الرصيد بداية اليوم',d?.opening,true],['invoices','فواتير اليوم',d?.invoices],['receipts','تحصيلات اليوم المسجلة',d?.receipts],['returns','مرتجعات اليوم',d?.returns],['other','صافي حركات أخرى',d?.other,true],['closing','الرصيد حتى آخر حركة في اليوم',d?.closing,true]];
  return el('section',{className:'madar-day-account'},el('div',{className:'madar-transaction-title'},el('h3',{},title),el('small',{},day||'تاريخ غير متاح')),el('div',{className:'madar-day-account-grid'},...items.map(([key,label,n,signed])=>{const cell=el('div',{className:'madar-account-fact'},el('small',{},label),el('strong',{},value(n,signed)));cell.dataset.dayField=key;if(Number.isSafeInteger(n))cell.dataset.amountMinor=String(n);return cell;})),el('p',{className:'madar-account-explanation'},d?'تحصيلات اليوم تشمل كل التحصيلات المسجلة لحساب العميل، ولا تُخصم مرة ثانية من الرصيد.':'لا يمكن تأكيد إجماليات اليوم من الحساب المتاح.'));
}
// The PG workspace returns one document total and first line reference; do not invent its line details.
function madarPostedOrder(order){return order.state==='invoiced'||order.state==='delivered';}
function madarPostedAccountButton(path,order){
  const dialog=el('dialog',{className:'sale-review madar-posted-account'});
  dialog.setAttribute('aria-label','حساب يوم الفاتورة');
  const content=el('div',{className:'sale-review-body'}),close=el('button',{type:'button',className:'secondary',onclick:()=>dialog.close()},'إغلاق');
  async function load(){
    content.replaceChildren(madarSkeleton('جارٍ تحميل حساب يوم الفاتورة…'));
    try{
      const account=await api(path+'/customers/'+order.customer+'/statement');
      if(!dialog.open)return;
      const first=account.entries?.find(e=>e.kind==='invoice'&&e.ref===order.first_line);
      const day=luxeInvoiceDay(first?.posted_at);
      content.replaceChildren(
        el('div',{className:'madar-transaction-customer'},el('span',{className:'madar-customer-avatar'},uiIcon('bag')),el('div',{},el('strong',{},order.customer_name),el('small',{},'فاتورة M-'+order.number))),
        el('div',{className:'madar-receipt-current'},el('small',{},'صافي هذه الفاتورة'),el('strong',{},money.format(order.total/100))),
        madarDailyAccountCard(day?account:null,day,'حساب العميل في يوم الفاتورة'),
        el('div',{className:'madar-receipt-current'},el('small',{},'الرصيد الحالي (قد يشمل أيامًا لاحقة)'),el('strong',{},Number.isSafeInteger(account.balance)?balanceText(account.balance):'غير متاح')),
        el('a',{href:path+'/sales-documents/'+order.id+'/print',target:'_blank',rel:'noopener',className:'quote-link'},'طباعة الفاتورة')
      );
    }catch(e){if(dialog.open)content.replaceChildren(el('p',{className:'error'},'تعذر تحميل الحساب: '+errorMessage(e)),el('button',{type:'button',className:'secondary',onclick:load},'إعادة المحاولة'));}
  }
  dialog.append(el('h2',{},'حساب يوم الفاتورة'),content,el('div',{className:'sale-review-actions'},close));
  const trigger=el('button',{type:'button',className:'secondary',onclick:()=>{document.body.append(dialog);dialog.showModal();load();}},'حساب يوم الفاتورة');
  dialog.addEventListener('close',()=>{dialog.remove();if(trigger.isConnected)trigger.focus({preventScroll:true});});
  return trigger;
}
function luxeInvoiceTotals(lines){
  const gross=lines.every(l=>Number.isSafeInteger(l.list_price)&&Number.isSafeInteger(l.paid_qty))?lines.reduce((s,l)=>s+l.list_price*l.paid_qty,0):null;
  const net=lines.reduce((s,l)=>s+l.total,0);return {gross,net,discount:gross===null?null:gross-net};
}
function luxeInvoiceSummary({name,title,lines,date,account=null,accountError='',mode='draft',direct=false,receipt=0,postedIds=[],reference='',print=null}){
  const {gross,net,discount}=luxeInvoiceTotals(lines), entries=account?.entries||[], today=cairoDate.format(new Date());
  const valid=Number.isSafeInteger(account?.balance)&&Array.isArray(account?.entries);
  const dated=valid&&entries.every(e=>luxeInvoiceDay(e.posted_at)!==null);
  const first=mode==='posted'?entries.find(e=>e.kind==='invoice'&&postedIds.includes(e.ref)):null;
  const day=mode==='posted'?luxeInvoiceDay(first?.posted_at):today;
  const prior=mode==='posted'?(first&&Number.isSafeInteger(first.balance)?first.balance-first.debit+first.credit:null):valid?account.balance:null;
  const dayReceipts=dated&&day?entries.filter(e=>e.kind==='receipt'&&luxeInvoiceDay(e.posted_at)===day).reduce((n,e)=>n+e.credit,0):null;
  const daily=operatingPreview?madarDailyAccount(account,day):null;
  const dayClosing=operatingPreview&&mode==='posted'?(daily?.closing??null):mode==='posted'&&dated&&day?entries.filter(e=>luxeInvoiceDay(e.posted_at)<=day).reduce((n,e)=>n+e.debit-e.credit,0):null;
  const inclusive=prior===null?null:prior+net;
  const closing=mode==='posted'?dayClosing:prior===null?null:direct?prior+net-receipt:prior;
  const fmt=n=>n===null||!Number.isSafeInteger(n)?'غير متاح':money.format(n/100);
  const balance=n=>n===null||!Number.isSafeInteger(n)?'غير متاح':money.format(Math.abs(n)/100)+(n>0?' على العميل':n<0?' لصالح العميل':'');
  const row=(key,label,value)=>{const r=el('div',{className:'luxe-invoice-row'},el('span',{},label),el('strong',{},value));r.dataset.invoiceField=key;return r;};
  const note=mode==='posted'?'الحساب السابق قبل ترحيل أول بند. التحصيل والرصيد حتى آخر حركة بتاريخ الفاتورة.':mode==='savedQuote'?'عرض سعر محفوظ لا يؤثر على الحساب. الحساب السابق هو الرصيد وقت المعاينة، وليس رصيدًا تاريخيًا للعرض.':direct?'الرصيد المتوقع بعد إصدار الفاتورة والتحصيل المصاحب. تحصيلات اليوم السابقة محسوبة بالفعل في الحساب السابق.':'الحساب السابق هو الرصيد الحالي وقت المراجعة. المستند لا يغيّر الرصيد قبل الفوترة؛ التحصيلات السابقة محسوبة فيه.';
  const rows=el('div',{className:'luxe-invoice-facts'},el('h3',{},title),el('p',{className:'luxe-invoice-note'},note),row('gross','الإجمالي قبل الخصم',fmt(gross)),row('discount','الخصم',fmt(discount)),row('net','الإجمالي بعد الخصم',fmt(net)),row('previous',mode==='posted'?'ح / سابق':'ح / سابق (وقت المعاينة)',balance(prior)),row('inclusive','الإجمالي شامل الحساب السابق',balance(inclusive)),row('collected',mode==='posted'?'إجمالي المحصل يوم الفاتورة':'إجمالي المحصل اليوم (مسجل)',fmt(operatingPreview?(daily?.receipts??null):dayReceipts)),...(receipt?[row('receipt',mode==='posted'?'تحصيل مصاحب للفاتورة':'تحصيل مصاحب عند الحفظ',fmt(receipt))]:[]));
  const lineNodes=lines.map(l=>{
    const pack=l.pack_size||1;
    const values=[['سعر القطعة',l.list_price],...(pack>1?[['سعر الكرتونة',l.list_price===null?null:l.list_price*pack]]:[]),['الصافي',l.total]];
    return el('article',{className:'luxe-invoice-item'},
      el('div',{className:'luxe-invoice-item-head'},el('strong',{},l.name),el('span',{className:'badge'},(l.paid_qty/pack)+(l.unit==='carton'?' كرتونة':' قطعة')+(l.bonus_qty?' + '+l.bonus_qty+' بونص':''))),
      el('div',{className:'luxe-invoice-item-values'},...values.map(([label,n])=>el('div',{},el('small',{},label),el('bdi',{},fmt(n))))),
      ...(l.discount_per_unit||l.allocated_discount?[el('small',{className:'luxe-invoice-note'},'خصم القطعة: '+fmt(l.discount_per_unit)+' · حصة الخصم العام: '+fmt(l.allocated_discount))]:[]));
  });
  const result=el('section',{className:'luxe-invoice-summary'},el('div',{className:'luxe-invoice-name'},el('h3',{},name),reference?el('small',{},reference):''),rows,el('div',{className:'luxe-invoice-balance'},row('closing',mode==='posted'?'رصيد العميل بنهاية يوم الفاتورة':direct?'الرصيد المتوقع بعد الحفظ':'الرصيد الحالي للعميل',balance(closing))),el('div',{className:'luxe-invoice-meta'},el('div',{},el('small',{},'الإجمالي'),el('strong',{},fmt(net))),el('div',{},el('small',{},mode==='posted'?'تاريخ الفاتورة':mode==='savedQuote'?'تاريخ المستند':'تاريخ المراجعة'),el('strong',{},date||'غير متاح'))),el('div',{className:'luxe-invoice-items-head'},el('h3',{},'الأصناف'),el('span',{className:'badge'},String(lines.length))),...lineNodes);
  if(operatingPreview&&mode==='posted')result.append(madarDailyAccountCard(account,day,'حساب العميل في يوم الفاتورة'));
  if(accountError)result.append(el('p',{className:'error',role:'status'},accountError));if(valid&&!dated)result.append(el('p',{className:'luxe-invoice-note'},'بعض الحركات بلا تاريخ صالح؛ إجماليات اليوم غير متاحة.'));
  if(print)result.append(print);return result;
}
function luxeSavedInvoice(path,doc){
  const quote=doc.kind==='quotations',posted=!quote&&doc.status==='invoiced';
  const dialog=el('dialog',{className:'sale-review luxe-saved-invoice'});dialog.setAttribute('aria-label','ملخص المستند');
  const body=el('div',{className:'sale-review-body'}),close=el('button',{type:'button',className:'secondary',onclick:()=>dialog.close()},'إغلاق');
  dialog.append(el('h2',{className:'luxe-review-heading'},quote?'بيان سعر':posted?'فاتورة بيع':'ملخص الطلب'),body,el('div',{className:'sale-review-actions'},close));
  const button=el('button',{type:'button',className:'secondary',onclick:async()=>{document.body.append(dialog);body.replaceChildren(el('p',{},'جارٍ تحميل حساب العميل…'));dialog.showModal();let account=null,accountError='';try{account=operatingPreview?await api(path+'/customers/'+doc.customer+'/statement'):(await api(path+'/customers/'+doc.customer+'/profile')).account;}catch(e){accountError='تعذر تحميل الحساب: '+errorMessage(e);}if(!dialog.open)return;
    const invoiceEntry=account?.entries.find(e=>e.kind==='invoice'&&doc.lines.some(l=>l.id===e.ref));
    body.replaceChildren(luxeInvoiceSummary({name:doc.customer_name,title:quote?'ملخص بيان السعر':posted?'ملخص الفاتورة':'ملخص الطلب',lines:doc.lines,date:posted?luxeInvoiceStamp(invoiceEntry?.posted_at):luxeInvoiceStamp(doc.created),account,accountError,mode:posted?'posted':quote?'savedQuote':'draft',receipt:doc.receipt_amount||0,postedIds:doc.lines.map(l=>l.id),reference:'M-'+doc.number,print:quote||posted?documentLink(path,'sales-documents',doc.id,'طباعة / حفظ PDF','print'):null}));}},'ملخص '+(quote?'بيان السعر':posted?'الفاتورة':'الطلب'));
  dialog.addEventListener('close',()=>dialog.remove());return button;
}
function salesComposer(path,data,locations,refresh,kind) {
  const quote=kind==='quotations', products=data.products.filter(p=>p.active), basket=new Map();
  const section=el('section',{className:'sales-composer'});
  if(!data.customers.length||!products.length){section.append(el('h2',{},quote?'عرض سعر جديد':'طلب جديد'),el('p',{className:'empty'},'أضف عميلًا وصنفًا نشطًا ضمن صلاحياتك أولًا.'));return section;}
  const customer=select('customer',data.customers.map(c=>[c.id,c.name]));
  const customerSearch=input('customer_search','search',{required:false,placeholder:operatingPreview?(data.customers.some(c=>c.phone||c.code)?'الاسم، الهاتف أو الكود':'اسم العميل أو المعرّف'):'بحث باسم العميل'});
  const source=select('stock_source',locations);
  const date=quote?input('valid_until','date',{required:false,min:cairoDate.format(new Date())}):input('expected_delivery_on','date',{required:false});
  const search=input('product_search','search',{required:false,placeholder:'ابحث باسم الصنف أو المعرّف'});
  const category=select('category',[['all','كل التصنيفات'],['none','بدون تصنيف'],...(data.product_categories||[]).map(c=>[c.id,c.name])]);
  const catalog=el('div',{className:'sale-catalog'}), cart=el('div',{className:'sale-cart'}), totals=el('div',{className:'sale-totals'});
  const draftFeedback=el('div',{className:'madar-draft-feedback',role:'status',hidden:true});
  const customerContext=el('div',{className:'madar-transaction-customer',role:'status'});
  const customerHint=el('p',{className:'madar-transaction-hint',role:'status',hidden:true});
  let selectedCustomer=customer.value;
  function showCustomer(){const c=data.customers.find(x=>x.id===customer.value);customerContext.replaceChildren(...(c?[el('span',{className:'madar-customer-avatar'},uiIcon('users')),el('div',{},el('strong',{},c.name),el('small',{},[c.phone,c.address].filter(Boolean).join(' · ')||'لا توجد بيانات اتصال'))]:[el('small',{},'اختار العميل')]));}
  const summary=el('div',{className:'sale-summary'}), message=el('p',{className:'sale-message'});message.setAttribute('role','status');
  const review=el('dialog',{className:'sale-review'});review.setAttribute('aria-label','مراجعة المستند الموحد'); const reviewBody=el('div',{className:'sale-review-body'});
  const confirm=el('button',{type:'button'},'تأكيد الحفظ'), back=el('button',{type:'button',className:'secondary',onclick:()=>review.close()},'رجوع');
  const reviewButton=el('button',{type:'button',onclick:openReview},'مراجعة وحفظ');
  const positions=new Map(data.stock_custody.positions.map(p=>[p.rep+':'+p.product,p.stock-p.reserved]));
  const available=p=>data.role==='rep'&&source.value==='main'?null:(positions.get(source.value+':'+p.id)||0);
  const price=n=>money.format(n/100);
  const limits=data.commercial_policy||{rep_discount_bps:0,rep_bonus_bps:0};
  const canDiscount=data.role!=='rep'||limits.rep_discount_bps>0,canBonus=data.role!=='rep'||limits.rep_bonus_bps>0;
  const tier=()=>data.customers.find(c=>c.id===customer.value)?.price_tier||'standard';
  const unitPrice=p=>p[tier()+'_price']||p.price;
  const paid=x=>x.qty*(x.unit==='carton'?x.p.pack_size:1);
  const shipped=x=>paid(x)+x.bonus;
  const lineValue=x=>(unitPrice(x.p)-x.discount)*paid(x);
  const docDiscount=amount('document_discount','');docDiscount.required=false;
  const docValue=()=>docDiscount.value===''?0:docDiscount.checkValidity()?cents(docDiscount.value):NaN;
  const payment=amount('receipt_amount','');payment.required=false;
  const direct=!quote&&!data.flow.approval&&!data.flow.fulfillment;
  const canCollect=data.access_config?.write==null||data.access_config.write.includes('collections');
  if(operatingPreview){payment.oninput=()=>{payment.value=madarArabicAmount(payment.value);};docDiscount.addEventListener('input',()=>{docDiscount.value=madarArabicAmount(docDiscount.value);});}
  const subtotal=()=>Array.from(basket.values()).reduce((sum,x)=>sum+lineValue(x),0);
  const total=()=>subtotal()-docValue();
  const btn=(title,fn,cls='secondary')=>el('button',{type:'button',className:cls,onclick:fn},title);
  let pending=null,busy=false,tree=null,reviewTicket=0;
  function clearDraftFeedback(){draftFeedback.hidden=true;draftFeedback.replaceChildren();}
  function draftChanged(message,undo){
    if(!operatingPreview)return;
    draftFeedback.hidden=false;
    draftFeedback.replaceChildren(el('span',{},message),...(undo?[btn('تراجع',undo)]:[]));
  }
  function saleItem(p){
    const stock=available(p);const add=btn(basket.has(p.id)?'مضاف ✓':'+ إضافة',()=>{if(!basket.has(p.id)&&basket.size<30){basket.set(p.id,{p,qty:1,discount:0,unit:'piece',bonus:0});renderCart();productList();draftChanged('أضيف '+p.name+' إلى المسودة.');}});add.disabled=basket.has(p.id)||basket.size>=30||busy;
    return el('div',{className:'sale-product'},el('div',{},el('strong',{},p.name),el('small',{},price(unitPrice(p))+(quote||stock===null?'':' · متاح '+stock)),...(luxePreview&&p.pack_size>1?[el('small',{},'كرتونة: '+p.pack_size+' قطعة · '+price(unitPrice(p)*p.pack_size))]:[])),add);
  }
  function productList(){
    if(luxePreview){if(!tree){tree=luxeProductTree(products,data.product_categories||[],saleItem);catalog.replaceChildren(tree.root);}else tree.draw();return;}
    const q=orderSearchText(search.value), cat=category.value;
    const matching=products.filter(p=>(cat==='all'||(cat==='none'?!p.category:p.category===cat))&&orderSearchText([p.name,p.id].join(' ')).includes(q));
    catalog.replaceChildren(...(matching.length?matching.slice(0,60).map(saleItem):[el('p',{className:'empty'},'لا توجد أصناف مطابقة')]),...(matching.length>60?[el('small',{},'أول 60 نتيجة؛ استخدم البحث لتضييق القائمة.')]:[]));
  }
  function updateTotal(){
    const valid=Number.isSafeInteger(docValue())&&docValue()>=0&&total()>0;
    totals.replaceChildren(el('small',{},basket.size+' صنف · '+Array.from(basket.values()).reduce((s,x)=>s+shipped(x),0)+' قطعة شاملة البونص'),el('strong',{},valid?price(total()):'—'));
    reviewButton.disabled=busy||!basket.size||!customer.value||!valid||Array.from(basket.values()).some(x=>!Number.isInteger(x.qty)||x.qty<1||!Number.isInteger(x.bonus)||x.bonus<0||shipped(x)>10000||!Number.isSafeInteger(x.discount)||x.discount<0||x.discount>=unitPrice(x.p));
  }
  function renderCart(){cart.replaceChildren(...(basket.size?Array.from(basket.values()).map(x=>{
    const qty=input('qty','number',{min:1,max:10000,step:1,value:String(x.qty)});qty.setAttribute('aria-label','كمية '+x.p.name);
    const unit=select('unit',[['piece','قطعة'],...(x.p.pack_size>1?[['carton','كرتونة ('+x.p.pack_size+' قطعة)']]:[])],x.unit);
    const bonus=input('bonus_qty','number',{min:0,max:9999,step:1,value:String(x.bonus)});bonus.required=false;
    const lineTotal=el('strong',{},price(lineValue(x)));
    const units=el('small',{className:'madar-line-units'},'');
    const showUnits=()=>{units.textContent=Number.isSafeInteger(paid(x))&&Number.isSafeInteger(shipped(x))?'الكمية المباعة '+paid(x)+' قطعة · إجمالي الصرف '+shipped(x)+' قطعة':'راجع الكمية';};showUnits();
    const discount=amount('discount',String(x.discount/100));discount.required=false;discount.setAttribute('aria-label','خصم القطعة '+x.p.name);
    function change(){if(operatingPreview)discount.value=madarArabicAmount(discount.value);x.qty=qty.valueAsNumber;x.unit=unit.value;x.bonus=bonus.value===''?0:bonus.valueAsNumber;x.discount=discount.value===''?0:discount.checkValidity()?cents(discount.value):NaN;lineTotal.textContent=Number.isFinite(lineValue(x))?price(lineValue(x)):'—';showUnits();updateTotal();}
    qty.oninput=discount.oninput=bonus.oninput=change;unit.onchange=change;
    const remove=btn('حذف',()=>{
      if(busy)return;
      const before=Array.from(basket.entries()),removed=x.p.id;
      basket.delete(removed);renderCart();productList();
      draftChanged('حذف '+x.p.name+' من المسودة.',()=>{
        if(busy||basket.has(removed)||basket.size>=30)return;
        const current=new Map(basket);current.set(removed,x);basket.clear();
        // Preserve all existing draft edits and original line order.
        for(const [id] of before)if(current.has(id)){basket.set(id,current.get(id));current.delete(id);}
        for(const [id,line] of current)basket.set(id,line);
        renderCart();productList();draftChanged('تمت استعادة الصنف في المسودة.');
      });
    });remove.disabled=busy;qty.disabled=busy;
    return el('div',{className:'sale-cart-row'},el('div',{},el('strong',{},x.p.name),el('small',{},price(unitPrice(x.p))+' / قطعة'),...(operatingPreview?[units]:[])),label('الكمية',qty),label('وحدة البيع',unit),...(canDiscount?[label('خصم القطعة (ج.م)',discount)]:[]),...(canBonus?[label('بونص (قطع)',bonus)]:[]),el('div',{className:'commercial-line-total'},el('small',{},'صافي البند قبل الخصم العام'),lineTotal),remove);
  }):[el('p',{className:'empty'},'اختار الأصناف لإضافتها هنا.') ]));updateTotal();}
  function openReview(){
    if(reviewButton.disabled)return;
    const lines=Array.from(basket.values()).map(x=>({product:x.p.id,qty:x.qty,unit:x.unit,expected_pack_size:x.unit==='carton'?x.p.pack_size:1,bonus_qty:x.bonus,expected_unit_price:unitPrice(x.p),discount_per_unit:x.discount}));
    pending={customer:customer.value,lines,document_discount:docValue()};
    if(quote){if(date.value)pending.valid_until=date.value;}else{pending.stock_source=source.value;if(data.flow.fulfillment&&date.value)pending.expected_delivery_on=date.value;}
    if(direct&&canCollect&&payment.value){if(!payment.checkValidity()||cents(payment.value)<=0){payment.reportValidity();return;}pending.receipt_amount=cents(payment.value);}
    if((quote||data.flow.fulfillment)&&!date.checkValidity()){date.reportValidity();return;}
    const warnings=!quote&&(!data.flow.approval)?Array.from(basket.values()).filter(x=>available(x.p)!==null&&shipped(x)>available(x.p)):[];
    if(!luxePreview){
    reviewBody.replaceChildren(el('h3',{},data.customers.find(c=>c.id===customer.value)?.name||''),el('p',{},'مستند موحد · '+lines.length+' بند'),...Array.from(basket.values()).map(x=>el('div',{className:'sale-review-line'},el('span',{},x.p.name+' × '+x.qty+(x.unit==='carton'?' كرتونة':' قطعة')+(x.bonus?' + '+x.bonus+' بونص':'')),el('strong',{},price(lineValue(x))))),el('div',{className:'sale-review-line'},el('strong',{},'الصافي بعد خصم المستند'),el('strong',{},price(total()))),...(pending.receipt_amount?[el('p',{},'تحصيل على حساب العميل: '+price(pending.receipt_amount))]:[]),...(warnings.length?[el('p',{className:'error'},'المخزون المتاح غير كافٍ لبعض الأصناف. راجع الكميات.')]:[]));
    confirm.disabled=!!warnings.length;message.textContent='';review.showModal();
      return;
    }
    const ticket=++reviewTicket;const draft=pending;
    let cumulative=0n,allocated=0n;
    const detail=Array.from(basket.values()).map(x=>{cumulative+=BigInt(lineValue(x));const target=BigInt(docValue())*cumulative/BigInt(subtotal());const share=Number(target-allocated);allocated=target;return {name:x.p.name,paid_qty:paid(x),unit:x.unit,pack_size:x.unit==='carton'?x.p.pack_size:1,bonus_qty:x.bonus,list_price:unitPrice(x.p),discount_per_unit:x.discount,allocated_discount:share,total:lineValue(x)-share};});
    const render=(account,accountError='')=>reviewBody.replaceChildren(luxeInvoiceSummary({name:data.customers.find(c=>c.id===draft.customer)?.name||'',title:quote?'ملخص بيان السعر':'ملخص '+(direct?'الفاتورة':'الطلب'),lines:detail,date:cairoDate.format(new Date()),account,accountError,direct,receipt:draft.receipt_amount||0}),...(warnings.length?[el('p',{className:'error'},'المخزون المتاح غير كافٍ لبعض الأصناف. راجع الكميات.')]:[]));
    confirm.disabled=true;message.textContent='';render(null,'جارٍ تحميل حساب العميل…');
    if(operatingPreview)reviewBody.prepend(madarSkeleton('جارٍ التحقق من حساب العميل…'));
    review.showModal();
    const customerPath=path+'/customers/'+draft.customer;
    const account=data.mode==='postgres_staging'
      ? api(customerPath+'/statement')
      : api(customerPath+'/profile').then(profile=>profile.account);
    account.then(statement=>{if(ticket===reviewTicket&&review.open)render(statement);}).catch(e=>{if(ticket===reviewTicket&&review.open)render(null,'تعذر تحميل الحساب؛ لا يمكن تأكيد الأرصدة: '+errorMessage(e));}).finally(()=>{if(ticket===reviewTicket&&review.open)confirm.disabled=!!warnings.length;});
  }
  confirm.onclick=async()=>{if(!pending||busy)return;busy=true;confirm.disabled=true;back.disabled=true;message.textContent='جارٍ الحفظ…';
    if(operatingPreview){confirm.dataset.pending='true';confirm.setAttribute('aria-busy','true');}
    try{await refresh('/sales-documents/'+kind,pending,'تم حفظ المستند الموحد بنجاح.',true);review.close();basket.clear();pending=null;clearDraftFeedback();}
    catch(e){message.textContent=errorMessage(e);confirm.disabled=false;}
    finally{busy=false;back.disabled=false;delete confirm.dataset.pending;confirm.removeAttribute('aria-busy');updateTotal();}
  };
  review.oncancel=e=>{if(busy)e.preventDefault();};
  review.addEventListener('close',()=>{if(!review.open)reviewTicket++;});
  customerSearch.oninput=()=>{
    const selected=customer.value,q=orderSearchText(customerSearch.value);
    if(operatingPreview){
      const matches=data.customers.filter(c=>madarTransactionCustomerMatches(c,q));
      customer.replaceChildren(...data.customers.filter(c=>c.id===selected||matches.includes(c)).map(c=>el('option',{value:c.id},c.name)));
      customer.value=selected;customerHint.hidden=matches.length>0;customerHint.textContent=matches.length?'':'لا توجد نتائج مطابقة.';return;
    }
    const matches=data.customers.filter(c=>orderSearchText(c.name).includes(q)||c.id===selected);customer.replaceChildren(...matches.map(c=>el('option',{value:c.id},c.name)));customer.value=matches.some(c=>c.id===selected&&orderSearchText(c.name).includes(q))?selected:(matches.find(c=>orderSearchText(c.name).includes(q))?.id||'');renderCart();productList();
  };
  customer.onchange=()=>{if(operatingPreview&&(basket.size||payment.value.trim()||docDiscount.value.trim())&&customer.value!==selectedCustomer){customer.value=selectedCustomer;customerHint.hidden=false;customerHint.textContent='أكمل أو امسح مسودة البيع قبل تغيير العميل.';return;}selectedCustomer=customer.value;customerHint.hidden=true;showCustomer();clearDraftFeedback();renderCart();productList();};docDiscount.oninput=updateTotal;source.onchange=productList;search.oninput=category.onchange=productList;
  summary.append(totals,reviewButton);review.append(el('h2',{className:'luxe-review-heading'},'مراجعة المستند الموحد'),reviewBody,message,el('div',{className:'sale-review-actions'},back,confirm));
  section.append(el('div',{className:'v2-section-head'},el('div',{},el('h2',{},quote?'عرض سعر جديد':'طلب جديد'),el('small',{},'مستند واحد · بنود متعددة'))),el('div',{className:'sale-setup'},label('بحث العميل',customerSearch),label('العميل',customer),...(operatingPreview?[customerHint,customerContext]:[]),...(!quote?[label('مصدر البضاعة',source)]:[]),...(quote||data.flow.fulfillment?[label(quote?'صالح حتى':'ميعاد التسليم',date)]:[])),el('div',{className:'sale-workspace'},el('div',{className:'sale-pane'},...(luxePreview?[]:[el('h3',{},'دليل الأصناف'),el('div',{className:'sale-filters'},label('بحث',search),label('التصنيف',category))]),catalog),el('div',{className:'sale-pane'},el('h3',{},'الأصناف المختارة'),...(operatingPreview?[draftFeedback]:[]),cart)),...(canDiscount?[label('خصم إجمالي المستند (ج.م)',docDiscount)]:[]),...(direct&&canCollect?[label('تحصيل مصاحب (ج.م) · اختياري',payment)]:[]),summary,review);
  section.luxeChooseCustomer=cid=>{
    if(!data.customers.some(c=>c.id===cid))return false;
    if(customer.value===cid)return true;
    if(basket.size||busy||(operatingPreview&&(payment.value.trim()||docDiscount.value.trim())))return false;
    customerSearch.value='';customer.replaceChildren(...data.customers.map(c=>el('option',{value:c.id},c.name)));customer.value=cid;customer.dispatchEvent(new Event('change'));return true;
  };
  showCustomer();productList();renderCart();return section;
}

function salesRecords(headers,records,layout){
  // One set of actual action nodes; CSS switches between compact row/card layouts.
  if(!records.length)return el('p',{className:'empty'},'مفيش سجلات لسه.');
  return el('div',{className:'sale-records'},records.map(row=>el('article',{className:'sale-record'},
    el('div',{className:'sale-record-title'},el('strong',{},row[layout.title]),el('small',{},row[layout.description])),
    el('div',{className:'sale-record-value'},el('strong',{},row[layout.amount]),row[layout.state]),
    el('details',{className:'sale-record-details'},el('summary',{},'التفاصيل والإجراءات'),el('dl',{},layout.details.flatMap(i=>[el('dt',{},headers[i]),el('dd',{},row[i])])),el('div',{className:'sale-record-actions'},row[layout.action])))));
}

function quotationsPanel(path, data, locations, refresh) {
  const controls = [salesComposer(path,data,locations,refresh,'quotations')];
  const grouped=unifiedRows(data.quotations,data.sales_documents,'quotations');
  const rows = grouped.map(quote => {
    const link = quote.group?documentLink(path,'sales-documents',quote.group.id,'عرض M-'+quote.group.number):quotationLink(path,quote);
    const endpoint = '/quotations/' + quote.id;
    const actions = luxePreview&&quote.group?[luxeSavedInvoice(path,quote.group)]:[];
    if ((!luxePreview||luxeActionAllowed(data.access_config,'sales'))&&quote.status === 'issued') {
      const conversion = [label('مصدر البضاعة',select('stock_source',locations))];
      if (data.flow.fulfillment) conversion.push(deliveryDateField());
      actions.push(form(conversion, 'تحويل لطلب', fields =>
        refresh(endpoint + '/convert',fields,'تم تحويل عرض السعر لطلب بالسعر المعروض.',true)));
    }
    if ((!luxePreview||luxeActionAllowed(data.access_config,'sales'))&&(quote.status === 'issued' || quote.status === 'expired')) {
      actions.push(form([], 'إلغاء العرض', () => refresh(endpoint + '/void',{},'تم إلغاء العرض.',true)));
    }
    if (quote.order_id) actions.push(el('bdi',{title:quote.order_id},quote.order_id.slice(0,8)));
    return [link,quote.customer_name,quote.product_name,String(quote.qty),quote.group?'متعدد':money.format(quote.unit_price/100),
      money.format(quote.total/100),quote.valid_until || '—',
      el('span',{className:'badge'},quotationStates[quote.status]),
      actions.length ? el('div',{className:'toolbar'},actions) : '—'];
  });
  const headers=['العرض','العميل','الصنف','الكمية','سعر الوحدة','الإجمالي','صالح حتى','الحالة','الإجراء / مرجع الطلب'];
  const search=input('quote_search','search',{required:false,placeholder:'اسم العميل أو الصنف'});
  const state=select('quote_state',[['','كل الحالات'],...Object.entries(quotationStates)]);
  const records=el('div');
  function render(){const q=orderSearchText(search.value);const indices=rows.map((_,i)=>i).filter(i=>(!state.value||grouped[i].status===state.value)&&orderSearchText(rows[i][1]+' '+rows[i][2]).includes(q));records.replaceChildren(salesRecords(headers,indices.map(i=>rows[i]),{title:1,description:2,amount:5,state:7,action:8,details:[0,3,4,6]}));records.querySelectorAll('.sale-record').forEach((r,i)=>r.dataset.quoteId=grouped[indices[i]].id);}
  search.oninput=state.onchange=render;render();
  const section=panel('عروض الأسعار', ...controls,el('h3',{},'سجل عروض الأسعار'),el('div',{className:'sale-filters'},label('بحث',search),label('الحالة',state)), records);
  section.luxeQuoteRow=id=>{search.value=state.value='';render();return [...records.querySelectorAll('.sale-record')].find(r=>r.dataset.quoteId===id);};
  return section;
}

function deliveryForm(orderId, refresh, canCollect = true) {
  const payment = amount('receipt_amount');
  payment.required = false;
  return form([
    label('اسم المستلم',input('recipient','text',{required:false,maxLength:120})),
    label('ملاحظة التسليم',input('delivery_note','text',{required:false,maxLength:250})),
    ...(canCollect?[label('تحصيل وقت التسليم بالجنيه (اختياري)',payment)]:[])
  ],'تأكيد التسليم',fields => {
    const data = {};
    if (fields.recipient.trim()) data.recipient = fields.recipient.trim();
    if (fields.delivery_note.trim()) data.delivery_note = fields.delivery_note.trim();
    if (canCollect && fields.receipt_amount) data.receipt_amount = cents(fields.receipt_amount);
    const message = canCollect && fields.receipt_amount
      ? 'تم تسليم الطلب وإصدار الفاتورة وتسجيل التحصيل على حساب العميل.'
      : 'تم تسليم الطلب وإصدار الفاتورة.';
    return refresh('/orders/'+orderId+'/deliver',data,message,true);
  });
}

// Manual visit workspace. A local elapsed timer is not GPS evidence or a persisted visit duration.
const luxeVisitDrafts=new Map();
function luxeVisitWorkspace(path,data,{openSale,openCollection,openFollowup,onNavigate,onSaved}){
  const key=JSON.stringify([user.email,path]);
  const can=k=>luxeActionAllowed(data.access_config,k);
  const get=()=>luxeVisitDrafts.get(key);let onChange=()=>{};
  const d=el('dialog',{className:'luxe-visit-dialog'});
  d.setAttribute('aria-label','زيارة نشطة');
  let timer=null,evidenceTimer=null,evidenceGeneration=0,evidenceVisibility=null,working=false;
  const stopTimer=()=>{clearInterval(timer);clearInterval(evidenceTimer);if(evidenceVisibility)document.removeEventListener('visibilitychange',evidenceVisibility);evidenceVisibility=null;timer=null;evidenceTimer=null;evidenceGeneration++;};
  d.addEventListener('close',stopTimer);
  d.addEventListener('cancel',e=>{if(working)e.preventDefault();});
  const action=(title,icon,fn,cls='')=>el('button',{type:'button',className:'secondary luxe-visit-action '+cls,onclick:fn},uiIcon(icon),el('span',{},title));
  function render(draft){
    stopTimer();
    const clock=el('bdi',{className:'luxe-visit-clock'}),fix=el('strong',{className:'luxe-visit-fix'},draft.fix?Math.round(draft.fix.accuracy)+' م':'—'),
      gps=el('strong',{className:'luxe-visit-gps'},draft.fix?'قراءة موقع':'غير متحقق'),
      message=el('p',{className:'luxe-visit-message',role:'status'});
    const gpsDuration=el('bdi',{className:'luxe-evidence-duration'},'—'), gpsState=el('span',{className:'luxe-evidence-state'},'جارٍ التحقق من جلسة التتبع…'), gpsUpdated=el('small',{},'لا تُضاف المدة المرصودة إلى الزيارة اليدوية تلقائيًا.');
    const evidence=el('div',{className:'luxe-evidence',role:'status'},el('div',{className:'luxe-evidence-label'},uiIcon('pin'),el('span',{},'مدة التواجد المرصودة'),gpsDuration),gpsState,gpsUpdated);
    const generation=evidenceGeneration;let fetching=false;
    async function readEvidence(){
      if(fetching||!d.open||!d.isConnected||document.hidden||generation!==evidenceGeneration)return;
      if(!draft.customerId){gpsState.textContent='لا يوجد معرّف عميل متاح للتحقق.';return;}
      fetching=true;
      try{
        const e=await api(path+'/customers/'+encodeURIComponent(draft.customerId)+'/tracking-evidence');
        if(generation!==evidenceGeneration||!d.open)return;
        const states={no_session:'لا توجد جلسة تتبع نشطة',waiting:'في انتظار قراءات التتبع',stale:'آخر قراءة قديمة · التواجد غير مؤكد',uncertain:'القراءة غير موثوقة',not_confirmed:'التواجد لدى هذا العميل غير مؤكد',observed:'تواجد مرصود · لم تُعتمد الزيارة بعد'};
        gpsState.textContent=states[e.state]||'التواجد غير مؤكد';
        evidence.dataset.state=e.state;
        const sec=e.state==='observed'&&Number.isFinite(e.observed_duration_ms)?Math.max(0,Math.floor(e.observed_duration_ms/1000)):null;
        gpsDuration.textContent=sec===null?'—':[Math.floor(sec/3600),Math.floor(sec/60)%60,sec%60].map(v=>String(v).padStart(2,'0')).join(' : ');
        gpsUpdated.textContent=e.observed_until_at?'آخر قراءة: '+new Date(e.observed_until_at).toLocaleTimeString('ar-EG',{timeZone:'Africa/Cairo',hour:'2-digit',minute:'2-digit',second:'2-digit'}):'لا توجد مدة مرصودة حتى الآن.';
      }catch(err){if(generation===evidenceGeneration&&d.open){evidence.dataset.state='unavailable';gpsDuration.textContent='—';gpsState.textContent='تعذّر تحديث أدلة التتبع';gpsUpdated.textContent='تحقق من الاتصال بالخادم.';}}
      finally{fetching=false;}
    }
    function tick(){if(!d.isConnected||!d.open){stopTimer();return;}const sec=Math.max(0,Math.floor((Date.now()-draft.started)/1000));clock.textContent=[Math.floor(sec/3600),Math.floor(sec/60)%60,sec%60].map(v=>String(v).padStart(2,'0')).join(' : ');}
    const close=()=>{if(!working)d.close();};
    const result=select('visit_result',[['','اختر نتيجة الزيارة'],['تمت الزيارة','تمت الزيارة'],['تم الاتفاق','تم الاتفاق'],['تحتاج متابعة','تحتاج متابعة'],['لم يتم اللقاء','لم يتم اللقاء']],draft.result||'');result.required=true;result.onchange=()=>{draft.result=result.value;};
    const notes=input('visit_notes','text',{required:false,maxLength:180,placeholder:'ملاحظات إضافية (اختياري)',value:draft.notes||''});notes.oninput=()=>{draft.notes=notes.value;};
    const locationButton=action('تحديث الموقع','pin',async()=>{if(working)return;working=true;locationButton.disabled=true;message.textContent='جارٍ التقاط الموقع…';try{draft.fix=await captureVisitLocation();fix.textContent=Math.round(draft.fix.accuracy)+' م';gps.textContent='قراءة موقع';message.textContent='المطابقة الجغرافية يقررها الخادم عند الحفظ.';}catch(e){draft.fix=null;fix.textContent='—';gps.textContent='غير متحقق';message.textContent=errorMessage(e);}finally{working=false;locationButton.disabled=false;}},'luxe-visit-location');
    const resumeAction=(fn)=>()=>{if(working||!draft.customerId)return;fn(draft.customerId);};
    const visitActions=[{id:'customer.order',title:'بيع',icon:'bag',allowed:!!draft.customerId&&can('sales'),run:resumeAction(openSale)},{id:'customer.collection',title:'تحصيل',icon:'wallet',allowed:!!draft.customerId&&can('collections'),run:resumeAction(openCollection)},{id:'customer.followups',title:'متابعة',icon:'calendar',allowed:!!draft.customerId&&can('field'),run:resumeAction(openFollowup)}];
    const visitButtons=()=>luxeActionOrder(path,'visit:rep',visitActions).map(a=>luxeActionButton(a,'secondary luxe-visit-action'));
    const operations=el('div',{className:'luxe-visit-operations'},el('strong',{},'إجراءات تمت خلال الجلسة'),...(draft.operations?.length?draft.operations.map(x=>el('div',{className:'luxe-visit-operation'},uiIcon('check'),el('span',{},x.label),el('small',{},new Date(x.time).toLocaleTimeString('ar-EG',{timeZone:'Africa/Cairo',hour:'2-digit',minute:'2-digit'})))):[el('small',{},'لم يتم حفظ إجراءات من هذه الجلسة بعد.')]),el('small',{},'سجل محلي للجلسة؛ المستندات محفوظة بحساب العميل.'));
    const save=el('button',{type:'submit',className:'luxe-visit-finish'},uiIcon('check'), 'إنهاء الزيارة وحفظها');
    const editor=el('form',{className:'luxe-visit-editor',onsubmit:async e=>{e.preventDefault();if(working)return;working=true;save.disabled=true;message.textContent='جارٍ حفظ الزيارة…';try{
      const intent={visit_draft:draft.id};const pendingKey=JSON.stringify([user.email,path+'/visits',intent]);
      let body=draft.pending&&sessionStorage.getItem(pendingKey)?draft.pending:null;
      if(!body){const policy=await api(path+'/fieldwork?'+new URLSearchParams({week:cairoDate.format(new Date())}));
      body={...(draft.planId?{plan_item:draft.planId}:{customer:draft.customerId}),notes:[result.value,notes.value.trim()].filter(Boolean).join(' · ')};
      if(policy.location_required)body.location=await captureVisitLocation();draft.pending=body;}
      await api(path+'/visits',body,true,intent);
      sessionStorage.removeItem(JSON.stringify([user.email,path+'/visits',intent]));
      luxeVisitDrafts.delete(key);onChange();d.close();await onSaved();
    }catch(e){message.textContent=errorMessage(e);}finally{working=false;save.disabled=false;}}},label('نتيجة الزيارة',result),el('div',{className:'luxe-visit-actions'},...visitButtons()),el('details',{className:'luxe-visit-notes',open:!!draft.notes},el('summary',{},'إضافة ملاحظات'),label('الملاحظات',notes)),save);
    const discard=el('button',{type:'button',className:'secondary luxe-visit-discard',onclick:()=>{if(draft.pending&&sessionStorage.getItem(JSON.stringify([user.email,path+'/visits',{visit_draft:draft.id}]))){message.textContent='حالة الحفظ غير مؤكدة. أعد محاولة الحفظ أولًا لتجنب تكرار الزيارة.';return;}if(!working&&confirm('إلغاء المسودة دون تسجيل زيارة؟')){luxeVisitDrafts.delete(key);onChange();d.close();}}},'إلغاء المسودة');
    const dockAction=(title,icon,run,primary=false)=>el('button',{type:'button',className:'secondary luxe-dock-action'+(primary?' luxe-dock-primary':''),onclick:run},uiIcon(icon),el('span',{},title));
    const navigate=(id)=>()=>{if(!working){d.close();onNavigate(id);}};
    const addPanel=el('div',{className:'luxe-visit-quick-sheet',hidden:true},el('strong',{},'إجراء للعميل'),...visitButtons());
    const add=dockAction('إضافة','plus',()=>{addPanel.hidden=!addPanel.hidden;add.setAttribute('aria-expanded',String(!addPanel.hidden));},true);add.setAttribute('aria-expanded','false');add.disabled=!draft.customerId;
    const dock=el('nav',{className:'luxe-profile-dock luxe-visit-dock'},dockAction('يومي','calendar',navigate('today')),dockAction('العملاء','users',navigate('customers')),add,dockAction('البيع','bag',navigate('sales')),dockAction('العهدة','wallet',navigate('cash')));dock.setAttribute('aria-label','تنقل الزيارة');
    d.replaceChildren(el('header',{className:'luxe-visit-head'},action('رجوع','arrow',close,'luxe-visit-back'),el('h2',{},'زيارة نشطة'),uiIcon('pin')),
      el('main',{className:'luxe-visit-content'},el('div',{className:'luxe-visit-identity'},el('span',{className:'luxe-visit-emblem'},uiIcon('store')),el('div',{},el('h3',{},draft.name),el('small',{},draft.address|| (draft.planId?'زيارة مخططة':'زيارة خارج الخطة')))),
      el('div',{className:'luxe-visit-sensors'},el('div',{},uiIcon('pin'),el('small',{},'قراءة الهاتف اليدوية'),gps),el('div',{},uiIcon('target'),el('small',{},'دقة القراءة اليدوية'),fix)),locationButton,
      el('div',{className:'luxe-visit-time'},el('span',{},uiIcon('clock'),'مدة الجلسة الحالية'),clock,el('small',{},'مؤقت محلي · لا يُسجل كمدة GPS')),
      evidence,operations,editor,message,discard),addPanel,dock);
    if(!d.open)d.showModal();tick();timer=setInterval(tick,1000);readEvidence();evidenceTimer=setInterval(readEvidence,30000);
    evidenceVisibility=()=>{if(!document.hidden&&d.open)readEvidence();};document.addEventListener('visibilitychange',evidenceVisibility);
  }
  function open(customerId=null,planned=null){
    if(!can('field'))return status('غير مصرح بتسجيل زيارة.',true);
    if(get()){const active=get();if(working)return;render(active);if((customerId&&customerId!==active.customerId)||(planned&&planned.id!==active.planId)){d.querySelector('.luxe-visit-message').textContent='فيه زيارة نشطة لعميل آخر. أنهِ أو ألغِ الجلسة الحالية أولًا.';}return;}
    const matches=data.customers.filter(c=>c.id===(planned?planned.customer_id:customerId));
    const c=matches.length===1?matches[0]:null;
    if(!planned&&!c)return status('اختر عميلًا أولًا.',true);
    // Use only the authorized server-provided customer ID, never a name match.
    const draft={id:crypto.randomUUID(),customerId:c?.id||null,planId:planned?.id||null,name:planned?.customer||c.name,address:c?.address||'',started:Date.now()};
    luxeVisitDrafts.set(key,draft);onChange();render(draft);
  }
  function recordOperation(suffix,body){const draft=get();if(!draft||!d.open)return false;let label=null;const cid=draft.customerId;if(suffix==='/sales-documents/orders'&&body.customer===cid)label='طلب بيع محفوظ';else if(suffix==='/customers/'+cid+'/receipts')label='تحصيل محفوظ';else if(suffix==='/followups'&&body.customer===cid)label='متابعة جديدة محفوظة';else if(/^\/(?:followups|missed-visit-followups)\/[^/]+\/(?:complete|reschedule)$/.test(suffix))label='تم تحديث متابعة العميل';if(!label)return false;(draft.operations??=[]).push({label,time:Date.now()});return true;}
  return {dialog:d,open,get,recordOperation,canStart:can('field'),subscribe:fn=>{onChange=fn;}};
}

function todayPanel(path, shortcuts, refresh, canCollect = true, visitUI=null, customerContext=null, operational={}) {
  const result = el('div', {className:'daily-result'});
  const actions = el('div',{className:'v2-quick'},shortcuts.map(([title,open],i) =>
    el('button',{type:'button',className:'secondary',onclick:open},uiIcon(['bag','wallet','pin','clock','box','wallet','wallet'][i]),title)));
  const section = el('section',{className:'v2-daily'+(luxePreview?' luxe-day-workspace':'')},el('div',{className:'v2-section-head'},el('div',{},el('h2',{},'مركز التشغيل الميداني'),el('small',{},'مهامك ومؤشراتك اليوم')),el('button',{type:'button',className:'secondary v2-icon-button',title:'تحديث اليوم',onclick:()=>load().catch(error=>status(errorMessage(error),true))},uiIcon('refresh'))),...(luxePreview?[result,el('details',{className:'luxe-day-more'},el('summary',{},'إجراءات أخرى'),actions,el('button',{type:'button',className:'secondary',onclick:()=>load().catch(error=>status(errorMessage(error),true))},uiIcon('refresh'),'تحديث اليوم'))]:[actions,result]));

  let loadTicket=0;
  async function load() {
    const ticket=++loadTicket;
    const data = await api(path + '/today');
    const [salesReport,followReport]=luxePreview?await Promise.allSettled([api(path+'/reports?'+new URLSearchParams({from:data.date,to:data.date})),api(path+'/followups?status=open')]):[];
    if (!result.isConnected||ticket!==loadTicket) return;
    const metrics=el('div',{className:'v2-metrics'},
      v2Metric('زيارات اليوم',String(data.visits),'pin',shortcuts[2][1],data.completed_planned+' / '+data.planned_count+' من الخطة'),
      v2Metric('تحصيل اليوم',money.format(data.collected/100),'wallet',shortcuts[1][1]),
      v2Metric('متابعات مستحقة',String(data.followups_due),'clock',shortcuts[3][1]),
      v2Metric('العهدة النقدية',money.format(data.custody/100),'wallet',shortcuts[5][1],'المتاح للتسليم: '+money.format(data.available_custody/100)));
    const appointments=el('div',{className:'v2-task-list'},data.pending_planned.length?data.pending_planned.map(item=>v2Task(item.customer,'زيارة','pin',shortcuts[2][1])):el('p',{className:'empty v2-empty'},'لا توجد زيارات مخططة متبقية.'));
    const followups=el('div',{className:'v2-task-list'},data.followup_preview.length?data.followup_preview.map(item=>luxePreview&&customerContext?customerContext(item):el('button',{type:'button',className:'v2-task',onclick:shortcuts[3][1]},uiIcon('clock'),el('span',{},item.customer_name,el('small',{},item.note)),el('bdi',{},item.due_date),uiIcon('arrow'))):el('p',{className:'empty v2-empty'},'لا توجد متابعات مستحقة.'));
    const deliveryEditor = el('section',{id:'today-delivery-form',hidden:true,tabIndex:-1});
    let selectedButton;
    function deliveryAction(item) {
      if(operational.canDeliver===false)return '—';
      const button = el('button',{type:'button',className:'secondary',onclick:() => {
        if (selectedButton !== button) {
          selectedButton?.setAttribute('aria-expanded','false');
          selectedButton = button;
          button.setAttribute('aria-expanded','true');
          const close = el('button',{type:'button',className:'secondary',onclick:() => {
            deliveryEditor.hidden = true;
            deliveryEditor.replaceChildren();
            selectedButton = undefined;
            button.setAttribute('aria-expanded','false');
            button.focus();
          }},'رجوع للقائمة');
          deliveryEditor.replaceChildren(
            el('h3',{},'تسليم طلب ',el('bdi',{},item.id.slice(0,8)),' · ',item.customer),
            deliveryForm(item.id,refresh,canCollect),...(luxePreview&&operational.popup?[]:[close]));
          deliveryEditor.hidden = false;
        }
        if(luxePreview&&operational.popup){operational.popup(deliveryEditor,'تأكيد التسليم',{onDismiss:()=>{deliveryEditor.hidden=true;deliveryEditor.replaceChildren();selectedButton=undefined;button.setAttribute('aria-expanded','false');}});return;}
        deliveryEditor.scrollIntoView({block:'start'});
        deliveryEditor.focus({preventScroll:true});
      }},'تأكيد التسليم');
      button.setAttribute('aria-label','تأكيد تسليم طلب '+item.id.slice(0,8)+' للعميل '+item.customer);
      button.setAttribute('aria-controls',deliveryEditor.id);
      button.setAttribute('aria-expanded','false');
      return button;
    }
    const deliveries = data.deliveries_due.length
      ? table(['الإجراء','الطلب','العميل','الصنف والكمية','ميعاد التسليم','الحالة'],
        data.deliveries_due.map(item => [
          deliveryAction(item), el('bdi',{title:item.id},item.id.slice(0,8)), item.customer,
          item.product + ' × ' + item.qty, el('bdi',{},item.expected_delivery_on),
          el('span',{className:'badge'},item.overdue ? 'متأخر عن التسليم' : 'تسليم النهارده')
        ]))
      : el('p',{className:'empty'},'مفيش شحنات مستحقة للتسليم النهارده أو متأخرة.');
    const delivered = data.delivered_today.length
      ? table(['الفاتورة','الطلب','العميل','وقت التسليم'],data.delivered_today.map(item => {
        const timestamp = item.delivered_at.replace(' ','T')+'Z';
        const invoice = documentLink(path,'orders',item.id,'فتح الفاتورة');
        invoice.setAttribute('aria-label','فتح فاتورة طلب '+item.id.slice(0,8)+' للعميل '+item.customer);
        return [invoice,el('bdi',{title:item.id},item.id.slice(0,8)),item.customer,
          el('time',{dateTime:timestamp},cairoTime.format(new Date(timestamp)))];
      }))
      : el('p',{className:'empty'},'لسه ما أكّدتش تسليم أي طلب النهارده.');
    const next=data.pending_planned[0];
    const focus=luxePreview?el('div',{className:'luxe-day-focus'}):'';
    function drawFocus(){if(!luxePreview)return;const active=visitUI?.get();focus.classList.toggle('luxe-day-has-visit',Boolean(active||next));focus.replaceChildren(el('div',{className:'luxe-day-next-copy'},el('small',{},active?'زيارة نشطة':'الزيارة التالية',uiIcon('pin')),el('h3',{},active?active.name:next?next.customer:'لا توجد زيارات متبقية'),el('small',{},operational.customers?.find(c=>c.id===(active?.customerId||next?.customer_id))?.address||''),el('small',{},data.completed_planned+' من '+data.planned_count+' من الخطة')),el('button',{type:'button',className:'luxe-day-start',onclick:()=>visitUI?.canStart&&(visitUI.get()||next)?visitUI.open(null,next):shortcuts[2][1]()},active?'استئناف الزيارة':next&&visitUI?.canStart?'بدء الزيارة':'فتح خطة اليوم',uiIcon('pin')));}
    drawFocus();visitUI?.subscribe(drawFocus);
    if(luxePreview){
      const line=(icon,title,value,fn,sub='')=>el('button',{type:'button',className:'secondary luxe-day-line',onclick:fn},uiIcon(icon),el('span',{},el('strong',{},title),el('small',{},sub)),el('bdi',{},value),uiIcon('arrow'));
      const detail=(title,icon,count,content,key)=>{const d=el('details',{className:'luxe-day-detail'},el('summary',{},uiIcon(icon),el('strong',{},title),el('bdi',{},String(count)),uiIcon('arrow')),content);d.dataset.dayTask=key;return d;};
      const due=followReport?.status==='fulfilled'?followReport.value.items.filter(x=>x.due_date<=data.date):data.followup_preview;
      const completeDue=followReport?.status==='fulfilled';
      const collectionDue=due.filter(x=>x.reason==='collection');const visitLeft=Math.max(0,data.planned_count-data.completed_planned);
      const fmt=n=>money.format(n/100),sales=salesReport?.status==='fulfilled'?fmt(salesReport.value.net_sales):'غير متاح';
      const planned=el('div',{className:'luxe-day-planned'},...(data.pending_planned.length?data.pending_planned.map(item=>line('pin',item.customer,'',()=>visitUI?.canStart?visitUI.open(null,item):shortcuts[2][1]())):[el('p',{className:'empty'},'لا توجد زيارات مخططة متبقية.')]),...(visitLeft>data.pending_planned.length?[el('button',{type:'button',className:'secondary',onclick:shortcuts[2][1]},'عرض كامل الخطة')]:[]));
      const taskList=el('div',{className:'luxe-day-task-content'}),taskSearch=input('day_task_search','search',{required:false,placeholder:'بحث باسم العميل أو الهاتف أو المنطقة'}),filters=el('div',{className:'luxe-day-task-filters'});let filter='all';
      const taskCards=new Map();
      const labels=[['all','الكل',data.followups_due],['general','متابعة عميل',due.filter(x=>x.reason==='general').length],['collection','تحصيل مطلوب',collectionDue.length],['visit','زيارة مطلوبة',due.filter(x=>x.reason==='visit').length]];
      function renderTasks(){const q=taskSearch.value.trim().toLowerCase();const matching=due.filter(x=>{const contact=operational.customers?.find(c=>c.id===x.customer)||{};return (filter==='all'||x.reason===filter)&&[x.customer_name,x.note,contact.phone,contact.address].some(v=>String(v||'').toLowerCase().includes(q));});filters.replaceChildren(...labels.map(([id,title,n])=>{const b=el('button',{type:'button',className:'secondary'+(filter===id?' active':''),onclick:()=>{filter=id;renderTasks();}},title+' '+(completeDue||id==='all'?n:'—'));b.setAttribute('aria-pressed',String(filter===id));b.dataset.dayFilter=id;return b;}));taskList.replaceChildren(...matching.map(x=>{if(!taskCards.has(x.id))taskCards.set(x.id,customerContext?customerContext(x):v2Task(x.customer_name,x.note,'clock',shortcuts[3][1]));return taskCards.get(x.id);}),...(matching.length?[]:[el('p',{className:'empty'},'لا توجد متابعات مطابقة.') ]));}
      taskSearch.addEventListener('input',renderTasks);renderTasks();
      const taskBox=el('div',{},taskSearch,filters,taskList,...(!completeDue?[el('p',{className:'stock-hint'},'معاينة أول المتابعات فقط؛ تعذر تحميل القائمة الكاملة.'),el('button',{type:'button',className:'secondary',onclick:shortcuts[3][1]},'فتح المتابعات')]:[]));
      const taskDetail=detail('متابعات العملاء','clock',data.followups_due,taskBox,'followups');
      const collectionLine=line('wallet','تحصيلات مطلوبة',completeDue?String(collectionDue.length):'—',()=>{taskDetail.open=true;filter='collection';renderTasks();taskDetail.scrollIntoView({block:'nearest'});},'متابعات تحصيل مستحقة، وليست إجمالي المديونية');
      const deliveryDetail=detail('طلبات للتسليم','truck',data.deliveries_due.length,el('div',{},deliveryEditor,deliveries),'deliveries');
      const visitDetail=detail('زيارات متبقية','calendar',visitLeft,planned,'visits');
      const progress=el('progress',{value:data.completed_planned,max:Math.max(1,data.planned_count),className:'luxe-day-progress'});progress.setAttribute('aria-label','إنجاز خطة اليوم');
      const metric=(key,title,value,sub,click)=>{const node=el(click?'button':'div',{className:'luxe-day-kpi'+(click?' secondary':''),...(click?{type:'button',onclick:click}:{})},el('small',{},title),el('strong',{},key==='visits'?el('bdi',{dir:'ltr'},value):value),el('small',{},sub));node.dataset.dayMetric=key;return node;};
      const kpis=el('div',{className:'luxe-day-kpis'},metric('visits','الزيارات',data.completed_planned+' / '+data.planned_count,'من الخطة · '+data.visits+' مسجلة',()=>{visitDetail.open=true;visitDetail.scrollIntoView({block:'nearest'});}),metric('sales','مبيعات اليوم',sales,'صافي مبيعات عملائك المرحّلة',operational.openSales?()=>operational.openSales(data.date):null),metric('collection','التحصيل اليوم',fmt(data.collected),'تحصيلك المسجل',operational.openCollections?()=>operational.openCollections(data.date):null));
      const custody=el('section',{className:'luxe-day-custody'},el('div',{},el('small',{},'عهدتي النقدية'),el('strong',{},fmt(data.custody)),el('small',{},'المتاح للتسليم: '+fmt(data.available_custody))),...(operational.openHandover?[el('button',{type:'button',className:'secondary',onclick:operational.openHandover},'تسليم العهدة')]:[]));
      result.replaceChildren(el('div',{className:'luxe-day-heading'},el('div',{},el('p',{className:'daily-date'},new Intl.DateTimeFormat('ar-EG',{dateStyle:'full',timeZone:'UTC'}).format(new Date(data.date+'T12:00:00Z')))),el('button',{type:'button',className:'secondary v2-icon-button',title:'تحديث اليوم',onclick:()=>load().catch(error=>status(errorMessage(error),true))},uiIcon('refresh'))),focus,kpis,progress,
        el('h3',{className:'luxe-day-task-title'},'المطلوب تنفيذه'),el('div',{className:'luxe-day-list'},taskDetail,collectionLine,deliveryDetail,visitDetail),custody,
        detail('تم التسليم','box',data.delivered_today.length,el('div',{},delivered),'completed-delivery'));
    }else result.replaceChildren(el('p',{className:'daily-date'},data.date),focus,metrics,
      el('div',{className:'v2-dashboard-columns'},panel('زيارات اليوم المخططة المتبقية',appointments),panel('متابعات مستحقة',followups)),
      panel('الشحنات المستحقة للتسليم',deliveryEditor,deliveries),panel('الطلبات اللي سلّمتها النهارده',delivered));
  }

  queueMicrotask(() => load().catch(error => {
    if (result.isConnected) status(errorMessage(error),true);
  }));
  return section;
}

function deliveryOverviewPanel(path) {
  const rep = select('delivery_rep',[['','كل المناديب']], '');
  rep.disabled = true;
  const results = el('div');
  const message = el('p');
  message.setAttribute('role','status');
  const reload = el('button',{type:'button',className:'secondary',onclick:load},'تحديث');
  const section = panel('متابعة التسليم',
    el('div',{className:'report-filters'},label('المندوب المعيّن للعميل',rep),reload),message,results);
  let data;
  let names;

  function render() {
    const rows = data.items.filter(item => !rep.value || rep.value === (item.rep || 'unassigned'));
    const groups = [['overdue','متأخرة'],['due','مستحقة النهارده'],['delivered','اتسلّمت النهارده']];
    results.replaceChildren(...groups.map(([state,title]) => {
      const items = rows.filter(item => item.delivery_status === state);
      const delivered = state === 'delivered';
      const records = items.map(item => {
        const timestamp = delivered ? item.delivered_at.replace(' ','T')+'Z' : '';
        return [
          el('bdi',{title:item.id},item.id.slice(0,8)),item.customer,
          el('bdi',{},names.get(item.rep) || 'بدون مندوب'),
          item.product+' × '+item.qty,
          delivered ? el('time',{dateTime:timestamp},cairoTime.format(new Date(timestamp)))
            : el('bdi',{},item.expected_delivery_on),
          ...(delivered ? [documentLink(path,'orders',item.id,'فتح الفاتورة')] : [])
        ];
      });
      return panel(title+' ('+items.length+')',items.length
        ? table(['الطلب','العميل','المندوب','الصنف والكمية',delivered ? 'وقت التسليم' : 'ميعاد التسليم',
          ...(delivered ? ['الفاتورة'] : [])],records)
        : el('p',{className:'empty'},'مفيش شحنات في القائمة دي.'));
    }));
  }

  async function load() {
    reload.disabled = true;
    message.className = '';
    message.textContent = 'جاري تحميل الشحنات…';
    try {
      const snapshot = await api(path+'/delivery-overview');
      if (!section.isConnected) return;
      data = snapshot;
      names = new Map(data.reps.map(item => [item.id,item.email]));
      const selected = rep.value;
      const options = [['','كل المناديب'],...names,['unassigned','بدون مندوب']];
      rep.replaceChildren(...options.map(([value,title]) => el('option',{value},title)));
      rep.value = options.some(([value]) => value === selected) ? selected : '';
      rep.disabled = false;
      message.textContent = data.date;
      render();
    } catch (error) {
      message.className = 'error';
      message.textContent = errorMessage(error);
    } finally {
      reload.disabled = false;
    }
  }

  rep.onchange = render;
  queueMicrotask(load);
  return section;
}

const notificationLabels = {
  'automation.followup':['متابعة جديدة من الأتمتة','customer'],
  'followup.assigned':['متابعة جديدة مُسندة إليك','customer'],
  'order.created':['طلب بيع بانتظار الاعتماد','orders'],
  'order.preparing':['طلب جاهز للتجهيز','orders'],
  'order.ready':['طلب جاهز للشحن','orders'],
  'order.shipped':['شحنة بانتظار التسليم','orders'],
  'invoice.posted':['تم إصدار فاتورة','orders'],
  'handover.requested':['طلب تسليم عهدة بانتظار المراجعة','cash'],
  'handover.approved':['تم اعتماد استلام العهدة','cash'],
  'handover.rejected':['تم رفض تسليم العهدة','cash'],
  'expense.pending':['مصروف عهدة بانتظار المراجعة','expense'],
  'expense.approved':['تم اعتماد المصروف','expense'],
  'expense.rejected':['تم رفض المصروف','expense'],
  'plan.submit':['خطة زيارات بانتظار الاعتماد','field'],
  'plan.approve':['تم اعتماد خطة الزيارات','field'],
  'plan.revise':['تم إرجاع خطة الزيارات للتعديل','field'],
  'sale_return.requested':['طلب مرتجع بانتظار الاعتماد','returns'],
  'sale_return.approved':['مرتجع بانتظار الاستلام','returns'],
  'sale_return.received':['تم استلام المرتجع','returns'],
  'sale_return.rejected':['تم رفض المرتجع','returns'],
  'stock_dispatch.overdue':['شحنة اتأخرت عن موعد الاستلام','stock-transfer'],
  'stock_dispatch.sent':['شحنة خرجت من المخزن','stock-transfer'],
  'stock_dispatch.incident_reported':['بلاغ فرق استلام شحنة','stock-transfer'],
  'stock_dispatch.incident_approved':['تم اعتماد تسوية بلاغ فرق الاستلام','stock-transfer'],
  'stock_dispatch.incident_dismissed':['تم إغلاق بلاغ فرق الاستلام من غير تسوية','stock-transfer']
};

function pushSupported() {
  return window.isSecureContext && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
}

async function currentPushSubscription() {
  if (!pushSupported()) return null;
  const registration = await navigator.serviceWorker.getRegistration('/');
  return registration ? registration.pushManager.getSubscription() : null;
}

function phonePushTest(path) {
  const storageKey = JSON.stringify(['push-test',user.email,path]);
  const result = el('span');
  result.setAttribute('role','status');
  const start = el('button',{type:'button',className:'secondary'},'إرسال تنبيه تجريبي');
  const refresh = el('button',{type:'button',className:'secondary',hidden:true},'تحديث الحالة');
  const controls = el('div',{className:'toolbar'},start,refresh,result);
  const labels = {
    queued:'الاختبار في قائمة الإرسال.',
    accepted:'خدمة الإرسال قبلت التنبيه. مستنيين تأكيد العرض من المتصفح.',
    shown:'المتصفح أكّد عرض التنبيه التجريبي.',
    failed:'خدمة الإرسال لم تقبل التنبيه. راجع إعدادات Push وجرّب تاني.',
    expired:'انتهت مهلة الاختبار من غير تأكيد عرض.'
  };
  let timer;
  let testId = sessionStorage.getItem(storageKey);

  async function check(id, until) {
    if (!controls.isConnected || id !== testId) return;
    let pending = true;
    try {
      const test = await api(path+'/push/test/'+id);
      if (!controls.isConnected || id !== testId) return;
      result.textContent = labels[test.status];
      pending = ['queued','accepted'].includes(test.status);
    } catch (error) {
      if (!controls.isConnected || id !== testId) return;
      if (error.message === 'not_found') {
        sessionStorage.removeItem(storageKey);
        testId = null;
        result.textContent = '';
        pending = false;
      } else {
        result.textContent = 'تعذّر تحديث حالة الاختبار.';
      }
    }
    refresh.hidden = !pending;
    if (pending && Date.now() < until) timer = setTimeout(() => check(id,until),3000);
  }

  refresh.onclick = () => {
    clearTimeout(timer);
    if (testId) check(testId,Date.now()+180000);
  };
  start.onclick = async () => {
    start.disabled = true;
    try {
      const subscription = await currentPushSubscription();
      if (!subscription) throw new Error('push_test_subscription');
      if (Notification.permission !== 'granted') throw new Error('push_permission');
      const registration = await navigator.serviceWorker.getRegistration('/');
      await registration.update().catch(() => {});
      const test = await api(path+'/push/test',{endpoint:subscription.endpoint});
      clearTimeout(timer);
      testId = test.id;
      sessionStorage.setItem(storageKey,testId);
      const delay = new Intl.NumberFormat('ar-EG').format(test.delay);
      result.textContent = 'اقفل الشاشة دلوقتي. أول محاولة إرسال بعد '+delay+' ثانية.';
      refresh.hidden = false;
      timer = setTimeout(() => check(test.id,Date.now()+180000),test.delay*1000);
    } catch (error) {
      status(errorMessage(error),true);
    } finally {
      start.disabled = false;
    }
  };
  queueMicrotask(() => { if (testId) check(testId,Date.now()+180000); });
  return controls;
}

function phoneNotifications(path) {
  const area = el('div',{className:'toolbar inbox-tools'});
  if (!pushSupported()) return area;

  function render(settings) {
    if (!area.isConnected || !settings.key) return;
    const button = el('button',{type:'button',className:'secondary'},settings.enabled
      ? 'إيقاف تنبيهات الموبايل' : 'تفعيل تنبيهات الموبايل');
    button.onclick = async () => {
      button.disabled = true;
      try {
        if (!settings.enabled && await Notification.requestPermission() !== 'granted') throw new Error('push_permission');
        let subscription = await currentPushSubscription();
        if (settings.enabled) {
          if (subscription) {
            await api(path+'/push/unsubscribe',{endpoint:subscription.endpoint});
            await subscription.unsubscribe();
          }
          render({...settings,enabled:false});
          status('تم إيقاف تنبيهات الموبايل.');
          return;
        }
        await navigator.serviceWorker.register('/sw.js');
        const registration = await navigator.serviceWorker.ready;
        const bytes = settings.key.replace(/-/g,'+').replace(/_/g,'/');
        const applicationServerKey = Uint8Array.from(atob(bytes.padEnd(Math.ceil(bytes.length/4)*4,'=')),char => char.charCodeAt(0));
        const existingKey = subscription?.options.applicationServerKey;
        if (subscription && (!existingKey || String(new Uint8Array(existingKey)) !== String(applicationServerKey))) {
          await subscription.unsubscribe();
          subscription = null;
        }
        if (!subscription) subscription = await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey});
        await api(path+'/push', subscription.toJSON());
        render({...settings,enabled:true});
        status('تم تفعيل تنبيهات الموبايل لهذا المتصفح.');
      } catch (error) {
        if (area.isConnected) status(errorMessage(error),true);
      } finally {
        button.disabled = false;
      }
    };
    area.replaceChildren(button);
    if (settings.enabled) area.append(phonePushTest(path));
  }
  queueMicrotask(() => api(path+'/push').then(render).catch(() => {}));
  return area;
}

function inboxPanel(path, goTo, setCount, access, {push=true, canOpen=()=>true}={}) {
  const results = el('div',{className:'inbox-results'});
  const filter = select('status',[['all','كل الإشعارات'],['unread','غير المقروءة']]);
  const canMark=luxeActionAllowed(access,'notifications');
  const categories={all:'كل الأقسام',sales:'المبيعات',finance:'المالية',field:'الميدان',inventory:'المخزون'};
  const priority=select('notice_priority',[['all','كل الأولويات'],['high','أولوية عالية'],['normal','عادية']]);
  const category=select('notice_category',Object.entries(categories));
  const key=JSON.stringify(['madar-inbox-filters-v1',user.email,path]);
  if(luxePreview)try{const v=JSON.parse(localStorage.getItem(key)||'{}');for(const [node,k] of [[filter,'status'],[category,'category'],[priority,'priority']])if([...node.options].some(o=>o.value===v[k]))node.value=v[k];}catch{}
  const metrics=el('div',{className:'luxe-notice-metrics'});
  const markAll = el('button',{type:'button',className:'secondary',hidden:!canMark},'قراءة الكل');
  let page = 1;
  let serial = 0;
  const pendingReads=new Set();
  let lastUnread=0;
  const updateMarkAll=()=>{markAll.disabled=!lastUnread||!canMark||pendingReads.size>0;};
  function updateReadRow(id,pending,read){
    const row=[...results.querySelectorAll('[data-notice-id]')].find(n=>n.dataset.noticeId===String(id));
    if(!row)return;
    const state=row.querySelector('.madar-notice-read-state'),button=row.querySelector('.madar-notice-read-button');
    row.classList.toggle('is-unread',!read&&!pending);
    if(pending){row.dataset.readPending='true';row.setAttribute('aria-busy','true');}
    else{delete row.dataset.readPending;row.removeAttribute('aria-busy');}
    if(state)state.textContent=pending?'مقروء · جارٍ الحفظ':read?'مقروء':'جديد';
    if(button){button.disabled=pending||read;button.hidden=read&&!pending;}
  }
  async function optimisticRead(item){
    if(pendingReads.has(item.id))return;
    pendingReads.add(item.id);updateMarkAll();status();updateReadRow(item.id,true,false);
    try{
      await api(path+'/notifications/'+item.id+'/read',{});
    }catch(error){
      pendingReads.delete(item.id);updateMarkAll();updateReadRow(item.id,false,false);
      throw error;
    }
    pendingReads.delete(item.id);updateMarkAll();updateReadRow(item.id,false,true);
    status('تم حفظ حالة القراءة.');
    // A failed refresh does not undo an acknowledged read. Server counts remain
    // authoritative; a later manual or live refresh reconciles them.
    await load(page);
  }

  async function load(destination = 1) {
    const ticket = ++serial;
    if(operatingPreview&&!results.children.length)results.replaceChildren(madarSkeleton('جارٍ تحميل الإشعارات…'));
    let data;
    try{
      data = await api(path + '/notifications?' + new URLSearchParams({status:filter.value,page:String(destination),...(luxePreview?{category:category.value,priority:priority.value}:{})}));
    }catch(error){
      if(ticket===serial&&results.isConnected&&results.querySelector('.madar-skeleton'))results.replaceChildren(el('p',{className:'error'},errorMessage(error)));
      throw error;
    }
    if (ticket !== serial || !results.isConnected) return;
    if (!data.items.length && destination > 1) {
      await load(destination-1);
      return;
    }
    page = destination;
    setCount(data.unread);
    lastUnread=data.unread;updateMarkAll();
    if(luxePreview)metrics.replaceChildren(...[['الإشعارات النشطة',data.total,'all','all'],['غير المقروءة',data.unread,'unread','all'],['أولوية عالية غير مقروءة',data.high_unread,'unread','high']].map(([t,n,f,p])=>{const b=el('button',{type:'button',className:'secondary luxe-notice-metric',onclick:()=>{filter.value=f;category.value='all';priority.value=p;saveFilters();change(()=>load());}},el('span',{},t),el('strong',{},String(n)));b.setAttribute('aria-pressed',String(filter.value===f&&priority.value===p&&category.value==='all'));return b;}));
    const rows = data.items.map(item => {
      const [label] = notificationLabels[item.kind]||[item.kind];
      const action = item.incident ? (item.kind === 'stock_dispatch.incident_reported' ? 'فتح البلاغ' : 'فتح القرار')
        : (item.transfer ? 'فتح الشحنة' : luxePreview ? 'فتح التفاصيل' : 'فتح القسم');
      const open = el('button',{type:'button',className:'secondary',disabled:!canOpen(item),onclick:() =>
        change(async () => {
          const current=await api(path+'/notifications/'+item.id);
          await openItem(current);
          await load(page);
        })},action);
      const read = !item.read_at && canMark ? [el('button',{type:'button',className:'secondary madar-notice-read-button',onclick:() =>
        change(async () => {
          if(operatingPreview)return optimisticRead(item);
          await api(path + '/notifications/' + item.id + '/read',{});
          await load(page);
        })},'تمت القراءة')] : [];
      const time=cairoTime.format(new Date(item.created.replace(' ','T')+'Z'));
      if(luxePreview){const icon={sales:'bag',finance:'wallet',field:'pin',inventory:'box'}[item.category]||'bell';const row=el('article',{className:'luxe-notice-row'+(item.read_at?'':' is-unread')},el('div',{className:'luxe-notice-icon'},uiIcon(icon)),el('div',{className:'luxe-notice-copy'},el('small',{},categories[item.category]||'النظام',' · ',time),el('strong',{},label),el('span',{},item.detail||''),el('div',{className:'luxe-notice-state'},item.priority==='high'?el('span',{className:'luxe-notice-priority'},'أولوية عالية'):'',el('span',{className:'madar-notice-read-state'},item.read_at?'مقروء':'جديد'))),el('div',{className:'luxe-notice-actions'},open,...read));row.dataset.noticeId=item.id;return row;}
      return [label,item.detail || '—',time,
        item.read_at ? 'مقروء' : el('span',{className:'badge'},'جديد'),el('div',{className:'toolbar'},open,...read)];
    });
    const previous = el('button',{type:'button',className:'secondary',disabled:page<=1,
      onclick:() => change(() => load(page-1))},'السابق');
    const next = el('button',{type:'button',className:'secondary',disabled:page*data.page_size>=data.count,
      onclick:() => change(() => load(page+1))},'التالي');
    const pages = data.count>data.page_size
      ? el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+page),next) : '';
    results.replaceChildren(luxePreview?el('div',{className:'luxe-notice-list'},...rows,...(!rows.length?[el('p',{className:'empty'},'لا توجد إشعارات مطابقة.')]:[])):table(['الإشعار','التفاصيل','الوقت','الحالة','الإجراء'],rows),pages);
    if(operatingPreview)for(const id of pendingReads)updateReadRow(id,true,false);
  }

  async function openItem(item) {
    if(luxePreview&&!item.active){status('انتهت الحالة المرتبطة بهذا الإشعار؛ حدّث القائمة.');return;}
    const target=notificationLabels[item.kind]?.[1];
    if(!target)return;
    if(await goTo(target,item)===false)return;
    if (!item.read_at && canMark) {
      try { await api(path + '/notifications/' + item.id + '/read',{}); }
      catch (error) { if (error.message !== 'notification_not_found') throw error; }
    }
  }

  async function change(action) {
    try { await action(); }
    catch (error) { if (results.isConnected) status(errorMessage(error),true); }
  }
  function saveFilters(){if(luxePreview)try{localStorage.setItem(key,JSON.stringify({status:filter.value,category:category.value,priority:priority.value}));}catch{}}
  filter.onchange=category.onchange=priority.onchange=()=>{saveFilters();change(()=>load());};
  markAll.onclick = () => change(async () => {
    await api(path + '/notifications/all/read',{});
    await load();
  });
  const update = el('button',{type:'button',className:'secondary',onclick:() => change(() => load(page))},'تحديث');
  const tools = el('div',{className:'toolbar inbox-tools'+(luxePreview?' luxe-notice-filters':'')},label('عرض',filter),...(luxePreview?[label('القسم',category),label('الأولوية',priority)]:[]),update,markAll);
  queueMicrotask(() => change(() => load()));
  const section=panel('الإشعارات',...(luxePreview?[el('p',{className:'stock-hint'},'MADAR / NOTIFICATION CENTER · الأحداث المرتبطة بعملياتك'),metrics]:[]),...(canMark&&push?[phoneNotifications(path)]:[]),tools,results);
  if(luxePreview)section.luxeActivate=()=>change(()=>load(page));
  return {
    section,
    openEvent(id) {
      return change(async () => {
        let item;
        try { item = await api(path+'/notifications/'+id); }
        catch (error) {
          if (error.message === 'notification_not_found') return;
          throw error;
        }
        await openItem(item);
        await load(page);
      });
    },
    async poll() {
      if (!results.isConnected || document.hidden) return;
      if(luxePreview&&section.getClientRects().length){await change(()=>load(page));return;}
      const ticket = serial;
      try {
        const data = await api(path+'/notifications?status=unread');
        if (ticket === serial && results.isConnected) setCount(data.unread);
      } catch { /* The manual refresh continues to show connection errors. */ }
    }
  };
}

// Shared V2 workspace shell. Existing panels and authorization stay intact.
const navIcons = {approvals:'box',attention:'bell',today:'dashboard',reports:'chart',customers:'users',sales:'bag',field:'pin',finance:'wallet',notifications:'bell',inventory:'box',procurement:'truck',settings:'settings'};
const iconPaths = {
 check:'M5 12l5 5L20 7',target:'M12 3v3 M12 18v3 M3 12h3 M18 12h3 M12 6a6 6 0 1 0 0 12 6 6 0 0 0 0-12 M12 10a2 2 0 1 0 0 4 2 2 0 0 0 0-4',store:'M3 9l2-6h14l2 6 M3 9v3a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0V9 M5 15v6h14v-6 M10 21v-6h4v6',
 search:'M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15 M16 16l5 5',
 home:'M3 10l9-7 9 7v11h-6v-7H9v7H3z', layers:'M12 3 22 8 12 13 2 8z M2 12l10 5 10-5 M2 16l10 5 10-5', calendar:'M3 5h18v16H3z M7 3v4 M17 3v4 M3 10h18 M7 14h3 M14 14h3', dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 chart:'M3 3v18h18 M7 16v-4 M12 16V7 M17 16V4', users:'M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2 M9.5 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M17 4a4 4 0 0 1 0 7 M21 21v-2a4 4 0 0 0-3-4',
 bag:'M4 7h16l1 14H3z M8 8V6a4 4 0 0 1 8 0v2',pin:'M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z M12 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6',wallet:'M20 7V5H4a2 2 0 0 0-2 2v12h20V9H5 M22 12h-6v4h6',bell:'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21h4',box:'M12 2 22 7v10l-10 5-10-5V7z M2 7l10 5 10-5 M12 12v10 M7 4.5l10 5',truck:'M2 5h13v13H2z M15 10h4l3 4v4h-7 M7 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4 M18 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4',settings:'M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2 M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14 M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',menu:'M4 6h16 M4 12h16 M4 18h16',plus:'M12 5v14 M5 12h14',arrow:'M9 18l6-6-6-6',refresh:'M20 10a8 8 0 1 0-2 8 M20 4v6h-6',close:'M6 6l12 12 M6 18 18 6',sun:'M12 3v2 M12 19v2 M3 12h2 M19 12h2 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2 M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10',clock:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18 M12 7v5l3 2'};
// Candidate 19: consistent 24-unit optical icon family, scoped to LUXE.
const luxeIconPaths={
  folder:['M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'],
  home:['M3 10.5 12 3l9 7.5','M5 9v11h5v-6h4v6h5V9'],
  users:['M15.5 21v-2.5a4.5 4.5 0 0 0-4.5-4.5H7a4.5 4.5 0 0 0-4.5 4.5V21','M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8','M16.5 3.2a4 4 0 0 1 0 7.6M18 14a4.5 4.5 0 0 1 3.5 4.4V21'],
  person:['M12 12a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9','M4 21v-1.5A5.5 5.5 0 0 1 9.5 14h5a5.5 5.5 0 0 1 5.5 5.5V21'],
  wallet:['M20 7V5a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v11H5a2 2 0 0 1-2-2V6','M21 12h-5a2.5 2.5 0 0 0 0 5h5','M16.5 14.5h.01'],
  chart:['M4 20h17M7 17v-5M12 17V8M17 17V4'],
  coins:['M4 6c0-1.7 3.6-3 8-3s8 1.3 8 3-3.6 3-8 3-8-1.3-8-3Z','M4 6v5c0 1.7 3.6 3 8 3s8-1.3 8-3V6','M4 11v5c0 1.7 3.6 3 8 3s8-1.3 8-3v-5'],
  statement:['M6 3h9l4 4v14H6zM15 3v5h4M9 12h7M9 16h7'],
  return:['M9 5 4 10l5 5M4 10h11a5 5 0 0 1 0 10h-4'],
  calendar:['M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM7 3v4M17 3v4M3 10h18M7 14h3M14 14h3'],
  bag:['M5 7h14l1.5 13a1 1 0 0 1-1 1h-15a1 1 0 0 1-1-1L5 7Z','M8 9V6a4 4 0 0 1 8 0v3'],
  layers:['m12 3 10 5-10 5L2 8z','m2 12 10 5 10-5','m2 16 10 5 10-5'],
  settings:['m10 2-.7 3-2.2 1.3-3-.9-2 3.5 2.2 2.1v2l-2.2 2.1 2 3.5 3-.9L9.3 19l.7 3h4l.7-3 2.2-1.3 3 .9 2-3.5-2.2-2.1v-2l2.2-2.1-2-3.5-3 .9L14.7 5 14 2z','M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7'],
  bell:['M18 9a6 6 0 0 0-12 0c0 6-2.5 7-3 8h18c-.5-1-3-2-3-8','M10 20a2 2 0 0 0 4 0'],
};
function luxeMark(){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
 svg.setAttribute('viewBox','0 0 32 32');svg.setAttribute('class','luxe-mark');svg.setAttribute('aria-hidden','true');
 const path=document.createElementNS(ns,'path');path.setAttribute('d','M3 28V4L16 19 29 4v24h-3V12L16 24 6 12v16z');path.setAttribute('fill','currentColor');svg.append(path);return svg;
}
const luxeMotionRuns=new WeakMap();
function luxeMotion(node,kind){
 if(!node.animate||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
 luxeMotionRuns.get(node)?.cancel();
 const animation=node.animate([{opacity:.65,transform:'translateY(4px)'},{opacity:1,transform:'translateY(0)'}],{duration:kind==='tab'?180:220,easing:'cubic-bezier(.2,.8,.2,1)'});
 luxeMotionRuns.set(node,animation);
 animation.finished.catch(()=>{}).finally(()=>{if(luxeMotionRuns.get(node)===animation)luxeMotionRuns.delete(node);});
}
function uiIcon(name) {
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg');
  for(const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'1.65','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',class:'v2-icon'})) svg.setAttribute(k,v);
  const paths=luxePreview&&luxeIconPaths[name]?luxeIconPaths[name]:[iconPaths[name]||iconPaths.dashboard];
  for(const d of paths){const path=document.createElementNS(ns,'path');path.setAttribute('d',d);svg.append(path);}if(luxePreview)svg.dataset.icon=name;return svg;
}
const luxeWorkspaces = [
  ['home','الرئيسية','home',['today','reports','approvals','attention','notifications']],
  ['relationships','العلاقات','users',['customers']],
  ['operations','العمليات','layers',['sales','field','inventory','procurement']],
  ['finance','المالية','wallet',['finance']],
  ['admin','الإدارة','settings',['settings']]
];
function companyNavigation(path, groups, identity, role, config, context=null) {
  if(config?.order) groups=[...groups].sort((a,b)=>{const rank=id=>config.order.includes(id)?config.order.indexOf(id):luxePreview?config.order.length:-1;return rank(a[0])-rank(b[0]);});
  const pages = new Map(), links = new Map(), mobileLinks = new Map();
  const nav = el('nav',{className:'company-nav v2-sidebar'});
  nav.setAttribute('aria-label','أقسام الشركة');
  const content = el('div',{className:'company-pages v2-content'});
  const heading=el('h1',{className:'v2-page-title'});
  const trail=el('span',{className:'v2-kicker'},'مساحة العمل / '+roles[role]);
  const drawerToggle=el('button',{type:'button',className:'secondary v2-icon-button v2-menu',onclick:()=>drawer(true)},uiIcon('menu'));
  drawerToggle.setAttribute('aria-label','فتح القائمة'); drawerToggle.setAttribute('aria-expanded','false');
  const shade=el('button',{type:'button',className:'v2-shade',hidden:true,onclick:()=>drawer(false)});
  shade.setAttribute('aria-label','إغلاق القائمة');
  const mobile=el('nav',{className:'v2-bottom'}); mobile.setAttribute('aria-label','التنقل السريع');
  const titles = new Map(groups.map(([id,title])=>[id,title]));
  const rail=el('nav',{className:'luxe-rail'});rail.setAttribute('aria-label','مساحات العمل');
  const railLinks=new Map(), subLinks=el('div',{className:'luxe-sub-links'}); const areaTitle=el('p',{className:'luxe-area-title'});
  const collapse=el('button',{type:'button',className:'secondary luxe-collapse',onclick:()=>{layout.classList.toggle('luxe-collapsed');collapse.setAttribute('aria-expanded',String(!layout.classList.contains('luxe-collapsed')));}},uiIcon('menu'));
  collapse.setAttribute('aria-label','طي القائمة الفرعية');collapse.setAttribute('aria-expanded','true');
  const palette=el('dialog',{className:'luxe-command'});palette.setAttribute('aria-label','مركز البحث');
  const search=input('luxe_search','search',{placeholder:'ابحث عن صفحة أو عميل أو صنف أو مورد أو مندوب',required:false});
  const results=el('div',{className:'luxe-command-results'});
  const closeSearch=el('button',{type:'button',className:'secondary',onclick:()=>palette.close()},'إغلاق');
  const searchButton=el('button',{type:'button',className:'secondary luxe-search',onclick:()=>{search.value='';find();palette.showModal();search.focus();}},uiIcon('search'),'بحث في مدار',el('span',{},'Ctrl K'));
  function find(){const q=search.value.trim().toLowerCase();const matches=[...titles].filter(([,t])=>t.toLowerCase().includes(q)).map(([id,t])=>[t,'قسم',()=>open(id)]);
    // Search existing, authorized workspace nodes; do not invent routes or bypass their handlers.
    if(q&&context?.fieldCenter&&pages.has('field')&&'مركز العمل الميداني'.includes(q))matches.push(['مركز العمل الميداني','الزيارات والمتابعات',()=>open('field',context.fieldCenter)]);
    if(q&&context?.performanceWorkspace?.classList.contains('team39-center')&&pages.has('field')&&'مركز إدارة الفريق'.includes(q))matches.push(['مركز إدارة الفريق','الزيارات والمتابعات',()=>open('field',context.performanceWorkspace)]);
    if(q&&pages.get('procurement')?.querySelector('.procurement-center')&&'مركز المشتريات'.includes(q))matches.push(['مركز المشتريات','الموردون والاستلام',()=>open('procurement')]);
    if(q&&pages.get('attention')?.querySelector('.luxe-task-center'))for(const [label,kind] of [['مركز الموافقات','approvals'],['مركز التنبيهات','all']])if(label.includes(q)&&(kind!=='approvals'||role!=='rep'))matches.push([label,'مركز المتابعات',()=>open('attention',null,{kind})]);
    if(q) for(const [id,title,sections] of groups){
      for(const section of sections){
        const heading=section.tagName==='SECTION'?section.querySelector('h2'):null;
        const label=heading?.textContent?.trim();
        if(label&&label!==title&&label.toLowerCase().includes(q)) matches.push([label,title,()=>open(id,section)]);
        for(const tab of section.querySelectorAll('.stock-tabs > button')){
          if(tab.disabled||tab.hidden||tab.parentElement.closest('dialog, [hidden]')&&tab.parentElement.closest('dialog, [hidden]')!==pages.get(id))continue;
          const name=tab.textContent.trim();
          if(name&&name.toLowerCase().includes(q))matches.push([name,title+' · تبويب',()=>{open(id,section);tab.click();tab.focus({preventScroll:true});}]);
        }
      }
    }
    if(q && context?.customers && pages.has('customers')) for(const c of context.customers.filter(c=>c.name.toLowerCase().includes(q)).slice(0,12))matches.push([c.name,'عميل',()=>{open('customers');context.openCustomer(c.id);}]);
    if(q&&context?.openProduct&&pages.has('inventory'))for(const p of context.products.filter(p=>p.name.toLowerCase().includes(q)||p.id.toLowerCase().includes(q)).slice(0,12))matches.push([p.name,'صنف',()=>{open('inventory');context.openProduct(p.id);}]);
    if(q&&context?.supplierWorkspace&&pages.has('procurement'))for(const v of context.supplierWorkspace.supplierItems().filter(v=>v.name.toLowerCase().includes(q)||v.id.toLowerCase().includes(q)).slice(0,12))matches.push([v.name,'مورد',()=>{open('procurement');context.supplierWorkspace.openSupplier(v.id);}]);
    if(q&&context?.openEmployee&&pages.has('field'))for(const m of context.employees.filter(m=>m.role==='rep'&&(role!=='rep'||m.email===user.email)&&m.email.toLowerCase().includes(q)).slice(0,12))matches.push([m.email,'مندوب',()=>{open('field',context.performanceWorkspace);context.openEmployee(m.id);}]);
    results.replaceChildren(...matches.map(([label,kind,fn])=>el('button',{type:'button',className:'secondary',onclick:()=>{palette.close();fn();}},el('span',{},label),el('small',{},kind))),...(!matches.length?[el('p',{className:'empty'},'لا توجد نتائج')]:[]));}
  search.oninput=find;palette.append(el('div',{className:'luxe-command-head'},search,closeSearch),results);
  palette.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();palette.close();searchButton.focus();}});
  palette.addEventListener('cancel',event=>{event.preventDefault();palette.close();searchButton.focus();});
  function syncRail(id){if(!luxePreview)return;const area=luxeWorkspaces.find(a=>a[3].includes(id));
    const grouped=MadarExperiences.grouped(activeExperience);
    trail.textContent=(grouped&&area?area[1]:'مساحة العمل')+' / '+roles[role];
    if(area)areaTitle.replaceChildren(uiIcon(area[2]),el('span',{},area[1]));
    for(const [key,b] of railLinks)b.setAttribute('aria-pressed',String(key===area?.[0]));
    const allowed=new Set(MadarExperiences.visible(activeExperience,[...links.keys()],id,luxeWorkspaces,nav.classList.contains('is-open')));
    for(const [key,b] of links)b.hidden=!allowed.has(key);
  }

  function drawer(opened) { nav.classList.toggle('is-open',opened); if(luxePreview&&currentId)syncRail(currentId); shade.hidden=!opened; drawerToggle.setAttribute('aria-expanded',String(opened)); }
  nav.append(el('div',{className:'v2-sidebar-head'},el('span',{className:'v2-mark'},'M'),el('div',{},el('strong',{},identity.public_name),el('small',{},'MADAR • '+roles[role])),el('button',{type:'button',className:'secondary v2-icon-button v2-menu',onclick:()=>drawer(false),title:'إغلاق القائمة'},uiIcon('close'))));
  nav.append(el('p',{className:'v2-nav-label'},'مساحة العمل'));
  let currentId;
  function open(id,target,filters) {
    if(luxePreview&&pages.has('attention')&&!pages.has('approvals')&&id==='approvals'){id='attention';filters={kind:filters?.kind||'approvals'};}
    if (!pages.has(id)) return;
    if(luxePreview&&currentId==='sales')for(const node of pages.get('sales').children)node.luxeCloseOrder?.(false);
    const changed=currentId!==id; currentId=id; companyPages.set(path,id);
    heading.textContent=titles.get(id); syncRail(id);syncFocus(id);
    for (const [key,page] of pages) {
      page.hidden=key!==id;
      for(const button of [links.get(key),mobileLinks.get(key)]) if(button) {
        if(key===id) button.setAttribute('aria-current','page'); else button.removeAttribute('aria-current');
      }
    }
    drawer(false);
    if(changed)for(const node of pages.get(id).children)if(node.luxeActivate)queueMicrotask(()=>node.luxeActivate());
    if(changed&&luxePreview&&content.isConnected)luxeMotion(pages.get(id),'page');
    if (target) { target.financeActivate?.(); target.fieldActivate?.(); target.tabIndex=-1; target.scrollIntoView({block:'start'}); target.focus({preventScroll:true}); }
    else if(changed && content.isConnected) window.scrollTo({top:0,behavior:'instant'});
    if(filters&&id==='reports')pages.get(id)?.querySelector('.bi-workspace')?.luxeDrill?.(filters);
    if(filters&&['approvals','attention'].includes(id))pages.get(id)?.querySelector('.luxe-task-center,.luxe-decision-center')?.luxeFilter?.(filters.kind);
  }
  for (const [id,title,sections] of groups) {
    const page=el('div',{id:'workspace-'+id},sections);
    const label=el('span',{},title);
    const button=el('button',{type:'button',className:'secondary v2-nav-link',onclick:()=>open(id)},uiIcon(navIcons[id]),label);
    button.setAttribute('aria-controls',page.id);button.dataset.section=id; pages.set(id,page); links.set(id,button);
    // A section index avoids having to scroll through unrelated operational forms.
    if(sections.length>1) {
      const sectionLinks=sections.filter(node=>node.tagName==='SECTION' && node.querySelector('h2')).map(node=>el('button',{type:'button',className:'secondary',onclick:()=>open(id,node)},node.querySelector('h2').textContent));
      if(sectionLinks.length>1) {
        const index=el('div',{className:'v2-section-index'+(luxePreview?' luxe-section-index':'')},sectionLinks);
        if(luxePreview){
          index.setAttribute('role','navigation');index.setAttribute('aria-label','أقسام '+title);
          const targets=sections.filter(node=>node.tagName==='SECTION' && node.querySelector('h2'));
          sectionLinks.forEach((button,i)=>{const target=targets[i];target.classList.add('luxe-index-target');target.id ||= 'luxe-section-'+id+'-'+i;button.setAttribute('aria-controls',target.id);button.prepend(uiIcon('layers'));button.addEventListener('click',()=>{sectionLinks.forEach(b=>b.removeAttribute('aria-current'));button.setAttribute('aria-current','location');});});
          index.prepend(el('span',{className:'luxe-index-label'},'داخل القسم'));
        }
        page.prepend(index);
      }
    }
    content.append(page); (luxePreview?subLinks:nav).append(button);
  }
  if(luxePreview){
    for(const [key,label,icon,ids] of luxeWorkspaces){const available=[...titles.keys()].filter(id=>ids.includes(id));if(!available.length)continue;
      const b=el('button',{type:'button',className:'luxe-rail-link',onclick:()=>{if(layout.classList.contains('luxe-collapsed')){layout.classList.remove('luxe-collapsed');collapse.setAttribute('aria-expanded','true');}open(available[0]);}},uiIcon(icon),el('span',{},label));railLinks.set(key,b);rail.append(b);}
    nav.append(areaTitle,subLinks);
    if(titles.has('reports'))nav.append(el('div',{className:'luxe-report-shortcuts'},el('p',{},'التقارير السريعة'),...([['مبيعات اليوم','chart','invoice'],['تحصيلات اليوم','wallet','receipt']].map(([label,icon,kind])=>el('button',{type:'button',className:'secondary v2-nav-link',onclick:()=>{const date=cairoDate.format(new Date());open('reports',null,{from:date,to:date,group:null,kind});}},uiIcon(icon),label)))));
    nav.append(collapse);
  }
  const noteCount=el('span',{className:'v2-unread',hidden:true});
  const bell=el('button',{type:'button',className:'secondary v2-icon-button v2-bell',onclick:()=>open('notifications')},uiIcon('bell'),noteCount); bell.setAttribute('aria-label','فتح الإشعارات');
  const mobileTitles={today:'يومي',customers:'العملاء',sales:'بيع',inventory:role==='rep'?'عهدتي':'المخزون',field:'الزيارات',finance:'الحسابات',reports:'التقارير',notifications:'التنبيهات',procurement:'المشتريات',settings:'الإعدادات'};
  if(config?.readOnly) Object.assign(mobileTitles,{today:'الرئيسية',sales:'الطلبات',inventory:'الأصناف',finance:'الأرصدة'});
  for(const id of config?.mobile||['today','customers','sales','inventory']) {
    const title=mobileTitles[id];
    if(!pages.has(id)) continue;
    const btn=el('button',{type:'button',className:'v2-bottom-link'+(id==='sales'&&!config?.readOnly?' v2-primary-nav':''),onclick:()=>{if(luxePreview&&id==='sales'&&!config?.readOnly&&context?.actions?.some(a=>a.allowed!==false&&a.id==='customer.order')&&actions){actions.button.click();}else open(id);}},uiIcon(id==='sales'&&!config?.readOnly?'plus':navIcons[id]),el('span',{},title));
    mobileLinks.set(id,btn); mobile.append(btn);
  }
  const more=el('button',{type:'button',className:'v2-bottom-link',onclick:()=>drawer(true)},uiIcon('menu'),el('span',{},'المزيد')); mobile.append(more);
  const actions=luxePreview&&context?.actions&&luxeActionOrder(path,'global:'+role,context.actions).length?luxeActionPalette(path,role,context.actions):null;
  // Alternate shell chrome is built only from the authorized navigation and
  // existing action descriptors. It mounts once; switching does not rebuild forms.
  const focusTitle=el('strong',{}), focusLinks=el('div',{className:'experience-focus-links'});
  const focusActions=el('div',{className:'experience-focus-actions'});
  const mobileGroups=el('nav',{className:'experience-mobile-groups'});mobileGroups.setAttribute('aria-label','مسارات التشغيل');
  const mobileActions=el('nav',{className:'experience-mobile-actions'});mobileActions.setAttribute('aria-label','اختصارات الإنجاز');
  const focusPanel=el('aside',{className:'experience-focus'},el('span',{className:'experience-eyebrow'},'WORKSPACE / FOCUS'),focusTitle,focusLinks,
    ...(context?.actions&&!config?.readOnly?[el('h3',{},'إجراءات سريعة'),focusActions]:[]));
  focusPanel.setAttribute('aria-label','إجراءات ومسارات العمل');
  function syncFocus(id){
    focusTitle.textContent=titles.get(id)||'';
    mobileGroups.replaceChildren(...luxeWorkspaces.flatMap(([key,label,icon,ids])=>{const authorized=[...titles.keys()].filter(k=>ids.includes(k));if(!authorized.length)return [];const b=el('button',{type:'button',className:'secondary',onclick:()=>open(authorized[0])},uiIcon(icon),label);b.setAttribute('aria-pressed',String(ids.includes(id)));return [b];}));
    const ids=['today','attention','customers','sales','field','inventory','finance','procurement','reports','notifications','settings'];
    const available=ids.filter(k=>k!==id&&pages.has(k));
    focusLinks.replaceChildren(...available.slice(0,6).map(k=>el('button',{type:'button',className:'secondary',onclick:()=>open(k)},uiIcon(navIcons[k]),titles.get(k))));
    if(context?.actions&&!config?.readOnly){const entries=luxeActionOrder(path,'global:'+role,context.actions);focusActions.replaceChildren(...entries.slice(0,7).map(a=>luxeActionButton(a,'secondary experience-action')));mobileActions.replaceChildren(...entries.slice(0,5).map(a=>luxeActionButton(a,'secondary experience-action')));mobileActions.hidden=!entries.length;}else{mobileActions.hidden=true;}
  }
  const head=el('div',{className:'v2-page-head'},el('div',{className:'v2-page-heading'},drawerToggle,el('div',{},trail,heading)),el('div',{className:'luxe-head-actions'},actions?.button||'',luxePreview?searchButton:'',pages.has('notifications')?bell:''));
  const layout=el('div',{className:'v2-shell',onkeydown:event=>{if(event.key==='Escape'&&nav.classList.contains('is-open')){drawer(false);drawerToggle.focus();}}},luxePreview?el('div',{className:'luxe-navigation'},rail,nav):nav,shade,el('div',{className:'v2-main'},head,luxePreview?mobileGroups:'',luxePreview?mobileActions:'',content),mobile,luxePreview?palette:'',actions?.dialog||'',luxePreview?focusPanel:'');
  if(luxePreview){layout.classList.add('luxe-shell');layout.addEventListener('madar-experience-change',()=>{layout.classList.remove('luxe-collapsed');collapse.setAttribute('aria-expanded','true');drawer(false);syncFocus(currentId);});layout.onkeydown=event=>{if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='k'){event.preventDefault();if(!palette.open)searchButton.click();}else if(event.key==='Escape'&&nav.classList.contains('is-open')){drawer(false);drawerToggle.focus();}};}
  const current=companyPages.get(path); const resolve=id=>id==='approvals'&&pages.has('attention')?'attention':id;open(pages.has(resolve(current))?resolve(current):pages.has(resolve(config?.home))?resolve(config.home):groups[0][0]);
  return {layout,nav,content,open,setUnread(count){
    noteCount.hidden=!count; noteCount.textContent=count?String(count):'';
    const button=links.get('notifications'); if(button) button.querySelector('span').textContent=count?'الإشعارات ('+count+')':'الإشعارات';
  }};
}

function v2Metric(title,value,icon,action,detail='') {
  const body=[el('div',{className:'v2-metric-label'},uiIcon(icon),el('span',{},title)),el('strong',{className:'v2-metric-value'},value),detail?el('small',{},detail):''];
  return action?el('button',{type:'button',className:'v2-metric',onclick:action},body):el('div',{className:'v2-metric'},body);
}
function v2Task(title,count,icon,action) {
  return el('button',{type:'button',className:'v2-task',onclick:action},uiIcon(icon),el('span',{},title),el('strong',{},String(count)),uiIcon('arrow'));
}
// Candidate 10: live review queues. Keep write checks and idempotency on the existing server.
function luxeDecisionCenter(path,mode,refresh,openOrder,openCustomer){
  const review=mode==='approvals';
  const titles={order:'طلبات البيع',return:'مرتجعات البيع',handover:'تسليم العهد',expense:'المصروفات',delivery:'تسليمات متأخرة',followup:'متابعات مستحقة',receive:'مرتجعات بانتظار الاستلام'};
  const icons={order:'bag',return:'box',handover:'wallet',expense:'wallet',delivery:'truck',followup:'clock',receive:'box'};
  const categories=review?['order','return','handover','expense']:['delivery','followup','receive'];
  const filter=select('decision_kind',[['','الكل'],...categories.map(k=>[k,titles[k]])]);
  const search=input('decision_search','search',{required:false,placeholder:'بحث بالاسم أو المرجع'});
  const notice=el('p',{className:'bi-notice',role:'status'}), metrics=el('div',{className:'luxe-decision-metrics'}), list=el('div',{className:'luxe-decision-list'});
  const update=el('button',{type:'button',className:'secondary',onclick:()=>load()},uiIcon('refresh'),'تحديث');
  const section=el('section',{className:'luxe-decision-center'},el('div',{className:'luxe-decision-heading'},el('div',{},el('small',{},'MADAR / INTELLIGENCE'),el('h2',{},review?'مركز الموافقات':'مركز التنبيهات التشغيلية'),el('p',{},review?'مراجعة الطلبات قبل اعتمادها · قواعد التشغيل الأصلية':'العمليات المستحقة التي تحتاج متابعة')),update),metrics,el('div',{className:'luxe-decision-filters'},search,filter),notice,list);
  let rows=[],stamp=0,failed=false;
  const fmt=n=>money.format(n/100);
  function render(){
    metrics.replaceChildren(...categories.map(k=>{const b=el('button',{type:'button',className:'secondary luxe-decision-metric',onclick:()=>{filter.value=filter.value===k?'':k;render();}},uiIcon(icons[k]),el('span',{},titles[k]),el('strong',{},failed?'—':String(rows.filter(x=>x.kind===k).length)));b.setAttribute('aria-pressed',String(filter.value===k));return b;}));
    const q=orderSearchText(search.value.trim());
    const visible=rows.filter(x=>(!filter.value||x.kind===filter.value)&&orderSearchText(x.title+' '+x.id+' '+x.subtitle).includes(q));
    list.replaceChildren(...visible.map(x=>{const actions=[];if(x.open)actions.push(el('button',{type:'button',className:'secondary',onclick:x.open},x.openLabel||'فتح التفاصيل',uiIcon('arrow')));
      if(x.receive){const qty=input('sellable_qty','number',{min:0,max:x.receive.qty,step:1,value:String(x.receive.qty)});const destination=select('stock_destination',x.receive.locations,x.receive.stock_rep);actions.push(el('details',{className:'luxe-decision-confirm'},el('summary',{},'مراجعة الاستلام'),form([label('الكمية الصالحة للبيع',qty),label('مكان الاستلام',destination)],'تأكيد استلام المرتجع',fields=>refresh(x.endpoint+'/receive',{...fields,sellable_qty:Number(fields.sellable_qty)},'تم استلام المرتجع.',true))));}
      if(x.decisions?.length){const confirm=el('details',{className:'luxe-decision-confirm'},el('summary',{},'مراجعة القرار'),el('p',{},'راجع البيانات أعلاه. القرار يطبق قواعد التشغيل الحالية.'),el('div',{className:'toolbar'},...x.decisions.map(([act,label])=>form([],label,()=>refresh(x.endpoint+'/'+act,{},'تم تسجيل القرار.',true)))));actions.push(confirm);}
      const a=el('article',{className:'luxe-decision-row'},el('div',{className:'luxe-decision-icon'},uiIcon(icons[x.kind])),el('div',{className:'luxe-decision-info'},el('small',{},titles[x.kind]),el('strong',{},x.title),el('span',{},x.subtitle),el('bdi',{className:'luxe-decision-ref'},x.id)),el('div',{className:'luxe-decision-value'},el('strong',{},x.amount==null?'':fmt(x.amount)),el('small',{},x.state)),el('div',{className:'luxe-decision-actions'},actions));a.dataset.decisionId=x.id;return a;}),...(!visible.length?[el('p',{className:'empty'},failed?'لم يتم تحميل القائمة. حاول التحديث.':'لا توجد عناصر مطابقة.')]:[]));
  }
  search.oninput=filter.onchange=render;
  async function load(){const t=++stamp;update.disabled=true;notice.textContent='جارٍ تحديث البيانات…';rows=[];failed=true;render();try{
    const d=await api(path);if(t!==stamp||!section.isConnected)return;
    const can=k=>d.role!=='rep'&&(d.access_config?.write==null||d.access_config.write.includes(k));
    const orders=unifiedRows(d.orders,d.sales_documents,'orders');
    const orderRow=(o,kind)=>({kind,id:o.id,title:o.customer,subtitle:o.product,amount:o.total,state:kind==='delivery'?'موعد التسليم '+o.expected_delivery_on:'بانتظار الاعتماد',open:()=>openOrder(o.id),openLabel:'فتح ملف الطلب',endpoint:'/orders/'+o.id,decisions:kind==='order'&&can('sales')?[['approve','تأكيد الاعتماد'],...(d.role==='owner'?[['cancel','تأكيد الإلغاء']]:[])]:[]});
    const retRow=(r,kind)=>({kind,id:r.id,title:r.customer,subtitle:r.product+' · '+r.qty+' وحدة',amount:r.amount,state:kind==='receive'?'بانتظار الاستلام':'بانتظار الاعتماد',open:()=>openOrder(r.order_id),openLabel:'فتح الطلب الأصلي',endpoint:'/returns/'+r.id,receive:kind==='receive'&&can('sales')?{qty:r.qty,stock_rep:r.stock_rep,locations:[['main','المخزن الرئيسي'],...d.stock_custody.reps.map(x=>[x.id,x.email])]}:null,decisions:kind==='return'&&can('sales')?[['approve','تأكيد الاعتماد'],['reject','تأكيد الرفض']]:[]});
    if(review){
      rows=[...orders.filter(o=>o.status==='waiting'&&!o.stage).map(o=>orderRow(o,'order')),...d.sales_returns.filter(r=>r.status==='pending').map(r=>retRow(r,'return')),...d.treasury.handovers.filter(h=>h.status==='pending').map(h=>({kind:'handover',id:h.id,title:h.email,subtitle:'طلب تسليم عهدة',amount:h.amount,state:'بانتظار المراجعة',endpoint:'/handovers/'+h.id,decisions:can('finance')?[['approve','تأكيد الاستلام'],['reject','تأكيد الرفض']]:[]})),...d.expenses.items.filter(e=>e.status==='pending').map(e=>({kind:'expense',id:e.id,title:e.email,subtitle:e.note,amount:e.amount,state:'بانتظار المراجعة',endpoint:'/expenses/'+e.id,decisions:can('finance')?[['approve','تأكيد الاعتماد'],['reject','تأكيد الرفض']]:[]}))];
    }else{
      const today=cairoDate.format(new Date());rows=[...orders.filter(o=>openDelivery(o)&&o.expected_delivery_on&&o.expected_delivery_on<today).map(o=>orderRow(o,'delivery')),...d.sales_returns.filter(r=>r.status==='approved').map(r=>retRow(r,'receive'))];
      try{const follow=await api(path+'/followups?status=open');if(t!==stamp||!section.isConnected)return;rows.push(...follow.items.filter(f=>f.due_date<=follow.today).map(f=>({kind:'followup',id:f.id,title:f.customer_name,subtitle:f.note,state:f.due_date,open:()=>openCustomer(f.customer),openLabel:'فتح متابعة العميل'})));}catch(e){notice.textContent='تعذر تحديث المتابعات: '+errorMessage(e);}
    }
    failed=false;render();if(notice.textContent==='جارٍ تحديث البيانات…')notice.textContent='آخر تحديث: '+cairoTime.format(new Date());
  }catch(e){if(t===stamp&&section.isConnected){rows=[];failed=true;render();notice.textContent=errorMessage(e);}}finally{if(t===stamp)update.disabled=false;}}
  section.luxeActivate=load;section.luxeFilter=kind=>{filter.value=categories.includes(kind)?kind:'';search.value='';render();};return section;
}

// Candidate 31: one operational inbox; keep existing API writes, role scope and historical views.
const luxeTaskFilters=new Map();
function luxeTaskCenter(path,role,refresh,{popup,openOrder,openCustomer,openReceipt,openVisit,history,notifications}){
  const office=role!=='rep', scope=JSON.stringify([user.email,path,role]);
  const titles={order:'طلب بيع',return:'مرتجع بيع',handover:'تسليم عهدة',expense:'مصروف',delivery:'تسليم متأخر',receive:'استلام مرتجع',followup:'متابعة عميل',collection:'تحصيل مطلوب',visit:'زيارة مطلوبة'};
  const icons={order:'bag',return:'return',handover:'wallet',expense:'wallet',delivery:'truck',receive:'box',followup:'clock',collection:'wallet',visit:'pin'};
  const approvalKinds=['order','return','handover','expense'];
  const tabs=[['all','الكل'],['customers','العملاء'],['collection','التحصيل'],...(office?[['approvals','الموافقات']]:[]),['operations','العمليات']];
  const stored=luxeTaskFilters.get(scope)||{kind:'all',query:'',late:false};let filter={...stored},rows=[],today='',stamp=0,ready=false,followReady=false,baseReady=false;
  const metrics=el('div',{className:'luxe-task-metrics'}),bar=el('div',{className:'luxe-task-tabs'}),list=el('div',{className:'luxe-task-list'}),notice=el('p',{className:'bi-notice',role:'status'});
  const search=input('task_search','search',{required:false,placeholder:'ابحث بالعميل أو الهاتف أو المنطقة أو المرجع',value:filter.query});search.setAttribute('aria-label','بحث المتابعات');
  const update=el('button',{type:'button',className:'secondary',onclick:()=>load()},uiIcon('refresh'),'تحديث');
  const late=el('button',{type:'button',className:'secondary',onclick:()=>{filter.late=!filter.late;render();}},uiIcon('clock'),'المتأخرة فقط');
  const section=el('section',{className:'luxe-task-center'},el('div',{className:'luxe-decision-heading'},el('div',{},el('h2',{},'المطلوب تنفيذه ومراجعته')),update),metrics,bar,el('div',{className:'luxe-task-search'},search,late),notice,list,el('div',{className:'toolbar luxe-task-history'},el('button',{type:'button',className:'secondary',onclick:history},'سجل المتابعات'),el('button',{type:'button',className:'secondary',onclick:notifications},'الإشعارات')));
  const fmt=n=>money.format(n/100);
  const matches=(r,k)=>k==='all'||k===r.kind||k==='customers'&&['followup','visit'].includes(r.kind)||k==='due-followups'&&['followup','visit','collection'].includes(r.kind)||k==='approvals'&&approvalKinds.includes(r.kind)||k==='operations'&&['delivery','receive'].includes(r.kind);
  const setFilter=(kind='all',onlyLate=false)=>{filter={kind,query:'',late:onlyLate};search.value='';render();};
  function count(k){return rows.filter(r=>matches(r,k)).length;}
  function available(k){return k==='all'?baseReady&&followReady:['customers','followup','collection','visit','due-followups'].includes(k)?followReady:baseReady;}
  function metric(title,value,fn){return el('button',{type:'button',className:'secondary luxe-task-metric',onclick:fn},el('small',{},title),el('strong',{},String(value)));}
  function review(r){
    const body=el('section',{className:'luxe-task-review'},el('h3',{},r.title),el('p',{},r.subtitle),el('div',{className:'luxe-task-review-value'},el('span',{},r.state),r.amount!=null?el('strong',{},fmt(r.amount)):''));
    if(r.open)body.append(el('button',{type:'button',className:'secondary',onclick:()=>{body.closest('dialog')?.close();r.open();}},r.openLabel||'فتح التفاصيل'));
    if(r.receive){const qty=input('sellable_qty','number',{min:0,max:r.receive.qty,step:1,value:String(r.receive.qty)});body.append(form([label('الكمية الصالحة للبيع',qty),label('مكان الاستلام',select('stock_destination',r.receive.locations,r.receive.stock_rep))],'تأكيد استلام المرتجع',fields=>refresh(r.endpoint+'/receive',{...fields,sellable_qty:Number(fields.sellable_qty)},'تم استلام المرتجع.',true)));}
    if(r.deliver)body.append(deliveryForm(r.id,refresh,r.canCollect));
    if(r.decisions?.length)body.append(el('p',{className:'stock-hint'},'راجع العملية قبل تسجيل القرار.'),el('div',{className:'toolbar'},...r.decisions.map(([act,label])=>form([],label,()=>refresh(r.endpoint+'/'+act,{},'تم تسجيل القرار.',true)))));
    if(r.task){const f=r.task,ep=(f.source==='missed_visit'?'/missed-visit-followups/':'/followups/')+f.id;if(r.canField){body.append(form([label('نتيجة المتابعة',input('outcome','text',{maxLength:250}))],'تسجيل النتيجة',fields=>refresh(ep+'/complete',fields,'تم إغلاق المتابعة.',true)));if(f.source==='manual')body.append(el('details',{},el('summary',{},'تأجيل المتابعة'),form([label('الموعد الجديد',input('date','date',{min:today}))],'حفظ الموعد',fields=>refresh(ep+'/reschedule',fields,'تم تحديث موعد المتابعة.',true))));}}
    section.append(body);if(!popup.open(body,titles[r.kind],undefined,{onDismiss:()=>body.remove()}))body.remove();
  }
  function render(){
    luxeTaskFilters.set(scope,{...filter});late.setAttribute('aria-pressed',String(filter.late));
    metrics.replaceChildren(metric('مطلوب تنفيذه',baseReady&&followReady?rows.length:'—',()=>setFilter()),metric('متأخر',baseReady&&followReady?rows.filter(r=>r.late).length:'—',()=>setFilter('all',true)),...(office?[metric('موافقات',baseReady?count('approvals'):'—',()=>setFilter('approvals'))]:[metric('تحصيلات مطلوبة',followReady?count('collection'):'—',()=>setFilter('collection'))]));
    bar.replaceChildren(...tabs.map(([k,t])=>{const b=el('button',{type:'button',className:'secondary',onclick:()=>setFilter(k,filter.late)},t+' '+(available(k)?count(k):'—'));b.dataset.taskFilter=k;b.setAttribute('aria-pressed',String(k===filter.kind||k==='approvals'&&approvalKinds.includes(filter.kind)||k==='operations'&&['delivery','receive'].includes(filter.kind)||k==='customers'&&['followup','visit'].includes(filter.kind)));return b;}));
    const q=orderSearchText(filter.query.trim());const visible=rows.filter(r=>matches(r,filter.kind)&&(!filter.late||r.late)&&orderSearchText([r.title,r.id,r.subtitle,r.phone,r.address].filter(Boolean).join(' ')).includes(q));
    list.replaceChildren(...visible.map(r=>{const buttons=[];const actionable=r.decisions?.length||r.receive||r.deliver||r.canField&&r.task;
      if(r.kind==='collection'&&r.canCollect)buttons.push(el('button',{type:'button',className:'luxe-task-action',onclick:()=>openReceipt(r.task.customer)},uiIcon('wallet'),'تحصيل'));
      if(r.kind==='visit'&&r.canField&&openVisit)buttons.push(el('button',{type:'button',className:'luxe-task-action',onclick:()=>openVisit(r.task.customer)},uiIcon('pin'),'بدء الزيارة'));
      if(actionable)buttons.push(el('button',{type:'button',className:buttons.length?'secondary':'luxe-task-action',onclick:()=>review(r)},r.task?'تسجيل النتيجة':r.deliver?'تأكيد التسليم':'مراجعة '+titles[r.kind]));
      if(r.open)buttons.push(el('button',{type:'button',className:'secondary',onclick:r.open},r.openLabel||'فتح التفاصيل'));
      const card=el('article',{className:'luxe-task-row'},el('div',{className:'luxe-task-icon'},uiIcon(icons[r.kind])),el('div',{className:'luxe-task-info'},el('small',{},titles[r.kind]),el('strong',{},r.title),el('span',{},r.subtitle),r.address?el('small',{},r.address):'',r.phone?el('small',{},r.phone):'',el('small',{className:r.late?'luxe-task-late':''},r.state)),el('div',{className:'luxe-task-value'},r.amount!=null?el('strong',{},fmt(r.amount)):'',r.due?el('small',{},r.due):''),el('div',{className:'luxe-task-actions'},buttons));card.dataset.decisionId=r.id;card.dataset.taskKind=r.kind;return card;}),...(!visible.length?[el('p',{className:'empty'},ready&&available(filter.kind)?'لا توجد مهام مطابقة.':'البيانات غير مكتملة؛ حدّث القائمة.')]:[]));
  }
  search.oninput=()=>{filter.query=search.value;render();};
  async function load(){const t=++stamp;update.disabled=true;notice.textContent='جارٍ تحديث المهام…';ready=followReady=baseReady=false;rows=[];render();try{
    const [base,follow]=await Promise.allSettled([api(path),api(path+'/followups?status=open')]);if(t!==stamp||!section.isConnected)return;
    const d=base.status==='fulfilled'?base.value:null;today=follow.status==='fulfilled'?follow.value.today:cairoDate.format(new Date());baseReady=!!d;followReady=follow.status==='fulfilled';
    const can=k=>d&&luxeActionAllowed(d.access_config,k);const officeCan=k=>office&&can(k);
    if(d){const orders=unifiedRows(d.orders,d.sales_documents,'orders');const orderRow=(o,kind)=>({kind,id:o.id,title:o.customer,subtitle:o.product,amount:o.total,state:kind==='delivery'?'متأخر': 'بانتظار الاعتماد',due:kind==='delivery'?o.expected_delivery_on:null,late:kind==='delivery',open:()=>openOrder(o.id),openLabel:'فتح الطلب',endpoint:'/orders/'+o.id,deliver:kind==='delivery'&&o.stage==='shipped'&&role!=='accountant'&&can('sales'),canCollect:can('collections'),decisions:kind==='order'&&officeCan('sales')?[['approve','تأكيد الاعتماد'],...(role==='owner'?[['cancel','تأكيد الإلغاء']]:[])]:[]});
      const retRow=(r,kind)=>({kind,id:r.id,title:r.customer,subtitle:r.product+' · '+r.qty+' وحدة',amount:r.amount,state:kind==='receive'?'بانتظار الاستلام':'بانتظار الاعتماد',open:()=>openOrder(r.order_id),openLabel:'فتح الطلب الأصلي',endpoint:'/returns/'+r.id,receive:kind==='receive'&&officeCan('sales')?{qty:r.qty,stock_rep:r.stock_rep,locations:[['main','المخزن الرئيسي'],...d.stock_custody.reps.map(x=>[x.id,x.email])]}:null,decisions:kind==='return'&&officeCan('sales')?[['approve','تأكيد الاعتماد'],['reject','تأكيد الرفض']]:[]});
      if(office){rows.push(...orders.filter(o=>o.status==='waiting'&&!o.stage).map(o=>orderRow(o,'order')),...d.sales_returns.filter(r=>r.status==='pending').map(r=>retRow(r,'return')),...d.sales_returns.filter(r=>r.status==='approved').map(r=>retRow(r,'receive')),...d.treasury.handovers.filter(h=>h.status==='pending').map(h=>({kind:'handover',id:h.id,title:h.email,subtitle:'طلب تسليم عهدة',amount:h.amount,state:'بانتظار المراجعة',endpoint:'/handovers/'+h.id,decisions:officeCan('finance')?[['approve','تأكيد الاستلام'],['reject','تأكيد الرفض']]:[]})),...d.expenses.items.filter(e=>e.status==='pending').map(e=>({kind:'expense',id:e.id,title:e.email,subtitle:e.note,amount:e.amount,state:'بانتظار المراجعة',endpoint:'/expenses/'+e.id,decisions:officeCan('finance')?[['approve','تأكيد الاعتماد'],['reject','تأكيد الرفض']]:[]})));}
      rows.push(...orders.filter(o=>openDelivery(o)&&o.expected_delivery_on&&o.expected_delivery_on<today).map(o=>orderRow(o,'delivery')));
    }
    if(followReady)rows.push(...follow.value.items.filter(f=>f.due_date<=today).map(f=>{const c=d?.customers.find(c=>c.id===f.customer);return {kind:f.reason==='collection'?'collection':f.reason==='visit'?'visit':'followup',id:f.id,title:f.customer_name,subtitle:f.note,phone:c?.phone,address:c?.address,due:f.due_date,late:f.due_date<today,state:f.due_date<today?'متأخرة':'اليوم',task:f,canField:can('field'),canCollect:can('collections'),open:()=>openCustomer(f.customer),openLabel:'ملف العميل'};}));
    rows.sort((a,b)=>Number(!!b.late)-Number(!!a.late)||(a.due||'9999').localeCompare(b.due||'9999')||Number(approvalKinds.includes(b.kind))-Number(approvalKinds.includes(a.kind))||a.title.localeCompare(b.title,'ar'));
    ready=true;render();notice.textContent=baseReady&&followReady?'':!baseReady&&!followReady?'تعذر تحميل المهام.':'القائمة جزئية؛ تعذر تحميل '+(!baseReady?'العمليات':'المتابعات')+'.';
  }catch(e){if(t===stamp&&section.isConnected){notice.textContent=errorMessage(e);render();}}finally{if(t===stamp)update.disabled=false;}}
  section.luxeActivate=load;section.luxeFilter=k=>setFilter(k==='followup'?'due-followups':k||'all');return section;
}

function luxeExecutive(path,data,go,links) {
  const end=cairoDate.format(new Date());
  const fmt=v=>v==null?'غير متاح':formatPiastres(v);
  const displayMoney=v=>v==null?'—':new Intl.NumberFormat('en-US',{maximumFractionDigits:2}).format(v/100);
  const shift=n=>{const d=new Date(end+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};
  const period=select('luxe_period',[['30','آخر 30 يومًا'],['7','آخر 7 أيام'],['month','هذا الشهر'],['1','اليوم']],'month');
  const dates=el('small',{className:'luxe-range'}),message=el('p',{className:'bi-notice',role:'status'}),output=el('div',{className:'luxe-exec-output'});
  const refresh=el('button',{type:'button',className:'secondary v2-icon-button',onclick:()=>load(),title:'تحديث'},uiIcon('refresh'));refresh.setAttribute('aria-label','تحديث النظرة العامة');
  const section=el('section',{className:'luxe-executive operational-executive'},el('div',{className:'luxe-exec-toolbar'},el('div',{className:'luxe-period-description'},el('small',{className:'luxe-exec-caption'},'أداء الشركة وما يحتاج تدخلك'),dates),el('div',{className:'luxe-period-controls'},period,refresh)),message,output);
  let ticket=0;period.onchange=load;
  const action=(title,value,icon,fn,detail,cls='')=>{const trend=detail.match(/([+-][0-9.]+%)/);return el('button',{type:'button',className:'secondary luxe-exec-metric '+cls,onclick:fn},el('div',{className:'luxe-kpi-icon'},uiIcon(icon)),el('div',{className:'luxe-kpi-content'},el('span',{className:'luxe-metric-top'},title),el('strong',{className:'luxe-figure'},el('bdi',{},displayMoney(value)),el('small',{className:'luxe-currency'},'ج.م')),el('small',{className:trend?'luxe-trend '+(trend[1][0]==='+'?'positive':'negative'):''},trend?(trend[1][0]==='+'?'▲ ':'▼ ')+trend[1]+' · مقارنة بالفترة السابقة':detail)));};
  const change=(a,b)=>b?((a-b)/Math.abs(b)*100>=0?'+':'')+((a-b)/Math.abs(b)*100).toFixed(1)+'%':'لا توجد قاعدة مقارنة';
  const box=(title,...children)=>el('div',{className:'luxe-pane'},el('h3',{},title),...children);
  async function load(){
    const t=++ticket,from=period.value==='month'?end.slice(0,7)+'-01':shift(1-Number(period.value));dates.textContent=from+' — '+end;message.textContent='جارٍ تحديث الأداء…';refresh.disabled=true;output.setAttribute('aria-busy','true');
    const q=dimension=>new URLSearchParams({from,to:end,dimension});
    try{
      const [daily,actors,perf,follow,latest]=await Promise.allSettled([api(path+'/business-intelligence?'+q('day')),api(path+'/business-intelligence?'+q('actor')),api(path+'/field-performance?'+new URLSearchParams({week:end})),api(path+'/followups?status=open'),api(path)]);
      if(t!==ticket||!section.isConnected)return;if(daily.status!=='fulfilled')throw daily.reason;
      const r=daily.value,c=r.current,p=r.previous;
      const drill=(id,kind)=>go('reports',null,{from:r.from_date,to:r.to_date,group:id,kind});
      // The API exposes a reference-cost margin, not a verified net profit. Never substitute it.
      const profitNote=c.missing_cost?'تكاليف غير مكتملة؛ صافي الربح غير متاح':'صافي الربح المحاسبي غير متاح من هذا التقرير';
      const profit=el('button',{type:'button',className:'secondary luxe-exec-metric luxe-profit-metric',onclick:()=>drill(null,null)},el('div',{className:'luxe-kpi-icon'},uiIcon('chart')),el('div',{className:'luxe-kpi-content'},el('span',{className:'luxe-metric-top'},'صافي الربح'),el('strong',{className:'luxe-figure'},'—'),el('small',{},profitNote)));
      const metrics=el('div',{className:'luxe-exec-metrics'},action('صافي المبيعات',c.net_sales,'chart',()=>drill(null,null),'مقارنة: '+change(c.net_sales,p.net_sales),'luxe-hero-metric'),action('التحصيلات',c.collections,'coins',()=>drill(null,'receipt'),'مقارنة: '+change(c.collections,p.collections)),profit);
      const reps=perf.status==='fulfilled'?perf.value.reps:[];
      let target=0,actual=0;
      for(const rep of reps){if(rep.targets.sales>0){target+=rep.targets.sales;actual+=rep.actual.sales;}}
      const pct=target?Math.round(actual/target*100):null;
      const bar=el('div',{className:'operational-progress'},el('span',{style:'width:'+Math.max(0,Math.min(100,pct??0))+'%'}));
      bar.setAttribute('role','progressbar');bar.setAttribute('aria-label','نسبة تحقيق مستهدف البيع الأسبوعي');bar.setAttribute('aria-valuemin','0');bar.setAttribute('aria-valuemax','100');if(pct!==null)bar.setAttribute('aria-valuenow',String(Math.max(0,Math.min(100,pct))));
      const targetBox=box('مستهدف البيع الأسبوعي',el('div',{className:'operational-target-main'},el('strong',{className:'luxe-figure'},pct===null?'—':pct+'%'),el('small',{},perf.status!=='fulfilled'?'تعذر تحميل المستهدف':target?'المحقق من المستهدف':'لم يُحدد مستهدف')),bar,el('div',{className:'luxe-target-values'},el('span',{},'المحقق',el('bdi',{},target?fmt(actual):'—')),el('span',{},'المستهدف',el('bdi',{},target?fmt(target):'—'))),el('small',{},perf.status==='fulfilled'?perf.value.week+' — '+perf.value.end+' · المناديب أصحاب مستهدف بيع فقط':''),el('button',{type:'button',className:'secondary',onclick:links.performance},'عرض المستهدفات',uiIcon('arrow')));
      const live=latest.status==='fulfilled'?latest.value:null;
      const orders=live?unifiedRows(live.orders,live.sales_documents,'orders'):[];
      const alertsList=[['طلبات تنتظر الاعتماد',live?orders.filter(x=>x.status==='waiting'&&!x.stage).length:null,'bag',()=>go('approvals',null,{kind:'order'})],['تسليمات متأخرة',live?orders.filter(x=>openDelivery(x)&&x.expected_delivery_on&&x.expected_delivery_on<end).length:null,'truck',()=>go('attention',null,{kind:'delivery'})],['عهد تنتظر الاستلام',live?live.treasury.handovers.filter(x=>x.status==='pending').length:null,'wallet',()=>go('approvals',null,{kind:'handover'})],['مرتجعات تنتظر المراجعة',live?live.sales_returns.filter(x=>x.status==='pending').length:null,'box',()=>go('approvals',null,{kind:'return'})],['مصروفات تنتظر المراجعة',live?live.expenses.items.filter(x=>x.status==='pending').length:null,'wallet',()=>go('approvals',null,{kind:'expense'})],['متابعات مستحقة',follow.status==='fulfilled'?follow.value.items.filter(x=>x.due_date<=follow.value.today).length:null,'clock',()=>go('attention',null,{kind:'followup'})]];
      const pending=alertsList.filter(x=>x[1]===null||x[1]>0);
      const alerts=box('مطلوب تدخلك',el('div',{className:'v2-task-list'},...(pending.length?pending.map(([title,count,icon,fn])=>v2Task(title,count===null?'—':count,icon,fn)):[el('p',{className:'operational-clear'},'لا توجد عمليات تحتاج تدخلك حاليًا')])),el('button',{type:'button',className:'secondary',onclick:()=>go('attention')},'كل المتابعات',uiIcon('arrow')));
      const weekly=k=>perf.status==='fulfilled'?reps.reduce((n,x)=>n+x.actual[k],0):null;
      const item=(title,value,note,fn)=>el('button',{type:'button',className:'secondary operational-stat',onclick:fn},el('small',{},title),el('strong',{},value===null?'—':String(value)),el('span',{},note,uiIcon('arrow')));
      // Count orders as shown in the original order workspace (mixed documents may be split into rows).
      const activeOrders=live?orders.filter(x=>x.status==='waiting').length:null;
      const operations=box('الأداء التشغيلي',el('div',{className:'operational-stats'},item('الزيارات',weekly('visits'),'الأسبوع الحالي',links.visits),item('عملاء مكتسبون',weekly('customers'),'الأسبوع الحالي',links.growth),item('طلبات قيد التنفيذ',activeOrders,'الحالة الحالية',links.orders)));
      const ar=actors.status==='fulfilled'?actors.value.groups:[];
      const detail=box('أداء الفريق',ar.length?el('div',{className:'operational-team'},...ar.slice().sort((a,b)=>b.net_sales-a.net_sales).slice(0,3).map(x=>el('button',{type:'button',className:'secondary operational-team-row',onclick:()=>go('reports',null,{from:r.from_date,to:r.to_date,dimension:'actor',group:x.id,kind:null})},el('span',{},x.label),el('bdi',{},fmt(x.net_sales)),uiIcon('arrow')))):el('p',{className:'empty'},actors.status==='fulfilled'?'لا توجد حركات في الفترة':'تعذر تحميل أداء الفريق'),el('button',{type:'button',className:'secondary',onclick:links.performance},'الفريق والمناطق',uiIcon('arrow')));
      const chartPane=box('المبيعات والتحصيلات عبر الفترة');
      const chartMode=el('div',{className:'luxe-chart-mode',role:'group','aria-label':'طريقة عرض الشارت'}), chartBody=el('div',{className:'luxe-chart-body'});
      function renderChart(mode){for(const button of chartMode.children)button.setAttribute('aria-pressed',String(button.dataset.mode===mode));chartBody.replaceChildren(luxeDailyChart(r,drill,fmt,mode==='cumulative'));}
      for(const [mode,title] of [['cumulative','تراكمي'],['daily','يومي']]){const button=el('button',{type:'button',className:'secondary',onclick:()=>renderChart(mode)},title);button.dataset.mode=mode;chartMode.append(button);}
      chartPane.firstElementChild.replaceWith(el('div',{className:'luxe-chart-toolbar'},el('h3',{},'المبيعات والتحصيلات عبر الفترة'),chartMode));chartPane.append(chartBody);renderChart('cumulative');
      output.replaceChildren(metrics,el('div',{className:'luxe-exec-mid'},chartPane,targetBox),operations,el('div',{className:'luxe-exec-bottom'},alerts,detail));message.textContent='';
    }catch(e){if(t===ticket&&section.isConnected){output.replaceChildren();message.textContent=errorMessage(e);}}finally{if(t===ticket){refresh.disabled=false;output.removeAttribute('aria-busy');}}
  }
  queueMicrotask(load);return section;
}

function managementToday(path,data,go,shortcuts) {
  const output=el('div',{className:'v2-dashboard-data'},el('p',{className:'empty'},'جارٍ تحميل مؤشرات اليوم…'));
  const date=cairoDate.format(new Date());
  const actionBar=el('div',{className:'v2-quick'},shortcuts.map(([title,icon,action])=>el('button',{type:'button',className:'secondary',onclick:action},uiIcon(icon),title)));
  const update=el('button',{type:'button',className:'secondary v2-icon-button',title:'تحديث المؤشرات',onclick:()=>load(true)},uiIcon('refresh')); update.setAttribute('aria-label','تحديث المؤشرات');
  const section=el('section',{className:'v2-daily'},el('div',{className:'v2-section-head'},el('div',{},el('h2',{},'نظرة على يوم العمل'),el('small',{},date+' · بتوقيت القاهرة')),update),actionBar,output);
  async function load(reloadWorkspace=false){
    update.disabled=true;
    try{
      const [report,follow,current]=await Promise.all([api(path+'/reports?'+new URLSearchParams({from:date,to:date})),api(path+'/followups?status=open'),reloadWorkspace?api(path):Promise.resolve(data)]);
      if(!output.isConnected)return;
      const total=kind=>report.totals[kind]?.amount||0, count=kind=>report.totals[kind]?.count||0;
      const due=follow.items.filter(x=>x.due_date<=follow.today);
      const fmt=v=>money.format(v/100);
      const metricGrid=el('div',{className:'v2-metrics'},
        v2Metric('صافي المبيعات',fmt(report.net_sales),'chart',()=>go('reports'),count('invoice')+' فواتير اليوم'),
        v2Metric('التحصيلات',fmt(total('receipt')),'wallet',()=>go('reports'),count('receipt')+' عمليات تحصيل'),
        v2Metric('المستحق على العملاء',fmt(report.snapshot.due),'users',()=>go('customers'),'الرصيد الحالي، دون فلتر تاريخ'),
        v2Metric('رصيد الخزينة',fmt(report.snapshot.cash),'wallet',()=>go('finance'),'الرصيد الحالي'));
      const tasks=el('div',{className:'v2-task-list'},
        v2Task('متابعات اليوم والمتأخرة',due.length,'clock',()=>go('field')),
        v2Task('طلبات تنتظر المعالجة',current.orders.filter(x=>x.status==='waiting').length,'bag',()=>go('sales')),
        v2Task('تسليمات أموال تنتظر الاعتماد',current.treasury.handovers.filter(x=>x.status==='pending').length,'wallet',()=>go('finance')),
        v2Task('مرتجعات تنتظر المراجعة',current.sales_returns.filter(x=>x.status==='pending').length,'box',()=>go('sales')));
      const recent=report.operations.slice(0,5).map(x=>el('div',{className:'v2-activity-row'},uiIcon(x.kind==='invoice'?'bag':x.kind==='receipt'?'wallet':'clock'),el('div',{},el('strong',{},reportKinds[x.kind]||x.kind),el('small',{},x.customer||x.email)),el('bdi',{},x.kind==='visit'?'—':fmt(x.amount))));
      output.replaceChildren(metricGrid,el('div',{className:'v2-dashboard-columns'},el('div',{},el('h3',{},'يحتاج إلى إجراء'),tasks),el('div',{},el('h3',{},'آخر حركات اليوم'),el('div',{className:'v2-task-list'},recent.length?recent:el('p',{className:'empty v2-empty'},'لا توجد حركات اليوم.')))));
    } catch(error){if(output.isConnected)output.replaceChildren(el('p',{className:'empty v2-empty'},'تعذر تحميل المؤشرات. '+errorMessage(error)));}
    finally{update.disabled=false;}
  }
  queueMicrotask(load); return section;
}

function inventoryLedgerPanel(path) {
  const today = cairoDate.format(new Date());
  const heading = el('h3',{tabIndex:-1});
  const results = el('div');
  const close = el('button',{type:'button',className:'secondary'},'إغلاق الكشف');
  const labels = {opening:'رصيد تأسيسي',sale:'بيع',return:'مرتجع مستلم',adjustment:'تسوية جرد',supplier_receipt:'استلام من مورد',supplier_return:'مرتجع لمورد',unbilled_supplier_return:'مرتجع قبل فاتورة المورد',
    dispatch_loss:'تسوية فقد في الطريق',transfer_issue:'صرف عهدة',transfer_return:'رد عهدة',transfer_receive:'استلام من المخزن',transfer_recover:'رد من بضاعة الطريق'};
  let selected;
  let location;
  let origin;
  let period = {from:today,to:today};
  let ticket = 0;
  const number = new Intl.NumberFormat('ar-EG');
  const quantity = value => value === null ? '—' : number.format(value);
  const controls = form([
    label('من تاريخ',input('from','date',{value:today})),
    label('إلى تاريخ',input('to','date',{value:today}))
  ],'عرض الحركة',async fields => {
    await load(fields);
  });
  controls.className = 'report-filters';
  const section = el('div',{hidden:true},heading,close,controls,results);
  function hide() {
    ticket++;
    section.hidden = true;
  }
  close.onclick = () => { hide(); origin?.focus(); };

  async function load(fields, page = 1) {
    const request = ++ticket;
    const query = new URLSearchParams({...fields,page:String(page)});
    if (location) query.set('location',location[0]);
    results.replaceChildren(el('p',{},'جارٍ تحميل حركة الصنف…'));
    try {
      const report = await api(path+'/products/'+selected.id+'/inventory-ledger?'+query);
      if (!section.isConnected || request !== ticket) return;
      period = fields;
      const stats = [['أول الفترة',report.opening],['الوارد بالفترة',report.incoming],
        ['المنصرف بالفترة',report.outgoing],['آخر الفترة',report.closing],
        ['المحجوز حاليًا',report.current.reserved],['المتاح حاليًا',report.current.available]];
      if (report.in_transit) stats.push(['في الطريق حاليًا',report.in_transit]);
      const blocks = [el('div',{className:'report-metrics'},stats.map(([title,value]) =>
        el('div',{},el('span',{},title),el('strong',{},quantity(value)))))];
      if (report.stock_difference) {
        blocks.push(el('p',{className:'error'},'فرق بين رصيد المخزون الحالي والحركة المسجلة: '+quantity(report.stock_difference)));
      }
      if (report.undated || report.invalid_seed) {
        blocks.push(el('p',{className:'error'},'الرصيد التاريخي غير متاح بسبب نقص أو عدم اتساق بيانات الحركة.'));
      } else if (report.inferred_seed) {
        blocks.push(el('p',{},'الكمية الافتتاحية للصنف القديم محسوبة من الرصيد والحركات المتاحة.'));
      }
      const rows = report.entries.map(entry => [
        cairoTime.format(new Date(entry.posted_at.replace(' ','T')+'Z')),labels[entry.kind],
        el('bdi',{title:entry.ref},entry.ref.slice(0,8)),entry.delta > 0 ? quantity(entry.delta) : '—',
        entry.delta < 0 ? quantity(-entry.delta) : '—',entry.damaged ? quantity(entry.damaged) : '—',
        quantity(entry.balance === null ? null : entry.balance-entry.delta),quantity(entry.balance),
        entry.actor || '—',entry.note || '—'
      ]);
      blocks.push(table(['الوقت','الحركة','المرجع','وارد','منصرف','تالف','قبل الحركة','بعد الحركة','المستخدم','ملاحظات الحركة'],rows));
      if (report.count > report.page_size) {
        const previous = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(fields,page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>load(fields,page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+page),next));
      }
      results.replaceChildren(...blocks);
    } catch (error) {
      if (section.isConnected && request === ticket) results.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }

  return {section,hide,open(product,button,stockLocation) {
    selected = product;
    location = stockLocation;
    origin = button;
    heading.textContent = 'كشف حركة '+product.name+(location ? ' · '+location[1] : '');
    section.hidden = false;
    heading.focus();
    return load(period);
  }};
}

function inventoryCountsPanel(path, role, refresh, onRecord, canWrite=true) {
  const heading = el('h3',{tabIndex:-1});
  const snapshot = el('p',{className:'account-balance'});
  snapshot.setAttribute('role','status');
  const history = el('div');
  const begin = el('button',{type:'button',className:'secondary'},'بدء الجرد');
  const close = el('button',{type:'button',className:'secondary'},'إغلاق الجرد');
  const counted = input('counted','number',{min:0,max:1000000000,step:1});
  const note = input('note','text',{required:false,maxLength:250});
  const number = new Intl.NumberFormat('ar-EG');
  let position;
  let route;
  let origin;
  let ticket = 0;
  const entry = form([label('الكمية المعدودة',counted),label('ملاحظة',note)],'حفظ نتيجة الجرد',async fields => {
    if (!position) return;
    const endpoint = route;
    const observed = position;
    const data = {...fields,counted:Number(fields.counted),expected:observed.expected,movement_revision:observed.movement_revision};
    await api(endpoint,data,true);
    sessionStorage.removeItem(JSON.stringify([user.email,endpoint,data]));
    onRecord?.();
    if (section.hidden || route !== endpoint || position !== observed) return;
    reset();
    status('تم حفظ نتيجة جرد الصنف.');
    await load();
  });
  const section = el('div',{hidden:true},heading,el('div',{className:'toolbar'},...(canWrite?[begin]:[]),close),snapshot,entry,history);

  function reset() {
    position = null;
    snapshot.textContent = '';
    entry.hidden = true;
    entry.reset();
    begin.textContent = 'بدء الجرد';
  }

  function reviewCell(item) {
    if (!item.difference) return 'مطابق';
    if (item.decision) {
      const when = cairoTime.format(new Date(item.reviewed_at.replace(' ','T')+'Z'));
      const decision = item.decision === 'adjust' ? 'تمت تسوية الكمية' : 'اتقفل من غير تسوية';
      return el('div',{},el('strong',{},decision),el('p',{},item.review_reason),
        el('small',{},item.reviewer+' · '+when));
    }
    if (role !== 'owner' || !canWrite) return errors[item.adjustment_block] || 'بانتظار المراجعة';
    const steps = [['close','إغلاق من غير تسوية','تم إغلاق مراجعة فرق الجرد.']];
    if (!item.adjustment_block) steps.unshift(['adjust','اعتماد تسوية الكمية','تم تحديث كمية الصنف وإضافة التسوية إلى كشف الحركة.']);
    const actions = steps.map(([action,title,message]) =>
      el('details',{},el('summary',{},title),
        form([label('سبب القرار',input('reason','text',{maxLength:250}))],title,
          fields=>refresh(route.slice(path.length)+'/'+item.id+'/'+action,fields,message,true))));
    return el('div',{},item.adjustment_block ? el('small',{},errors[item.adjustment_block]) : '',actions);
  }

  async function load(page = 1, capture = false) {
    const request = ++ticket;
    try {
      const report = await api(route+'?page='+page);
      if (!section.isConnected || request !== ticket) return;
      if (capture) {
        position = report.position;
        snapshot.textContent = 'رصيد الصنف حسب مدار '+number.format(position.expected)+' وحدة.';
        entry.hidden = false;
        begin.textContent = 'تحديث رصيد الجرد';
      }
      const rows = report.items.map(item => {
        const variance = item.difference
          ? (item.difference < 0 ? 'عجز ' : 'زيادة ')+number.format(Math.abs(item.difference))
          : 'مطابق';
        return [cairoTime.format(new Date(item.created.replace(' ','T')+'Z')),item.email,
          number.format(item.expected),number.format(item.counted),variance,item.note || '—',reviewCell(item)];
      });
      history.replaceChildren(table(['وقت الجرد','المستخدم','رصيد مدار','العد الفعلي','الفرق','ملاحظة','المراجعة'],rows));
      if (report.count > report.page_size) {
        const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>load(page+1)},'التالي');
        history.append(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
      }
    } catch (error) {
      if (!section.isConnected || request !== ticket) return;
      if (capture) snapshot.textContent = '';
      history.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }

  begin.onclick = async () => {
    if (entry.querySelector('button').disabled) return;
    position = null;
    entry.hidden = true;
    snapshot.textContent = 'جارٍ تحديث رصيد الجرد…';
    history.replaceChildren();
    begin.disabled = true;
    await load(1,true);
    begin.disabled = false;
  };
  function hide() {
    ticket++;
    section.hidden = true;
  }
  close.onclick = () => { hide(); origin?.focus(); };
  return {section,hide,open(product,button,location) {
    route = location ? path+'/stock-custody/'+location[0]+'/products/'+product.id+'/counts'
      : path+'/products/'+product.id+'/inventory-counts';
    origin = button;
    heading.textContent = 'جرد '+product.name+(location ? ' · '+location[1] : '');
    reset();
    history.replaceChildren();
    section.hidden = false;
    heading.focus();
    return load();
  }};
}

function formatPiastres(value) {
  if (value === null) return '—';
  const amount = BigInt(value);
  const whole = amount/100n;
  const remainder = amount < 0n ? -amount % 100n : amount % 100n;
  return money.formatToParts(amount < 0n && whole === 0n ? -0 : whole)
    .map(part=>part.type === 'fraction' ? piastreDigits.format(remainder) : part.value).join('');
}

function inventoryValuationPanel(path, role, canWrite=true) {
  const result = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  let search = '';
  let ticket = 0;

  async function load(page = 1) {
    const request = ++ticket;
    const query = new URLSearchParams({search,page:String(page)});
    const report = await madarRead(result,'جارٍ تحميل تقييم المخزون…',()=>api(path+'/inventory-valuation?'+query),()=>request===ticket,'cards');
    if (!result.isConnected || request !== ticket) return;
    const metric = (title,value) => el('div',{},el('span',{},title),el('strong',{},value));
    const blocks = [el('div',{className:'report-metrics'},
      metric('قيمة المخزون بتكلفة مسجّلة',formatPiastres(report.valued_stock)),
      metric('قيمة المحجوز بتكلفة مسجّلة',formatPiastres(report.valued_reserved)),
      metric('أصناف لها رصيد وتكلفتها ناقصة',number.format(report.missing_products)))];
    if (report.missing_units) {
      blocks.push(el('p',{},'فيه '+number.format(report.missing_units)+' وحدة تكلفتها لسه ناقصة.'));
    }
    const headers = ['الصنف','المخزون','محجوز','تكلفة الوحدة','القيمة التقديرية'];
    if (role === 'owner' && canWrite) headers.push('الإجراء');
    const rows = report.items.map(item => {
      const name = item.active ? item.name : item.name+' (مؤرشف)';
      const values = [name,number.format(item.stock),number.format(item.reserved),
        item.unit_cost === null ? 'غير مسجلة' : formatPiastres(item.unit_cost),
        item.value === null ? '—' : formatPiastres(item.value)];
      if (role === 'owner' && canWrite) {
        const field = amount('cost',item.unit_cost === null ? '' : (item.unit_cost/100).toFixed(2));
        field.required = false;
        const editor = form([label('تكلفة الوحدة بالجنيه',field),
          el('small',{},'لو سيبت الخانة فاضية، التكلفة هتظهر كغير مسجلة.')],
          'حفظ التكلفة',async fields => {
            const cost = fields.cost === '' ? null : cents(fields.cost);
            await api(path+'/products/'+item.id+'/reference-cost',{unit_cost:cost,revision:item.revision},true);
            status('تم حفظ تكلفة الصنف.');
            await load(page);
          });
        values.push(el('details',{},el('summary',{},'تعديل التكلفة'),editor));
      }
      return values;
    });
    blocks.push(table(headers,rows));
    if (report.count > report.page_size) {
      const go = pageNo => load(pageNo).catch(error=>status(errorMessage(error),true));
      const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>go(page-1)},'السابق');
      const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
        onclick:()=>go(page+1)},'التالي');
      blocks.push(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
    }
    result.replaceChildren(...blocks);
  }

  const controls = form([label('بحث عن صنف',input('search','search',{required:false,maxLength:120}))],
    'عرض التقييم',async fields => {
      search = fields.search;
      await load();
    });
  return panel('تقييم المخزون بالتكلفة المرجعية',controls,result);
}

// LUXE entity workspaces: action context remains scoped to a single record.
const luxeEntityState=new Map();
function luxeEntityWorkspace(path,kind,icon){
  const key=path+'::'+kind;
  const title=el('h2',{}),content=el('div',{className:'luxe-entity-content'}),message=el('div',{className:'crm-dialog-notice'});
  message.setAttribute('role','status');
  const close=el('button',{type:'button',className:'secondary luxe-entity-close',onclick:()=>dialog.close()},uiIcon('close'));
  close.setAttribute('aria-label','إغلاق الملف');
  const dialog=el('dialog',{className:'crm-dialog luxe-entity-dialog'},el('div',{className:'crm-dialog-head'},title,close),message,content);
  const names={product:['ملف الصنف الشامل','PRODUCT 360'],supplier:['ملف المورد الشامل','SUPPLIER 360'],employee:['ملف المندوب الشامل','EMPLOYEE 360'],territory:['ملف المنطقة الشامل','TERRITORY 360'],wallet:['ملف الحساب المالي الشامل','WALLET 360'],purchase:['ملف أمر الشراء الشامل','PURCHASE 360']};
  dialog.setAttribute('aria-label',names[kind][0]);
  dialog.onclose=()=>{if(dialog.isConnected)luxeEntityState.delete(key);};
  function open(item,metrics,views,initial='overview'){
    title.textContent=item.name;message.textContent='';message.classList.remove('error');
    const area=el('div',{className:'luxe-entity-view'}),nav=el('div',{className:'crm-tabs'});
    function activate(id){const selected=views.find(v=>v[0]===id)||views[0];luxeEntityState.set(key,{id:item.id,view:selected[0]});for(const b of nav.children)b.setAttribute('aria-pressed',String(b.dataset.view===selected[0]));area.replaceChildren();if(kind==='employee'||kind==='territory'){const body=el('div',{className:'luxe-scoped-view'});area.append(body);selected[3](body);}else selected[3](area);}
    for(const [id,label] of views){const btn=el('button',{type:'button',className:'secondary',onclick:()=>activate(id)},label);btn.dataset.view=id;nav.append(btn);}
    const actions=luxeActionSurface(path,kind,views.filter(v=>v[0]!=='overview').map(([id,title,icon])=>({id:kind+'.'+id,title,icon,run:()=>activate(id)})));
    const figures=el('div',{className:'luxe-entity-metrics'},metrics.map(([label,value])=>el('div',{},el('small',{},label),el('strong',{},el('bdi',{},value)))));
    content.replaceChildren(el('div',{className:'luxe-entity-identity'},el('span',{className:'luxe-entity-icon'},uiIcon(icon)),el('div',{},el('small',{},names[kind][1]),el('strong',{},item.name),el('small',{},item.id.slice(0,8)))),figures,actions,nav,area);
    if(!dialog.open)dialog.showModal();activate(initial);
  }
  return {dialog,open,previous:()=>luxeEntityState.get(key),forget:()=>luxeEntityState.delete(key)};
}

function supplierStatementPanel(path, refresh, canWrite=true) {
  const heading = el('h3',{tabIndex:-1});
  const close = el('button',{type:'button',className:'secondary'},'إغلاق كشف الحساب');
  const result = el('div');
  const section = el('div',{hidden:true},heading,close,result);
  let ticket = 0;
  let origin;

  close.onclick = () => {
    ticket++;
    section.hidden = true;
    origin?.focus();
  };

  async function load(supplier, page = 1) {
    const request = ++ticket;
    try {
      const route = '/suppliers/'+supplier.id;
      const statement = await api(path+route+'/statement?page='+page);
      if (!section.isConnected || request !== ticket) return;
      const rows = statement.entries.map(row => {
        const value = BigInt(row.signed_amount);
        return [cairoTime.format(new Date(row.posted_at.replace(' ','T')+'Z')),reportKinds[row.kind],
          row.note || '—',row.kind === 'supplier_invoice' ? formatPiastres(value) : '—',
          row.kind === 'supplier_return' ? formatPiastres(-value) : '—',
          row.kind === 'supplier_payment' ? formatPiastres(-value) : '—',
          row.kind === 'supplier_refund' ? formatPiastres(value) : '—',formatPiastres(row.balance)];
      });
      const balance = BigInt(statement.balance);
      const blocks = [el('p',{className:'account-balance'},balance < 0n ? 'رصيد لصالحنا ' : 'المستحق للمورد ',
        el('strong',{},formatPiastres(balance < 0n ? -balance : balance)))];
      if (balance > 0n && canWrite) {
        blocks.push(form([
          label('المبلغ المدفوع بالجنيه',supplierMoneyField('amount')),
          label('ملاحظة',input('note','text',{required:false,maxLength:250}))
        ],'تسجيل دفعة من الخزينة',fields=>refresh(route+'/payments',
          {amount:cents(fields.amount),note:fields.note},'تم تسجيل الدفعة على حساب المورد.',true)));
      } else if (balance < 0n && canWrite) {
        blocks.push(form([
          label('المبلغ المسترد بالجنيه',supplierMoneyField('amount')),
          label('ملاحظة',input('note','text',{required:false,maxLength:250}))
        ],'تسجيل استرداد إلى الخزينة',fields=>refresh(route+'/refunds',
          {amount:cents(fields.amount),note:fields.note},'تم تسجيل الاسترداد وإضافة المبلغ للخزينة.',true)));
      }
      blocks.push(table(['التاريخ','الحركة','المرجع أو الملاحظة','مستحق جديد','إشعار خصم','مدفوع','مسترد','الرصيد بعد الحركة'],rows));
      if (statement.count > statement.page_size) {
        const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(supplier,page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*statement.page_size>=statement.count,
          onclick:()=>load(supplier,page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
      }
      result.replaceChildren(...blocks);
    } catch (error) {
      if (section.isConnected && request === ticket) result.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }

  return {section,open(supplier,button) {
    origin = button;
    heading.textContent = 'كشف حساب '+supplier.name;
    result.replaceChildren(el('p',{},'جارٍ تحميل كشف الحساب…'));
    section.hidden = false;
    heading.focus();
    return load(supplier);
  }};
}

function supplierMoneyField(name, value) {
  const field = amount(name,value);
  field.pattern = '[0-9]{1,11}(\\.[0-9]{1,2})?';
  return field;
}

function supplierBalancesPanel(path, statement) {
  const results = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  let filters = {state:'all',search:''};
  let ticket = 0;

  async function load(page = 1) {
    const request = ++ticket;
    const query = new URLSearchParams({...filters,page:String(page)});
    try {
      const report = await api(path+'/supplier-balances?'+query);
      if (!results.isConnected || request !== ticket) return;
      const totals = report.totals;
      const metric = (title,value) => el('div',{},el('span',{},title),el('strong',{},value));
      const summary = el('div',{className:'report-metrics'},
        metric('إجمالي الفواتير',formatPiastres(totals.invoiced)),
        metric('إجمالي المدفوع',formatPiastres(totals.paid)),
        metric('المتبقي للموردين',formatPiastres(totals.due)),
        ...(BigInt(totals.refunded) ? [metric('مبالغ مستردة',formatPiastres(totals.refunded))] : []),
        ...(BigInt(totals.supplier_credit) ? [metric('رصيد لصالحنا عند الموردين',formatPiastres(totals.supplier_credit))] : []),
        metric('استلامات بانتظار الفاتورة',number.format(totals.uninvoiced_count)));
      const rows = report.items.map(item=>{
        const button = el('button',{type:'button',className:'secondary'},'كشف الحساب');
        button.onclick = () => statement.open(item,button);
        return [item.name,formatPiastres(item.invoiced),formatPiastres(item.paid),formatPiastres(item.credits),formatPiastres(item.refunded),
          BigInt(item.due)<0n ? formatPiastres(-BigInt(item.due))+' لصالحنا' : formatPiastres(item.due),
          number.format(item.uninvoiced_count),formatPiastres(item.uninvoiced_value),button];
      });
      const blocks = [summary];
      if (totals.uninvoiced_count) blocks.push(el('p',{},
        'قيمة الاستلامات اللي لسه من غير فاتورة حسب تكلفتها المسجّلة '+formatPiastres(totals.uninvoiced_value)+'.'));
      blocks.push(table(['المورد','الفواتير','المدفوع','إشعارات الخصم','المسترد','الرصيد','استلامات بلا فاتورة','تكلفة الاستلامات','الحساب'],rows));
      if (report.count > report.page_size) {
        const previous = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>load(page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+page),next));
      }
      results.replaceChildren(...blocks);
    } catch (error) {
      if (results.isConnected && request === ticket) status(errorMessage(error),true);
    }
  }
  const controls = form([
    label('اسم المورد',input('search','search',{required:false,maxLength:120})),
    label('الحالة',select('state',[['all','كل الموردين'],['due','لهم مستحقات'],['credit','رصيد لصالحنا'],['uninvoiced','استلامات بلا فاتورة']]))
  ],'عرض المستحقات',async fields=>{
    filters = fields;
    await load();
  });
  controls.className = 'report-filters';
  const section=panel('مستحقات الموردين',controls,results);section.load=()=>load();return section;
}

function purchaseDocumentForm(suppliers, products, refresh, catalog=[], categories=[]) {
  const lines = [];
  const list = el('div');
  const add = el('button',{type:'button',className:'secondary'},'إضافة صنف');

  function syncButtons() {
    add.disabled = lines.length >= Math.min(30,products.length);
    for (const line of lines) line.remove.disabled = lines.length === 1;
  }

  add.onclick = () => {
    const selected = new Set(lines.map(line=>line.product.value));
    const product = select('',products,products.find(([id])=>!selected.has(id))?.[0]);
    const qty = input('','number',{min:1,max:1000000000,step:1});
    const remove = el('button',{type:'button',className:'secondary'},'حذف السطر');
    const row = el('div',{className:'toolbar'},luxeProductField('الصنف',product,catalog,categories),label('الكمية المطلوبة',qty),remove);
    const line = {product,qty,remove};
    remove.onclick = () => {
      lines.splice(lines.indexOf(line),1);
      row.remove();
      syncButtons();
    };
    lines.push(line);
    list.append(row);
    syncButtons();
  };
  add.onclick();
  return form([label('المورد',select('supplier',suppliers)),
    label('موعد التوريد',input('expected_on','date',{required:false})),
    label('ملاحظة',input('note','text',{required:false,maxLength:250})),list,add],
  'إنشاء أمر شراء',fields=>refresh('/purchase-documents',{
    supplier:fields.supplier,note:fields.note,expected_on:fields.expected_on || null,
    lines:lines.map(line=>({product:line.product.value,qty:Number(line.qty.value)}))
  },'تم إنشاء أمر الشراء.',true));
}

const purchaseScheduleFilters = new Map();

function purchaseOrdersPanel(path, suppliers, products, refresh, canWrite=true, catalog=[], categories=[]) {
  const entity=luxePreview?luxeEntityWorkspace(path,'purchase','bag'):null;
  const result = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  const states = {open:'مفتوح',complete:'مكتمل',cancelled:'أُلغي المتبقي',closed_partial:'مغلق بعد استلام جزئي'};
  const schedules = {late:'متأخر',today:'مستحق النهارده',upcoming:'قادم',unscheduled:'من غير موعد'};
  let filter = purchaseScheduleFilters.get(path) || 'open';
  const supplierFilter=select('purchase_supplier',[['','كل الموردين'],...suppliers]);
  let ticket = 0;
  const create = !canWrite ? '' : suppliers.length && products.length ? purchaseDocumentForm(suppliers,products,refresh,catalog,categories)
    : el('p',{},'أمر الشراء يحتاج موردًا وصنفًا نشطًا.');

  function actions(item) {
    if (item.status !== 'open') return item.cancel_reason || '—';
    const endpoint = '/purchase-orders/'+item.id;
    const receive = form([
      label('الكمية المستلمة',input('qty','number',{min:1,max:item.remaining,step:1})),
      label('تكلفة شراء الوحدة بالجنيه',amount('unit_cost')),
      label('مرجع المورد',input('supplier_ref','text',{required:false,maxLength:120}))
    ],'حفظ الاستلام',fields=>refresh(endpoint+'/receive',
      {...fields,qty:Number(fields.qty),unit_cost:cents(fields.unit_cost)},'تم تسجيل الدفعة المستلمة.',true));
    const cancel = form([label('سبب إلغاء المتبقي',input('reason','text',{maxLength:250}))],
      'تأكيد إلغاء المتبقي',fields=>refresh(endpoint+'/cancel',fields,'تم إلغاء الكمية المتبقية للصنف.',true));
    return el('div',{},el('details',{},el('summary',{},'استلام دفعة'),receive),
      el('details',{},el('summary',{},'إلغاء المتبقي'),cancel));
  }

  function openPurchase(doc,initial='overview'){
    const pending=doc.lines.filter(x=>x.status==='open'), count=doc.lines.length, received=doc.lines.filter(x=>x.received>0).length;
    const views=[['overview','ملخص الطلب','bag',area=>area.append(el('dl',{className:'luxe-entity-facts'},el('dt',{},'المورد'),el('dd',{},doc.supplier_name),el('dt',{},'الحالة'),el('dd',{},states[doc.status]),el('dt',{},'موعد التوريد'),el('dd',{},doc.expected_on||'غير محدد'),el('dt',{},'الملاحظات'),el('dd',{},doc.note||'—')),el('div',{className:'luxe-purchase-progress'},...doc.lines.map(x=>{const bar=el('progress',{max:x.qty,value:x.received});bar.setAttribute('aria-label','استلام '+x.product_name);return el('div',{},el('div',{className:'finance-heading'},el('strong',{},x.product_name),el('bdi',{},x.received+' / '+x.qty)),bar,el('small',{},states[x.status]));})))],
      ['lines','الأصناف','box',area=>area.append(stockResponsiveTable(['الصنف','المطلوب','المستلم','المتبقي','الحالة'],doc.lines.map(x=>[x.product_name,number.format(x.qty),number.format(x.received),number.format(x.remaining),states[x.status]]),'أصناف أمر الشراء'))]];
    if(canWrite&&pending.length){views.push(['receive','استلام دفعة','truck',area=>{const pick=select('purchase_line',pending.map(x=>[x.id,x.product_name+' · '+x.remaining+' متبقي']));const holder=el('div');const draw=()=>{const x=pending.find(i=>i.id===pick.value);holder.replaceChildren(form([label('الكمية المستلمة',input('qty','number',{min:1,max:x.remaining,step:1})),label('تكلفة شراء الوحدة بالجنيه',amount('unit_cost')),label('مرجع المورد',input('supplier_ref','text',{required:false,maxLength:120}))],'حفظ الاستلام',f=>refresh('/purchase-orders/'+x.id+'/receive',{...f,qty:Number(f.qty),unit_cost:cents(f.unit_cost)},'تم تسجيل الدفعة المستلمة.',true)));};pick.onchange=draw;area.append(label('الصنف المطلوب استلامه',pick),holder);draw();}],
      ['schedule','موعد التوريد','calendar',area=>area.append(form([label('موعد التوريد',input('expected_on','date',{required:false,value:doc.expected_on||''}))],'حفظ الموعد',f=>refresh('/purchase-documents/'+doc.id+'/schedule',{expected_on:f.expected_on||null,revision:doc.schedule_revision},'تم تحديث موعد التوريد.',true)))],
      ['cancel','إلغاء المتبقي','close',area=>{const pick=select('purchase_line',pending.map(x=>[x.id,x.product_name+' · '+x.remaining+' متبقي']));area.append(el('p',{className:'stock-hint'},'الإلغاء يخص الكمية غير المستلمة للصنف المحدد فقط.'),form([label('الصنف',pick),label('سبب الإلغاء',input('reason','text',{maxLength:250}))],'تأكيد إلغاء المتبقي',f=>refresh('/purchase-orders/'+f.purchase_line+'/cancel',{reason:f.reason},'تم إلغاء الكمية المتبقية للصنف.',true)));}]);}
    entity.open({id:doc.id,name:'أمر شراء · '+doc.id.slice(0,8)},[['الحالة',states[doc.status]],['أصناف لها استلام',received+' / '+count],['موعد التوريد',doc.expected_on||'غير محدد']],views,initial);
  }
  async function load(page = 1) {
    const request = ++ticket;
    try {
      const query = new URLSearchParams({page:String(page),schedule:filter,...(luxePreview&&supplierFilter.value?{supplier:supplierFilter.value}:{})});
      const orders = await api(path+'/purchase-documents?'+query);
      if (!result.isConnected || request !== ticket) return;
      const blocks = orders.items.map(doc=>{
        if(entity){const button=el('button',{type:'button',className:'luxe-finance-row',onclick:()=>openPurchase(doc)},el('span',{className:'luxe-entity-icon'},uiIcon('bag')),el('span',{className:'luxe-finance-row-label'},el('strong',{},doc.supplier_name),el('small',{},doc.id.slice(0,8)+' · '+(doc.expected_on||'بدون موعد'))),el('span',{className:'badge'},states[doc.status]),uiIcon('arrow'));button.dataset.purchaseId=doc.id;return button;}
        const when = doc.expected_on ? ' · '+doc.expected_on : '';
        const caption = schedules[doc.schedule] ? ' · '+schedules[doc.schedule] : '';
        const title = el('summary',{},doc.supplier_name,' · ',el('bdi',{title:doc.id},doc.id.slice(0,8)),
          ' · ',states[doc.status],' · ',number.format(doc.lines.length),' صنف',when,caption);
        const schedule = canWrite&&doc.status === 'open' ? form([
          label('موعد التوريد',input('expected_on','date',{required:false,value:doc.expected_on || ''}))
        ],'حفظ الموعد',fields=>refresh('/purchase-documents/'+doc.id+'/schedule',
          {expected_on:fields.expected_on || null,revision:doc.schedule_revision},'تم تحديث موعد التوريد.',true)) : '';
        const rows = doc.lines.map(item=>[
          item.product_name,number.format(item.qty),number.format(item.received),number.format(item.remaining),
          el('span',{className:'badge'},states[item.status]),canWrite?actions(item):'—'
        ]);
        return el('details',{},title,doc.note ? el('p',{},doc.note) : '',schedule,
          table(['الصنف','المطلوب','تم استلامه','لم يُستلم','الحالة','الإجراء'],rows));
      });
      if (!blocks.length) blocks.push(el('p',{},'مفيش أوامر شراء مطابقة للفلتر.'));
      blocks.unshift(el('div',{className:'report-metrics'},Object.entries(schedules).map(([id,title])=>
        el('div',{},el('span',{},title),el('strong',{},number.format(orders.schedule_counts[id]))))));
      if (orders.count > orders.page_size) {
        const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*orders.page_size>=orders.count,
          onclick:()=>load(page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
      }
      result.replaceChildren(...blocks);
      if(entity){result.append(entity.dialog);const prev=entity.previous();if(prev&&!entity.dialog.open){let doc=orders.items.find(x=>x.id===prev.id);if(!doc){ // The order may leave the open filter after the final receipt.
          const all=await api(path+'/purchase-documents?'+new URLSearchParams({schedule:'all',page:'1'}));doc=all.items.find(x=>x.id===prev.id);if(request!==ticket||!result.isConnected)return;
        }if(doc)openPurchase(doc,prev.view);else{entity.forget();result.prepend(el('p',{className:'stock-hint'},'تم تحديث الأمر. استخدم فلتر كل الأوامر للوصول إليه مرة أخرى.'));}}}
    } catch (error) {
      if (result.isConnected && request === ticket) status(errorMessage(error),true);
    }
  }

  const filterControl = select('schedule',[
    ['open','التوريدات المفتوحة'],['all','كل الأوامر'], ...Object.entries(schedules)
  ],filter);
  filterControl.onchange = () => {
    filter = filterControl.value;
    purchaseScheduleFilters.set(path,filter);
    return load();
  };
  supplierFilter.onchange=()=>load();
  queueMicrotask(()=>load());
  const workspace=panel('أوامر الشراء',create,label('متابعة التوريد',filterControl),...(luxePreview?[label('المورد',supplierFilter)]:[]),result);
  workspace.setSchedule=key=>{supplierFilter.value='';filterControl.value=key;return filterControl.onchange();};
  workspace.createForm=create instanceof HTMLElement&&create.matches('form')?create:null;
  return workspace;
}

function supplierInvoicePanel(path, suppliers, refresh) {
  const receiptList = el('div');
  const selected = new Map();
  const selection = el('p');
  selection.setAttribute('role','status');
  const numbers = new Intl.NumberFormat('ar-EG');
  let supplier;
  let ticket = 0;
  const posting = form([
    label('رقم فاتورة المورد',input('invoice_ref','text',{maxLength:120})),
    label('إجمالي الفاتورة بالجنيه',supplierMoneyField('amount'))
  ],'إثبات فاتورة مجمّعة',fields=>refresh('/suppliers/'+supplier+'/invoices',{
    amount:cents(fields.amount),invoice_ref:fields.invoice_ref,receipts:[...selected.keys()]
  },'تم إثبات فاتورة واحدة للاستلامات المختارة.',true));

  function updateSelection() {
    const estimate = [...selected.values()].reduce((a,b)=>a+BigInt(b),0n);
    selection.textContent = selected.size
      ? 'تم اختيار '+numbers.format(selected.size)+' استلام · تكلفتها المسجّلة '+formatPiastres(estimate)+'.'
      : '';
    posting.hidden = !selected.size;
  }

  async function load(page = 1) {
    const request = ++ticket;
    try {
      const report = await api(path+'/suppliers/'+supplier+'/uninvoiced-receipts?page='+page);
      if (!receiptList.isConnected || request !== ticket) return;
      const rows = report.items.map(row=>{
        const checked = el('input',{type:'checkbox',checked:selected.has(row.id)});
        checked.setAttribute('aria-label','اختيار استلام '+row.product+' '+row.id.slice(0,8));
        checked.onchange = () => {
          if (checked.checked && selected.size >= 30) {
            checked.checked = false;
            status('الحد الأقصى ٣٠ استلام في الفاتورة.',true);
            return;
          }
          if (checked.checked) selected.set(row.id,row.total_cost);
          else selected.delete(row.id);
          updateSelection();
        };
        return [checked,cairoTime.format(new Date(row.created.replace(' ','T')+'Z')),row.product,
          row.supplier_ref || el('bdi',{title:row.id},row.id.slice(0,8)),numbers.format(row.qty),formatPiastres(row.total_cost)];
      });
      const blocks = [table(['اختيار','التاريخ','الصنف','مرجع الاستلام','الكمية','تكلفة الاستلام'],rows)];
      if (report.count > report.page_size) {
        const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>load(page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
      }
      receiptList.replaceChildren(...blocks);
    } catch (error) {
      if (receiptList.isConnected && request === ticket) status(errorMessage(error),true);
    }
  }

  const pick = form([label('المورد',select('supplier',suppliers))],'عرض الاستلامات غير المفوترة',async fields=>{
    if (supplier !== fields.supplier) {
      supplier = fields.supplier;
      selected.clear();
      posting.reset();
      updateSelection();
    }
    receiptList.replaceChildren();
    await load();
  });
  updateSelection();
  return el('details',{},el('summary',{},'فاتورة واحدة لعدة استلامات'),pick,receiptList,selection,posting);
}

// V36 supplier history uses server-scoped pagination; no client-side slicing of a global page.
function luxeSupplierHistory(path,item,kind){
  const orders=kind==='orders', result=el('div',{className:'procurement-history-result'});
  const state=select('supplier_history_state',orders?[['all','كل الأوامر'],['open','مفتوحة'],['late','متأخرة'],['today','مستحقة اليوم'],['upcoming','قادمة'],['unscheduled','بلا موعد']]:[['all','كل الاستلامات'],['uninvoiced','بانتظار الفاتورة'],['invoiced','مفوترة'],['returned','بها مرتجع']]);
  let ticket=0;
  async function load(page=1){
    const request=++ticket;result.replaceChildren(el('p',{className:'stock-hint'},'جارٍ تحميل السجل…'));
    try{
      const query=new URLSearchParams({supplier:item.id,page:String(page),[orders?'schedule':'state']:state.value});
      const r=await api(path+(orders?'/purchase-documents?':'/procurement?')+query);
      if(request!==ticket||!result.isConnected)return;
      const states={open:'مفتوح',complete:'مكتمل',closed_partial:'مغلق جزئيًا',cancelled:'ملغى'};
      const rows=orders?r.items.map(d=>[d.id.slice(0,8),d.expected_on||'—',states[d.status],d.lines.map(l=>l.product_name+' '+l.received+'/'+l.qty).join(' · ')]):r.receipts.map(x=>[luxeSalesDay(x.created),x.product,String(x.qty),formatPiastres(x.total_cost),x.invoice_amount!==null?'مفوترة':x.invoiceable_qty>0?'بانتظار الفاتورة':'مرتجع بالكامل',String(x.returned_qty)]);
      result.replaceChildren(el('p',{className:'stock-hint'},r.count+' سجل'),stockResponsiveTable(orders?['المرجع','موعد التوريد','الحالة','الأصناف (مستلم/مطلوب)']:['التاريخ','الصنف','المستلم','التكلفة','الفاتورة','المرتجع'],rows,orders?'أوامر المورد':'استلامات المورد'));
      if(r.count>r.page_size)result.append(el('div',{className:'toolbar report-pager'},el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),el('span',{},'صفحة '+page),el('button',{type:'button',className:'secondary',disabled:page*r.page_size>=r.count,onclick:()=>load(page+1)},'التالي')));
    }catch(e){if(result.isConnected&&request===ticket)result.replaceChildren(el('p',{className:'error'},errorMessage(e)));}
  }
  state.onchange=()=>load();queueMicrotask(()=>load());return el('div',{className:'procurement-history'},label('الحالة',state),result);
}

function luxeProcurementCenter(path,controls){
  const metrics=el('div',{className:'procurement-metrics'}),stages=el('div',{className:'sales-center-stages'}),notice=el('p',{className:'stock-hint',role:'status'});
  const btn=(title,run,primary=false)=>el('button',{type:'button',className:primary?'':'secondary',onclick:run},title);
  const quick=el('div',{className:'sales-center-quick'}),section=el('section',{className:'procurement-center sales-center'},el('div',{className:'sales-center-head'},el('div',{},el('small',{},'PROCUREMENT & SUPPLIERS / V36'),el('h2',{},'مركز المشتريات'),el('p',{},'التوريد والاستلام وحسابات الموردين في مكان واحد')),quick),el('div',{className:'sales-center-financial'},el('h3',{},'موقف الموردين والتوريد'),el('small',{},'أرصدة حالية لكل التواريخ · تكلفة الاستلام غير المفوتر ليست مديونية'),metrics),el('div',{className:'sales-center-flow'},el('h3',{},'متابعة العمليات'),stages,notice));
  let ticket=0;
  function setQuick(actions){quick.replaceChildren(...actions.map(([title,fn,primary])=>btn(title,fn,primary)));}
  async function load(){
    const req=++ticket;notice.textContent='جارٍ تحميل المؤشرات…';
    try{
      const [balances,orders,receipts,returned]=await Promise.all([api(path+'/supplier-balances'),api(path+'/purchase-documents?schedule=open'),api(path+'/procurement'),api(path+'/procurement?state=returned')]);
      if(!section.isConnected||req!==ticket)return;
      const t=balances.totals;
      metrics.replaceChildren(...[['due','مستحق للموردين',formatPiastres(t.due),t.due],['credit','رصيد لصالحنا',formatPiastres(t.supplier_credit),t.supplier_credit],['unbilled','تكلفة استلامات غير مفوترة',formatPiastres(t.uninvoiced_value),t.uninvoiced_value],['open','أوامر شراء مفتوحة',String(orders.count),orders.count]].map(([k,l,v,raw])=>{const n=el('div',{className:'sales-center-metric'},el('span',{},l),el('strong',{},v));n.dataset.metric=k;n.dataset.amount=String(raw);return n;}));
      const flow=[['late','توريد متأخر',orders.schedule_counts.late,'clock',()=>controls.orders('late')],['today','توريد اليوم',orders.schedule_counts.today,'calendar',()=>controls.orders('today')],['upcoming','توريد قادم',orders.schedule_counts.upcoming,'truck',()=>controls.orders('upcoming')],['unscheduled','توريد بلا موعد',orders.schedule_counts.unscheduled,'calendar',()=>controls.orders('unscheduled')],['receipts','كل الاستلامات',receipts.count,'box',()=>controls.receipts('all')],['uninvoiced','بانتظار الفاتورة',t.uninvoiced_count,'statement',()=>controls.receipts('uninvoiced')],['returned','استلامات بها مرتجع',returned.count,'return',()=>controls.receipts('returned')],['suppliers','دليل الموردين',balances.count,'store',controls.suppliers]];
      stages.replaceChildren(...flow.map(([k,l,n,icon,fn])=>{const b=el('button',{type:'button',className:'secondary sales-center-stage',onclick:fn},uiIcon(icon),el('span',{},l),el('strong',{},String(n)));b.dataset.stage=k;return b;}));notice.textContent='اختر المرحلة لفتح السجل المفلتر.';
    }catch(e){if(section.isConnected&&req===ticket){notice.textContent=errorMessage(e);notice.append(btn('إعادة المحاولة',load));}}
  }
  queueMicrotask(load);return {section,setQuick};
}

function procurementPanel(path, data, refresh, popup=null) {
  const result = el('div');
  const statement = supplierStatementPanel(path,refresh,luxeActionAllowed(data.access_config,'procurement'));
  const number = new Intl.NumberFormat('ar-EG');
  const products = data.products.filter(item=>item.active).map(item=>[item.id,item.name]);
  const canWrite=luxeActionAllowed(data.access_config,'procurement');
  const entity=luxePreview?luxeEntityWorkspace(path,'supplier','store'):null;
  let supplierItems=[], orderWorkspace=null, directoryWorkspace=null, receiptWorkspace=null, receiptList=null, loaded=false, receiptTicket=0, loadTicket=0;
  const receiptState=select('procurement_receipt_state',[['all','كل الاستلامات'],['uninvoiced','بانتظار الفاتورة'],['invoiced','مفوترة'],['returned','بها مرتجع']]);
  const receiptSupplier=select('procurement_receipt_supplier',[['','كل الموردين']]);
  const supplierSearch=input('procurement_supplier_search','search',{required:false,placeholder:'اسم المورد أو الهاتف'});
  const focus=node=>node?.scrollIntoView({block:'start'});
  const center=luxePreview?luxeProcurementCenter(path,{orders:k=>{orderWorkspace?.setSchedule(k);focus(orderWorkspace);},receipts:k=>{receiptSupplier.value='';receiptState.value=k;loadReceipts();focus(receiptWorkspace);},suppliers:()=>focus(directoryWorkspace)}):null;
  function openSupplier(item,initial='overview'){
    const singleton=[[item.id,item.name]];
    const views=[['overview','البيانات','store',area=>area.append(el('dl',{className:'luxe-entity-facts'},el('dt',{},'المورد'),el('dd',{},item.name),el('dt',{},'الهاتف'),el('dd',{},item.phone||'—')))],
      ['orders','أوامر الشراء','bag',area=>area.append(luxeSupplierHistory(path,item,'orders'))],
      ['receipts','الاستلامات والمرتجعات','truck',area=>area.append(luxeSupplierHistory(path,item,'receipts'))],
      ['statement','كشف الحساب','wallet',area=>{const ledger=supplierStatementPanel(path,refresh,canWrite);area.append(ledger.section);ledger.open(item,entity.dialog.querySelector('[data-view=statement]'));}],
      ...(canWrite&&products.length?[
        ['purchase','أمر شراء','bag',area=>area.append(purchaseDocumentForm(singleton,products,refresh,data.products,data.product_categories||[]))],
        ['receive','استلام بضاعة','truck',area=>area.append(form([luxeProductField('الصنف',select('product',products),data.products,data.product_categories||[]),label('الكمية المستلمة',input('qty','number',{min:1,max:1000000000,step:1})),label('تكلفة شراء الوحدة بالجنيه',amount('unit_cost')),label('مرجع المورد',input('supplier_ref','text',{required:false,maxLength:120}))],'تأكيد استلام البضاعة',fields=>refresh('/supplier-receipts',{supplier:item.id,...fields,qty:Number(fields.qty),unit_cost:cents(fields.unit_cost)},'تم تسجيل الاستلام وإضافة الكمية للمخزون.',true)))]]:[]),
      ...(canWrite?[['invoice','إثبات فاتورة','chart',area=>{const invoice=supplierInvoicePanel(path,singleton,refresh);invoice.open=true;area.append(invoice);invoice.querySelector('form').requestSubmit();}]]:[])];
    const balance=el('span',{className:'luxe-supplier-balance'},'جارٍ التحميل…');
    entity.open(item,[['صافي حساب المورد',balance],['الهاتف',item.phone||'غير مسجل']],views,initial);
    api(path+'/suppliers/'+item.id+'/statement').then(r=>{if(!balance.isConnected)return;const due=BigInt(r.balance);balance.textContent=formatPiastres(due<0n?-due:due)+(due<0n?' لصالحنا':due>0n?' مستحق للمورد':'');}).catch(e=>{if(balance.isConnected)balance.textContent=errorMessage(e);});
  }

  async function load() {
    const req=++loadTicket;
    try {
      const report = await api(path+'/procurement');
      if (!result.isConnected||req!==loadTicket) return;
      supplierItems=report.suppliers;
      const suppliers = report.suppliers.map(item=>[item.id,item.name]);
      receiptSupplier.replaceChildren(...[['','كل الموردين'],...suppliers].map(([id,name])=>el('option',{value:id},name)));
      orderWorkspace=purchaseOrdersPanel(path,suppliers,products,refresh,canWrite,data.products,data.product_categories||[]);
      const blocks=[orderWorkspace];
      const invoicePanel=canWrite&&suppliers.length?supplierInvoicePanel(path,suppliers,refresh):null;
      if(invoicePanel)blocks.push(invoicePanel);
      let receiveForm=null;
      if (canWrite&&suppliers.length && products.length) {
        receiveForm=form([
          label('المورد',select('supplier',suppliers)),
          luxeProductField('الصنف',select('product',products),data.products,data.product_categories||[]),
          label('الكمية المستلمة',input('qty','number',{min:1,max:1000000000,step:1})),
          label('تكلفة شراء الوحدة بالجنيه',amount('unit_cost')),
          label('مرجع المورد',input('supplier_ref','text',{required:false,maxLength:120}))
        ],'تأكيد استلام البضاعة',fields=>refresh('/supplier-receipts',
          {...fields,qty:Number(fields.qty),unit_cost:cents(fields.unit_cost)},
          'تم تسجيل الاستلام وإضافة الكمية للمخزون.',true));
        blocks.push(receiveForm);
      } else if(canWrite)blocks.push(el('p',{},'تسجيل الاستلام يحتاج موردًا وصنفًا نشطًا.'));
      const directory=el('div');
      function drawDirectory(){
        const term=orderSearchText(supplierSearch.value);
        const items=supplierItems.filter(item=>!term||orderSearchText(item.name+' '+(item.phone||'')).includes(term));
        directory.replaceChildren(stockResponsiveTable(['المورد','الهاتف','الحساب'],items.map(item=>{
          const button=el('button',{type:'button',className:'secondary'},luxePreview?'فتح ملف المورد':'كشف الحساب');
          button.onclick=()=>luxePreview?openSupplier(item):statement.open(item,button);
          if(luxePreview)button.dataset.supplierId=item.id;
          return [item.name,item.phone?el('bdi',{},item.phone):'—',button];
        }),'دليل الموردين'));
      }
      supplierSearch.oninput=drawDirectory;drawDirectory();
      directoryWorkspace=luxePreview?el('div',{className:'luxe-entity-directory procurement-anchor'},el('h3',{},'دليل الموردين'),label('بحث',supplierSearch),directory):el('details',{},el('summary',{},'دليل الموردين'),directory);
      if(luxePreview)blocks.unshift(directoryWorkspace);else blocks.push(directoryWorkspace);
      receiptList=el('div');receiptWorkspace=el('div',{className:'procurement-anchor'},el('h3',{},'سجل الاستلام'),...(luxePreview?[el('div',{className:'sales-center-filters'},label('المورد',receiptSupplier),label('حالة الاستلام',receiptState))]:[]),receiptList);
      receiptState.onchange=receiptSupplier.onchange=()=>loadReceipts();
      blocks.push(receiptWorkspace);result.replaceChildren(...blocks);loaded=true;
      const actions=[];
      if(supplierForm instanceof HTMLElement)actions.push(['+ مورد',()=>popup?.open(supplierForm,'إضافة مورد'),true]);
      if(orderWorkspace.createForm)actions.push(['+ أمر شراء',()=>popup?.open(orderWorkspace.createForm,'إنشاء أمر شراء'),true]);
      if(receiveForm)actions.push(['استلام بضاعة',()=>popup?.open(receiveForm,'استلام بضاعة')]);
      if(invoicePanel)actions.push(['إثبات فاتورة',()=>{invoicePanel.open=true;popup?.open(invoicePanel,'إثبات فاتورة مجمعة');}]);
      actions.push(['مستحقات الموردين',()=>{focus(balances);balances.load();}]);
      center?.setQuick(actions);
      await loadReceipts(1,report);
      const prev=entity?.previous();
      if(prev&&companyPages.get(path)==='procurement'&&!entity.dialog.open){const item=report.suppliers.find(x=>x.id===prev.id);if(item)openSupplier(item,prev.view);else entity.forget();}
    }catch(error){if(result.isConnected)status(errorMessage(error),true);}
  }
  async function loadReceipts(page=1,initial=null){
    if(!loaded)return;
    const ticket=++receiptTicket;
    try{
      const report=initial||await api(path+'/procurement?'+new URLSearchParams({page:String(page),...(luxePreview?{supplier:receiptSupplier.value,state:receiptState.value}:{})}));
      if(ticket!==receiptTicket||!receiptList.isConnected)return;
      const blocks=[];
      const rows = report.receipts.map(receipt=>{
        const recorded = receipt.invoice_amount !== null;
        const defaultAmount = BigInt(receipt.invoiceable_cost) <= 10000000000000n
          ? (Number(receipt.invoiceable_cost)/100).toFixed(2) : '';
        const invoice = recorded ? el('div',{},receipt.invoice_ref,
          receipt.invoice_id === receipt.id ? ' · إجمالي '+formatPiastres(receipt.invoice_amount) : '')
          : receipt.invoiceable_qty <= 0 ? 'مرتجع بالكامل' : !canWrite?'بانتظار الفاتورة':el('details',{},el('summary',{},'إثبات فاتورة'),
            form([label('رقم فاتورة المورد',input('invoice_ref','text',{maxLength:120})),
              label('قيمة الفاتورة بالجنيه',supplierMoneyField('amount',defaultAmount))],
            'إثبات المستحق',fields=>refresh('/supplier-receipts/'+receipt.id+'/invoice',
              {amount:cents(fields.amount),invoice_ref:fields.invoice_ref},'تم إثبات الفاتورة على حساب المورد.',true)));
        const remaining = receipt.qty-receipt.returned_qty;
        const returnedQuantity = () => label('الكمية المرتجعة',input('qty','number',{min:1,max:remaining,step:1}));
        const returnEndpoint = '/supplier-receipts/'+receipt.id;
        let returnControl = '—';
        if (canWrite && remaining > 0 && recorded) {
          returnControl = el('details',{},el('summary',{},'مرتجع للمورد'),
            form([returnedQuantity(),label('قيمة إشعار الخصم بالجنيه',supplierMoneyField('amount')),
              label('مرجع إشعار الخصم',input('credit_ref','text',{maxLength:120}))],
            'تأكيد المرتجع',fields=>refresh(returnEndpoint+'/returns',
              {qty:Number(fields.qty),amount:cents(fields.amount),credit_ref:fields.credit_ref},
              'تم تسجيل المرتجع وإشعار الخصم.',true)));
        } else if (canWrite && remaining > 0) {
          returnControl = el('details',{},el('summary',{},'مرتجع قبل الفاتورة'),
            form([returnedQuantity(),label('سبب الإرجاع',input('reason','text',{maxLength:250}))],
              'تأكيد الإرجاع للمورد',fields=>refresh(returnEndpoint+'/unbilled-returns',
                {qty:Number(fields.qty),reason:fields.reason},'تم خصم الكمية المرتجعة من المخزون.',true)));
        }
        return [cairoTime.format(new Date(receipt.created.replace(' ','T')+'Z')),
          receipt.supplier,receipt.product,number.format(receipt.qty),formatPiastres(receipt.unit_cost),
          formatPiastres(receipt.total_cost),receipt.supplier_ref || '—',
          (receipt.purchase_document || receipt.purchase_order)
            ? el('bdi',{title:receipt.purchase_document || receipt.purchase_order},
              (receipt.purchase_document || receipt.purchase_order).slice(0,8)) : '—',
          receipt.email,invoice,number.format(receipt.returned_qty),returnControl];
      });
      blocks.push(stockResponsiveTable(['وقت الاستلام','المورد','الصنف','الكمية','تكلفة الوحدة',
        'إجمالي تكلفة الاستلام','مرجع المورد','أمر الشراء','المستخدم','الفاتورة','الكمية المرتجعة','المرتجع'],rows,'سجل الاستلام'));
      if (report.count > report.page_size) {
        const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>loadReceipts(page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>loadReceipts(page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
      }
      receiptList.replaceChildren(...blocks);
    } catch (error) {
      if (result.isConnected) status(errorMessage(error),true);
    }
  }

  const supplierForm = data.role === 'owner' && canWrite ? form([
    label('اسم المورد',input('name','text',{maxLength:120})),
    label('الهاتف',input('phone','tel',{required:false,maxLength:50,dir:'ltr'}))
  ],'إضافة مورد',fields=>refresh('/suppliers',fields,'تم إضافة المورد.',true)) : '';
  queueMicrotask(()=>load());
  const balances=supplierBalancesPanel(path,statement);
  const workspace=panel('الموردون واستلام البضاعة',center?.section||'',balances,supplierForm,result,statement.section,entity?.dialog||'');
  workspace.supplierItems=()=>supplierItems;
  workspace.openSupplier=id=>{const item=supplierItems.find(v=>v.id===id);if(entity&&item)openSupplier(item);};
  return workspace;
}

// V2 inventory quantities: API and stored stock always use base pieces.
function stockQuantity(value, product) {
  if (value == null) return '—';
  const qty=Number(value), pack=Number(product?.pack_size||1);
  const digits=new Intl.NumberFormat(document.documentElement.lang==='ar'?'ar-EG':'en-US');
  if (!Number.isSafeInteger(qty)) return '—';
  if (!Number.isSafeInteger(pack)||pack<=1||Math.abs(qty)<pack) return digits.format(qty)+' قطعة';
  const abs=Math.abs(qty), cartons=Math.floor(abs/pack), rest=abs%pack;
  return (qty<0?'−':'')+digits.format(cartons)+' كرتونة'+(rest?' + '+digits.format(rest)+' قطعة':'');
}
function stockMetric(title,value,detail='') {
  return el('div',{className:'stock-metric'},el('small',{},title),el('strong',{},String(value)),detail?el('small',{},detail):'');
}
function stockResponsiveTable(headers, rows, name='') {
  const result=table(headers,rows);
  result.classList.add('stock-responsive');
  if(name) result.setAttribute('aria-label',name);
  if(luxePreview && result.querySelector('table')){
    result.classList.add('luxe-data-table');result.setAttribute('role','region');result.tabIndex=0;
    result.setAttribute('aria-label',name||'سجل البيانات');
    if(name) result.querySelector('table').setAttribute('aria-label',name);
  }
  result.querySelectorAll('tbody tr').forEach(tr=>Array.from(tr.cells).forEach((cell,i)=>cell.dataset.label=headers[i]));
  return result;
}
function productConfigurationForms(item,unassigned,refresh){
        const edit = form([
          label('سعر البيع بالجنيه',amount('price',(item.price/100).toFixed(2))),
          label('التصنيف',select('category',unassigned,item.category || '')),
          label('الحالة',select('active',[['yes','نشط'],['no','مؤرشف']],item.active ? 'yes' : 'no'))
        ],'حفظ', fields => refresh('/products/'+item.id+'/settings',
          {price:cents(fields.price),category:fields.category || null,active:fields.active === 'yes',revision:item.revision},
          'تم حفظ إعدادات الصنف.',true));
        const optionalPrice=v=>v===''?null:cents(v);
        const commercialEdit=form([label('قطع في الكرتونة',input('pack_size','number',{min:1,max:10000,step:1,value:String(item.pack_size||1)})),label('سعر الجملة للقطعة',amount('wholesale_price',item.wholesale_price==null?'':String(item.wholesale_price/100))),label('سعر التجزئة للقطعة',amount('retail_price',item.retail_price==null?'':String(item.retail_price/100)))],'حفظ إعدادات البيع',fields=>refresh('/products/'+item.id+'/commercial',{pack_size:Number(fields.pack_size),wholesale_price:optionalPrice(fields.wholesale_price),retail_price:optionalPrice(fields.retail_price),revision:item.commercial_revision},'تم حفظ إعدادات البيع.',true));
        for(const i of commercialEdit.querySelectorAll('input[name$="_price"]'))i.required=false;
    return [edit,commercialEdit];
  }

function productManagementControls(data,unassigned,refresh,editable){
  const actions = [];
  if (editable) {
    const pol=data.commercial_policy||{rep_discount_bps:0,rep_bonus_bps:0};
    actions.push(el('details',{},el('summary',{},'سياسة خصم وبونص المناديب'),form([label('أقصى خصم %',input('rep_discount','number',{min:0,max:100,step:0.01,value:String(pol.rep_discount_bps/100)})),label('أقصى بونص % من القطع المدفوعة',input('rep_bonus','number',{min:0,max:100,step:0.01,value:String(pol.rep_bonus_bps/100)}))],'حفظ السياسة',f=>refresh('/commercial-policy',{rep_discount_bps:Math.round(Number(f.rep_discount)*100),rep_bonus_bps:Math.round(Number(f.rep_bonus)*100)},'تم حفظ السياسة.',true))));
    const newCategory = form([label('اسم التصنيف',input('name','text',{maxLength:100}))],
      'إضافة تصنيف',fields => refresh('/product-categories',fields,'تم إضافة تصنيف الصنف.',true));
    const newProduct = form([
      label('الاسم',input('name')),
      label('السعر بالجنيه',amount('price')),
      label('الكمية الافتتاحية',input('stock','number',{min:0,step:1,max:1000000000,value:'0'})),
      label('التصنيف',select('category',unassigned))
    ],'إضافة صنف',fields => refresh('/products',
      {...fields,category:fields.category || null,price:cents(fields.price),stock:Number(fields.stock)},'تم تسجيل الصنف.',true));
    actions.push(el('div',{className:'grid'},panel('صنف جديد',newProduct),panel('تصنيف جديد',newCategory)));
  }
  return actions;
}

function inventoryPanel(path, data, refresh) {
  const owner = data.role === 'owner';
  const options = data.product_categories.map(item => [item.id,item.name]);
  const categories = new Map(options);
  const filters = el('div',{className:'inventory-filters'});
  const query = input('search','search',{required:false,maxLength:120,placeholder:'اسم الصنف أو المعرّف'});
  const category = select('category',[['','كل التصنيفات'],['none','بدون تصنيف'],...options]);
  const show = select('show',[['','كل الأصناف'],['active','نشطة'],['archived','مؤرشفة']]);
  const availability=select('inventory_availability',[['all','كل الأرصدة'],['empty','نشطة بلا متاح'],['reserved','محجوزة'],['transit','في الطريق']]);
  filters.append(label('بحث',query),label('التصنيف',category),label('حالة الصنف',show),...(luxePreview?[label('الرصيد',availability)]:[]));
  const results = el('div',{});
  const unassigned = [['','بدون تصنيف'],...options];
  const ledger = inventoryLedgerPanel(path);
  const counts = inventoryCountsPanel(path,data.role,refresh);
  const headings = ['الصنف','التصنيف','السعر','إجمالي المخزون (يشمل الطريق)','في الطريق','محجوز','متاح','تالف من المرتجعات (تراكمي)','الحالة','الحركة والجرد'];
  if (owner && !luxePreview) headings.push('الإجراء');

  const canWrite=luxeActionAllowed(data.access_config,'inventory');
  const entity=luxePreview?luxeEntityWorkspace(path,'product','box'):null;
  const productForms=item=>productConfigurationForms(item,unassigned,refresh);
  function productLocations(item,area){
    const custody=data.stock_custody, positions=new Map(custody.positions.filter(x=>x.product===item.id).map(x=>[x.rep,x])), transit=new Map(custody.transit.filter(x=>x.product===item.id).map(x=>[x.rep,x.qty]));
    const locations=[['main','المخزن الرئيسي'],...custody.reps.map(r=>[r.id,r.email])];
    area.append(el('p',{className:'stock-hint'},'الأرصدة الفعلية حسب الموقع؛ الشحنات في الطريق ليست ضمن الرصيد الفعلي.'),stockResponsiveTable(['الموقع','فعلي','محجوز','متاح','وارد في الطريق'],locations.map(([id,name])=>{const x=positions.get(id)||{stock:0,reserved:0};return [name,stockQuantity(x.stock,item),stockQuantity(x.reserved,item),stockQuantity(x.stock-x.reserved,item),id==='main'?'—':stockQuantity(transit.get(id)||0,item)];}),'توزيع الصنف حسب الموقع'));
  }
  function productTransfers(item,area){
    const result=el('div'),states={pending:'بانتظار الاعتماد',in_transit:'في الطريق',partial:'استلام جزئي',posted:'مكتمل',closed:'مغلق',rejected:'مرفوض'};
    let ticket=0;async function load(page=1){const req=++ticket;result.replaceChildren(el('p',{},'جارٍ التحميل…'));try{const r=await api(path+'/stock-transfers?'+new URLSearchParams({product:item.id,page:String(page)}));if(!result.isConnected||req!==ticket)return;const names=new Map(data.stock_custody.reps.map(x=>[x.id,x.email]));result.replaceChildren(stockResponsiveTable(['المندوب','الاتجاه','الكمية','في الطريق','الحالة','الموعد'],r.items.map(x=>[names.get(x.rep)||'—',x.direction==='issue'?'صرف':'رد',stockQuantity(x.qty,item),stockQuantity(x.remaining,item),states[x.status],x.expected_on||'—']),'تحويلات الصنف'));if(r.count>r.page_size)result.append(el('div',{className:'toolbar report-pager'},el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),el('span',{},'صفحة '+page),el('button',{type:'button',className:'secondary',disabled:page*r.page_size>=r.count,onclick:()=>load(page+1)},'التالي')));}catch(e){if(result.isConnected&&req===ticket)result.replaceChildren(el('p',{className:'error'},errorMessage(e)));}}
    area.append(el('p',{className:'stock-hint'},'سجل التحويلات لهذا الصنف فقط؛ التنفيذ من مركز العهد.'),result);load();
  }
  function openProduct(item,initial='overview'){
    const views=[['overview','نظرة عامة','box',area=>area.append(el('dl',{className:'luxe-entity-facts'},el('dt',{},'التصنيف'),el('dd',{},categories.get(item.category)||'—'),el('dt',{},'سعر البيع'),el('dd',{},money.format(item.price/100)),el('dt',{},'الحالة'),el('dd',{},item.active?'نشط':'مؤرشف'),el('dt',{},'في الطريق'),el('dd',{},stockQuantity(item.in_transit,item))))],
      ['locations','الأرصدة حسب الموقع','box',area=>productLocations(item,area)],
      ['transfers','التحويلات','truck',area=>productTransfers(item,area)],
      ['movement','كشف الحركة','chart',area=>{const l=inventoryLedgerPanel(path);area.append(l.section);l.open(item,entity.dialog.querySelector('[data-view=movement]'));}],
      ...(canWrite?[['count','الجرد','check',area=>{const c=inventoryCountsPanel(path,data.role,refresh);area.append(c.section);c.open(item,entity.dialog.querySelector('[data-view=count]'));}]]:[]),
      ...(owner&&canWrite?[['settings','إعدادات البيع','settings',area=>area.append(...productForms(item))]]:[])];
    entity.open(item,[['المتاح للبيع',stockQuantity(item.available,item)],['إجمالي المخزون',stockQuantity(item.stock,item)],['محجوز',stockQuantity(item.reserved,item)]],views,initial);
  }

  function render() {
    const name = query.value.trim().toLocaleLowerCase('ar');
    const items = data.products.filter(item =>
      (item.name.toLocaleLowerCase('ar').includes(name)||String(item.id).toLowerCase().includes(name))
      && (!category.value || (item.category || 'none') === category.value)
      && (!show.value || show.value === (item.active ? 'active' : 'archived')) && ({all:true,empty:item.active&&item.available<=0,reserved:item.reserved>0,transit:item.in_transit>0}[availability.value]));
    const rows = items.map(item => {
      const open=el('button',{type:'button',className:'secondary luxe-product-open',onclick:()=>openProduct(item)},item.name);open.dataset.productId=item.id;
      const values = [luxePreview?open:item.name,categories.get(item.category) || '—',money.format(item.price/100),stockQuantity(item.stock,item),
        stockQuantity(item.in_transit,item),stockQuantity(item.reserved,item),stockQuantity(item.available,item),stockQuantity(item.damaged,item),
        el('span',{className:'badge'},item.active ? 'نشط' : 'مؤرشف')];
      const movement = el('button',{type:'button',className:'secondary'},'كشف الحركة');
      movement.onclick = () => { counts.hide(); return ledger.open(item,movement); };
      const count = el('button',{type:'button',className:'secondary'},'جرد المخزن الرئيسي');
      count.onclick = () => { ledger.hide(); return counts.open(item,count); };
      values.push(luxePreview?el('button',{type:'button',className:'secondary',onclick:()=>openProduct(item)},'فتح ملف الصنف'):el('div',{className:'toolbar'},movement,count));
      if (owner && !luxePreview) {
        values.push(el('details',{},el('summary',{},'تعديل'),...productForms(item)));
      }
      return values;
    });
    results.replaceChildren(el('small',{className:'stock-result-count'},items.length+' صنف مطابق'),stockResponsiveTable(headings,rows,'دليل الأصناف'));
  }

  query.oninput = render;
  category.onchange = render;
  show.onchange = availability.onchange = render;
  render();
  const prev=entity?.previous();if(prev&&companyPages.get(path)==='inventory')queueMicrotask(()=>{if(entity.dialog.isConnected){const item=data.products.find(x=>x.id===prev.id);if(item)openProduct(item,prev.view);else entity.forget();}});

  const actions=productManagementControls(data,unassigned,refresh,owner&&(!luxePreview||canWrite));
  const workspace=panel('دليل الأصناف والمخزون',el('p',{className:'stock-hint'},'إجمالي الشركة يشمل الكميات في الطريق؛ التالف هنا مجموع القطع غير الصالحة من المرتجعات المستلمة وليس رصيد مخزن تالف مستقل.'),...(actions.length?[el('details',{className:'stock-action-box'},el('summary',{},'إدارة الأصناف والتصنيفات وسياسات البيع'),actions)]:[]),filters,ledger.section,counts.section,results,entity?.dialog||'');
  workspace.openProduct=id=>{const item=data.products.find(p=>p.id===id);if(entity&&item)openProduct(item);};
  workspace.setAvailability=k=>{query.value=category.value=show.value='';availability.value=k;render();};
  return workspace;
}

function pendingCustodyCounts(path, open) {
  const results = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  let ticket = 0;
  async function load(page = 1) {
    const request = ++ticket;
    try {
      const report = await api(path+'/stock-custody-counts?page='+page);
      if (!results.isConnected || request !== ticket) return;
      const rows = report.items.map(item => {
        const review = el('button',{type:'button',className:'secondary'},'فتح الجرد');
        review.onclick = () => open(item,review);
        const when = cairoTime.format(new Date(item.created.replace(' ','T')+'Z'));
        const delta = (item.difference < 0 ? 'عجز ' : 'زيادة ')+number.format(Math.abs(item.difference));
        return [item.rep_email,item.product_name,when,number.format(item.expected),
          number.format(item.counted),delta,review];
      });
      results.replaceChildren(table(['المندوب','الصنف','وقت العد','رصيد مدار','العد الفعلي','الفرق','الإجراء'],rows));
      if (report.count > report.page_size) {
        results.append(el('div',{className:'toolbar report-pager'},
          el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),
          el('span',{},'صفحة '+page),
          el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
            onclick:()=>load(page+1)},'التالي')));
      }
    } catch (error) {
      if (results.isConnected && request === ticket) results.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }
  queueMicrotask(load);
  return {load, section:el('div',{},el('h3',{},'فروق عهد المناديب للمراجعة'),results)};
}

const dispatchIncidentStates = {pending:'بانتظار المراجعة',approved:'تمت التسوية',dismissed:'أُغلق من غير تسوية'};

function dispatchIncidentReportPanel(path, data, openIncident) {
  const today = cairoDate.format(new Date());
  let filter = dispatchIncidentFilters.get(path) || {from:today,to:today,rep:'',product:'',status:''};
  const result = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  const timestamp = value => value ? cairoTime.format(new Date(value.replace(' ','T')+'Z')) : '—';
  let ticket = 0;

  async function load(page = 1) {
    const request = ++ticket;
    const query = new URLSearchParams();
    for (const [key,value] of Object.entries(filter)) if (value) query.set(key,value);
    result.replaceChildren(el('p',{},'جارٍ تحميل تقرير فروق الاستلام…'));
    try {
      const report = await api(path+'/stock-dispatch-incident-report?'+query+'&page='+page);
      if (!result.isConnected || request !== ticket) return;
      const totals = report.totals;
      const metrics = [['البلاغات',totals.cases],['بانتظار المراجعة',totals.pending_cases],
        ['تمت تسويتها',totals.approved_cases],['أُغلقت من غير تسوية',totals.dismissed_cases],
        ['إجمالي الكمية المبلّغ عنها',totals.reported_qty],['الكمية المسوّاة',totals.settled_qty],
        ['الكمية المبلّغ عنها في البلاغات المفتوحة',totals.pending_qty]];
      const summary = el('div',{className:'report-metrics'},metrics.map(([label,value]) =>
        el('div',{},el('span',{},label),el('strong',{},number.format(value)))));
      const rows = report.items.map(item => {
        const open = el('button',{type:'button',className:'secondary',onclick:async () => {
          try { await openIncident({id:item.transfer,incident:item.id}); }
          catch (error) { status(errorMessage(error),true); }
        }},'فتح البلاغ');
        return [timestamp(item.created),item.rep,item.product,el('bdi',{title:item.transfer},item.transfer.slice(0,8)),
          number.format(item.qty),number.format(item.settled_qty),dispatchIncidentStates[item.status],item.reason,
          timestamp(item.reviewed_at),item.review_reason || '—',open];
      });
      const download = el('a',{className:'quote-link',href:'/api/v1'+path+'/stock-dispatch-incident-report.csv?'+query},
        'تصدير CSV');
      result.replaceChildren(el('div',{className:'toolbar'},download),summary,table(['تاريخ البلاغ','المندوب','الصنف','مرجع التحويل','الكمية المبلّغ عنها',
        'الكمية المسوّاة','الحالة','سبب البلاغ','تاريخ القرار','سبب القرار','الإجراء'],rows));
      if (report.count > report.page_size) {
        result.append(el('div',{className:'toolbar report-pager'},
          el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),
          el('span',{},'صفحة '+number.format(page)),
          el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
            onclick:()=>load(page+1)},'التالي')));
      }
    } catch (error) {
      if (result.isConnected && request === ticket) result.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }

  const controls = form([
    label('تاريخ البلاغ من',input('from','date',{value:filter.from})),
    label('تاريخ البلاغ إلى',input('to','date',{value:filter.to})),
    label('المندوب',select('rep',[['','كل المناديب'],...data.stock_custody.reps.map(rep=>[rep.id,rep.email])],filter.rep)),
    label('الصنف',select('product',[['','كل الأصناف'],...data.products.map(product=>[product.id,product.name])],filter.product)),
    label('الحالة الحالية',select('status',[['','كل الحالات'],...Object.entries(dispatchIncidentStates)],filter.status))
  ],'عرض التقرير',async fields => {
    filter = fields;
    dispatchIncidentFilters.set(path,fields);
    await load();
  });
  controls.className = 'report-filters';
  queueMicrotask(()=>load());
  return panel('تقرير فروق الاستلام',controls,result);
}

function dispatchIncidents(path, endpoint, role, refresh, pending, selectedIncident) {
  const results = el('div');
  const heading = selectedIncident ? 'تفاصيل بلاغ فرق الاستلام' : pending ? 'بلاغ فرق الاستلام · للمراجعة' : 'بلاغات فرق الاستلام';
  const section = el('details',{},el('summary',{},heading),results);
  let ticket = 0;
  const time = value => value ? cairoTime.format(new Date(value.replace(' ','T')+'Z')) : '—';
  function render(report, page = 1) {
    const rows = report.items.map(item => {
      const actions = [];
      if (item.status === 'pending' && role === 'owner') {
        const action = endpoint+'/incidents/'+item.id;
        const max = Math.min(item.qty,report.remaining);
        if (max > 0) {
          const qty = input('qty','number',{min:1,max,step:1,value:String(max)});
          actions.push(form([label('الكمية المفقودة المؤكدة',qty),
            label('سبب اعتماد التسوية',input('reason','text',{maxLength:250}))],
            'اعتماد التسوية',fields=>refresh(action+'/approve',{...fields,qty:Number(fields.qty)},
              'تم اعتماد تسوية الكمية المفقودة.',true)));
        }
        actions.push(form([label('سبب إغلاق البلاغ',input('reason','text',{maxLength:250}))],
          'إغلاق من غير تسوية',fields=>refresh(action+'/dismiss',fields,'تم إغلاق البلاغ.',true)));
      }
      return [time(item.created),item.reporter,String(item.qty),item.reason,dispatchIncidentStates[item.status],
        item.status === 'pending' ? '—' : String(item.settled_qty),item.review_reason || '—',item.reviewer || '—',time(item.reviewed_at),
        actions.length ? el('div',{},actions) : '—'];
    });
    results.replaceChildren(table(['وقت البلاغ','المبلّغ','كمية البلاغ','السبب','الحالة','الكمية المسوّاة',
      'سبب القرار','المراجع','وقت المراجعة','الإجراء'],rows));
    if (report.count > report.page_size) {
      results.append(el('div',{className:'toolbar report-pager'},
        el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),
        el('span',{},'صفحة '+page),
        el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>load(page+1)},'التالي')));
    }
  }

  async function load(page = 1) {
    const request = ++ticket;
    results.replaceChildren(el('p',{},'جارٍ تحميل البلاغات…'));
    try {
      const report = await api(path+endpoint+'/incidents?page='+page);
      if (!results.isConnected || !section.open || request !== ticket) return;
      render(report,page);
    } catch (error) {
      if (results.isConnected && section.open && request === ticket) results.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }
  if (selectedIncident) {
    section.open = true;
    render({items:[selectedIncident.item],remaining:selectedIncident.remaining,count:1,page_size:1});
  } else {
    section.ontoggle = () => { if (section.open) return load(); };
  }
  return section;
}

const stockWorkspaceState=new Map();
function stockCustodyPanel(path, data, locations, refresh) {
  const previous=stockWorkspaceState.get(path)||{};
  const {positions,reps,approval,transit} = data.stock_custody;
  const isRep = data.role === 'rep';
  const canWrite=luxeActionAllowed(data.access_config,'inventory');
  const locationNames = new Map(locations);
  const quantities = new Map(positions.map(item => [item.rep+':'+item.product,item]));
  const onRoute = new Map(transit.map(item => [item.rep+':'+item.product,item.qty]));
  const ledger = inventoryLedgerPanel(path);
  const location = select('location',isRep ? locations.slice(1) : locations);
  if([...location.options].some(o=>o.value===previous.location))location.value=previous.location;
  const balances = el('div',{className:'stock-balances'});
  const search=input('stock_search','search',{required:false,maxLength:120,placeholder:'ابحث عن صنف'});
  const scope=select('stock_scope',[['all','كل الأصناف'],['present','لها رصيد أو شحنة'],['reserved','محجوزة'],['transit','في الطريق'],['empty','غير متاحة']]);
  const number=new Intl.NumberFormat('ar-EG');
  const summary=el('div',{className:'stock-metrics'});
  let activate=()=>{};
  const pending = isRep ? null : pendingCustodyCounts(path,(item,button) => {
    activate('balances'); location.value = item.stock_rep;
    showBalances();
    counts.open({id:item.product,name:item.product_name},null,[location.value,locationNames.get(location.value)]);
  });
  let onCount=()=>{};
  const counts = inventoryCountsPanel(path,data.role,refresh,() => {pending?.load();onCount();},canWrite);
  function showBalances() {
    ledger.hide(); counts.hide();
    const current = [location.value,locationNames.get(location.value)];
    stockWorkspaceState.set(path,{...stockWorkspaceState.get(path),location:current[0]});
    const main=current[0]==='main';
    const records=data.products.map(product=>{
      const position=quantities.get(current[0]+':'+product.id)||{stock:0,reserved:0};
      const transitQty=main?Number(product.in_transit||0):Number(onRoute.get(current[0]+':'+product.id)||0);
      return {product,stock:Number(position.stock),reserved:Number(position.reserved),available:Number(position.stock)-Number(position.reserved),transit:transitQty};
    });
    const sum=key=>number.format(records.reduce((n,r)=>n+r[key],0));
    summary.replaceChildren(stockMetric('الرصيد الفعلي',sum('stock'),'قطعة في الموقع'),stockMetric('المتاح',sum('available'),'قطعة قابلة للصرف'),stockMetric('المحجوز',sum('reserved'),'قطعة ضمن الرصيد'),stockMetric(main?'خرج ولم يُستلم':'وارد في الطريق',sum('transit'),'خارج الرصيد الفعلي'));
    const q=search.value.trim().toLocaleLowerCase('ar');
    const filtered=records.filter(r=>(r.product.name.toLocaleLowerCase('ar').includes(q)||String(r.product.id).toLowerCase().includes(q))&&({all:true,present:r.stock!==0||r.transit!==0,reserved:r.reserved>0,transit:r.transit>0,empty:r.available<=0}[scope.value]));
    const rows=filtered.map(({product,stock,reserved,available,transit})=>{
      const movement=el('button',{type:'button',className:'secondary',onclick:()=>{counts.hide();return ledger.open(product,movement,current);}},'كشف الحركة');
      const count=el('button',{type:'button',className:'secondary',onclick:()=>{ledger.hide();return counts.open(product,count,main?undefined:current);}},main?'جرد المخزن':'جرد العهدة');
      return [el('div',{className:'stock-item-name'},el('strong',{},product.name),el('small',{},product.active?'نشط':'مؤرشف')),stockQuantity(stock,product),stockQuantity(reserved,product),el('strong',{className:available<=0?'stock-empty':'stock-available'},stockQuantity(available,product)),stockQuantity(transit,product),el('div',{className:'toolbar stock-row-actions'},movement,...(canWrite?[count]:[]))];
    });
    const quickCount=el('details',{className:'luxe-count-tree'},el('summary',{},'اختيار صنف للجرد'));
    const canCount=canWrite;
    if(luxePreview&&canCount){const tree=luxeProductTree(filtered.map(r=>r.product),data.product_categories||[],p=>el('div',{className:'luxe-tree-choice'},el('span',{},p.name),el('button',{type:'button',className:'secondary',onclick:e=>{ledger.hide();counts.open(p,e.currentTarget,main?undefined:current);}},'جرد')));quickCount.append(tree.root);}
    balances.replaceChildren(...(luxePreview&&canCount?[quickCount]:[]),el('small',{className:'stock-result-count'},filtered.length+' من '+records.length+' صنف'),stockResponsiveTable(['الصنف','الرصيد الفعلي','محجوز','متاح',main?'صادر في الطريق':'وارد في الطريق','الإجراءات'],rows,'أرصدة الموقع'));
  }
  location.onchange=search.oninput=scope.onchange=showBalances;
  showBalances();

  const controls = [];
  if (data.role === 'owner' && canWrite) {
    controls.push(form([label('تنفيذ التحويلات المسجلة من الإدارة',
      select('approval',[['yes','بعد الاعتماد'],['no','مباشر']],approval ? 'yes' : 'no'))],
      'حفظ طريقة الترحيل',fields => refresh('/stock-transfer-settings',{approval:fields.approval === 'yes'},
        'تم حفظ طريقة ترحيل التحويلات.',true)));
  }
  const available = isRep ? data.products.filter(item => item.available > 0) : data.products;
  let singleTransfer=null;
  if (canWrite && reps.length && available.length) {
    const direction = select('direction',[['issue','صرف من المخزن للمندوب'],['return','رد من المندوب للمخزن']]);
    const expected = input('expected_on','date',{required:false});
    const dateField = label('موعد الاستلام المتوقع',expected);
    direction.onchange = () => {
      dateField.hidden = direction.value !== 'issue';
      expected.disabled = dateField.hidden;
    };
    const productSelect=select('product',available.map(item=>[item.id,item.name]));
    const unit=select('transfer_unit',[['piece','قطعة'],['carton','كرتونة']]);
    const qty=input('qty','number',{min:1,step:1,max:1000000000,value:'1'});
    const hint=el('small',{className:'stock-hint'});
    const update=()=>{const p=available.find(x=>x.id===productSelect.value);const pack=Number(p?.pack_size||1);unit.options[1].disabled=pack<=1;if(pack<=1)unit.value='piece';hint.textContent='الكمية بالقطعة: '+Number(qty.value||0)*(unit.value==='carton'?pack:1);};
    productSelect.onchange=unit.onchange=qty.oninput=update;update();
    const fields = [
      ...(!isRep ? [
        label('اتجاه التحويل',direction),
        label('المندوب',select('rep',reps.map(rep => [rep.id,rep.email])))
      ] : []),
      luxeProductField('الصنف',productSelect,available,data.product_categories||[]),label('الوحدة',unit),label('الكمية',qty),hint,
      ...(!isRep ? [dateField] : [])
    ];
    singleTransfer=form(fields,isRep ? 'طلب رد للمخزن' : 'تسجيل تحويل',values =>
      refresh('/stock-transfers',{
        direction:isRep ? 'return' : values.direction,rep:isRep ? reps[0].id : values.rep,
        product:values.product,qty:Number(values.qty)*(values.transfer_unit==='carton'?Number(available.find(p=>p.id===values.product)?.pack_size||1):1),
        ...(!isRep && values.direction === 'issue' && values.expected_on ? {expected_on:values.expected_on} : {})
      },isRep ? 'تم إرسال طلب الرد للمراجعة.' : 'تم تسجيل التحويل.',true));
    controls.push(singleTransfer);
  }

  if(reps.length && available.length && canWrite){
    const dir=select('direction',isRep?[['return','رد للمخزن']]:[['issue','صرف للمندوب'],['return','رد للمخزن']]);
    const recipient=select('rep',reps.map(r=>[r.id,r.email]));
    const rows=el('div',{className:'stock-batch-lines'}), lines=[];
    const add=el('button',{type:'button',className:'secondary'},'إضافة صنف');
    function appendLine(){
      if(lines.length>=30)return;
      const product=select('product',available.map(p=>[p.id,p.name]));
      const unit=select('unit',[['piece','قطعة'],['carton','كرتونة']]);
      const qty=input('qty','number',{min:1,max:1000000000,step:1,value:'1'});
      const update=()=>{unit.options[1].disabled=Number(available.find(p=>p.id===product.value)?.pack_size||1)<=1;if(unit.options[1].disabled)unit.value='piece';};
      product.onchange=update;update();
      const row=el('div',{className:'stock-batch-line'},luxeProductField('الصنف',product,available,data.product_categories||[]),label('الوحدة',unit),label('الكمية',qty));
      const line={product,unit,qty,row};lines.push(line);
      row.append(el('button',{type:'button',className:'secondary',onclick:()=>{if(lines.length>1){lines.splice(lines.indexOf(line),1);row.remove();add.disabled=false;}}},'حذف البند'));
      rows.append(row);add.disabled=lines.length>=30;
    }
    add.onclick=appendLine;appendLine();
    controls.push(el('details',{className:'stock-action-box'},el('summary',{},'تحويل دفعة أصناف'),el('p',{className:'stock-hint'},'حفظ المجموعة مرة واحدة؛ الاعتماد والاستلام لكل صنف على حدة.'),form([label('الاتجاه',dir),label('المندوب',recipient),rows,add],'حفظ دفعة التحويلات',async()=>{
      const items=lines.map(l=>({product:l.product.value,qty:Number(l.qty.value)*(l.unit.value==='carton'?Number(available.find(p=>p.id===l.product.value)?.pack_size||1):1)}));
      if(new Set(items.map(x=>x.product)).size!==items.length)throw new Error('invalid_stock_transfer');
      await refresh('/stock-transfers/batch',{direction:dir.value,rep:recipient.value,items},'تم تسجيل دفعة التحويلات.',true);
    })));
  }

  const states = {pending:'بانتظار الاعتماد',in_transit:'في الطريق',partial:'متبقي في الطريق',
    posted:'مكتمل',closed:'مغلق برد أو تسوية',rejected:'مرفوض'};
  const schedules = {late:'متأخرة',today:'موعدها اليوم',upcoming:'قادمة',unscheduled:'بلا موعد'};
  const saved = stockTransferFilters.get(path);
  const filter = select('status',[['all','كل الحالات'],...Object.entries(states)],saved?.status);
  const scheduleFilter = select('schedule',[['all','كل المواعيد'],['open','الشحنات المفتوحة'],
    ...Object.entries(schedules)],saved?.schedule);
  const incidentFilter = select('incident',[['all','كل التحويلات'],['pending','بلاغات للمراجعة']],saved?.incident);
  const metrics = el('div',{className:'report-metrics'});
  const history = el('div');
  const transferHeaders = ['الصنف','المندوب','التحويل','الكمية','استلم المندوب','في الطريق','رجع للمخزن','فقد معتمد',
        'الحالة','الموعد المتوقع','حالة الموعد','المسجل','المراجع','وقت المراجعة','الإجراء'];
  const selected = el('div',{hidden:true,tabIndex:-1});
  const selectedBody = el('div');
  const close = el('button',{type:'button',className:'secondary',onclick:() => {
    selectedStockTransfers.delete(path);
    selected.hidden = true;
  }},'إغلاق تفاصيل الشحنة');
  selected.append(el('h3',{},'تفاصيل الشحنة'),close,selectedBody);
  let selectionTicket = 0;
  async function openTransfer(target, focus = true) {
    const request = ++selectionTicket;
    activate('transfers');
    selectedStockTransfers.set(path,target);
    selected.hidden = false;
    selectedBody.replaceChildren(el('p',{},'جارٍ تحميل الشحنة…'));
    if (focus) {
      selected.focus();
      selected.scrollIntoView({block:'start'});
    }
    try {
      const endpoint = path+'/stock-transfers/'+target.id;
      const [item, incident] = await Promise.all([
        api(endpoint),
        target.incident ? api(endpoint+'/incidents/'+target.incident) : null
      ]);
      if (selected.isConnected && !selected.hidden && request === selectionTicket) {
        const card=transferCard(item,incident);card.querySelector('details').open=true;selectedBody.replaceChildren(card);
      }
    } catch (error) {
      if (selected.isConnected && !selected.hidden && request === selectionTicket) {
        selectedBody.replaceChildren(el('p',{className:'error'},errorMessage(error)));
      }
      if (focus) throw error;
    }
  }

  function transferRow(item, selectedIncident) {
    const endpoint = '/stock-transfers/'+item.id;
    const actions = [];
    if (canWrite && !isRep && item.direction === 'issue' && (item.remaining > 0 || item.status === 'pending')) {
      const date = input('expected_on','date',{required:false,value:item.expected_on || ''});
      actions.push(el('details',{},el('summary',{},'تعديل موعد الاستلام'),
        form([label('موعد الاستلام المتوقع',date)],'حفظ الموعد',fields =>
          refresh(endpoint+'/schedule',{expected_on:fields.expected_on || null,revision:item.schedule_revision},
            'تم حفظ موعد الاستلام.',true))));
    }
    if (canWrite && !isRep && item.status === 'pending') {
      const issue = item.direction === 'issue';
      const choices = [
        ['approve',issue ? 'اعتماد وتسجيل الخروج' : 'اعتماد وترحيل',
          issue ? 'تم تسجيل خروج البضاعة وهي في الطريق.' : 'تم ترحيل الرد للمخزن.'],
        ['reject','رفض','تم رفض التحويل.']
      ];
      actions.push(...choices.map(([action,title,message]) =>
        form([],title,() => refresh(endpoint+'/'+action,{},message,true))));
    }
    if (canWrite && item.remaining > 0) {
      const action = isRep ? 'receive' : 'recover';
      const quantity = input('qty','number',{min:1,step:1,max:item.remaining});
      const note = input('note','text',{required:!isRep,maxLength:250});
      const title = isRep ? 'تأكيد الاستلام' : 'تسجيل رجوع للمخزن';
      actions.push(el('details',{},el('summary',{},title),form([
        label(isRep ? 'الكمية المستلمة فعليًا' : 'الكمية التي رجعت فعليًا',quantity),
        label(isRep ? 'ملاحظة' : 'سبب الرد',note)
      ],title,fields => refresh(endpoint+'/'+action,{qty:Number(fields.qty),note:fields.note},
        isRep ? 'تمت إضافة الكمية المؤكدة لعهدتك.' : 'تمت إعادة الكمية المؤكدة للمخزن.',true))));
    }
    if (canWrite && item.remaining > 0 && !item.pending_incident) {
      const quantity = input('qty','number',{min:1,max:item.remaining,step:1});
      actions.push(el('details',{},el('summary',{},'بلاغ فرق استلام'),
        form([label('الكمية اللي ماوصلتش',quantity),label('تفاصيل الفرق',input('reason','text',{maxLength:250}))],
          'إرسال البلاغ',fields => refresh(endpoint+'/incidents',{...fields,qty:Number(fields.qty)},
            'تم إرسال البلاغ لمراجعة المالك.',true))));
    }
    if (item.has_incidents || selectedIncident) {
      actions.push(dispatchIncidents(path,endpoint,canWrite?data.role:'reader',refresh,item.pending_incident,selectedIncident));
    }
    const issue = item.direction === 'issue';
    return [item.product,locationNames.get(item.rep),issue ? 'صرف للمندوب' : 'رد للمخزن',
      String(item.qty),issue ? String(item.received) : '—',issue ? String(item.remaining) : '—',
      issue ? String(item.recovered) : '—',issue ? String(item.lost) : '—',states[item.status],
      item.expected_on ? el('bdi',{},item.expected_on) : '—',
      item.schedule ? el('span',{className:'badge'},schedules[item.schedule]) : '—',item.actor,item.reviewer || '—',item.reviewed_at
        ? cairoTime.format(new Date(item.reviewed_at.replace(' ','T')+'Z')) : '—',
      actions.length ? el('div',{className:'toolbar'},actions) : '—'];
  }
  function transferCard(item,incident) {
    const values=transferRow(item,incident);
    const matches=data.products.filter(p=>p.name===item.product);const p=matches.length===1?matches[0]:null;
    const quantity=value=>value==='—'?value:(p?stockQuantity(Number(value),p):String(value)+' قطعة');
    const meta=el('dl',{className:'stock-transfer-meta'});
    for(let i=4;i<14;i++) meta.append(el('dt',{},transferHeaders[i]),el('dd',{},i<=7?quantity(values[i]):values[i]));
    return el('article',{className:'stock-transfer-card'},el('div',{className:'stock-transfer-head'},el('div',{},el('strong',{},item.product),el('small',{},values[2]+' · '+(values[1]||'—'))),el('span',{className:'badge'},values[8])),el('div',{className:'stock-transfer-qty'},el('span',{},'الكمية'),el('strong',{},quantity(values[3])),el('span',{},'متبقي في الطريق'),el('strong',{},quantity(values[5]))),el('details',{className:'stock-transfer-details'},el('summary',{},'التفاصيل والإجراءات'),el('small',{className:'stock-hint'},'عرض الكراتين حسب التعبئة الحالية؛ الأصل محفوظ بالقطعة.'),meta,values[14]));
  }
  let ticket = 0;
  async function load(page = 1) {
    const request = ++ticket;
    const query = new URLSearchParams({page:String(page),status:filter.value,schedule:scheduleFilter.value,incident:incidentFilter.value});
    history.replaceChildren(el('p',{},'جارٍ تحميل التحويلات…'));
    try {
      const report = await api(path+'/stock-transfers?'+query);
      if (!history.isConnected || request !== ticket) return;
      metrics.replaceChildren(...Object.entries(schedules).map(([state,title]) => {
        const {shipments,qty} = report.summary[state];
        const button = el('button',{type:'button',className:'secondary',onclick:() => {
          scheduleFilter.value = state;
          changeFilter();
        }},title);
        button.setAttribute('aria-pressed',String(scheduleFilter.value===state));
        return el('div',{},button,el('strong',{},String(shipments)+' شحنة'),el('small',{},String(qty)+' وحدة متبقية'));
      }));
      history.replaceChildren(report.items.length?el('div',{className:'stock-transfer-list'},report.items.map(item=>transferCard(item))):el('p',{className:'empty'},'لا توجد تحويلات مطابقة.'));
      if (report.count > report.page_size) {
        history.append(el('div',{className:'toolbar report-pager'},
          el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),
          el('span',{},'صفحة '+page),
          el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
            onclick:()=>load(page+1)},'التالي')));
      }
    } catch (error) {
      if (history.isConnected && request === ticket) history.replaceChildren(el('p',{className:'error'},errorMessage(error)));
    }
  }
  function changeFilter() {
    stockTransferFilters.set(path,{status:filter.value,schedule:scheduleFilter.value,incident:incidentFilter.value});
    return load();
  }
  filter.onchange = scheduleFilter.onchange = incidentFilter.onchange = changeFilter;
  queueMicrotask(load);
  if (selectedStockTransfers.has(path)) queueMicrotask(() => openTransfer(selectedStockTransfers.get(path),false));
  const panes=new Map(), buttons=new Map();
  const tabs=el('div',{className:'stock-tabs'});tabs.setAttribute('aria-label','أقسام المخزون والعهد');
  const balancePane=el('div',{className:'stock-pane'},isRep?'':label('موقع المخزون',location),summary,el('div',{className:'stock-filters'},label('بحث',search),label('عرض',scope)),counts.section,ledger.section,balances);
  const transferPane=el('div',{className:'stock-pane'},selected,...controls.map((c,i)=>c.tagName==='DETAILS'?c:el('details',{className:'stock-action-box'},el('summary',{},data.role==='owner'&&canWrite&&i===0?'سياسة اعتماد التحويلات':isRep?'طلب رد للمخزن':'تحويل جديد'),c)),el('div',{className:'stock-filters'},label('الحالة',filter),label('موعد الاستلام',scheduleFilter),label('بلاغات الاستلام',incidentFilter)),metrics,history);
  const definitions=[['balances','الأرصدة',balancePane],['transfers','التحويلات',transferPane]];
  if(pending)definitions.push(['review','فروق الجرد',el('div',{className:'stock-pane'},pending.section)]);
  activate=id=>{stockWorkspaceState.set(path,{...stockWorkspaceState.get(path),tab:id});for(const [key,pane] of panes){pane.hidden=key!==id;buttons.get(key).setAttribute('aria-pressed',String(key===id));}};
  for(const [id,title,pane] of definitions){panes.set(id,pane);const b=el('button',{type:'button',className:'secondary',onclick:()=>activate(id)},title);buttons.set(id,b);tabs.append(b);}
  activate(panes.has(previous.tab)?previous.tab:'balances');
  return {openTransfer,onCount:fn=>{onCount=fn;},section:panel(isRep?'عهدة الأصناف':'المخزن الرئيسي وعهد الأصناف',tabs,...panes.values()),singleTransfer,balances:(k='all',loc)=>{activate('balances');if(loc&&[...location.options].some(o=>o.value===loc))location.value=loc;scope.value=k;search.value='';showBalances();},transfers:(status='all',schedule='all',incident='all')=>{activate('transfers');filter.value=status;scheduleFilter.value=schedule;incidentFilter.value=incident;selected.hidden=true;selectedStockTransfers.delete(path);return changeFilter();},review:()=>{if(pending)activate('review');}};
}

function orderHistoryDetails(path) {
  const names = {
    'order.created':'تسجيل الطلب',
    'order.approved':'اعتماد الطلب',
    'order.preparing':'بدء التجهيز',
    'order.ready':'اكتمال التجهيز',
    'order.shipped':'تسجيل الشحن',
    'order.delivered':'تأكيد التسليم',
    'invoice.posted':'إصدار الفاتورة',
    'order.cancelled':'إلغاء الطلب'
  };
  const content = el('div');
  const status = el('p');
  status.setAttribute('role','status');
  const details = el('details',{},el('summary',{},'سجل مراحل الطلب'),status,content);
  let loading = false;
  let loaded = false;
  details.ontoggle = async () => {
    if (!details.open || loading || loaded) return;
    loading = true;
    status.textContent = 'جاري تحميل سجل المراحل…';
    try {
      const {events} = await api(path + '/history');
      if (events.length) {
        content.replaceChildren(el('ol',{},events.map(event => {
          const timestamp = event.created.replace(' ','T')+'Z';
          return el('li',{},el('strong',{},names[event.action]),' · ',
            el('time',{dateTime:timestamp},cairoTime.format(new Date(timestamp))),' · ',
            el('bdi',{},event.actor_email));
        })));
      }
      status.textContent = events.length ? '' : 'مفيش مراحل مسجّلة للطلب ده.';
      loaded = true;
    } catch {
      status.textContent = 'تعذّر تحميل السجل. اقفله وافتحه تاني للمحاولة.';
    } finally {
      loading = false;
    }
  };
  return details;
}

function orderSearchText(value) {
  const digits = '٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹';
  return value.normalize('NFKC').toLowerCase().replace(/[أإآٱ]/g,'ا')
    .replace(/[ـ\u064B-\u065F\u0670]/g,'')
    .replace(/[٠-٩۰-۹]/g,digit=>String(digits.indexOf(digit)%10))
    .replace(/\s+/g,' ').trim();
}

function deliveryDateField(value = '') {
  return label('ميعاد التسليم المتوقّع',input('expected_delivery_on','date',{required:false,value}));
}

function openDelivery(order) {
  return order.requires_delivery && order.status === 'waiting' && order.stage !== 'cancelled';
}

function unifiedRows(records,docs,kind){
  const byId=new Map(records.map(r=>[r.id,r]));const hidden=new Set();const groups=[];
  for(const d of (docs||[]).filter(x=>x.kind===kind)){
    const children=d.lines.map(l=>byId.get(l.id));if(children.some(c=>!c)||d.status==='mixed')continue;
    for(const c of children)hidden.add(c.id);
    const first=children[0], names=d.lines.map(l=>l.name+' × '+(l.paid_qty/l.pack_size)+(l.unit==='carton'?' كرتونة':' قطعة')+(l.bonus_qty?' + '+l.bonus_qty+' بونص':'')).join(' · ');
    groups.push({...first,group:d,children,total:d.total,qty:d.lines.reduce((sum,l)=>sum+l.qty,0),...(kind==='orders'?{product:names}:{product_name:names})});
  }
  return [...groups,...records.filter(r=>!hidden.has(r.id))];
}

// Fulfilment uses the existing order lifecycle and role checks, not parallel stock writes.
function inventoryFulfillmentPanel(path,data,locations,refresh) {
  const role=data.role, names=new Map(locations);
  const states=[['preparing','بانتظار التجهيز'],['ready','جاهز للشحن'],['shipped','في الطريق للتسليم']];
  const records=unifiedRows(data.orders,data.sales_documents,'orders').filter(o=>o.status==='waiting'&&states.some(([id])=>id===o.stage));
  const result=el('div',{className:'stock-transfer-list'});
  const search=input('fulfillment_search','search',{required:false,maxLength:120,placeholder:'اسم العميل أو الصنف'});
  const stage=select('fulfillment_stage',[['','كل المراحل'],...states]);
  const metrics=el('div',{className:'stock-metrics stock-fulfillment-metrics'},states.map(([id,name])=>stockMetric(name,records.filter(r=>r.stage===id).length,'طلب')));
  function render(){
    const q=search.value.trim().toLocaleLowerCase('ar');
    const found=records.filter(o=>(!stage.value||o.stage===stage.value)&&[o.customer,o.product,o.group?.number,o.id].some(v=>String(v||'').toLocaleLowerCase('ar').includes(q)));
    result.replaceChildren(...(found.length?found.map(o=>{
      const children=o.children||[o];
      const lines=children.map(line=>{
        const product=data.products.filter(p=>p.name===line.product);
        return el('li',{},line.product+' · '+stockQuantity(line.qty,product.length===1?product[0]:null));
      });
      const canChange=role==='owner'&&luxeActionAllowed(data.access_config,'sales')&&['preparing','ready'].includes(o.stage);
      const action=o.stage==='preparing'?'ready':'ship';
      const actionName=o.stage==='preparing'?'تم التجهيز':'تسجيل الشحن';
      return el('article',{className:'stock-transfer-card'},el('div',{className:'stock-transfer-head'},el('div',{},el('strong',{},o.customer),el('small',{},o.group?'M-'+o.group.number:o.id.slice(0,8))),el('span',{className:'badge'},states.find(([id])=>id===o.stage)[1])),el('small',{},'المصدر: '+(names.get(o.stock_source)||'—')+' · التسليم: '+(o.expected_delivery_on||'غير محدد')),el('ul',{className:'stock-fulfillment-lines'},lines),canChange?form([],actionName,()=>refresh('/orders/'+o.id+'/'+action,{},actionName+' بنجاح.',true)):'');
    }):[el('p',{className:'empty'},'لا توجد طلبات في مراحل التجهيز والشحن المطابقة.')]));
  }
  search.oninput=stage.onchange=render;render();
  const section=panel('التجهيز والشحن',el('p',{className:'stock-hint'},'الطلبات المعتمدة بدورة التجهيز والتسليم فقط. تسجيل التسليم والفوترة من شاشة المبيعات.'),metrics,el('div',{className:'stock-filters'},label('بحث',search),label('المرحلة',stage)),result);section.setStage=k=>{search.value='';stage.value=k;render();};return section;
}

// Candidate 37: stock operations projection, using scoped workspace positions and transfer reports.
function luxeInventoryCenter(path,data,custody,products,fulfillment,valuation,popup){
  const rep=data.role==='rep',fmt=new Intl.NumberFormat('ar-EG'),metrics=el('div',{className:'procurement-metrics'}),stages=el('div',{className:'sales-center-stages'}),notice=el('p',{className:'stock-hint',role:'status'}),quick=el('div',{className:'sales-center-quick'});
  const focus=(node,fn)=>{fn?.();node?.scrollIntoView({block:'start'});};
  const button=(title,run,primary=false)=>el('button',{type:'button',className:primary?'':'secondary',onclick:run},title);
  const {positions,transit}=data.stock_custody;
  const sum=(rows,key)=>rows.reduce((n,x)=>n+Number(x[key]||0),0);
  const stock=sum(positions,'stock'),reserved=sum(positions,'reserved'),inTransit=sum(transit,'qty');
  const metric=(k,l,v)=>{const n=el('div',{className:'sales-center-metric'},el('span',{},l),el('strong',{},fmt.format(v)+' قطعة'));n.dataset.metric=k;n.dataset.amount=String(v);return n;};
  metrics.append(metric('physical','الرصيد الفعلي',stock),metric('available','متاح للصرف',stock-reserved),metric('reserved','محجوز ضمن الفعلي',reserved),metric('transit','في الطريق خارج الفعلي',inTransit));
  if(custody.singleTransfer)quick.append(button(rep?'طلب رد للمخزن':'+ تحويل جديد',()=>{if(!popup?.open(custody.singleTransfer,rep?'طلب رد للمخزن':'تحويل جديد')){custody.transfers();custody.singleTransfer.closest('details')?.setAttribute('open','');focus(custody.section);}},true));
  quick.append(button(rep?'عرض عهدتي':'أرصدة المواقع',()=>focus(custody.section,()=>custody.balances('all',rep?undefined:'main'))));
  if(products)quick.append(button('دليل الأصناف',()=>focus(products,()=>products.setAvailability('all'))));
  const section=el('section',{className:'sales-center procurement-center inventory-center'},el('div',{className:'sales-center-head'},el('div',{},el('small',{},'INVENTORY & CUSTODY / V37'),el('h2',{},rep?'مركز عهدة الأصناف':'مركز المخزون والعهد'),el('p',{},rep?'رصيد عهدتك والشحنات المخصصة لك فقط':'المخزن الرئيسي وعهد المناديب والتجهيز في مكان واحد')),quick),el('div',{className:'sales-center-financial'},el('h3',{},'موقف الأرصدة الحالي'),el('small',{},'جميع الأرقام بالقطعة الأساسية، لا تُضاف الشحنات في الطريق إلى المتاح.'),metrics),el('div',{className:'sales-center-flow'},el('h3',{},'قائمة العمليات'),stages,notice));
  let ticket=0;async function load(){const req=++ticket;notice.textContent='جارٍ تحميل قوائم العمل…';try{
    const [pending,open,incidents,counts]=await Promise.all([api(path+'/stock-transfers?status=pending'),api(path+'/stock-transfers?schedule=open'),api(path+'/stock-transfers?incident=pending'),rep?null:api(path+'/stock-custody-counts')]);if(!section.isConnected||req!==ticket)return;
    const list=[['pending','تحويلات بانتظار الاعتماد',pending.count,'check',()=>focus(custody.section,()=>custody.transfers('pending'))],['transit','شحنات مفتوحة في الطريق',open.count,'truck',()=>focus(custody.section,()=>custody.transfers('all','open'))],['late','شحنات متأخرة',open.summary.late.shipments,'clock',()=>focus(custody.section,()=>custody.transfers('all','late'))],['incidents','تحويلات بها بلاغ مفتوح',incidents.count,'statement',()=>focus(custody.section,()=>custody.transfers('all','all','pending'))]];
    if(!rep){const orders=unifiedRows(data.orders,data.sales_documents,'orders').filter(o=>o.status==='waiting');list.push(['counts','فروق جرد العهد للمراجعة',counts.count,'check',()=>focus(custody.section,custody.review)],['empty','أصناف نشطة بلا متاح',data.products.filter(x=>x.active&&x.available<=0).length,'box',()=>focus(products,()=>products.setAvailability('empty'))],['preparing','طلبات بانتظار التجهيز',orders.filter(x=>x.stage==='preparing').length,'box',()=>focus(fulfillment,()=>fulfillment.setStage('preparing'))],['ready','طلبات جاهزة للشحن',orders.filter(x=>x.stage==='ready').length,'truck',()=>focus(fulfillment,()=>fulfillment.setStage('ready'))]);}
    stages.replaceChildren(...list.map(([k,l,n,i,fn])=>{const b=el('button',{type:'button',className:'secondary sales-center-stage',onclick:fn},uiIcon(i),el('span',{},l),el('strong',{},fmt.format(n)));b.dataset.stage=k;b.dataset.count=String(n);return b;}));notice.textContent='اختر قائمة لفتح السجل المفلتر.';
  }catch(e){if(section.isConnected&&req===ticket){notice.textContent=errorMessage(e);notice.append(button('إعادة المحاولة',load));}}}
  if(valuation)quick.append(button('تقييم المخزون',()=>focus(valuation)));
  custody.onCount(load);queueMicrotask(load);return section;
}

// Candidate 35: a read-only operational projection over the existing sales engines.
const luxeSalesCenterPreferences = new Map();
function luxeSalesDay(timestamp){
  if(!timestamp)return '';
  if(/^\d{4}-\d{2}-\d{2}$/.test(timestamp))return timestamp;
  const d=new Date(timestamp.replace(' ','T')+(/(?:Z|[+-]\d{2}:\d{2})$/.test(timestamp)?'':'Z'));
  return Number.isFinite(d.getTime())?cairoDate.format(d):'';
}
function luxeSalesProjection(data){
  const orders=unifiedRows(data.orders,data.sales_documents,'orders');
  const quotes=unifiedRows(data.quotations,data.sales_documents,'quotations');
  const returnStates={pending:'بانتظار الاعتماد',approved:'بانتظار الاستلام',received:'تم الاستلام',rejected:'مرفوض'};
  const customerRep=new Map(data.customers.map(c=>[c.id,c.rep]));
  const repForOrder=new Map(data.orders.map(o=>[o.id,customerRep.get(o.customer_id)]));
  const docRefs=new Map((data.sales_documents||[]).flatMap(d=>d.lines.map(l=>[l.id,'M-'+d.number])));
  const ref=r=>r.group?'M-'+r.group.number:(docRefs.has(r.id)?docRefs.get(r.id)+' / '+r.id.slice(0,8):r.id.slice(0,8));
  return [
    ...quotes.filter(q=>q.status==='issued').map(q=>({id:q.id,kind:'quote',stage:'quote',name:q.customer_name,description:q.product_name,amount:q.total,ref:ref(q),date:q.issued_date,deadline:q.valid_until,rep:customerRep.get(q.customer),record:q})),
    ...orders.map(o=>({id:o.id,kind:'order',stage:o.status==='waiting'?(o.stage||'waiting'):o.status,name:o.customer,description:o.product,amount:o.total,ref:ref(o),date:luxeSalesDay(o.status==='invoiced'?o.invoiced_at:o.created_at),deadline:openDelivery(o)?o.expected_delivery_on:null,rep:customerRep.get(o.customer_id),record:o})),
    ...data.sales_returns.map(r=>({id:r.id,kind:'return',stage:'return',name:r.customer,description:r.product,amount:r.amount,ref:r.id.slice(0,8),date:luxeSalesDay(r.created),rep:repForOrder.get(r.order_id),state:returnStates[r.status],record:r}))
  ];
}
function luxeSalesTotals(data,from,to){
  const inPeriod=ts=>{const day=luxeSalesDay(ts);return day&&(!from||day>=from)&&(!to||day<=to);};
  // Sum original ledger-linked lines, not grouped display records (which may have different posting dates).
  const gross=data.orders.filter(o=>o.status==='invoiced'&&inPeriod(o.invoiced_at)).reduce((s,o)=>s+BigInt(o.total),0n);
  const returned=data.sales_returns.filter(r=>r.status==='received'&&inPeriod(r.posted_at)).reduce((s,r)=>s+BigInt(r.amount),0n);
  return {gross,returned,net:gross-returned};
}
function luxeSalesCenter(path,data,actions){
  const entries=luxeSalesProjection(data), today=cairoDate.format(new Date());
  const repsByCustomer=new Map(data.customers.map(c=>[c.id,c.rep]));
  const activeStages=['waiting','preparing','ready','shipped'];
  const stages=[['quote','عروض الأسعار السارية','statement'],['waiting','بانتظار الاعتماد','check'],['preparing','قيد التجهيز','box'],['ready','جاهز للشحن','box'],['shipped','في الطريق للتسليم','truck'],['invoiced','تم البيع / مفوتر','bag'],['return','المرتجعات','return'],['cancelled','ملغى','close']];
  const saved=luxeSalesCenterPreferences.get(path+'|'+user.email)||{};
  let selected=saved.stage||'active',page=1;
  const period=select('sales_center_period',[['month','هذا الشهر'],['today','اليوم'],['week','آخر 7 أيام'],['all','كل التواريخ']],saved.period||'month');
  const query=input('sales_center_search','search',{required:false,placeholder:'العميل، الصنف، المرجع',value:saved.query||''});
  const due=select('sales_center_due',[['','كل المواعيد'],['today','تسليم اليوم'],['overdue','تسليم متأخر']],saved.due||'');
  const rep=data.role==='owner'?select('sales_center_rep',[['','كل المناديب'],['unassigned','غير مخصص'],...data.members.filter(m=>m.role==='rep').map(m=>[m.id,m.email])],saved.rep||''):null;
  const metrics=el('div',{className:'sales-center-metrics'}),stageList=el('div',{className:'sales-center-stages'}),list=el('div',{className:'sales-center-list'}),pager=el('div',{className:'sales-center-pager'});
  const resultTitle=el('h3',{}),count=el('p',{className:'stock-hint'});count.setAttribute('role','status');
  const stageFilter=select('sales_center_stage',[['active','طلبات قيد التنفيذ'],['all','كل السجلات'],...stages.map(([k,l])=>[k,l])],selected);
  const canWrite=luxeActionAllowed(data.access_config,'sales');
  const button=(title,fn,primary=false)=>el('button',{type:'button',className:primary?'':'secondary',onclick:fn},title);
  const quick=el('div',{className:'sales-center-quick'},...(canWrite&&data.customers.length&&data.products.some(p=>p.active)?[button('+ طلب بيع',actions.newOrder,true),button('+ عرض سعر',actions.newQuote)]:[]),...(luxeActionAllowed(data.access_config,'collections')&&data.customers.length?[button('تحصيل',actions.receipt)]:[]));
  const header=el('div',{className:'sales-center-head'},el('div',{},el('small',{},'SALES OPERATIONS / V35'),el('h2',{},'مركز المبيعات'),el('p',{},data.role==='rep'?'متابعة مبيعات عملائك المخصصين':'متابعة دورة البيع من العرض حتى التسليم والمرتجع')),quick);
  const section=el('section',{className:'sales-center'},header,el('div',{className:'sales-center-financial'},el('div',{className:'sales-center-financial-head'},el('div',{},el('h3',{},'ملخص المبيعات المرحّلة'),el('small',{},'لا يشمل عروض الأسعار أو التحصيلات أو الطلبات المعلقة')),label('الفترة',period)),metrics),el('div',{className:'sales-center-flow'},el('h3',{},'مراحل العمليات الحالية'),el('p',{className:'stock-hint'},'كل التواريخ · المستند الموحد يُحسب مرة واحدة عند تطابق حالة بنوده.'),stageList),el('div',{className:'sales-center-queue'},el('div',{className:'sales-center-queue-head'},resultTitle,count),el('div',{className:'sales-center-filters'},label('بحث',query),label('المرحلة',stageFilter),label('موعد التسليم',due),...(rep?[label('المندوب',rep)]:[]),button('مسح الفلاتر',()=>{query.value=due.value='';if(rep)rep.value='';selected='active';stageFilter.value=selected;update();})),list,pager));
  function repMatches(r){return !rep?.value|| (rep.value==='unassigned'?!r.rep:r.rep===rep.value);}
  function renderMetrics(){
    const first=period.value==='month'?today.slice(0,7)+'-01':period.value==='today'?today:period.value==='week'?(()=>{const d=new Date(today+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-6);return d.toISOString().slice(0,10);})():'';
    const visibleOrders=data.orders.filter(o=>repMatches({rep:repsByCustomer.get(o.customer_id)}));
    const visibleIds=new Set(visibleOrders.map(o=>o.id));
    const totals=luxeSalesTotals({...data,orders:visibleOrders,sales_returns:data.sales_returns.filter(r=>visibleIds.has(r.order_id))},first,period.value==='all'?'':today);
    metrics.replaceChildren(...[['net','صافي المبيعات',totals.net],['gross','إجمالي الفواتير',totals.gross],['returned','مرتجعات مرحّلة',totals.returned]].map(([k,l,v])=>{const n=el('div',{className:'sales-center-metric'+(k==='net'?' sales-center-net':'')},el('span',{},l),el('strong',{},formatPiastres(v)));n.dataset.metric=k;n.dataset.amount=String(v);return n;}));
  }
  function selectStage(k){selected=k;stageFilter.value=k;update();}
  function renderStages(){stageList.replaceChildren(...stages.map(([k,l,icon])=>{const items=entries.filter(r=>r.stage===k&&repMatches(r));const b=el('button',{type:'button',className:'secondary sales-center-stage',onclick:()=>selectStage(k)},uiIcon(icon),el('span',{},l),el('strong',{},String(items.length)),el('small',{},formatPiastres(items.reduce((s,r)=>s+BigInt(r.amount),0n))));b.dataset.stage=k;b.setAttribute('aria-pressed',String(selected===k));return b;}));}
  function actionFor(r){
    if(r.kind==='quote')return [canWrite?'مراجعة / تحويل العرض':'عرض التفاصيل',()=>actions.quote(r.id)];
    if(r.kind==='return')return [canWrite&&data.role!=='rep'&&r.record.status==='pending'?'مراجعة واعتماد':canWrite&&data.role!=='rep'&&r.record.status==='approved'?'مراجعة الاستلام':'عرض المرتجع',()=>actions.return(r.id)];
    const title=canWrite?({waiting:data.role!=='rep'?'مراجعة واعتماد':'متابعة الاعتماد',preparing:data.role==='owner'?'مراجعة التجهيز':'متابعة التجهيز',ready:data.role==='owner'?'مراجعة الشحن':'متابعة الشحن',shipped:data.role!=='accountant'?'تسجيل التسليم':'متابعة التسليم',invoiced:'عرض الفاتورة',cancelled:'عرض الطلب'})[r.stage]:'عرض الطلب';
    return [title||'عرض الطلب',()=>actions.order(r.id)];
  }
  function renderList(){
    const term=orderSearchText(query.value);const matches=entries.filter(r=>repMatches(r)&&(selected==='all'||(selected==='active'?activeStages.includes(r.stage):r.stage===selected))&&(!term||orderSearchText([r.name,r.description,r.ref,r.id].join(' ')).includes(term))&&(!due.value||(r.kind==='order'&&activeStages.includes(r.stage)&&r.deadline&&(due.value==='today'?r.deadline===today:r.deadline<today))));
    const pages=Math.max(1,Math.ceil(matches.length/20));page=Math.min(page,pages);resultTitle.textContent=stageFilter.selectedOptions[0]?.textContent||'العمليات';count.textContent=matches.length+' سجل';
    list.replaceChildren(...(matches.length?matches.slice((page-1)*20,page*20).map(r=>{const [title,run]=actionFor(r);const row=el('article',{className:'sales-center-row'},el('div',{className:'sales-center-identity'},el('strong',{},r.name),el('small',{},r.description),el('bdi',{},r.ref)),el('div',{className:'sales-center-status'},el('span',{className:'badge'},r.state||stages.find(s=>s[0]===r.stage)?.[1]||r.stage),el('small',{},r.date||'—'),r.deadline?el('small',{className:r.kind==='order'&&r.deadline<today?'sales-center-overdue':''},(r.kind==='quote'?'صالح حتى ':'التسليم ')+r.deadline):''),el('strong',{className:'sales-center-value'},formatPiastres(BigInt(r.amount))),el('div',{className:'sales-center-row-actions'},button(title,run,true)));row.dataset.recordId=r.id;row.dataset.stage=r.stage;return row;}):[el('p',{className:'empty'},'لا توجد عمليات مطابقة للفلاتر.')]));
    pager.replaceChildren(...(pages>1?[el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>{page--;renderList();}},'السابق'),el('span',{},page+' / '+pages),el('button',{type:'button',className:'secondary',disabled:page===pages,onclick:()=>{page++;renderList();}},'التالي')]:[]));
  }
  function update(){page=1;luxeSalesCenterPreferences.set(path+'|'+user.email,{stage:selected,period:period.value,query:query.value,due:due.value,rep:rep?.value});renderMetrics();renderStages();renderList();}
  query.oninput=due.onchange=update;period.onchange=update;if(rep)rep.onchange=update;stageFilter.onchange=()=>selectStage(stageFilter.value);update();return section;
}

function orderSearchPanel(path, orders, row) {
  const saved = orderFilters.get(path);
  const search = input('order_search','search',{required:false,maxLength:120,value:saved?.query || ''});
  const statuses = ['waiting','preparing','ready','shipped','invoiced','cancelled'];
  const statusFilter = select('order_status',[['','كل الحالات'],...(luxePreview?[['active','قيد التنفيذ']]:[]),...statuses.map(state=>[state,states[state]])],
    saved?.status || '');
  const deliveryFilter = select('order_delivery',[
    ['','كل مواعيد التسليم'], ['today','تسليم النهارده'], ['overdue','متأخر عن التسليم']
  ],saved?.delivery || '');
  const from = input('order_from','date',{required:false,value:saved?.from || ''});
  const to = input('order_to','date',{required:false,value:saved?.to || ''});
  const results = el('div');
  const message = el('p',{hidden:true});
  message.setAttribute('role','status');
  const summary = el('div',{className:'report-metrics'});
  summary.setAttribute('role','status');
  const number = new Intl.NumberFormat('ar-EG');
  const indexed = orders.map(order => {
    const timestamp = order.status === 'invoiced' ? order.invoiced_at : order.created_at;
    const date = timestamp ? cairoDate.format(new Date(timestamp.replace(' ','T')+'Z')) : '';
    return {
      order,date,name:orderSearchText(order.customer+' '+order.product),reference:(order.id+(order.group?.id||'')).replaceAll('-','').toLowerCase(),
      status:order.status === 'invoiced' ? 'invoiced' : (order.stage || order.status)
    };
  });

  let activeOrder=null;
  function closeOrder(restoreFocus=false){
    if(!activeOrder)return;
    const {page,salesPage,home,actions,history,toolbar,btn,returnScroll}=activeOrder;activeOrder=null;
    if(history&&toolbar)toolbar.prepend(history);
    home.append(actions);page.remove();salesPage.classList.remove('luxe-order-focused');
    if(restoreFocus&&btn.isConnected){btn.focus({preventScroll:true});window.scrollTo({top:returnScroll,behavior:'instant'});}
  }
  function render() {
    const query = orderSearchText(search.value);
    const reference = /^[a-f0-9-]+$/.test(query) ? query.replaceAll('-','') : '';
    const status = statusFilter.value;
    const delivery = deliveryFilter.value;
    const first = from.value;
    const last = to.value;
    if (first && last && first > last) {
      message.textContent = 'تاريخ البداية لازم يكون قبل تاريخ النهاية أو نفس اليوم.';
      message.hidden = false;
      summary.hidden = true;
      results.replaceChildren();
      return;
    }
    const today = cairoDate.format(new Date());
    const matches = indexed.filter(item => (!status || (status==='active'?item.order.status==='waiting':item.status===status))
      && (!delivery || (openDelivery(item.order) && item.order.expected_delivery_on &&
        (delivery === 'today' ? item.order.expected_delivery_on === today : item.order.expected_delivery_on < today)))
      && (!first && !last || (item.date && (!first || item.date >= first) && (!last || item.date <= last)))
      && (item.name.includes(query) || (reference && item.reference.includes(reference))));
    const filtered = query || status || delivery || first || last;
    message.hidden = true;
    summary.hidden = false;
    const invoices = matches.filter(item => item.status === 'invoiced');
    const invoiceTotal = invoices.reduce((total,item) => total + BigInt(item.order.total),0n);
    const metrics = [
      ['الطلبات غير المفوترة',number.format(matches.length-invoices.length)],
      ['الفواتير الصادرة',number.format(invoices.length)],
      ['إجمالي قيمة الفواتير',formatPiastres(invoiceTotal)]
    ];
    summary.replaceChildren(...metrics.map(([title,value]) => el('div',{},el('span',{},title),el('strong',{},value))));
    const content = !matches.length
      ? el('p',{className:'empty'},'مفيش طلبات أو فواتير مطابقة للفلاتر.')
      : salesRecords(['المرجع','تاريخ الطلب / الفاتورة','ميعاد التسليم المتوقّع','العميل','الصنف','مصدر البضاعة',
        'الكمية','الإجمالي','الحالة','الإصدار','الإجراء'], matches.map(item => row(item.order,item.date)), {title:3,description:4,amount:7,state:8,action:10,details:[0,1,2,5,6,9]});
    results.replaceChildren(content);
    if(luxePreview&&matches.length){
      const records=content.querySelectorAll('.sale-record');
      matches.forEach((item,i)=>{const o=item.order,record=records[i],actions=record?.querySelector('.sale-record-actions');if(!actions)return;const home=actions.parentElement;
        const btn=el('button',{type:'button',className:'secondary luxe-order-open',onclick:()=>{
          closeOrder(false);
          const salesPage=section.closest('#workspace-sales');if(!salesPage)return;
          const returnScroll=window.scrollY;
          const steps=['waiting','preparing','ready','shipped','invoiced'],labels=['الإنشاء','التجهيز','جاهز للشحن','الشحن','الفوترة'];const index=steps.indexOf(item.status);
          const hasStagedWorkflow=Boolean(o.stage);
          const flow=el('div',{className:'luxe-order-flow'},steps.map((k,j)=>el('div',{className:j===index?'current':hasStagedWorkflow&&index>j?'done':''},el('span',{},hasStagedWorkflow&&index>j?'✓':String(j+1)),el('small',{},labels[j]))));
          const ref=o.group?'M-'+o.group.number:o.id.slice(0,8);
          const title=el('h2',{tabIndex:-1},'طلب '+ref);title.id='luxe-order-page-title';
          const back=el('button',{type:'button',className:'secondary luxe-order-back',onclick:()=>closeOrder(true)},uiIcon('arrow'),'رجوع للطلبات');
          const heading=el('div',{className:'luxe-order-page-head'},el('div',{},el('small',{},'المبيعات / الطلبات'),title),back);
          const lines=o.children||[o];
          const identity=el('div',{className:'luxe-order-identity'},el('div',{},el('small',{},'العميل'),el('h3',{},o.customer)),el('div',{},el('small',{},'تاريخ الطلب / الفاتورة'),el('bdi',{},item.date||'—')),el('div',{},el('small',{},'التسليم المتوقع'),el('bdi',{},o.expected_delivery_on||'—')),el('div',{},el('small',{},'إجمالي الطلب'),el('strong',{className:'luxe-figure'},money.format(o.total/100))),el('span',{className:'badge'},states[item.status]||item.status));
          // Reuse original authorized action forms and event history, not copies or parallel writes.
          const toolbar=actions.querySelector('.toolbar');const history=toolbar?.querySelector('details');
          const eventPanel=el('div',{className:'luxe-order-events'},el('h3',{},'سجل الأحداث'));
          if(history){eventPanel.append(history);history.open=true;}
          const operationPanel=el('div',{className:'luxe-order-operations'},el('h3',{},'الإجراءات المتاحة'),actions);
          const page=el('section',{className:'luxe-order-page'},heading,identity,item.status==='cancelled'?el('p',{className:'luxe-order-state-note'},'الطلب ملغى'):item.status==='invoiced'&&!hasStagedWorkflow?el('p',{className:'luxe-order-state-note'},'مفوتر · لا توجد مراحل شحن مسجلة في السجل الحالي.'):flow,
            el('div',{className:'luxe-order-workspace'},el('div',{className:'luxe-order-lines'},el('h3',{},'بنود الطلب'),stockResponsiveTable(['الصنف','الكمية','الإجمالي'],lines.map(x=>[x.product,String(x.qty),money.format(x.total/100)]),'بنود الطلب'),el('div',{className:'luxe-order-total'},el('span',{},'إجمالي الطلب'),el('bdi',{},money.format(o.total/100)))),el('div',{className:'luxe-order-side'},operationPanel,eventPanel)));
          page.setAttribute('aria-labelledby',title.id);
          activeOrder={id:o.id,page,salesPage,home,actions,history,toolbar,btn,returnScroll};
          salesPage.append(page);salesPage.classList.add('luxe-order-focused');window.scrollTo({top:0,behavior:'instant'});title.focus({preventScroll:true});
        }},'فتح ملف الطلب',uiIcon('arrow'));btn.dataset.orderId=o.id;record.prepend(btn);
      });
    }
  }

  function applyFilters() {
    closeOrder(false);
    orderFilters.set(path,{query:search.value,status:statusFilter.value,delivery:deliveryFilter.value,
      from:from.value,to:to.value});
    render();
  }
  function applyDates(date) {
    from.value = to.value = date;
    applyFilters();
  }
  search.oninput = statusFilter.onchange = deliveryFilter.onchange = from.onchange = to.onchange = applyFilters;
  render();
  const section=panel('الطلبات والفواتير',el('div',{className:'report-filters'},
    label('بحث بالعميل أو الصنف أو مرجع الفاتورة',search),label('الحالة',statusFilter),label('ميعاد التسليم',deliveryFilter),
    label('من تاريخ',from),label('إلى تاريخ',to),
    el('button',{type:'button',className:'secondary',onclick:() => applyDates(cairoDate.format(new Date()))},'النهارده'),
    el('button',{type:'button',className:'secondary',onclick:() => applyDates('')},'كل التواريخ')),
    message,summary,results);
  section.luxeCloseOrder=closeOrder;
  section.luxeOrderId=()=>activeOrder?.id||null;
  section.luxeOpenOrder=id=>{
    const found=orders.find(o=>o.id===id||o.children?.some(c=>c.id===id));
    if(!found){status('الطلب غير موجود في القائمة المحملة. أعد فتح مساحة الشركة لتحديثها.',true);return false;}
    closeOrder(false);
    const locate=()=>Array.from(results.querySelectorAll('.luxe-order-open')).find(b=>b.dataset.orderId===found.id);
    let button=locate();
    if(!button){search.value=found.id;statusFilter.value=deliveryFilter.value=from.value=to.value='';applyFilters();button=locate();}
    if(!button)return false;button.click();return true;
  };
  return section;
}

function warehouseCompany(path,data){
  const allowed=data.access_config.write?.includes('inventory');
  const version=viewVersion;
  let product=null,rep=null;
  const chosen=el('p',{className:'stock-hint',role:'status'},'اختر صنفًا ومندوبًا من القوائم.');
  const qty=input('qty','number',{min:1,max:1000000000,step:1});
  const issue=allowed?form([chosen,label('الكمية',qty)],'طلب صرف للمندوب',async fields=>{
      if(!product||!rep)throw new Error('invalid_stock_transfer');
      const result=await api(path+'/stock-transfers',{product:product.id,rep:rep.id,direction:'issue',qty:Number(fields.qty)},true);
      if(version!==viewVersion)return;
      status('تم تسجيل التحويل · '+(states[result.status]||result.status));product=null;rep=null;qty.value='';updateSelection();await Promise.all([stock.load(1),transfers.load(1)]);
  }):null;
  function updateSelection(){
    chosen.textContent=(product?product.name:'لم يتم اختيار صنف')+' · '+(rep?rep.email:'لم يتم اختيار مندوب');
    if(issue)issue.querySelector('button[type=submit]').disabled=!product||!rep;
  }
  function listing(section,title,headers,makeRow){
    const search=input('warehouse_search','search',{required:false,maxLength:120,placeholder:'بحث'}),body=el('div',{},el('p',{className:'empty'},'جارٍ التحميل…')),pager=el('div',{className:'toolbar'});let ticket=0;
    async function load(page=1){
      const stamp=++ticket;body.replaceChildren(el('p',{className:'empty'},'جارٍ التحميل…'));pager.replaceChildren();
      try{
        const result=await api(path+'/restricted-view/warehouse?'+new URLSearchParams({section,page:String(page),search:search.value}));
        if(stamp!==ticket||version!==viewVersion||!body.isConnected)return;
        body.replaceChildren(result.items.length?stockResponsiveTable(headers,result.items.map(makeRow),title):el('p',{className:'empty'},'لا توجد نتائج.'));
        pager.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),el('span',{},'صفحة '+page),el('button',{type:'button',className:'secondary',disabled:!result.has_more,onclick:()=>load(page+1)},'التالي'));
      }catch(e){if(stamp===ticket&&version===viewVersion&&body.isConnected)body.replaceChildren(el('p',{className:'empty',role:'alert'},errorMessage(e)));}
    }
    return {node:panel(title,form([label('بحث',search)],'بحث',()=>load(1)),body,pager),load};
  }
  const stock=listing('stock','رصيد المخزن',['الصنف','الرصيد','المحجوز','المتاح',...(allowed?['اختيار']:[])],r=>[r.name,String(r.stock),String(r.reserved),String(r.available),...(allowed?[el('button',{type:'button',className:'secondary',disabled:r.available<=0,onclick:()=>{product=r;updateSelection();}},'اختيار الصنف')]:[])]);
  const reps=allowed?listing('reps','المندوبون',['المندوب','اختيار'],r=>[el('bdi',{},r.email),el('button',{type:'button',className:'secondary',onclick:()=>{rep=r;updateSelection();}},'اختيار المندوب')]):null;
  const transfers=listing('transfers','تحويلات العهدة',['الصنف','المندوب','النوع','الكمية','المستلم','المتبقي','الحالة',...(allowed?['الإجراءات']:[])],r=>{
    const actions=allowed&&r.status==='pending'?el('div',{className:'toolbar'},...['approve','reject'].map(action=>form([],action==='approve'?'اعتماد':'رفض',async()=>{
      await api(path+'/stock-transfers/'+r.id+'/'+action,{},true);
      if(version!==viewVersion)return;
      status(action==='approve'?'تم اعتماد التحويل':'تم رفض التحويل');await Promise.all([stock.load(1),transfers.load(1)]);
    }))):'—';
    return [r.product_name,el('bdi',{},r.rep_email),r.direction==='issue'?'صرف':'استرجاع',String(r.qty),String(r.received),String(r.remaining),states[r.status]||r.status,...(allowed?[actions]:[])];
  });
  const parts=[['inventory',stock.node],...(allowed?[['inventory',reps.node],['inventory',panel('صرف عهدة',issue)]]:[]),['inventory',transfers.node]];
  const main=panel('أمين المخزن',el('p',{},allowed?'إدارة أرصدة الكميات وتحويلات عهدة المندوبين.':'متابعة أرصدة الكميات والتحويلات دون تنفيذ عمليات.'));
  const groups=[['today','مساحة أمين المخزن',[main]],['inventory','المخزون',parts.map(x=>x[1])]];
  // Existing Unity shell, only two permitted pages. No legacy account/finance panels.
  const nav=operatingPreview?operatingWorkspace(path,data,[['today',main],...parts],[]):companyNavigation(path,groups,data.branding,data.role,{home:'inventory',order:['inventory','today'],mobile:['inventory','today'],readOnly:!allowed});
  document.body.dataset.workspace='company';workspace.replaceChildren(nav.layout);
  updateSelection();void stock.load(1);if(reps)void reps.load(1);void transfers.load(1);
}

function restrictedCompany(path,data){
  if(data.access_config.read?.includes('warehouse'))return warehouseCompany(path,data);
  const configs={
    customers:{nav:'customers',title:'دليل العملاء',headers:['العميل','الهاتف','العنوان'],row:r=>[r.name,r.phone||'—',r.address||'—']},
    catalog:{nav:'inventory',title:'دليل الأصناف',headers:['الصنف','التصنيف','السعر'],row:r=>[r.name,r.category||'—',money.format(r.price/100)]},
    orders:{nav:'sales',title:'بنود الطلبات',headers:['العميل','الصنف','الكمية','القيمة','الحالة'],row:r=>[r.customer,r.product,String(r.qty),money.format(r.total/100),states[r.status]||r.status]},
    receivables:{nav:'finance',title:'أرصدة العملاء',headers:['العميل','الرصيد'],row:r=>[r.name,money.format(r.balance/100)]}
  };
  const groups=[['today','مساحة القراءة',[panel('وضع القراءة المقيدة',el('p',{},'الدور: '+data.access_config.profile),el('p',{},'تعرض هذه المساحة البيانات التي سمحت بها الإدارة فقط. لا يمكن إنشاء أو تعديل العمليات. استخدم القائمة للتنقل، وأعد فتح مساحة العمل بعد تغيير الصلاحيات.'))]]];
  for(const scope of data.access_config.read){
    const cfg=configs[scope];if(!cfg)continue;
    const search=input('restricted_search','search',{required:false,maxLength:120,placeholder:'بحث بالاسم'});
    const result=el('div',{},el('p',{className:'empty'},'اضغط عرض البيانات.'));
    const pager=el('div',{className:'toolbar'});let ticket=0;
    async function load(page=1){const stamp=++ticket;result.replaceChildren(el('p',{className:'empty'},'جارٍ التحميل…'));pager.replaceChildren();try{
      const r=await api(path+'/restricted-view/'+scope+'?'+new URLSearchParams({page:String(page),search:search.value}));
      if(stamp!==ticket||!result.isConnected)return;
      result.replaceChildren(r.items.length?stockResponsiveTable(cfg.headers,r.items.map(cfg.row),cfg.title):el('p',{className:'empty'},'لا توجد نتائج.'));
      pager.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق'),el('span',{},'صفحة '+page),el('button',{type:'button',className:'secondary',disabled:!r.has_more,onclick:()=>load(page+1)},'التالي'));
    }catch(e){if(stamp===ticket&&result.isConnected)result.replaceChildren(el('p',{className:'empty'},errorMessage(e)));}}
    groups.push([cfg.nav,cfg.title,[panel(cfg.title,el('div',{className:'toolbar'},search,el('button',{type:'button',onclick:()=>load()},'عرض البيانات')),result,pager)]]);
  }
  const keys=groups.map(g=>g[0]);const nav=operatingPreview?operatingWorkspace(path,data,groups.flatMap(([id,,nodes])=>nodes.map(node=>[id,node])),[]):companyNavigation(path,groups,data.branding,data.role,{home:'today',order:keys,mobile:keys.slice(0,4),readOnly:true});
  document.body.dataset.workspace='company';workspace.replaceChildren(nav.layout);
}

// V43: existing owner write endpoints, central settings are published read-only.
const companyControlTabs=new Map();
function luxeCompanyControl(path,data,refresh,teams,blocks,actions){
  const output=el('div',{className:'company43-output'}),tabs=el('div',{className:'stock-tabs company43-tabs'}),body=el('div',{className:'company43-body'});
  const section=panel('مركز إدارة الشركة',el('p',{className:'stock-hint'},'إعدادات التشغيل الخاصة بالشركة · التكوين المركزي يظهر للقراءة فقط.'),output,tabs,body);
  section.classList.add('company43-center');
  const owner=data.role==='owner';
  const yn=x=>x?'مفعّل':'متوقف';
  const fact=(label,value)=>el('div',{className:'company43-fact'},el('span',{},label),el('strong',{},String(value)));
  const facts=rows=>el('div',{className:'company43-facts'},rows.map(([k,v])=>fact(k,v)));
  const link=(text,fn)=>el('button',{type:'button',className:'secondary',onclick:fn},text);
  const readOnly=()=>el('p',{className:'stock-hint'},'هذه الإعدادات منشورة من الإدارة المركزية. تعديلها لا يتم من حساب الشركة.');
  const people=el('div',{},...(owner?[panel('حسابات المستخدمين',stockResponsiveTable(['البريد','الدور'],data.members.map(m=>[el('bdi',{},m.email),roles[m.role]||m.role]),'حسابات الشركة')),...blocks]:[]),teams);
  const entries=[['people','المستخدمون والفرق',people]];
  function mount(){
    tabs.replaceChildren();body.replaceChildren();
    let selected=companyControlTabs.get(path);if(!entries.some(e=>e[0]===selected))selected=entries[0][0];
    function activate(key){companyControlTabs.set(path,key);for(const [id,,node] of entries){node.hidden=id!==key;buttons.get(id).setAttribute('aria-pressed',String(id===key));}}
    const buttons=new Map();
    for(const [key,title,node] of entries){const b=link(title,()=>activate(key));buttons.set(key,b);tabs.append(b);body.append(node);}
    activate(selected);
  }
  if(!owner){output.append(el('p',{className:'stock-hint'},'عرض فرق المبيعات فقط حسب صلاحية المحاسب.'));mount();return section;}
  output.append(el('p',{className:'empty'},'جارٍ قراءة الإعدادات المنشورة…'));body.append(people);
  async function load(){try{
    const s=await api(path+'/company-control');if(!section.isConnected)return;
    const pct=(name,value)=>input(name,'number',{min:0,max:100,step:.01,value:String(value/100)});
    const units=(name,value)=>input(name,'number',{min:0,max:10000,step:1,value:String(value)});
    const policy=s.performance;
    const operating=el('div',{className:'company43-grid'},panel('دورة البيع المنشورة',flowSteps(s.flow),facts([['الإصدار',s.flow.version],['اعتماد الطلبات',yn(s.flow.approval)],['التجهيز والشحن',yn(s.flow.fulfillment)]]),readOnly()),panel('حدود الخصومات والبونص',el('p',{className:'stock-hint'},'تطبق على المندوب وفق محرك التسعير الحالي.'),form([label('أقصى خصم %',pct('rep_discount',s.commercial.rep_discount_bps)),label('أقصى بونص %',pct('rep_bonus',s.commercial.rep_bonus_bps))],'حفظ سياسة الخصم والبونص',f=>refresh('/commercial-policy',{rep_discount_bps:Math.round(Number(f.rep_discount)*100),rep_bonus_bps:Math.round(Number(f.rep_bonus)*100)},'تم حفظ سياسة الخصم والبونص.',true))),panel('اعتماد تحويلات المخزون',form([label('تحويلات الإدارة',select('approval',[['yes','بعد الاعتماد'],['no','مباشر']],s.stock_approval?'yes':'no'))],'حفظ سياسة التحويل',f=>refresh('/stock-transfer-settings',{approval:f.approval==='yes'},'تم حفظ سياسة التحويل.',true))));
    const targets=el('div',{className:'company43-grid'},panel('مستهدف الزيارات الافتراضي',el('p',{className:'stock-hint'},'يسري من الأسبوع الحالي '+s.week+' حتى تغييره. لا يلغي الاستثناءات الفردية.'),form([label('زيارات أسبوعياً',units('target',s.visit_target))],'حفظ مستهدف الشركة',f=>refresh('/field-targets',{week:s.week,rep:null,target:Number(f.target)},'تم حفظ مستهدف الشركة.',true))),panel('سياسة الأداء والحوافز الافتراضية',el('p',{className:'stock-hint'},'الأسبوع الحالي · تقديرات وليست رواتب معتمدة.'),form([label('صافي مبيعات (ج.م)',amount('sales',(policy.sales/100).toFixed(2))),label('تحصيل (ج.م)',amount('collections',(policy.collections/100).toFixed(2))),label('عملاء مكتسبون',units('customers',policy.customers)),label('عمولة التحصيل %',pct('commission',policy.commission_bps)),label('الحافز (ج.م)',amount('bonus',(policy.bonus/100).toFixed(2)))],'حفظ سياسة الشركة',f=>refresh('/field-performance-policy',{week:s.week,rep:null,policy:{sales:cents(f.sales),collections:cents(f.collections),customers:Number(f.customers),commission_bps:Math.round(Number(f.commission)*100),bonus:cents(f.bonus)}},'تم حفظ سياسة الشركة.',true))),panel('مستهدفات المناديب',stockResponsiveTable(['المندوب','الزيارات','السياسة'],s.rep_targets.map(r=>[el('bdi',{},r.email),String(r.target),r.override==null?'افتراضي الشركة':'مخصص']),'مستهدفات الزيارات'),link('فتح مركز إدارة الفريق',actions.performance)));
    const field=el('div',{className:'company43-grid'},panel('سياسة التحقق والتتبع',facts([['موقع الزيارة',s.visit_location_required?'إلزامي':'اختياري'],['نطاق التحقق',s.visit_radius+' متر'],['التتبع',yn(s.tracking.enabled)],['نطاق الدخول',s.tracking.entry_radius+' متر'],['نطاق الخروج',s.tracking.exit_radius+' متر'],['إصدار التتبع',s.tracking.version]]),readOnly(),link('فتح مركز العمل الميداني',actions.field)),panel('المتابعات والإشعارات',facts([['متابعات الزيارات الفائتة التلقائية',yn(s.automatic_followups)]]),readOnly(),link('فتح إعدادات إشعارات الجهاز',actions.notifications)));
    const central=el('div',{className:'company43-grid'},panel('الوحدات والصلاحيات',facts([['المشتريات',yn(s.modules.procurement)],['ذكاء الأعمال',yn(s.modules.analytics)],['إصدار الصلاحيات',s.access_version],['إصدار مساحة العمل',s.workspace_version]]),readOnly()),panel('هوية الشركة والمستندات',facts([['الاسم الظاهر',s.branding.public_name],['اللون',s.branding.accent],['الشعار',s.branding.logo_url?'مخصص':'افتراضي'],['حقول العميل الإلزامية',s.workspace.required_contact.map(k=>({phone:'الهاتف',address:'العنوان'}[k])).join('، ')||'لا يوجد'],['عنوان الفاتورة',s.workspace.invoice_title||'افتراضي'],['عنوان عرض السعر',s.workspace.quote_title||'افتراضي'],['عنوان كشف الحساب',s.workspace.statement_title||'افتراضي']]),readOnly()),panel('تفضيلات المستخدم',el('p',{className:'stock-hint'},'تغيير المظهر والخط من إعدادات الحساب أعلى الشاشة. ترتيب الإجراءات محفوظ على هذا الجهاز ولا يغير الصلاحيات.'),link('فتح مركز الإجراءات',actions.shortcuts)));
    entries.splice(0,0,['operating','سياسات التشغيل',operating]);entries.push(['targets','المستهدفات والحوافز',targets],['field','الميدان والإشعارات',field],['central','التكوين المركزي',central]);
    output.replaceChildren(el('div',{className:'company43-metrics'},stockMetric('المستخدمون',data.members.length),stockMetric('المناديب',s.rep_targets.length),stockMetric('إصدار دورة البيع',s.flow.version),stockMetric('مستهدف الزيارات',s.visit_target,'أسبوعياً')));mount();
  }catch(e){if(section.isConnected)output.replaceChildren(el('p',{className:'error'},errorMessage(e)),link('إعادة المحاولة',load));}}
  queueMicrotask(load);return section;
}

function postgresStagingTransfers(path, data, locations, refresh) {
  const repOnly = data.role === 'rep';
  const canWrite = luxeActionAllowed(data.access_config,'inventory');
  const controls = [];
  if(canWrite && data.role==='owner') controls.push(form([label('تحويلات الإدارة',
      select('approval',[['yes','بعد الاعتماد'],['no','مباشر']],data.stock_transfer_approval?'yes':'no'))],
    'حفظ طريقة الترحيل',fields=>refresh('/stock-transfer-settings',{approval:fields.approval==='yes'},'تم حفظ طريقة الترحيل.',true)));
  if (canWrite && data.return_locations.length && data.products.length) {
    const direction = select('direction',repOnly ? [['return','رد للمخزن']] :
      [['issue','صرف للمندوب'],['return','رد للمخزن']]);
    const rep = select('rep',data.return_locations.map(r=>[r.id,repOnly?'عهدتي':r.email]));
    const expected = input('expected_on','date',{required:false});
    const dateField = label('موعد الاستلام المتوقع',expected);
    direction.onchange=()=>{dateField.hidden=direction.value!=='issue';expected.disabled=dateField.hidden;};
    direction.onchange();
    controls.push(form([label('اتجاه التحويل',direction),label('المندوب',rep),
      label('الصنف',select('product',data.products.map(p=>[p.id,p.name]))),
      label('الكمية بالقطعة',input('qty','number',{min:1,max:1000000000,step:1,value:'1'})),dateField],
      repOnly?'طلب رد للمخزن':'تسجيل تحويل',fields=>refresh('/stock-transfers',{
        direction:fields.direction,rep:fields.rep,product:fields.product,qty:Number(fields.qty),
        ...(fields.direction==='issue' && fields.expected_on?{expected_on:fields.expected_on}:{})
      },'تم تسجيل التحويل.',true)));
  }
  const states={pending:'بانتظار الاعتماد',in_transit:'في الطريق',partial:'متبقي في الطريق',
    posted:'مكتمل',closed:'مغلق',rejected:'مرفوض'};
  const names=new Map(locations);
  const record=item=>{
    const endpoint='/stock-transfers/'+item.id;
    const actions=[];
    if(canWrite && !repOnly && item.direction==='issue' && (item.status==='pending'||item.remaining>0)){
      actions.push(form([label('موعد الاستلام المتوقع',input('expected_on','date',{required:false,value:item.expected_on||''}))],
        'حفظ الموعد',fields=>refresh(endpoint+'/schedule',{expected_on:fields.expected_on||null,revision:item.schedule_revision},'تم حفظ الموعد.',true)));
    }
    if(canWrite && !repOnly && item.status==='pending'){
      actions.push(form([],item.direction==='issue'?'اعتماد وتسجيل الخروج':'اعتماد وترحيل',
        ()=>refresh(endpoint+'/approve',{},'تم اعتماد التحويل.',true)));
      actions.push(form([],'رفض',()=>refresh(endpoint+'/reject',{},'تم رفض التحويل.',true)));
    }
    if(canWrite && item.remaining>0){
      const fields=[label('الكمية',input('qty','number',{min:1,max:item.remaining,step:1,value:String(item.remaining)})),
        label('ملاحظة',input('note','text',{required:!repOnly,maxLength:250}))];
      const action=repOnly?'receive':'recover';
      actions.push(form(fields,repOnly?'تأكيد الاستلام':'استرداد للمخزن',
        values=>refresh(endpoint+'/'+action,{qty:Number(values.qty),note:values.note||''},'تم تسجيل الحركة.',true)));
    }
    if(canWrite && item.remaining>0 && !item.pending_incident){
      actions.push(form([label('الكمية اللي ماوصلتش',input('qty','number',{min:1,max:item.remaining,step:1})),
        label('تفاصيل الفرق',input('reason','text',{maxLength:250}))], 'إرسال البلاغ',fields=>
        refresh(endpoint+'/incidents',{qty:Number(fields.qty),reason:fields.reason},'تم إرسال البلاغ لمراجعة المالك.',true)));
    }
    if(item.has_incidents) actions.push(dispatchIncidents(path,endpoint,canWrite?data.role:'reader',refresh,item.pending_incident,null));
    return [item.id.slice(0,8),item.product_name,names.get(item.rep)||'—',item.direction==='issue'?'صرف':'رد',
      String(item.qty),String(item.received),String(item.remaining),String(item.recovered),String(item.lost),
      item.expected_on||'—',states[item.status],el('div',{className:'toolbar'},actions)];
  };
  const columns=['مرجع التحويل','الصنف','العهدة','الاتجاه','الكمية','استلم','في الطريق','رجع','فقد','الموعد','الحالة','الإجراءات'];
  const schedule=select('schedule',[['all','كل المواعيد'],['late','متأخرة'],['today','اليوم'],['upcoming','قادمة'],['unscheduled','بلا موعد'],['open','مفتوحة']]);
  const state=select('status',[['all','كل الحالات'],...Object.entries(states)]);
  const incident=select('incident',[['all','كل البلاغات'],['pending','بلاغ مفتوح']]);
  const results=el('div');
  let ticket=0;
  async function load(page=1){
    const request=++ticket;
    results.replaceChildren(el('p',{},'جارٍ تحميل سجل التحويلات…'));
    try {
      const query=new URLSearchParams({page:String(page),schedule:schedule.value,status:state.value,incident:incident.value});
      const report=await madarRead(results,'جارٍ تحميل سجل التحويلات…',()=>api(path+'/stock-transfers/history?'+query),()=>request===ticket);
      if(!results.isConnected||request!==ticket)return;
      const labels={late:'متأخرة',today:'اليوم',upcoming:'قادمة',unscheduled:'بلا موعد'};
      const summary=el('div',{className:'report-metrics'},Object.entries(report.summary).map(([key,value])=>
        el('div',{},el('span',{},labels[key]),el('strong',{},String(value.shipments)+' شحنة / '+value.qty+' قطعة'))));
      results.replaceChildren(summary,table(columns,report.items.map(record)));
      if(report.count>report.page_size) results.append(el('div',{className:'toolbar report-pager'},
        el('button',{type:'button',disabled:page===1,onclick:()=>load(page-1)},'السابق'),el('span',{},'صفحة '+page),
        el('button',{type:'button',disabled:page*report.page_size>=report.count,onclick:()=>load(page+1)},'التالي')));
    }catch(error){if(results.isConnected&&request===ticket)results.replaceChildren(el('p',{className:'error'},errorMessage(error)));}
  }
  const history=el('details',{},el('summary',{},'سجل التحويلات الكامل ومواعيد الاستلام'),
    el('div',{className:'toolbar'},label('الموعد',schedule),label('الحالة',state),label('البلاغ',incident)),results);
  history.ontoggle=()=>{if(history.open)load();};
  for(const field of [schedule,state,incident]) field.onchange=()=>load();
  return panel('تحويلات المخزون والعهد',...controls,table(columns,data.stock_transfers.map(record)),history);
}

function postgresStagingCounts(path,data,locations,refresh) {
  const available = locations.filter(([id])=>data.role !== 'rep' || id !== 'main');
  const product = select('product',data.products.map(p=>[p.id,p.name]));
  const location = select('location',available);
  let pending;
  const ledger = inventoryLedgerPanel(path);
  const movementLocations = [['all','إجمالي الشركة'],...available].filter(([id])=>data.role!=='rep'||id!=='all');
  const movementLocation = select('movement_location',movementLocations);
  const movement = el('button',{type:'button',className:'secondary',onclick:()=>{
    const item=data.products.find(p=>p.id===product.value);
    if(item) ledger.open(item,movement,movementLocation.value==='all'?null:movementLocations.find(([id])=>id===movementLocation.value));
  }},'فتح كشف الحركة');
  movementLocation.onchange=()=>ledger.hide();
  const counts = inventoryCountsPanel(path,data.role,refresh,()=>pending?.load(),
    luxeActionAllowed(data.access_config,'inventory'));
  const open = el('button',{type:'button',className:'secondary',onclick:()=>{
    const item=data.products.find(p=>p.id===product.value);
    if(item) counts.open(item,open,location.value==='main'?null:available.find(([id])=>id===location.value));
  }},'فتح سجل الجرد');
  product.onchange=()=>{counts.hide();ledger.hide();};
  location.onchange=()=>counts.hide();
  if(data.role!=='rep') pending=pendingCustodyCounts(path,(item,button)=>{
    counts.open({id:item.product,name:item.product_name},button,[item.stock_rep,item.rep_email]);
  });
  return panel('الجرد وتسوية الفروق',el('div',{className:'toolbar'},label('الصنف',product),
    label('المخزن أو العهدة',location),open),pending?.section||'',counts.section,
    el('div',{className:'toolbar'},label('نطاق الحركة',movementLocation),movement),ledger.section);
}

// Scoped receivable read surface for the intentionally limited staging workspace.
function postgresStagingReceivables(path,openAccount) {
  const search=input('search','search',{required:false,maxLength:120});
  const state=select('status',[['all','كل الأرصدة'],['due','مستحق على العملاء'],['credit','رصيد لصالح العملاء'],['zero','رصيد صفر']]);
  const results=el('div'),summary=el('div',{className:'stock-metrics'}),pager=el('div',{className:'crm-pagination'});
  const notice=el('p',{className:'stock-hint',role:'status'});let sequence=0;
  async function load(page=1){
    const ticket=++sequence;notice.textContent='جارٍ تحميل الأرصدة…';
    try {
      const r=await madarRead(results,'جارٍ تحميل أرصدة العملاء…',()=>api(path+'/receivables?'+new URLSearchParams({status:state.value,search:search.value,page:String(page)})),()=>ticket===sequence);
      if(ticket!==sequence||!results.isConnected)return;
      const metric=(label,value)=>stockMetric(label,formatPiastres(value));
      summary.replaceChildren(metric('مستحق على العملاء',r.summary.due),metric('رصيد لصالح العملاء',r.summary.credit));
      results.replaceChildren(stockResponsiveTable(['العميل','المندوب','الرصيد','متابعة التحصيل'],
        r.items.map(x=>{const button=el('button',{type:'button',className:'secondary',onclick:()=>openAccount(x.id)},x.name);button.dataset.customerId=x.id;
          return [button,x.rep_email||'—',formatPiastres(x.balance),x.next_followup||'—'];}),'أرصدة العملاء'));
      notice.textContent=r.count+' نتيجة';const pages=Math.max(1,Math.ceil(r.count/r.page_size));
      pager.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>load(page-1)},'السابق'),
        el('span',{},page+' / '+pages),el('button',{type:'button',className:'secondary',disabled:page>=pages,onclick:()=>load(page+1)},'التالي'));
    }catch(error){if(ticket===sequence&&results.isConnected)notice.textContent=errorMessage(error);}
  }
  queueMicrotask(()=>load());
  return panel('الأواجل وأرصدة العملاء',form([label('البحث',search),label('الرصيد',state)],'عرض الأرصدة',()=>load()),summary,notice,results,pager);
}

function postgresStagingCatalog(path,data,refresh){
  const content=el('div'),notice=el('p',{className:'stock-hint',role:'status'});
  const editable=data.role==='owner'&&luxeActionAllowed(data.access_config,'inventory');
  queueMicrotask(async()=>{
    try{
      const r=await madarRead(content,'جارٍ تحميل دليل الأصناف…',()=>api(path+'/products'));if(!content.isConnected)return;
      const options=[['','بدون تصنيف'],...r.categories.map(x=>[x.id,x.name])], names=new Map(options);
      const rows=r.products.map(x=>{
        const item={...x,pack_size:x.commercial.pack_size,wholesale_price:x.commercial.wholesale_price,retail_price:x.commercial.retail_price,commercial_revision:x.commercial.revision};
        const actions=editable?productConfigurationForms(item,options,refresh):[];
        return [x.name,names.get(x.category||''),formatPiastres(x.price),String(x.stock),String(x.available),x.active?'نشط':'مؤرشف',
          ...(editable?[el('details',{},el('summary',{},'إعدادات الصنف'),...actions)]:[])];
      });
      content.replaceChildren(...productManagementControls(r,options,refresh,editable),
        stockResponsiveTable(['الصنف','التصنيف','السعر','المخزون','المتاح','الحالة',...(editable?['الإجراء']:[])],rows,'دليل الأصناف'));
    }catch(error){if(content.isConnected)notice.textContent=errorMessage(error);}
  });
  return panel('إدارة الأصناف والأسعار',notice,content);
}

function postgresOpeningBatchPanel(path,data,refresh){
  const rows=el('textarea',{rows:5,placeholder:'معرف العميل\tالرصيد بالجنيه\tرقم المراجعة',maxLength:30000});
  const day=input('effective_on','date',{value:cairoDate.format(new Date()),max:cairoDate.format(new Date())});
  const source=input('source','text',{maxLength:250}),reason=input('reason','text',{maxLength:250});
  const result=el('div'),notice=el('p',{className:'stock-hint',role:'status'});
  let approved=null,version=0;
  const submit=el('button',{type:'button',disabled:true,onclick:async()=>{const payload=approved;submit.disabled=true;if(payload)await refresh('/opening-balances/batch',payload,'تم ترحيل كل الأرصدة دون حذف أي سجل.',true);}},'ترحيل الدفعة المعتمدة');
  function invalidate(){version++;approved=null;submit.disabled=true;result.replaceChildren();notice.textContent='';}
  for(const control of [rows,day,source,reason])control.oninput=invalidate;
  const preview=el('button',{type:'button',className:'secondary',onclick:async()=>{
    invalidate();const v=version;
    try{
      const cells=rows.value.replace(/\r/g,'').split('\n').filter(x=>x.trim()).map(x=>x.split('\t').map(f=>f.trim()));
      if(!cells.length||cells.length>100||cells.some(x=>x.length!==3||!/^[-]?[0-9]{1,11}(\.[0-9]{1,2})?$/.test(x[1])||!/^\d{1,9}$/.test(x[2])))throw new Error('الصق من 1 إلى 100 صفًا: المعرف، الرصيد، رقم المراجعة.');
      const payload={items:cells.map(([customer,value,revision])=>({customer,amount:value.startsWith('-')?-cents(value.slice(1)):cents(value),
        revision:Number(revision),effective_on:day.value,source:source.value,reason:reason.value}))};
      const report=await api(path+'/opening-balances/preview',payload);
      if(v!==version||!result.isConnected)return;
      notice.textContent=report.valid_count+' / '+report.count+' صالح · مدين '+formatPiastres(report.debit_delta)+' · دائن '+formatPiastres(report.credit_delta);
      const valid=report.items.map(x=>[String(x.index+1),x.name,formatPiastres(x.before),formatPiastres(x.after),formatPiastres(x.delta),'صالح']);
      const failed=report.errors.map(x=>[String(x.index+1),'—','—','—','—',errors[x.error]||x.error]);
      result.replaceChildren(stockResponsiveTable(['الصف','العميل','السابق','الجديد','الفرق','التحقق'],[...valid,...failed],'معاينة الأرصدة'));
      if(!report.errors.length){approved=payload;submit.disabled=false;}
    }catch(error){if(v===version)notice.textContent=errorMessage(error);}
  }},'معاينة الدفعة');
  return panel('استيراد أرصدة افتتاحية أو تصحيح جماعي',
    el('p',{},'الصق 3 أعمدة من Excel: معرف العميل، الرصيد (المدين موجب والدائن سالب)، المراجعة الحالية (0 لأول إدخال). يتم رفض الدفعة بالكامل عند أي خطأ.'),
    el('details',{},el('summary',{},'معرفات العملاء'),stockResponsiveTable(['العميل','المعرف'],data.customers.map(c=>[c.name,c.id]),'معرفات العملاء')),
    label('بيانات الدفعة',rows),label('تاريخ الأثر',day),label('المصدر',source),label('السبب',reason),
    el('div',{className:'toolbar'},preview,submit),notice,result);
}

function postgresOpeningBalancePanel(path,customer,data,refresh){
  const section=el('section',{},el('h2',{},'الرصيد الافتتاحي للعميل'));
  const content=el('div'),notice=el('p',{className:'stock-hint',role:'status'});
  const route='/customers/'+customer+'/opening-balance';
  const owner=data.role==='owner'&&luxeActionAllowed(data.access_config,'finance');
  section.append(el('p',{className:'stock-hint'},'الرصيد المدين موجب والدائن سالب. التصحيح يضيف الفرق فقط ولا يحذف قيدًا تاريخيًا.'),notice,content);
  queueMicrotask(async()=>{
    try{
      const v=await api(path+route);if(!section.isConnected)return;
      notice.textContent=v.known?'الرصيد الافتتاحي المعتمد: '+balanceText(v.amount):'لا يوجد رصيد افتتاحي معتمد.';
      const history=stockResponsiveTable(['المراجعة','الرصيد السابق','الرصيد الجديد','تاريخ الأثر','المصدر','السبب'],
        v.items.map(x=>[String(x.revision),formatPiastres(x.previous_amount),formatPiastres(x.amount),x.effective_on,x.source,x.reason]),'سجل الأرصدة الافتتاحية');
      content.replaceChildren(history);
      if(owner){
        const value=input('amount','text',{inputMode:'decimal',pattern:'-?[0-9]{1,11}(\\.[0-9]{1,2})?',dir:'ltr',value:(v.amount/100).toFixed(2)});
        const day=input('effective_on','date',{value:v.effective_on||cairoDate.format(new Date()),min:v.effective_on||undefined,max:cairoDate.format(new Date())});
        const edit=form([label('الرصيد بالجنيه (مدين + / دائن -)',value),label('تاريخ الأثر',day),
          label('مصدر الرصيد الموثوق',input('source','text',{maxLength:250})),label('سبب التسجيل أو التصحيح',input('reason','text',{maxLength:250}))],
          v.known?'ترحيل تصحيح الرصيد':'ترحيل الرصيد الافتتاحي',fields=>{
            const negative=fields.amount.startsWith('-'),minor=cents(negative?fields.amount.slice(1):fields.amount);
            return refresh(route,{...fields,amount:negative?-minor:minor,revision:v.revision},'تم ترحيل الرصيد دون تغيير السجلات السابقة.',true);
          });
        content.append(edit);
      }
    }catch(error){if(section.isConnected)notice.textContent=errorMessage(error);}
  });
  return section;
}

// A single navigation shell for the real isolated PostgreSQL workspace.
const operatingTaskPages=new Map();
const operatingSidebarModes=new Map();
// All existing operational nodes remain mounted, including unsaved form values.
function operatingWorkspace(path, data, parts, quick) {
  const role=data.role, groups=new Map(), buttons=new Map(), panels=new Map(), tasks=new Map();
  const titles={today:role==='rep'?'يومي':'نظرة عامة',sales:'المبيعات والطلبات',customers:'العملاء',field:'الزيارات والمتابعات',inventory:role==='rep'?'عهدة الأصناف':'المخزون',procurement:'المشتريات',finance:'المالية والحسابات',reports:'التقارير',notifications:'الإشعارات',commerce:'التجارة الإلكترونية',settings:'المستخدمون والإعدادات'};
  const plan=role==='rep'?['today','customers','sales','field','inventory','finance','reports','notifications','commerce','procurement','settings']:
    role==='accountant'?['today','finance','customers','sales','inventory','procurement','reports','field','notifications','commerce','settings']:
    ['today','sales','customers','inventory','procurement','finance','reports','field','commerce','notifications','settings'];
  for(const [id,node] of parts){if(!groups.has(id))groups.set(id,[]);groups.get(id).push(node);}
  const keys=plan.filter(id=>groups.has(id));
  const header=el('div',{className:'operating-page-heading'},el('span',{className:'operating-role'},data.restricted?(data.access_config?.read?.includes('warehouse')?'أمين مخزن':'قراءة مقيدة'):roles[role]||role,el('span',{className:'operating-mobile-company'},' · '+data.branding.public_name)));
  const title=el('h1',{tabIndex:-1});header.append(title);
  const dateLabel=el('p',{className:'operating-date'},new Intl.DateTimeFormat('ar-EG',{dateStyle:'full',timeZone:'Africa/Cairo'}).format(new Date()));header.append(dateLabel);
  const toolbar=el('div',{className:'operating-actions'});
  const content=el('div',{className:'operating-pages'});
  const sidebar=el('nav',{className:'operating-sidebar'});sidebar.setAttribute('aria-label','أقسام العمل');
  const sidebarList=el('div',{className:'operating-sidebar-list'});
  const sidebarTasks=new Map();
  const sidebarRole=data.restricted?(data.access_config?.read?.includes('warehouse')?'أمين مخزن':'قراءة مقيدة'):roles[role]||role;
  const menu=el('dialog',{className:'operating-menu'});menu.setAttribute('aria-label','كل أقسام العمل');
  const menuList=el('nav');menuList.setAttribute('aria-label','كل الأقسام');
  const menuSearch=el('input',{type:'search',placeholder:'ابحث عن قسم أو وظيفة',className:'operating-menu-search'});
  menuSearch.setAttribute('aria-label','ابحث عن قسم أو وظيفة');
  const menuEmpty=el('p',{className:'empty',hidden:true},'لا توجد نتائج مطابقة.');
  const menuTaskList=el('nav',{className:'operating-search-tasks',hidden:true});menuTaskList.setAttribute('aria-label','الوظائف المطابقة');
  const menuTaskTitle=el('h3',{className:'operating-search-title',hidden:true},'الوظائف');
  const norm=value=>String(value||'').normalize('NFKC').replace(/[\u064B-\u065F\u0670\u0640]/g,'').replace(/[أإآ]/g,'ا').replace(/ى/g,'ي').trim().toLowerCase();
  function searchDirectory(){
    const q=norm(menuSearch.value);let count=0;
    for(const b of menuList.querySelectorAll('button[data-section]')){b.hidden=!norm(b.textContent).includes(q);if(!b.hidden)count++;}
    for(const group of menuList.querySelectorAll('.operating-directory-group'))group.hidden=![...group.querySelectorAll('button[data-section]')].some(b=>!b.hidden);
    const matches=[];
    if(q)for(const [id,t] of tasks)for(const [index,name] of t.labels.entries()){
      if(!norm(name+' '+titles[id]).includes(q))continue;
      const button=el('button',{type:'button',className:'secondary operating-search-task',onclick:()=>{menu.close();open(id);selectTask(id,index,true);}},uiIcon(navIcons[id]||'layers'),el('span',{},el('strong',{},name),el('small',{},titles[id])),uiIcon('arrow'));
      button.dataset.taskSection=id;matches.push(button);
    }
    menuTaskList.replaceChildren(...matches);
    menuTaskList.hidden=!matches.length;menuTaskTitle.hidden=!matches.length;
    menuEmpty.hidden=count+matches.length>0;
  }
  menuSearch.addEventListener('input',searchDirectory);
  menuSearch.addEventListener('keydown',e=>{if(e.key==='Enter'){const match=menuList.querySelector('button[data-section]:not([hidden])')||menuTaskList.querySelector('button');if(match){e.preventDefault();match.click();}}});
  function openDirectory(focusSearch=true){menuSearch.value='';searchDirectory();if(!menu.open)menu.showModal();if(focusSearch)menuSearch.focus();else menuClose.focus();}
  const taskDialog=el('dialog',{className:'operating-task-menu madar-bottom-sheet'});taskDialog.setAttribute('aria-label','وظائف القسم');
  const taskList=el('nav',{className:'operating-task-list'});taskList.setAttribute('aria-label','اختيار الوظيفة');
  const taskSearch=el('input',{type:'search',className:'operating-menu-search',placeholder:'ابحث عن وظيفة'});taskSearch.setAttribute('aria-label','ابحث عن وظيفة');
  const taskEmpty=el('p',{className:'empty',hidden:true},'لا توجد وظيفة مطابقة.');
  taskSearch.addEventListener('input',()=>{const q=taskSearch.value.trim();let count=0;for(const b of taskList.querySelectorAll('button')){b.hidden=!b.textContent.includes(q);if(!b.hidden)count++;}taskEmpty.hidden=count>0;});
  const sheetGrip=el('div',{className:'madar-sheet-grip'});sheetGrip.setAttribute('aria-hidden','true');
  let gripStart=null;
  sheetGrip.addEventListener('pointerdown',e=>{if(e.pointerType==='touch'){gripStart={id:e.pointerId,y:e.clientY,x:e.clientX};sheetGrip.setPointerCapture(e.pointerId);}});
  sheetGrip.addEventListener('pointercancel',()=>{gripStart=null;});
  sheetGrip.addEventListener('pointerup',e=>{if(gripStart?.id===e.pointerId&&e.clientY-gripStart.y>72&&Math.abs(e.clientX-gripStart.x)<80)taskDialog.close();gripStart=null;});
  taskDialog.append(sheetGrip,el('div',{className:'operating-menu-head'},el('h2',{},'وظائف القسم'),el('button',{type:'button',className:'secondary',onclick:()=>taskDialog.close()},'إغلاق')),taskSearch,taskList,taskEmpty);
  const bottom=el('nav',{className:'operating-bottom'});bottom.setAttribute('aria-label','التنقل السريع');
  const layout=el('div',{className:'operating-shell'});layout.dataset.role=role;
  layout.dataset.sidebar=operatingSidebarModes.get(path)||'expanded';
  let current='';
  const collapse=el('button',{type:'button',className:'operating-sidebar-collapse',onclick:()=>setSidebarMode(layout.dataset.sidebar==='compact'?'expanded':'compact')},uiIcon('menu'));
  const sideSearch=el('button',{type:'button',className:'operating-sidebar-search',onclick:()=>openDirectory()},uiIcon('search'),el('span',{},'بحث عن وظيفة'),el('kbd',{className:'operating-search-key'},'Ctrl K'));
  sideSearch.setAttribute('aria-haspopup','dialog');sideSearch.setAttribute('aria-label','بحث في الأقسام والوظائف');
  function setSidebarMode(mode){
    layout.dataset.sidebar=mode;operatingSidebarModes.set(path,mode);
    collapse.setAttribute('aria-expanded',String(mode!=='compact'));
    collapse.setAttribute('aria-label',mode==='compact'?'توسيع الشريط الجانبي':'طي الشريط الجانبي');
    collapse.title=collapse.getAttribute('aria-label');
    if(mode==='compact')for(const id of sidebarTasks.keys())setSidebarTaskOpen(id,false);
  }
  setSidebarMode(layout.dataset.sidebar);
  const context=el('div',{className:'operating-sidebar-context'},el('div',{className:'operating-sidebar-context-icon'},uiIcon('layers')),el('div',{className:'operating-sidebar-context-text'},el('strong',{},data.branding.public_name),el('small',{},sidebarRole)));
  const sideHead=el('div',{className:'operating-sidebar-head'},context,collapse);
  sidebar.append(sideHead,sideSearch,sidebarList);
  function setSidebarTaskOpen(id,expanded){
    const state=sidebarTasks.get(id);if(!state)return;
    state.list.hidden=!expanded;state.toggle.setAttribute('aria-expanded',String(expanded));
    state.toggle.setAttribute('aria-label',(expanded?'إخفاء وظائف ':'إظهار وظائف ')+titles[id]);
  }
  function link(id,where){
    const btn=el('button',{type:'button',className:'operating-nav-button',onclick:()=>{if(menu.open)menu.close();open(id,true);}},uiIcon(navIcons[id]|| (id==='commerce'?'store':'layers')),el('span',{},titles[id]));
    btn.dataset.section=id;btn.setAttribute('aria-controls','operating-page-'+id);btn.setAttribute('aria-label',titles[id]);btn.title=titles[id];
    if(where===bottom){const short={today:role==='rep'?'يومي':'الرئيسية',sales:'الطلبات',field:'الزيارات',finance:'المالية',customers:'العملاء',reports:'التقارير'};btn.lastElementChild.textContent=short[id]||titles[id];btn.setAttribute('aria-label',titles[id]);}
    if(!buttons.has(id))buttons.set(id,[]);buttons.get(id).push(btn);
    where.append(btn);return btn;
  }
  function addSidebarRoute(id,group){
    const row=el('div',{className:'operating-sidebar-row'});
    link(id,row);group.append(row);
    const t=tasks.get(id);if(!t)return;
    const list=el('div',{className:'operating-sidebar-tasks',id:'operating-sidebar-tasks-'+id,hidden:true});
    const toggle=el('button',{type:'button',className:'operating-sidebar-task-toggle',onclick:()=>{
      if(layout.dataset.sidebar==='compact')setSidebarMode('expanded');
      const opening=list.hidden;
      for(const key of sidebarTasks.keys())setSidebarTaskOpen(key,false);
      setSidebarTaskOpen(id,opening);
    }},uiIcon('arrow'));
    toggle.setAttribute('aria-controls',list.id);row.append(toggle);
    const subButtons=t.labels.map((name,index)=>{
      const button=el('button',{type:'button',className:'operating-sidebar-task',onclick:()=>{open(id);selectTask(id,index,true);}},name);
      button.setAttribute('aria-pressed',String(t.index===index));button.title=name;
      button.dataset.taskIndex=String(index);list.append(button);return button;
    });
    sidebarTasks.set(id,{list,toggle,subButtons});setSidebarTaskOpen(id,false);group.append(list);
  }
  // The exact authorized route set is shared across desktop sidebar, drawer and search.
  const navigationGroups=[
    ['مساحة العمل',role==='accountant'?['today','finance','reports']:['today','reports']],
    [role==='rep'?'العمل الميداني':'العلاقات والمبيعات',role==='rep'?['customers','sales','field']:['sales','customers','commerce']],
    ['التشغيل',['inventory','procurement','field']],
    ['الإدارة',['finance','notifications','settings','commerce']]
  ];
  for(const id of keys){
    const page=el('div',{className:'operating-page',id:'operating-page-'+id});
    page.hidden=true;
    const nodes=groups.get(id);
    // Only split groups whose complete list of tasks can be described using
    // their genuine existing headings. Panels stay mounted to preserve drafts.
    const labels=nodes.map(node=>node.querySelector('h2')?.textContent?.trim());
    if(id!=='today'&&nodes.length>1&&labels.every(Boolean)){
      const selectedLabel=el('strong',{className:'operating-task-current'});
      selectedLabel.setAttribute('aria-live','polite');
      const trigger=el('button',{className:'secondary operating-task-trigger',type:'button',onclick:()=>openTaskDirectory(id)},uiIcon('layers'),'كل الوظائف');
      trigger.setAttribute('aria-haspopup','dialog');
      const tabStrip=el('div',{className:'operating-task-tabs'});tabStrip.setAttribute('aria-label','وظائف مباشرة');
      const tabButtons=labels.map((name,index)=>{
        const b=el('button',{type:'button',className:'secondary operating-task-tab',onclick:()=>selectTask(id,index,true)},name);
        b.dataset.taskIndex=String(index);tabStrip.append(b);return b;
      });
      const saved=operatingTaskPages.get(path+':'+id);
      const initial=role==='accountant'&&id==='customers'?nodes.indexOf(quick.find(a=>a.id==='customer-account')?.node):0;
      const chosen=labels.includes(saved)?labels.indexOf(saved):Math.max(0,initial);
      tasks.set(id,{nodes,labels,index:chosen,selectedLabel,tabStrip,tabButtons});
      page.append(el('nav',{className:'operating-task-bar','ariaLabel':'التنقل داخل القسم'},tabStrip,trigger,selectedLabel));
      selectTask(id,chosen);
    }
    page.append(...nodes);panels.set(id,page);content.append(page);
  }
  const groupedKeys=new Set();
  function addGroup(label,ids){
    const available=ids.filter(id=>keys.includes(id)&&!groupedKeys.has(id));
    if(!available.length)return;
    const group=el('div',{className:'operating-sidebar-group'},el('div',{className:'operating-nav-group'},label));
    const directory=el('div',{className:'operating-directory-group'},el('h3',{className:'operating-nav-group'},label));
    for(const id of available){addSidebarRoute(id,group);link(id,directory);groupedKeys.add(id);}
    sidebarList.append(group);menuList.append(directory);
  }
  for(const [label,ids] of navigationGroups)addGroup(label,ids);
  addGroup('أقسام أخرى',keys.filter(id=>!groupedKeys.has(id)));
  const mobilePlan=role==='rep'?['today','customers','sales','field']:role==='accountant'?['today','finance','customers','reports']:['today','sales','finance','customers'];
  for(const id of mobilePlan.filter(k=>groups.has(k)))link(id,bottom);
  const more=el('button',{type:'button',className:'operating-nav-button',onclick:()=>openDirectory(false)},uiIcon('menu'),el('span',{},'الأقسام'));
  more.setAttribute('aria-haspopup','dialog');bottom.append(more);
  const openMenu=el('button',{type:'button',className:'secondary operating-menu-trigger',onclick:openDirectory},uiIcon('search'),el('span',{},'بحث'),el('kbd',{className:'operating-search-key'},'Ctrl K'));
  openMenu.setAttribute('aria-haspopup','dialog');openMenu.setAttribute('aria-label','بحث في الأقسام والوظائف');
  const menuClose=el('button',{type:'button',className:'secondary operating-directory-close',onclick:()=>menu.close()},'إغلاق');
  const menuContext=el('div',{className:'operating-directory-context'},el('strong',{},data.branding.public_name),el('small',{},sidebarRole));
  menu.append(el('div',{className:'operating-menu-head'},el('div',{},el('h2',{},'مساحة العمل'),menuContext),menuClose),menuSearch,menuList,menuTaskTitle,menuTaskList,menuEmpty);
  layout.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();openDirectory();}});
  function selectTask(id,index,focus=false){
    const t=tasks.get(id);if(!t||!t.nodes[index])return false;
    t.index=index;operatingTaskPages.set(path+':'+id,t.labels[index]);
    t.selectedLabel.textContent=t.labels[index];
    for(const [i,button] of t.tabButtons.entries())button.setAttribute('aria-pressed',String(i===index));
    const side=sidebarTasks.get(id);if(side)for(const [i,button] of side.subButtons.entries())button.setAttribute('aria-pressed',String(i===index));
    for(const [i,node] of t.nodes.entries())node.hidden=i!==index;
    if(layout.isConnected&&current===id)t.nodes[index].luxeActivate?.();
    if(focus&&layout.isConnected){window.scrollTo({top:0,behavior:'instant'});t.tabButtons[index].scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});t.nodes[index].tabIndex=-1;t.nodes[index].focus({preventScroll:true});}
    return true;
  }
  function openTaskDirectory(id){
    const t=tasks.get(id);if(!t)return;
    taskList.replaceChildren(...t.labels.map((name,index)=>{
      const b=el('button',{className:'secondary operating-task-option',type:'button',onclick:()=>{taskDialog.close();selectTask(id,index,true);}},el('span',{},name),uiIcon(index===t.index?'check':'arrow'));
      if(index===t.index)b.setAttribute('aria-current','page');return b;
    }));
    taskSearch.value='';taskSearch.dispatchEvent(new Event('input'));taskDialog.showModal();if(matchMedia('(max-width:740px)').matches)taskDialog.querySelector('.operating-menu-head button').focus({preventScroll:true});else taskSearch.focus();
  }
  function open(id,moveFocus=false){
    if(!groups.has(id))return false;
    const changed=current!==id;current=id;companyPages.set(path,id);
    if(changed)for(const key of sidebarTasks.keys())if(key!==id)setSidebarTaskOpen(key,false);
    title.textContent=titles[id];dateLabel.hidden=id!=='today';layout.dataset.page=id;
    for(const [key,page] of panels){page.hidden=key!==id;for(const b of buttons.get(key))key===id?b.setAttribute('aria-current','page'):b.removeAttribute('aria-current');}
    toolbar.replaceChildren(...quick.filter(a=>(a.page===id||id==='today'&&a.home)&&panels.has(a.page)).map(a=>{
      const b=el('button',{type:'button',className:'secondary operating-action',onclick:()=>openNode(a.node,true)},uiIcon(a.icon),a.label);
      b.dataset.action=a.id;return b;
    }));
    toolbar.hidden=!toolbar.children.length;
    if(mobilePlan.includes(id))more.removeAttribute('aria-current');else more.setAttribute('aria-current','page');
    if(changed){const task=tasks.get(id);if(task){task.nodes[task.index].luxeActivate?.();if(layout.isConnected)task.tabButtons[task.index].scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});}else for(const n of groups.get(id))n.luxeActivate?.();}
    if(moveFocus&&layout.isConnected){title.focus({preventScroll:true});window.scrollTo({top:0,behavior:'instant'});}
    return true;
  }
  function openNode(node,focus=false){
    const match=parts.find(([id,part])=>part===node||part.contains(node));
    if(!match||!open(match[0]))return false;
    const task=tasks.get(match[0]);if(task){const index=task.nodes.indexOf(match[1]);if(index!==-1)selectTask(match[0],index);}
    if(task&&node===match[1])window.scrollTo({top:0,behavior:'instant'});
    else node.scrollIntoView({block:'start',behavior:'instant'});
    if(focus){node.tabIndex=-1;node.focus({preventScroll:true});}
    return true;
  }
  const chrome=el('div',{className:'operating-main'},
    el('div',{className:'operating-page-head'},header,el('div',{className:'operating-page-tools'},openMenu,toolbar)),content);
  layout.dataset.foundation='unity';
  layout.append(sidebar,chrome,bottom,menu,taskDialog);
  const preferred=companyPages.get(path);
  open(groups.has(preferred)?preferred:!data.restricted&&role==='accountant'&&groups.has('finance')?'finance':keys[0]);
  return {layout,open,openNode};
}

function postgresStagingCompany(path, data, refresh, version) {
  document.body.dataset.workspace = 'company';
  let operatingNav=null;
  const goNode=(node,focus=false)=>operatingNav?operatingNav.openNode(node,focus):node.scrollIntoView({block:'start'});
  const canSales = luxeActionAllowed(data.access_config, 'sales');
  const canCollect = luxeActionAllowed(data.access_config, 'collections');
  const locations = [['main','المخزن الرئيسي'],
    ...data.return_locations.map(rep => [rep.id,data.role === 'rep' ? 'عهدتي' : 'عهدة '+rep.email])];
  const labels = {
    waiting:'بانتظار الاعتماد', preparing:'قيد التجهيز', ready:'جاهز للشحن',
    shipped:'تم الشحن', delivered:'تم التسليم', invoiced:'تم إصدار الفاتورة',
    cancelled:'ملغى', mixed:'حالات متعددة'
  };
  const actions = {
    approve:['اعتماد','تم اعتماد الطلب.'], ready:['تم التجهيز','الطلب جاهز للشحن.'],
    ship:['تسجيل الشحن','تم تسجيل شحن الطلب.'], cancel:['إلغاء الطلب','تم إلغاء الطلب.']
  };
  const orders = table(['رقم الطلب','العميل','الإجمالي','الحالة','الإجراءات'], data.order_documents.map(order => [
    String(order.number)+(order.channel==='ONLINE_STORE'?' · ONLINE STORE':''), order.customer_name, money.format(order.total/100), labels[order.state] || order.state,
    el('div',{className:'toolbar'},...(madarPostedOrder(order)?[...(operatingPreview?[madarPostedAccountButton(path,order)]:[]),el('a',{href:path+'/sales-documents/'+order.id+'/print',target:'_blank',rel:'noopener'},'طباعة الفاتورة')]:[]),...order.actions.map(action => {
      if (action === 'deliver') return deliveryForm(order.first_line, refresh, canCollect);
      const [label, message] = actions[action];
      return form([], label, () => refresh('/orders/'+order.first_line+'/'+action, {}, message, true));
    }),...(canSales ? order.returnable.map(line => returnRequestForm(line,line.remaining,refresh)) : []))
  ]));
  const quoteStates = {issued:'ساري', expired:'منتهي', converted:'تم التحويل', void:'ملغى', mixed:'حالات متعددة'};
  const quotes = table(['رقم العرض','العميل','الإجمالي','الحالة','الإجراءات'], data.quote_documents.map(quote => {
    const endpoint = '/quotations/'+quote.lines[0].id;
    const print = el('a',{href:path+'/sales-documents/'+quote.id+'/print',target:'_blank',rel:'noopener'},'طباعة عرض السعر');
    const canConvert = canSales && quote.status === 'issued';
    const canVoid = canSales && ['issued','expired'].includes(quote.status);
    return [String(quote.number), quote.customer_name, money.format(quote.total/100), quoteStates[quote.status],
      el('div',{className:'toolbar'},print,
        ...(canConvert ? [form([label('مصدر البضاعة',select('stock_source',locations))],'تحويل إلى طلب',
          fields => refresh(endpoint+'/convert',fields,'تم تحويل عرض السعر إلى طلب.',true))] : []),
        ...(canVoid ? [form([],'إلغاء العرض',() => refresh(endpoint+'/void',{},'تم إلغاء عرض السعر.',true))] : []))];
  }));
  const customer = select('customer', data.customers.map(item => [item.id,item.name]));
  const report = el('div');
  let request = 0;
  const accountForm = form([label('العميل',customer)], 'عرض كشف الحساب', async ({customer:id}) => {
    const ticket = ++request;
    const endpoint = path+'/customers/'+id;
    const {account,contact,orders} = await madarRead(report,'جارٍ تحميل ملف العميل…',()=>api(endpoint+'/account'),()=>ticket===request&&version===viewVersion&&customer.value===id);
    if (ticket !== request || version !== viewVersion || customer.value !== id) return;
    const controls=customerContactControls({contact,required_contact:data.required_contact,price_tier:data.customers.find(c=>c.id===id)?.price_tier},data.role,id,refresh,k=>luxeActionAllowed(data.access_config,k));
    const recentOrders = table(['الصنف','الكمية','الإجمالي','الحالة'], orders.map(order => [
      order.product,String(order.qty),money.format(order.total/100),
      labels[order.stage || order.status] || order.stage || order.status
    ]));
    const profileHead=el('div',{className:'madar-profile-head'},el('h3',{},account.customer.name),
      el('div',{className:'madar-profile-actions'},
        ...(salesPanel?[el('button',{type:'button',onclick:()=>{if(salesPanel.luxeChooseCustomer(id))goNode(salesPanel,true);else status('أكمل مسودة البيع الحالية أولًا.',true);}},'بيع لهذا العميل')]:[]),
        ...(collectionPanel?[el('button',{type:'button',className:'secondary',onclick:()=>{if(collectionPanel.luxeChooseCustomer(id))goNode(collectionPanel,true);else status('أكمل مسودة التحصيل الحالية أولًا.',true);}},'تحصيل من العميل')]:[])));
    report.replaceChildren(operatingPreview?profileHead:el('h3',{},account.customer.name),controls.details,...controls.contactForm,...controls.pricing,
      ...(data.opening_balances_enabled&&data.role!=='rep'?[postgresOpeningBalancePanel(path,id,data,refresh)]:[]),
      el('details',{},el('summary',{},'آخر طلبات العميل'),recentOrders),customerStatementPanel(endpoint,account),
      ...(canCollect && data.role !== 'rep' && account.balance < 0 ? [customerCashRefundForm(id,refresh)] : []));
    status();
  });
  customer.onchange = () => { request++; report.replaceChildren(); };
  const wallets=data.role!=='rep'?financialWalletsPanel(path,data,refresh):null;
  const crm=data.role==='owner'&&luxeActionAllowed(data.access_config,'customers')?
    customerManagementControls(path,data.role,refresh,data.return_locations.map(r=>({...r,role:'rep'})),data.required_contact||[]):null;
  const fieldPanel=fieldworkPanel(path,data.role,data.customers,refresh,data.return_locations.map(r=>({...r,role:'rep'})),luxeActionAllowed(data.access_config,'field'));
  const followPanel=followupsPanel(path,data.customers,refresh,null,luxeActionAllowed(data.access_config,'field'));
  const inbox=inboxPanel(path,async (target,item)=>{
    if(target==='field'&&item.plan_week){if(operatingNav)goNode(fieldPanel.section);return fieldPanel.openPlan(item.subject,item.plan_week);}
    if(target==='customer'&&item.customer_id){if(operatingNav)goNode(followPanel,true);else followPanel.scrollIntoView({block:'center'});return true;}
    return false;
  },()=>{},data.access_config,{push:false,canOpen:item=>!!item.plan_week||!!item.customer_id});
  const salesPanel=canSales&&data.flow?salesComposer(path,data,locations,refresh,'orders'):null;
  const collectionPanel=canCollect?salesReceiptPanel(data.customers,refresh,path).section:null;
  const orderPanel=panel('أحدث 100 طلب',orders);
  const cashPanel=treasuryPanel(data.treasury,data.role,refresh,luxeActionAllowed(data.access_config,'finance'));
  const openPanel=node=>()=>goNode(node,true);
  const legacyReport=reportPanel(path,data.role);
  const insights=data.access_config.modules.analytics!==false?businessIntelligencePanel(path,data.role,legacyReport,id=>{customer.value=id;accountForm.requestSubmit();goNode(accountForm);}):legacyReport;
  const dayPanel=data.role==='rep'?todayPanel(path,[
    ['المبيعات',openPanel(salesPanel||orderPanel)],['التحصيل',openPanel(collectionPanel||cashPanel)],
    ['الزيارات',openPanel(fieldPanel.section)],['المتابعات',openPanel(followPanel)],
    ['الطلبات',openPanel(orderPanel)],['العهدة',openPanel(cashPanel)],['التقارير',openPanel(insights)]
  ],refresh,canCollect,null,null,{customers:data.customers,canDeliver:canSales,openSales:openPanel(insights),openCollections:openPanel(collectionPanel||cashPanel),openHandover:openPanel(cashPanel)}):null;
  const livePanelBody=el('div',{},operatingPreview?madarSkeleton('جارٍ قراءة بيانات نطاق العمل…',data.role==='rep'?'rows':'cards'):el('p',{},'جارٍ قراءة بيانات نطاق العمل…'));
  const livePanel=operatingPreview?panel('التحديثات التشغيلية',livePanelBody):panel('التحديثات التشغيلية',el('p',{className:'stock-hint'},'قراءة تلقائية للطلبات والمخزون والتنبيهات المصرح بها. لا تستبدل النماذج المفتوحة.'),livePanelBody);
  if(operatingPreview)livePanel.classList.add('operating-overview');
  livePanel.dataset.liveSummary='true';let liveTicket=0;
  // The owner overview is a read projection of the existing reports/live-summary
  // API; monetary values are never inferred from order rows or synthetic UI data.
  function operatingMetric(key,title,value,period,icon,target){
    const available=typeof value==='number'&&Number.isFinite(value);
    const node=el('button',{type:'button',className:'secondary operating-kpi',onclick:()=>goNode(target,true)},
      el('div',{className:'operating-kpi-head'},el('span',{},title),el('span',{className:'operating-kpi-icon'},uiIcon(icon))),
      el('strong',{className:'operating-kpi-value',ariaLabel:available?money.format(value/100):'غير متاح'},available?el('bdi',{className:'operating-kpi-amount'},money.formatToParts(value/100).filter(p=>!['currency','literal'].includes(p.type)).map(p=>p.value).join('')):'—',...(available?[el('span',{className:'operating-kpi-currency'},'ج.م.')]:[])),
      el('small',{},available?period:'لم تتوفر قراءة هذا المؤشر'));
    node.dataset.metric=key;if(available)node.dataset.minor=String(value);return node;
  }
  function projectedOverview(state,report,liveOrders){
    const waiting=state.orders.filter(x=>x.state==='waiting').length;
    const inPreparation=state.orders.filter(x=>x.state==='preparing'||x.state==='ready').length;
    const shipped=state.orders.filter(x=>x.state==='shipped').length;
    const row=(title,count,icon,node)=>{
      const b=el('button',{type:'button',className:'secondary operating-decision',onclick:()=>goNode(node,true)},el('span',{className:'operating-decision-icon'},uiIcon(icon)),el('span',{},title),el('strong',{},String(count)),uiIcon('arrow'));
      b.dataset.hasWork=String(count>0);return b;
    };
    const open=(title,node)=>el('button',{type:'button',className:'secondary operating-view-link',onclick:()=>goNode(node,true)},title,uiIcon('arrow'));
    const fresh=el('p',{className:'operating-fresh'},el('span',{className:'operating-status-dot'}),'آخر قراءة ناجحة: '+new Date().toLocaleTimeString('ar-EG'));
    const stock=table(['الصنف','الكمية','محجوز','متاح'],state.inventory.map(r=>[r.name,String(r.stock),String(r.reserved),String(r.stock-r.reserved)]));
    const reportCards=data.role!=='rep'?el('div',{className:'operating-kpis'},
      operatingMetric('net_sales','صافي المبيعات',report?.net_sales,'اليوم · بعد المرتجعات','chart',insights),
      operatingMetric('receipts','التحصيلات',report?.totals?.receipt?.amount,'اليوم · حركات مرحلة','wallet',collectionPanel||cashPanel),
      operatingMetric('due','مستحقات العملاء',report?.snapshot?.due,'الرصيد الحالي','users',accounts),
      operatingMetric('cash','رصيد الخزينة',report?.snapshot?.cash,'الرصيد الحالي','coins',cashPanel)):null;
    const decisions=el('div',{className:'operating-decision-block'},el('div',{className:'operating-block-head'},el('div',{},el('h3',{},'متابعة العمليات'),el('small',{},'من أحدث '+state.orders.length+' طلب معروض')),open('عرض الطلبات',orderPanel)),
      el('div',{className:'operating-decision-grid'},
      row('بانتظار الاعتماد',waiting,'check',orderPanel),
      row('تجهيز أو جاهز للشحن',inPreparation,'box',orderPanel),
      row('تم الشحن',shipped,'truck',orderPanel),
      row('إشعارات غير مقروءة',state.notifications_unread,'bell',inbox.section)));
    const ordersCard=el('div',{className:'operating-detail-card'},el('div',{className:'operating-block-head'},el('h3',{},'أحدث الطلبات'),open('كل الطلبات',orderPanel)),el('div',{className:'operating-data-window'},liveOrders));
    const stockCard=el('div',{className:'operating-detail-card'},el('div',{className:'operating-block-head'},el('h3',{},data.role==='rep'?'عهدتي من الأصناف':'المخزون الرئيسي')),el('div',{className:'operating-data-window'},stock));
    return [fresh,...(reportCards?[reportCards]:[]),decisions,el('div',{className:'operating-detail-grid'},ordersCard,stockCard)];
  }
  async function updateLivePanel(){
    const ticket=++liveTicket;
    try{
      const today=cairoDate.format(new Date());
      const requests=[api(path+'/live-summary')];
      if(operatingPreview&&data.role!=='rep')requests.push(api(path+'/reports?'+new URLSearchParams({from:today,to:today})));
      const [liveResult,reportResult]=await Promise.allSettled(requests);
      if(ticket!==liveTicket||version!==viewVersion||!livePanelBody.isConnected)return;
      if(liveResult.status!=='fulfilled')throw liveResult.reason;
      const state=liveResult.value;
      const liveOrders=table(['الطلب','العميل','المبلغ','الحالة'],state.orders.map(o=>[String(o.number)+(o.channel==='ONLINE_STORE'?' · ONLINE STORE':''),o.customer_name,money.format(o.total/100),operatingPreview?el('span',{className:'operating-order-state'},labels[o.state]||o.state):labels[o.state]||o.state]));
      liveOrders.querySelectorAll('tbody tr').forEach((row,i)=>{if(state.orders[i]){row.dataset.liveOrder=state.orders[i].id;const badge=row.querySelector('.operating-order-state');if(badge)badge.dataset.status=state.orders[i].state;}});
      if(operatingPreview){
        livePanelBody.replaceChildren(...projectedOverview(state,reportResult?.status==='fulfilled'?reportResult.value:null,liveOrders));
      }else livePanelBody.replaceChildren(el('small',{},'آخر قراءة ناجحة: '+new Date().toLocaleTimeString('ar-EG')),
        stockMetric('إشعارات غير مقروءة',state.notifications_unread),panel('أحدث الطلبات',liveOrders),
        panel(data.role==='rep'?'عهدتي من الأصناف':'المخزون الرئيسي',table(['الصنف','الكمية','المحجوز'],state.inventory.map(r=>[r.name,String(r.stock),String(r.reserved)]))));
    }catch(e){if(ticket===liveTicket&&livePanelBody.isConnected)livePanelBody.replaceChildren(el('p',{className:'error'},'تعذر تحديث القراءة: '+errorMessage(e)));}
  }
  // Build each existing panel once, preserving its original mount order in the
  // diagnostic view; only the explicit operating preview groups those DOM nodes.
  const parts=[];
  const add=(id,...nodes)=>nodes.filter(Boolean).forEach(node=>parts.push([id,node]));
  add('today',livePanel);
  if(data.commerce_pilot_enabled)add('commerce',panel('ONLINE COMMERCE · اختبار',el('p',{},'المتجر التجريبي متصل بقاعدة بيانات هذه الشركة. لا توجد مدفوعات أو شحن فعلي.'),el('a',{href:'/blanca/manage',target:'_blank',rel:'noopener'},'إدارة متجر BLANCA')));
  if(dayPanel)add('today',dayPanel);
  if(salesPanel)add('sales',salesPanel);
  add('sales',orderPanel);
  add('inventory',postgresStagingTransfers(path,data,locations,refresh));
  if(data.products.length)add('inventory',postgresStagingCounts(path,data,locations,refresh));
  if(data.role!=='rep')add('inventory',inventoryValuationPanel(path,data.role,luxeActionAllowed(data.access_config,'inventory')),stockReconciliationPanel(path));
  if(data.role!=='rep'&&data.access_config.modules.procurement)add('procurement',procurementPanel(path,data,refresh));
  add('finance',cashPanel,expensesPanel(data.expenses,data.role,refresh,luxeActionAllowed(data.access_config,'finance')));
  if(data.role!=='rep')add('finance',panel('الحسابات والمحافظ المالية',wallets[0]),
      cashCountsPanel(path,data.role,refresh,luxeActionAllowed(data.access_config,'finance')),
      postingPeriodPanel(path,data.role,refresh,luxeActionAllowed(data.access_config,'finance')),
      chartAccountsPanel(path,data.role,refresh,luxeActionAllowed(data.access_config,'finance')),
      trialBalancePanel(path),reconciliationPanel(path));
  if(['owner','accountant'].includes(data.role))add('inventory',dispatchIncidentReportPanel(path,
      {...data,stock_custody:{...data.stock_custody,reps:data.return_locations}},async ({id,incident})=>{
        const endpoint='/stock-transfers/'+id;
        const detail=await api(path+endpoint+'/incidents/'+incident);
        const dialog=el('dialog',{className:operatingPreview?'madar-bottom-sheet':''},el('button',{type:'button',onclick:()=>dialog.close()},'إغلاق'),
          dispatchIncidents(path,endpoint,luxeActionAllowed(data.access_config,'inventory')?data.role:'reader',async (...args)=>{await refresh(...args);dialog.close();},false,detail));
        dialog.addEventListener('close',()=>dialog.remove());document.body.append(dialog);dialog.showModal();
      }));
  add('sales',returnsPanel(path,data.sales_returns,data.role,locations,refresh,canSales));
  if(canSales)add('sales',salesComposer(path,data,locations,refresh,'quotations'));
  add('sales',panel('أحدث 100 عرض سعر',quotes));
  if(collectionPanel)add('finance',collectionPanel);
  if(data.role!=='rep')add('inventory',postgresStagingCatalog(path,data,refresh));
  if(data.role==='owner')add('settings',panel('حسابات الموظفين',table(['البريد','الدور','الجلسات'],data.members.map(m=>[m.email,roles[m.role]||m.role,
      form([],'إنهاء الجلسات',async()=>{if(!window.confirm('إنهاء الجلسات الحالية للموظف؟ يمكنه تسجيل الدخول مجددًا.'))return;const r=await api(path+'/members/'+m.id+'/revoke-sessions',{confirm:true});status('تم إنهاء الجلسات: '+r.revoked_sessions);})])),form([
      label('البريد',input('email','email',{dir:'ltr'})),label('كلمة المرور',password()),label('الدور',select('role',[['rep','مندوب'],['accountant','محاسب']]))
    ],'إضافة مستخدم',fields=>refresh('/members',fields,'تم إنشاء حساب المستخدم.'))));
  if(crm)add('customers',panel('إدارة العملاء',crm.create,crm.importBox));
  if(data.opening_balances_enabled&&data.role==='owner'&&luxeActionAllowed(data.access_config,'finance'))add('finance',postgresOpeningBatchPanel(path,data,refresh));
  add('field',fieldPanel.section,followPanel);
  add('notifications',inbox.section);
  add('field',performancePanel(path,data.role,data.return_locations.map(r=>({...r,role:'rep'})),refresh,data.role==='owner'&&luxeActionAllowed(data.access_config,'field')));
  add('reports',insights);
  if(data.role!=='rep')add('reports',deliveryOverviewPanel(path),deliveryPerformancePanel(path));
  if(data.role==='owner')add('field',trackingDashboard(path,data.return_locations.map(r=>({...r,role:'rep'})),data.customers));
  add('field',growthPanel(path,data.role,data.return_locations.map(r=>({...r,role:'rep'})),refresh,{canWrite:luxeActionAllowed(data.access_config,'field')}));
  add('finance',postgresStagingReceivables(path,id=>{customer.value=id;accountForm.requestSubmit();goNode(accountForm);}));
  const directory=el('div',{className:'madar-customer-directory'});
  if(operatingPreview&&data.customers.length){
    const search=el('input',{type:'search',placeholder:'ابحث باسم العميل أو الهاتف أو الكود',ariaLabel:'بحث العملاء'});
    const results=el('div',{className:'madar-customer-results'});
    const counter=el('small',{className:'stock-hint','ariaLive':'polite'});
    let limit=12;
    function drawDirectory(){
      const matches=data.customers.filter(c=>orderSearchText([c.name,c.phone,c.code].filter(Boolean).join(' ')).includes(orderSearchText(search.value)));
      counter.textContent='عرض '+Math.min(limit,matches.length)+' من '+matches.length+' عميل';
      results.replaceChildren(...matches.slice(0,limit).map(c=>{
        const btn=el('button',{type:'button',className:'secondary madar-customer-result',onclick:()=>{customer.value=c.id;customer.onchange();accountForm.requestSubmit();drawDirectory();}},el('span',{className:'madar-customer-avatar'},uiIcon('users')),el('span',{},el('strong',{},c.name),...(c.phone?[el('small',{},c.phone)]:[])));
        btn.setAttribute('aria-pressed',String(customer.value===c.id));return btn;
      }),...(matches.length>limit?[el('button',{type:'button',className:'secondary',onclick:()=>{limit+=12;drawDirectory();}},'عرض المزيد')]:[]),
       ...(matches.length?[]:[el('p',{className:'empty'},'لا يوجد عميل مطابق.')]));
    }
    search.oninput=()=>{limit=12;drawDirectory();};
    customer.addEventListener('change',drawDirectory);
    directory.append(search,counter,results);drawDirectory();
  }
  const accounts=panel('كشف حساب العميل',...(operatingPreview&&data.customers.length?[directory]:[]),data.customers.length ? accountForm : el('p',{className:'empty'},'مفيش عملاء متاحين.'),report);
  add('customers',accounts);
  if(operatingPreview){
    const quick=[
      ...(salesPanel?[{id:'new-order',page:'sales',node:salesPanel,label:'طلب بيع جديد',icon:'plus',home:data.role!=='accountant'}]:[]),
      ...(collectionPanel?[{id:'collect',page:'finance',node:collectionPanel,label:'تسجيل تحصيل',icon:'wallet',home:true}]:[]),
      {id:'customer-account',page:'customers',node:accounts,label:'كشف حساب عميل',icon:'statement',home:data.role==='accountant'},
      {id:'orders',page:'sales',node:orderPanel,label:'متابعة الطلبات',icon:'bag',home:data.role==='owner'},
      {id:'field',page:'field',node:fieldPanel.section,label:'الزيارات',icon:'pin',home:data.role==='rep'},
      {id:'cash',page:'finance',node:cashPanel,label:data.role==='rep'?'عهدة التحصيل':'الخزينة',icon:'wallet',home:data.role==='accountant'}
    ];
    // Lead with verified live operational data; the existing daily workspace remains available below it.
    operatingNav=operatingWorkspace(path,data,parts,quick);
    workspace.replaceChildren(operatingNav.layout);
  }else{
    workspace.replaceChildren(el('h1',{},data.branding.public_name),
      el('p',{},'بيئة قبول PostgreSQL معزولة · الطلبات والمخزون والعهدة والتحصيل وكشف الحساب'),
      ...parts.map(([,node])=>node));
  }
  if(wallets)wallets[1]();
  updateLivePanel();
  return ()=>{updateLivePanel();inbox.poll();};
}

async function showCompany(id, eventId, selectedOrder, resumeVisit=false) {
  const version = ++viewVersion;
  window.MadarLive?.setScope(null);
  clearInterval(notificationTimer);
  const firstRead=company!==id;
  if(firstRead)workspace.replaceChildren(operatingPreview?madarSkeleton('جارٍ تحميل مساحة الشركة…','cards'):el('p',{},'جارٍ تحميل مساحة الشركة…'));
  company = id;
  const path = '/companies/' + id;
  let data;
  try { data=await api(path); }
  catch(error) {
    if(version!==viewVersion)return;
    if(error.message!=='company_activation_pending'){
      if(operatingPreview&&firstRead)workspace.replaceChildren(el('div',{className:'madar-load-error'},el('p',{className:'error'},errorMessage(error)),el('button',{type:'button',onclick:()=>{company=null;showCompany(id).catch(e=>status(errorMessage(e),true));}},'إعادة المحاولة')));
      throw error;
    }
    setIdentity(null);
    workspace.replaceChildren(panel('الشركة بانتظار التفعيل',el('p',{},'تم إنشاء حساب الشركة. العمليات غير متاحة حتى اعتماد ربط قاعدة البيانات في بيئة الاختبار.'),el('button',{type:'button',onclick:()=>showCompany(id).catch(e=>status(errorMessage(e),true))},'إعادة التحقق')));
    return;
  }
  if (version !== viewVersion) return;
  setIdentity(data.branding);
  const liveScope = (onChange) => window.MadarLive?.setScope({company:id,account:user.email,role:data.role,access:data.access_config,baseline:data.live_revisions,onChange,
    refresh:()=>{if(company===id&&version===viewVersion&&window.confirm('تحديث مساحة العمل؟ سيتم فقدان أي إدخال غير محفوظ.'))showCompany(id).catch(e=>status(errorMessage(e),true));},
    invalidate:()=>{if(company!==id||version!==viewVersion)return;viewVersion++;clearInterval(notificationTimer);company=null; user=null;clearCompanyCaches();workspace.replaceChildren(el('p',{},'تغيرت صلاحيات الجلسة. جارٍ إعادة التحقق…'));start().catch(e=>status(errorMessage(e),true));}});
  if(data.restricted){restrictedCompany(path,data);liveScope();return;}
  const postgresStaging = data.mode === 'postgres_staging';
  const refresh = async (suffix, body, message, retryable = false, intent = body) => {
    const pendingKey = retryable ? JSON.stringify([user.email, path + suffix, intent]) : null;
    await api(path + suffix, body, retryable, intent);
    if (company === id) {
      const reopen=!postgresStaging&&luxePreview?ordersPanel.luxeOrderId?.():null;
      const resume=!!(!postgresStaging&&luxePreview&&visitUI?.recordOperation(suffix,body));
      if(resume){selectedCustomers.delete(path);customerViews.delete(path);}
      await showCompany(id,undefined,reopen,resume);
      status(message);
    }
    if (pendingKey) sessionStorage.removeItem(pendingKey);
  };
  if (postgresStaging) {
    const update=postgresStagingCompany(path,data,refresh,version);
    liveScope(update);
    return;
  }
  const blocks = [];
  if (data.role === 'owner') {
    const reps = data.members.filter(member => member.role === 'rep').map(member => [member.id,member.email]);
    blocks.push(panel('إضافة مستخدم', form([
      label('البريد', input('email','email',{dir:'ltr'})),
      label('كلمة المرور', password()),
      label('الدور', select('role', [['rep','مندوب'],['accountant','محاسب']]))
    ], 'إضافة', fields => refresh('/members', fields, 'تم إنشاء حساب المستخدم.'))));

  }
  const repView = data.role === 'rep';
  const locations = [['main','المخزن الرئيسي'],...data.stock_custody.reps.map(rep =>
    [rep.id,repView ? 'عهدتي' : 'عهدة '+rep.email])];
  const locationNames = new Map(locations);
  const custody = stockCustodyPanel(path,data,locations,refresh);
  const activeProducts = data.products.filter(item => item.active);
  const newOrder = salesComposer(path,data,locations,refresh,'orders');
  const salesReceipt = salesReceiptPanel(data.customers,refresh,path);
  const committed = new Map();
  for (const record of data.sales_returns) {
    if (record.status !== 'rejected') {
      committed.set(record.order_id, (committed.get(record.order_id) || 0) + record.qty);
    }
  }
  const canSalesWrite=!luxePreview||luxeActionAllowed(data.access_config,'sales');
  const ordersPanel = orderSearchPanel(path,unifiedRows(data.orders,data.sales_documents,'orders'),(order,date) => {
    const endpoint = '/orders/' + order.id;
    const actions = [orderHistoryDetails(path + endpoint),...(luxePreview&&order.group?[luxeSavedInvoice(path,order.group)]:[])];
    if (canSalesWrite && !repView && openDelivery(order)) {
      actions.push(el('details',{},el('summary',{},'تعديل ميعاد التسليم'),
        form([deliveryDateField(order.expected_delivery_on || '')],'حفظ الميعاد',fields =>
          refresh(endpoint+'/delivery-schedule',{
            expected_delivery_on:fields.expected_delivery_on || null,revision:order.delivery_schedule_revision
          },'تم حفظ ميعاد التسليم.',true))));
    }
    const step = (path, title, message) => form([], title, () => refresh(endpoint + '/' + path, {}, message, true));
    if (canSalesWrite && order.status === 'waiting' && !order.stage && data.role !== 'rep') {
      actions.push(step('approve', 'اعتماد', 'تم اعتماد الطلب.'));
    }
    if (canSalesWrite && order.stage === 'preparing' && data.role === 'owner') {
      actions.push(step('ready', 'تم التجهيز', 'الطلب جاهز للشحن.'));
    }
    if (canSalesWrite && order.stage === 'ready' && data.role === 'owner') {
      actions.push(step('ship', 'تسجيل الشحن', 'تم تسجيل شحن الطلب.'));
    }
    if (canSalesWrite && order.stage === 'shipped' && data.role !== 'accountant') {
      actions.push(deliveryForm(order.id,refresh,data.access_config?.write==null||data.access_config.write.includes('collections')));
    }
    if (canSalesWrite && data.role === 'owner' && order.status === 'waiting' && [null,'preparing','ready'].includes(order.stage)) {
      actions.push(step('cancel', 'إلغاء الطلب', 'تم إلغاء الطلب وتحرير أي مخزون محجوز.'));
    }
    if (order.delivery_recipient || order.delivery_note) {
      const details = el('dl',{className:'customer-contact'});
      if (order.delivery_recipient) details.append(el('dt',{},'اسم المستلم'),el('dd',{},order.delivery_recipient));
      if (order.delivery_note) details.append(el('dt',{},'ملاحظة التسليم'),el('dd',{},order.delivery_note));
      actions.push(el('details',{},el('summary',{},'تفاصيل التسليم'),details));
    }
    if (order.status === 'invoiced') actions.push(
      ...(luxePreview&&!luxeActionAllowed(data.access_config,'collections')?[]:[el('button',{type:'button',className:'secondary',onclick:() => {if(luxePreview)openReceipt(order.customer_id);else salesReceipt.open(order.customer_id);}},'تحصيل للعميل')]),
      order.group?documentLink(path,'sales-documents',order.group.id,'طباعة الفاتورة الموحدة'):documentLink(path,'orders',order.id,'طباعة الفاتورة'),
      documentLink(path,'orders',order.id,'فاتورة مع تحصيل اليوم','print-with-receipts')
    );
    for(const line of (order.children||[order])){
      const remaining=line.qty-(committed.get(line.id)||0);
      if(canSalesWrite&&line.status==='invoiced'&&remaining>0)actions.push(returnRequestForm(line,remaining,refresh));
    }
    const action = el('div', {className:'toolbar'}, actions);
    const state = order.status === 'invoiced' && order.stage === 'delivered'
      ? 'تم التسليم · '+states.invoiced : (states[order.stage] || states[order.status]);
    return [el('bdi', {title:order.group?.id||order.id}, order.group?'M-'+order.group.number:order.id.slice(0,8)),date ? el('bdi',{},date) : '—',
      order.expected_delivery_on ? el('bdi',{},order.expected_delivery_on) : '—',
      order.customer,order.product,locationNames.get(order.stock_source) || '—',String(order.qty),money.format(order.total / 100),
      el('span', {className:'badge'},state),String(order.version),action];
  });
  const quotes = quotationsPanel(path,data,locations,refresh);
  const operationPopup=luxePreview?luxeOperationPopup():null;
  const customerPicker=luxePreview?luxeOperationCustomerPicker(data.customers):null;
  const returnable=cid=>data.orders.some(o=>o.customer_id===cid&&o.status==='invoiced'&&o.qty>(committed.get(o.id)||0));
  const openSale=(section,customerId,lockCustomer=false)=>{
    if(operationPopup){const composer=section.matches('.sales-composer')?section:section.querySelector('.sales-composer');return operationPopup.open(composer,section===quotes?'بيان سعر':'طلب بيع',customerId,{lockCustomer});}
    navigation.open('sales',section);const picker=section.querySelector('select[name=customer]');if(picker&&customerId){picker.value=customerId;picker.dispatchEvent(new Event('change'));}
  };
  const openReceipt=(cid,lockCustomer=false)=>operationPopup?operationPopup.open(salesReceipt.section,'تحصيل على حساب العميل',cid,{lockCustomer}):(navigation.open('sales',salesReceipt.section),cid&&salesReceipt.open(cid));
  const accounts = accountsPanel(path,data.customers,data.role,data.treasury.cash,refresh,{
    documents:cid=>(data.sales_documents||[]).filter(d=>d.customer===cid),navigate:id=>navigation.open(id),popup:(section,title,options)=>operationPopup?.open(section,title,undefined,options),receipt:openReceipt,openOrder:orderId=>{navigation.open('sales',ordersPanel);ordersPanel.luxeOpenOrder(orderId);},returnOrders:cid=>data.orders.filter(o=>o.customer_id===cid&&o.status==='invoiced').map(o=>({...o,remaining:o.qty-(committed.get(o.id)||0)})).filter(o=>o.remaining>0),order:activeProducts.length?customerId=>openSale(newOrder,customerId):null,quote:activeProducts.length?customerId=>openSale(quotes,customerId):null,visit:luxePreview&&repView?customerId=>visitUI.open(customerId):null},data.access_config);
  const visitUI=luxePreview&&repView?luxeVisitWorkspace(path,data,{openSale:cid=>openSale(newOrder,cid,true),openCollection:cid=>openReceipt(cid,true),openFollowup:cid=>accounts.open(cid,'tasks',undefined,true),onNavigate:target=>target==='cash'?navigation.open('finance',cash):navigation.open(target),onSaved:async()=>{await showCompany(id);status('تم تسجيل الزيارة.');}}):null;
  const canAction=k=>luxeActionAllowed(data.access_config,k);
  const direct={order:canAction('sales')&&activeProducts.length?cid=>openSale(newOrder,cid):null,receipt:canAction('collections')?openReceipt:null,visit:canAction('field')&&visitUI?cid=>visitUI.open(cid):null,quote:canAction('sales')&&activeProducts.length?cid=>openSale(quotes,cid):null,followup:canAction('field')?(cid,task)=>accounts.open(cid,'tasks',task,false,'followup'):null,canReturn:cid=>canAction('sales')&&returnable(cid),returnOrder:cid=>accounts.open(cid,'returns',undefined,false,'return'),edit:data.role!=='rep'&&canAction('customers'),openOrder:canAction('sales')?id=>{navigation.open('sales',ordersPanel);ordersPanel.luxeOpenOrder(id);}:null};
  function followupCard(item){
    const raw=data.customers.find(c=>c.id===item.customer)||{};
    const context=luxeCustomerContext({id:item.customer,name:item.customer_name,phone:raw.phone,address:raw.address,rep:data.members.find(m=>m.id===raw.rep)?.email,followup:item});
    context.taskMode=true;
    const card=el('article',{className:'luxe-followup-card'},luxeCustomerContextCard(context,{open:()=>accounts.open(item.customer),compact:true}));
    const ds=[{id:'customer.followups',title:'تسجيل النتيجة',icon:'check',allowed:canAction('field'),run:()=>accounts.open(item.customer,'tasks',item.id)},{id:'customer.order',title:'بيع',icon:'bag',allowed:!!direct.order,run:()=>direct.order(item.customer)},{id:'customer.collection',title:'تحصيل',icon:'wallet',allowed:!!direct.receipt,run:()=>direct.receipt(item.customer)},{id:'customer.visit',title:'زيارة',icon:'pin',allowed:!!direct.visit,run:()=>direct.visit(item.customer)},{id:'customer.statement',title:'كشف حساب',icon:'statement',run:()=>accounts.open(item.customer,'statement')}];
    card.append(luxeDynamicCustomerActions(path,'customer:'+data.role,context,ds));
    // Fetch only on demand/visibility. The profile endpoint is scoped by server role.
    const load=el('button',{type:'button',className:'secondary luxe-context-load',onclick:async()=>{load.disabled=true;try{const p=await api(path+'/customers/'+item.customer+'/profile');if(!card.isConnected)return;const latest=[...p.account.entries.map(e=>e.posted_at),...p.visits.map(v=>v.visit_date)].filter(Boolean).sort().at(-1);Object.assign(context,{phone:p.contact.phone,address:p.contact.address,rep:p.contact.rep_email,team:p.contact.team,balance:p.account.balance,last:latest?.slice(0,16)});card.replaceChildren(luxeCustomerContextCard(context,{open:()=>accounts.open(item.customer),compact:true}),luxeDynamicCustomerActions(path,'customer:'+data.role,context,ds));}catch(e){load.disabled=false;status(errorMessage(e),true);}}},'عرض رصيد العميل وآخر تعامل');card.append(load);return card;
  }
  const directory=receivablesPanel(path,data.role,accounts,refresh,data.members,data.workspace_config,data.access_config,direct);
  const field = fieldworkPanel(path,data.role,data.customers,refresh,data.members);
  const followup = followupsPanel(path,data.customers,refresh,followupCard);
  const cash = treasuryPanel(data.treasury,data.role,refresh,canAction('finance'));
  const expense = expensesPanel(data.expenses,data.role,refresh,canAction('finance'));
  const finance = financeWorkspace(path,data,refresh,accounts,(...args)=>navigation.open(...args),{cash,expense,receipt:salesReceipt.section,openReceipt:()=>openReceipt(),openPopup:(node,title)=>operationPopup?.open(node,title),admin:data.role==='rep'?[]:[['counts','جرد الخزينة',cashCountsPanel(path,data.role,refresh,canAction('finance'))],['chart','دليل الحسابات',chartAccountsPanel(path,data.role,refresh,canAction('finance'))],['period','الإقفال المالي',postingPeriodPanel(path,data.role,refresh,canAction('finance'))]]});
  async function openStockTransfer(target) {
    navigation.open('inventory',custody.section);
    await custody.openTransfer(target);
  }
  const reports = [reportPanel(path,data.role),itemMovementPanel(path,data.teams.items)];
  if (data.role !== 'rep') reports.splice(1,0,deliveryPerformancePanel(path),dispatchIncidentReportPanel(path,data,openStockTransfer),
    salesMarginPanel(path),trialBalancePanel(path),reconciliationPanel(path),stockReconciliationPanel(path));
  const returns = returnsPanel(path,data.sales_returns,data.role,locations,refresh,canSalesWrite);
  const salesCenter=luxePreview?luxeSalesCenter(path,data,{
    newOrder:()=>openSale(newOrder),newQuote:()=>openSale(quotes),receipt:()=>openReceipt(),
    order:oid=>{navigation.open('sales',ordersPanel);ordersPanel.luxeOpenOrder(oid);},
    quote:qid=>{const row=quotes.luxeQuoteRow(qid);if(row){row.querySelector('details').open=true;operationPopup.open(row,'تفاصيل عرض السعر');}else status('عرض السعر غير موجود في القائمة الحالية.',true);},
    return:rid=>{navigation.open('sales',returns);focusNoticeRow(returns,rid);}
  }):null;
  const destinations = {orders:['sales',ordersPanel],returns:['sales',returns],field:['field',field.section],
    cash:['finance',cash],expense:['finance',expense]};
  const inbox = inboxPanel(path, async (key,item) => {
    if (key === 'stock-transfer') {
      await openStockTransfer({id:item.transfer,incident:item.incident});
    } else if(key==='customer') {
      if(!data.customers.some(c=>c.id===item.customer_id)){status('ملف العميل غير متاح. حدّث مساحة الشركة.',true);return false;}
      navigation.open('customers');accounts.open(item.customer_id,'tasks');
    } else if(luxePreview&&key==='orders') {
      navigation.open('sales',ordersPanel);return ordersPanel.luxeOpenOrder(item.subject);
    } else if(luxePreview&&key==='field'&&item.plan_week) {
      navigation.open('field',field.section);return await field.openPlan(item.subject,item.plan_week);
    } else if(luxePreview&&['returns','cash','expense'].includes(key)) {
      const [page,target]=destinations[key];navigation.open(page,target);return focusNoticeRow(target,item.subject);
    } else {
      navigation.open(...destinations[key]);
    }
  }, count => navigation.setUnread(count),data.access_config);
  const performanceWorkspace=luxePreview?luxePerformanceWorkspace(path,data,refresh):performancePanel(path,data.role,data.members,refresh);
  const trackingWorkspace=data.role==='owner'?trackingDashboard(path,data.members,data.customers):null;
  const fieldCenter=luxePreview?luxeFieldCenter(path,data,refresh,{customer:cid=>accounts.open(cid),plan:async week=>{field.section.fieldActivate();await field.openWeek(week);},gps:()=>trackingWorkspace?.fieldActivate()}):null;
  const groups = [
    ['reports','التقارير',data.access_config?.modules.analytics===false?reports:[businessIntelligencePanel(path,data.role,reports,cid=>accounts.open(cid))]],
    ['customers','العملاء',[directory]],
    ['sales','المبيعات',[...(salesCenter?[salesCenter]:[]),newOrder,salesReceipt.section,quotes,
      ordersPanel,...(repView ? [] : [deliveryOverviewPanel(path)]),returns]],
    ['field','الزيارات والمتابعات',[fieldWorkspace(path,field,followup,trackingWorkspace,growthPanel(path,data.role,data.members,refresh,{canWrite:canAction('field'),quote:direct.quote,order:direct.order}),performanceWorkspace,fieldCenter)]],
    ['finance','الحسابات والأواجل',[finance]],
    ['notifications','الإشعارات',[inbox.section]]
  ];
  if(luxePreview){
    const openOrder=orderId=>{navigation.open('sales',ordersPanel);ordersPanel.luxeOpenOrder(orderId);};
    const openCustomer=cid=>accounts.open(cid);
    groups.push(['attention','مركز المتابعات',[luxeTaskCenter(path,data.role,refresh,{popup:operationPopup,openOrder,openCustomer,openReceipt,openVisit:visitUI?cid=>visitUI.open(cid):null,history:()=>navigation.open('field',followup),notifications:()=>navigation.open('notifications')})]]);
  }
  const productWorkspace=data.role!=='rep'?inventoryPanel(path,data,refresh):null;
  const supplierWorkspace=data.role!=='rep'&&data.access_config?.modules.procurement!==false?procurementPanel(path,data,refresh,operationPopup):null;
  const fulfillmentWorkspace=!repView?inventoryFulfillmentPanel(path,data,locations,refresh):null;
  const valuationWorkspace=!repView?inventoryValuationPanel(path,data.role,luxeActionAllowed(data.access_config,'inventory')):null;
  const inventoryCenter=luxePreview?luxeInventoryCenter(path,data,custody,productWorkspace,fulfillmentWorkspace,valuationWorkspace,operationPopup):null;
  if (data.role !== 'rep') {
    groups.push(['inventory','المخزون',[...(inventoryCenter?[inventoryCenter]:[]),custody.section,fulfillmentWorkspace,productWorkspace,valuationWorkspace]]);
    if(supplierWorkspace) groups.push(['procurement','الموردون والاستلام',[supplierWorkspace]]);
    const teamsSettings=teamsPanel(data.teams,data.members,data.role,refresh);
    const companyControl=luxePreview?luxeCompanyControl(path,data,refresh,teamsSettings,blocks,{performance:()=>navigation.open('field',performanceWorkspace),field:()=>navigation.open('field',fieldCenter),notifications:()=>navigation.open('notifications'),shortcuts:()=>{const b=document.querySelector('.luxe-global-action');if(b)b.click();else status('استخدم إجراء جديد في شريط الأدوات.');}}):null;
    groups.push(['settings','إدارة الشركة',companyControl?[companyControl]:[teamsSettings,...(blocks.length ? [el('div',{className:'grid'},blocks)] : [])]]);
  } else {
    groups.push(['inventory','عهدة الأصناف',[...(inventoryCenter?[inventoryCenter]:[]),custody.section]]);
    const shortcuts = [
      ['طلب جديد', () => openSale(newOrder)],
      ['تسجيل تحصيل', () => openReceipt()],
      ['زيارة اليوم', async () => {
        navigation.open('field',field.section);
        try { await field.openToday(); }
        catch (error) { status(errorMessage(error),true); }
      }],
      ['المتابعات', () => navigation.open('field',followup)],
      ['عهدة الأصناف', () => navigation.open('inventory',custody.section)],
      ['تسليم عهدة', () => navigation.open('finance',cash)],
      ['تسجيل مصروف', () => navigation.open('finance',expense)]
    ];
    groups.unshift(['today','يومي',[todayPanel(path,shortcuts,refresh,data.access_config?.write==null||data.access_config.write.includes('collections'),visitUI,followupCard,{customers:data.customers,openSales:date=>navigation.open('reports',null,{from:date,to:date,dimension:'day'}),openCollections:date=>navigation.open('reports',null,{from:date,to:date,dimension:'day',kind:'receipt'}),openHandover:canAction('finance')?()=>{if(!operationPopup)return navigation.open('finance',cash);const hidden=cash.hidden;cash.hidden=false;if(!operationPopup.open(cash,'تسليم العهدة',undefined,{onDismiss:()=>{cash.hidden=hidden;}}))cash.hidden=hidden;}:null,popup:(section,title,options)=>operationPopup?.open(section,title,undefined,options)})]]);
  }
  if (!repView) {
    const daily=managementToday(path,data,(...args)=>navigation.open(...args),[
      ['طلب جديد','bag',()=>openSale(newOrder)],['تحصيل','wallet',()=>openReceipt()],
      ['العملاء','users',()=>navigation.open('customers',directory)],['المتابعات','clock',()=>navigation.open('field',followup)]
    ]);
    const overview=luxePreview&&data.access_config?.modules.analytics!==false;
    const fieldNode=()=>groups.find(g=>g[0]==='field')[2][0];
    const openField=label=>{navigation.open('field');const tab=Array.from(fieldNode().querySelectorAll('.field-tabs button')).find(b=>b.textContent===label);tab?.click();};
    const openOrders=()=>{navigation.open('sales',ordersPanel);const filter=ordersPanel.querySelector('select[name=order_status]');if(filter){for(const name of ['order_search','order_delivery','order_from','order_to']){const control=ordersPanel.querySelector('[name='+name+']');if(control)control.value='';}filter.value='active';filter.dispatchEvent(new Event('change'));}};
    groups.unshift(['today',overview?'نظرة عامة':'مركز التشغيل',overview?[
      luxeExecutive(path,data,(...args)=>navigation.open(...args),{performance:()=>openField('الأداء والمستهدفات'),visits:()=>openField('الزيارات والخطط'),growth:()=>openField('اكتساب العملاء'),orders:openOrders}),
      el('details',{className:'operational-daily-details'},el('summary',{},'تفاصيل اليوم والإجراءات السريعة'),daily)
    ]:[daily]]);
  }
  const available=(group,condition=true)=>!!condition&&luxeActionAllowed(data.access_config,group);
  const actionEntries=[
    {id:'customer.order',title:'طلب بيع جديد',icon:'bag',hint:'المبيعات · اختيار العميل والصنف',allowed:available('sales',data.customers.length&&activeProducts.length),run:()=>openSale(newOrder)},
    {id:'customer.collection',title:'تسجيل تحصيل',icon:'wallet',hint:'حساب العميل · اختيار العميل والمبلغ',allowed:available('collections',data.customers.length),run:()=>openReceipt()},
    {id:'customer.quote',title:'عرض سعر جديد',icon:'bag',hint:'المبيعات · اختيار العميل والأصناف',allowed:available('sales',data.customers.length&&activeProducts.length),run:()=>openSale(quotes)},
    {id:'customer.return',title:'مرتجع عميل',icon:'return',branch:'returns',hint:'اختيار العميل ثم الفاتورة والكمية المتاحة',allowed:available('sales',luxePreview&&data.customers.some(c=>returnable(c.id))),run:()=>customerPicker.open('مرتجع عميل',cid=>accounts.open(cid,'returns',undefined,false,'return'),c=>returnable(c.id))},
    {id:'customer.followup-new',title:'تسجيل متابعة',icon:'clock',branch:'followup',hint:'اختيار العميل ثم تسجيل متابعة أو نتيجة',allowed:available('field',luxePreview&&data.customers.length),run:()=>customerPicker.open('تسجيل متابعة',cid=>accounts.open(cid,'tasks',undefined,false,'followup'))},
    {id:'customer.followups',title:'المتابعات',icon:'clock',hint:'العملاء · قائمة المتابعات',allowed:available('field'),run:()=>navigation.open('field',followup)},
    {id:'customer.visit-now',title:'زيارة عميل',icon:'pin',branch:'visit',hint:'اختيار العميل وفتح جلسة الزيارة',allowed:available('field',!!visitUI&&data.customers.length),run:()=>customerPicker.open('زيارة عميل',cid=>visitUI.open(cid))},
    {id:'customer.visit',title:'زيارة اليوم',icon:'pin',hint:'الميدان · الخطة اليومية',allowed:available('field',repView),run:async()=>{navigation.open('field',field.section);try{await field.openToday();}catch(e){status(errorMessage(e),true);}}},
    {id:'finance.expense',title:'تسجيل مصروف',icon:'wallet',hint:'المالية · التصنيف والمبلغ',allowed:available('finance',data.expenses.categories.length),run:()=>navigation.open('finance',expense)},
    {id:'finance.handover',title:'تسليم عهدة',icon:'wallet',hint:'المالية · عهدة التحصيل',allowed:available('finance',repView&&data.treasury.balances.some(b=>b.custody>b.pending)),run:()=>navigation.open('finance',cash)},
    {id:'decision.approvals',title:'مراجعة الموافقات',icon:'check',hint:'الطلبات والمرتجعات والعهد والمصروفات',allowed:!repView&&['sales','finance'].some(k=>available(k)),run:()=>navigation.open('approvals')},
    {id:'inventory.directory',title:'مراجعة الأصناف والمخزون',icon:'box',hint:'المخزون · ملف الصنف أو العهدة',allowed:true,run:()=>navigation.open('inventory')},
    {id:'procurement.center',title:'مركز المشتريات',icon:'truck',hint:'التوريد والاستلام وحسابات الموردين',allowed:!!supplierWorkspace&&luxePreview,run:()=>navigation.open('procurement')},
    {id:'procurement.directory',title:'الموردون وأوامر الشراء',icon:'truck',hint:'المشتريات · اختيار المورد أو الطلب',allowed:!!supplierWorkspace,run:()=>navigation.open('procurement')}
  ];
  const navigation = companyNavigation(path,groups,data.branding,data.role,data.workspace_config,{customers:data.customers,openCustomer:accounts.open,products:data.products,openProduct:productWorkspace?.openProduct,supplierWorkspace:luxePreview?supplierWorkspace:null,employees:data.members,fieldCenter,performanceWorkspace,openEmployee:luxePreview?performanceWorkspace.openRep:null,actions:actionEntries});
  if(luxePreview)navigation.layout.append(accounts.section);
  if(visitUI)navigation.layout.append(visitUI.dialog);
  if(operationPopup)navigation.layout.append(operationPopup.dialog);
  if(customerPicker)navigation.layout.append(customerPicker.dialog);
  document.body.dataset.workspace='company';
  notificationTimer = setInterval(inbox.poll,45000);
  if(data.access_config?.profile){navigation.content.prepend(el('p',{className:'access-banner'},'الدور المخصص: '+data.access_config.profile+' · '+(data.access_config.write.length?data.access_config.write.map(k=>accessGroupTitles[k]).join('، '):'قراءة فقط')));}
  workspace.replaceChildren(navigation.layout);
  liveScope(()=>inbox.poll());
  if(resumeVisit&&visitUI?.get()){navigation.open('today');visitUI.open();}
  if(luxePreview&&selectedOrder&&!resumeVisit){navigation.open('sales',ordersPanel);ordersPanel.luxeOpenOrder(selectedOrder);}
  if (eventId) await inbox.openEvent(eventId);
}

function applyAppearance(settings) {
  const root = document.documentElement;
  if (!settings) {
    delete root.dataset.theme;
    delete root.dataset.font;
    delete root.dataset.madarPalette;
    return;
  }
  if(operatingPreview)unitySetAppearance(user?.email,settings);
  else root.dataset.theme = settings.mode === 'dark' ? settings.dark_theme : settings.light_theme;
  root.dataset.font = settings.font_size;
}

function appearanceControls(activeUser) {
  const element = el('div',{className:'appearance-controls'});
  let saving = false;

  async function save(data) {
    if (saving) return;
    saving = true;
    try {
      const settings = await api('/me/appearance',data);
      if (user !== activeUser) return;
      activeUser.appearance = settings;
      applyAppearance(settings);
      render();
      status('تم حفظ مظهر الواجهة.');
    } finally {
      saving = false;
    }
  }

  function render() {
    const current = activeUser.appearance;
    const mode = (operatingPreview?unityAppearance(activeUser.email,current).mode:current.mode) === 'dark' ? 'light' : 'dark';
    const toggle = el('button',{type:'button',className:'secondary',onclick:async () => {
      toggle.disabled = true;
      try {
        if(operatingPreview){unitySetAppearance(activeUser.email,current,{mode});render();}else await save({...current, mode});
      } catch (error) {
        if (user === activeUser) status(errorMessage(error),true);
      } finally {
        toggle.disabled = false;
      }
    }},uiIcon('sun'));
    toggle.setAttribute('aria-label',mode === 'dark' ? 'الوضع الداكن' : 'الوضع الفاتح');
    toggle.title=mode === 'dark' ? 'الوضع الداكن' : 'الوضع الفاتح';
    const fields = [
      label('المظهر الفاتح المفضّل',select('light_theme',[['classic',luxePreview?'Ivory':'مدار كلاسيك'],['cloud',luxePreview?'Platinum':'فاتح ناعم']],current.light_theme)),
      label('المظهر الداكن المفضّل',select('dark_theme',[['navy',luxePreview?'Midnight':'كحلي داكن'],['graphite',luxePreview?'Obsidian':'جرافيت داكن']],current.dark_theme)),
      label('حجم الخط',select('font_size',[['normal','عادي'],['large','كبير']],current.font_size))
    ];
    const options = form(operatingPreview?fields.slice(-1):fields,'حفظ المظهر',values =>
      save(operatingPreview?{light_theme:current.light_theme,dark_theme:current.dark_theme,font_size:values.font_size,mode:current.mode,revision:current.revision}:{...values,mode:current.mode,revision:current.revision}));
    const settings = el('details',{className:'appearance-settings'},el('summary',{},'المظهر'),
      el('div',{className:'appearance-popover'},options));
    if(operatingPreview){
      const chosen=unityAppearance(activeUser.email,current).palette;
      const paletteGrid=el('div',{className:'madar-palette-grid',role:'group',ariaLabel:'ألوان مدار'});
      for(const [id,title] of unityPalettes){
        const button=el('button',{type:'button',className:'secondary madar-palette-choice',onclick:()=>{unitySetAppearance(activeUser.email,current,{palette:id});for(const b of paletteGrid.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.palette===id));}},el('i',{ariaHidden:'true'}),title);
        button.dataset.palette=id;button.setAttribute('aria-pressed',String(id===chosen));paletteGrid.append(button);
      }
      settings.open=true;settings.querySelector('.appearance-popover').prepend(el('strong',{},'لون مدار'),paletteGrid,el('small',{},'تفضيل هذا الجهاز'));
    }
    element.replaceChildren(toggle,settings);
  }

  render();
  return element;
}

function clearCompanyCaches() {
      selectedCustomers.clear();
      customerViews.clear();
      customerStatementPeriods.clear();
      orderFilters.clear();
      reportFilters.clear();
      itemFilters.clear();
      fieldWeeks.clear(); fieldTabs.clear(); performanceWeeks.clear(); teamPeriods.clear();
      followupFilters.clear();
      receivableFilters.clear();
      companyPages.clear();operatingTaskPages.clear();
      stockTransferFilters.clear();
      dispatchIncidentFilters.clear();
      selectedStockTransfers.clear();
}

function showLogin() {
  window.MadarLive?.setScope(null);
  restoreOperatingStatus();
  clearInterval(notificationTimer);
  company=null; user=null;
  delete document.body.dataset.workspace;
  setIdentity(null);
  applyAppearance(null);
  session.replaceChildren(experienceControl());
  const signIn = form([
    label('البريد', input('email','email',{autocomplete:'username',dir:'ltr'})),
    label('كلمة المرور', input('password','password',{autocomplete:'current-password',dir:'ltr'}))
  ], 'دخول', async data => {
    await api('/login', data);
    await start();
  });
  if(operatingPreview){
    workspace.replaceChildren(el('div',{className:'login v2-login operating-login'},
      el('div',{className:'operating-login-visual'},el('div',{className:'operating-login-art',role:'img',ariaLabel:'هوية مدار الرسمية الكاملة'})),
      el('div',{className:'operating-login-content'},el('h1',{},'مرحبًا بك في مدار'),panel('تسجيل الدخول',signIn))));
  }else workspace.replaceChildren(el('div',{className:'login v2-login'},el('div',{className:'v2-login-brand'},el('span',{className:'v2-mark'},'M'),el('span',{},'MADAR OS')),el('h1',{},'مرحبًا بك في مدار'),el('p',{className:'empty'},'مساحة واحدة لإدارة أعمالك.'),panel('تسجيل الدخول',signIn)));
}

async function start() {
  try {
    user = await api('/me');
  } catch (error) {
    if (error.message !== 'login_required') throw error;
    showLogin();
    return;
  }
  const logout = el('button', {className:'secondary', onclick:async () => {
    try {
      const subscription = user.mode === 'postgres_staging' ? null : await currentPushSubscription().catch(() => null);
      await api('/logout', subscription ? {push_endpoint:subscription.endpoint} : {});
      if (subscription) subscription.unsubscribe().catch(() => {});
      viewVersion++;
      user = null;
      company = null;
      clearInterval(notificationTimer);
      clearCompanyCaches();
      status();
      showLogin();
    } catch (error) {
      status(errorMessage(error), true);
    }
  }}, operatingPreview&&!user.master?'تسجيل الخروج':'خروج');
  restoreOperatingStatus();
  applyAppearance(user.appearance);
  const accountIdentity=el('bdi',{className:'v2-account-email'},user.email);
  if(operatingPreview&&!user.master){
    logout.classList.add('operating-signout');
    session.replaceChildren(operatingStatusControl(),operatingAccountControl(user,logout));
  }else session.replaceChildren(luxePreview?el('div',{className:'luxe-account-chip'},el('span',{className:'luxe-account-glyph'},uiIcon('person')),el('div',{className:'luxe-account-copy'},accountIdentity,el('small',{},user.master?'إدارة المنصة':'الحساب الحالي'))):accountIdentity, experienceControl(), appearanceControls(user), logout);
  if (user.master && user.mode === 'postgres_staging') {
    await showStagingAutomationCompanies();
  } else if (user.master) {
    await showMaster();
  } else if (user.companies.length) {
    const launch = new URLSearchParams(window.location.search);
    const inbox = launch.get('inbox');
    const eventId = launch.get('event');
    const companyId = user.companies.find(item => item.id === inbox)?.id || user.companies[0].id;
    if (companyId === inbox) {
      companyPages.set('/companies/' + companyId,'notifications');
      const clean=new URL(location.href);clean.searchParams.delete('inbox');clean.searchParams.delete('event');history.replaceState(null,'',clean);
    }
    if (user.companies.length > 1) {
      const picker = select('company',user.companies.map(item => [item.id,item.name]),companyId);
      picker.setAttribute('aria-label','الشركة');
      picker.onchange = async () => {
        status();
        try { await showCompany(picker.value); }
        catch (error) { status(errorMessage(error), true); }
      };
      logout.parentElement.insertBefore(picker, logout);
    }
    await showCompany(companyId, companyId === inbox && /^[0-9]{1,18}$/.test(eventId || '') ? eventId : null);
  } else {
    workspace.replaceChildren(el('p', {}, 'مفيش شركة مرتبطة بحسابك.'));
  }
}

start().catch(error => status(errorMessage(error), true));
