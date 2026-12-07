const workspace = document.querySelector('#workspace');
const session = document.querySelector('#session');
const brand = document.querySelector('.brand');
const notice = document.querySelector('#notice');
const roles = {owner:'مالك', accountant:'محاسب', rep:'مندوب'};
const states = {waiting:'بانتظار الاعتماد', invoiced:'مفوتر',
  preparing:'قيد التجهيز', ready:'جاهز للشحن', shipped:'تم الشحن', cancelled:'ملغى'};
const errors = {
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
  invalid_customer_import:'راجع الصفوف والأعمدة المطلوبة (حتى 100 عميل).',
  invalid_customer_workbook:'ملف Excel غير صالح. استخدم XLSX بدون تشفير أو ماكرو، حتى 512 كيلوبايت.',
  customer_workbook_limits:'الحد الأقصى 100 صف بيانات و30 عمودًا لكل ورقة.',
  customer_workbook_header:'لازم يكون الصف الأول عناوين الأعمدة وبعده بيانات.',
  customer_workbook_unavailable:'مكتبة قراءة Excel غير متاحة على الخادم. يمكنك استخدام النسخ واللصق.',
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
const money = new Intl.NumberFormat('ar-EG', {style:'currency', currency:'EGP'});
const piastreDigits = new Intl.NumberFormat('ar-EG',{minimumIntegerDigits:2,useGrouping:false});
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
  return node;
}

function status(message = '', error = false) {
  notice.textContent = message;
  notice.className = error ? 'error' : '';
  const modalNotice=document.querySelector('.crm-dialog[open] .crm-dialog-notice');
  if(modalNotice){modalNotice.textContent=message;modalNotice.classList.toggle('error',error);}
}

async function api(path, body, retryable = false, intent = body) {
  const headers = {};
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
  return el('form', {onsubmit: async event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    button.disabled = true;
    status();
    try {
      await submit(data);
    } catch (error) {
      status(errorMessage(error), true);
    } finally {
      button.disabled = false;
    }
  }}, controls, button);
}

function panel(title, ...contents) {
  return el('section', {}, el('h2', {}, title), contents);
}

function table(headers, records) {
  if (!records.length) return el('p', {className:'empty'}, 'مفيش سجلات لسه.');
  return el('div', {className:'scroll'}, el('table', {},
    el('thead', {}, el('tr', {}, headers.map(title => el('th', {scope:'col'}, title)))),
    el('tbody', {}, records.map(record => el('tr', {}, record.map(value => el('td', {}, value)))))));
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
    el('button', {className:'secondary', onclick:() => masterCompany(item).catch(error => status(errorMessage(error),true))},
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

const brandAccents = [['teal','كحلي وتركواز'],['blue','أزرق'],['slate','رمادي داكن']];

function setIdentity(identity) {
  if (!identity) {
    delete document.body.dataset.accent;
    brand.replaceChildren('مدار ',el('span',{},'MADAR'));
    document.title = 'مدار';
    return;
  }
  document.body.dataset.accent = identity.accent;
  const logo = identity.logo_url ? [el('img',{src:identity.logo_url,alt:'',className:'company-logo'})] : [];
  brand.replaceChildren(...logo,el('strong',{},identity.public_name));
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
    masterCompany(company).catch(error => status(errorMessage(error),true))},'رجوع لإعدادات الشركة'),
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
  const stage=el('div',{className:'master-config-stage'}),preview=el('div',{className:'master-preview'});
  const rolePicker=select('preview_role',Object.entries(masterRoleTitles),role);
  rolePicker.onchange=()=>{role=rolePicker.value;render();};
  function render(){
    const entry=config[role];
    const home=select('home',entry.order.map(k=>[k,masterModuleTitles[k]]),entry.home);
    const mobile=entry.mobile??=['today','customers','sales','inventory'];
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
  }
  const save=async extra=>{await api(path+'/draft',{expected_version:info.active.version,expected_draft:info.draft?.id??null,...extra});await editWorkspaceConfig(item);status('تم حفظ المسودة. لم تتغير مساحة عمل الشركة بعد.');};
  const publish=async fields=>{if(!fields.confirm){status('أكد نشر المسودة أولاً.',true);return;}await api(path+'/publish',{draft_id:info.draft.id});await editWorkspaceConfig(item);status('تم نشر ترتيب مساحة العمل.');};
  const release=info.draft?panel('مسودة محفوظة',el('p',{},'النشر يطبق المسودة المحفوظة فقط، وليس التعديلات غير المحفوظة في المعاينة.'),form([label('أؤكد نشر المسودة للشركة',input('confirm','checkbox'))],'نشر المسودة المحفوظة',publish)):panel('لا توجد مسودة',el('p',{className:'empty'},'احفظ التعديلات أولاً ثم انشرها.'));
  const fieldSettings=panel('حقول العميل الإلزامية',el('p',{className:'empty'},'تسري عند إنشاء العميل أو تعديل التواصل أو تحويل عميل محتمل. لا تغير السجلات القديمة تلقائيًا.'),...Object.entries({phone:'رقم الهاتف',address:'العنوان'}).map(([k,title])=>{const c=input(k,'checkbox',{required:false,checked:settings.required_contact.includes(k)});c.onchange=()=>{settings.required_contact=Object.keys({phone:1,address:1}).filter(x=>x===k?c.checked:settings.required_contact.includes(x));};return el('label',{className:'master-contact-toggle'},el('span',{},title),c);}));
  const docs=panel('عناوين المستندات المطبوعة',el('p',{className:'empty'},'تطبق على الطباعة بعد النشر. تظل المراجع والقيم المالية ثابتة.'),...Object.entries({invoice_title:'عنوان الفاتورة',quote_title:'عنوان عرض السعر',statement_title:'عنوان كشف الحساب'}).map(([k,title])=>{const c=input(k,'text',{required:false,maxLength:80,value:settings[k],placeholder:'العنوان الافتراضي'});c.oninput=()=>settings[k]=c.value;return label(title,c);}));
  workspace.replaceChildren(masterBack(()=>masterCompany(item)),masterHeading('تخصيص مساحة العمل · '+item.name,'ترتيب الواجهة حسب الدور من دون تغيير صلاحياته أو قواعد التشغيل.'),el('div',{className:'v2-metrics'},v2Metric('الإصدار المنشور',String(info.active.version),'settings'),v2Metric('المسودة',info.draft?'محفوظة':'لا توجد','clock')),
    el('div',{className:'master-editor-grid'},panel('تخصيص التنقل',label('الدور',rolePicker),stage,form([],'حفظ مسودة',()=>save({config}))),panel('معاينة القائمة',preview,el('p',{className:'empty'},'معاينة ترتيب التنقل فقط، لا تعرض بيانات الشركة أو تحاكي صلاحياتها.'))),fieldSettings,docs,form([],'حفظ مسودة جميع الإعدادات',()=>save({config})),release,panel('سجل إصدارات مساحة العمل',table(['الإصدار','تاريخ النشر','الإجراء'],[...info.history,{version:0,created:'الإعداد الأصلي'}].map(r=>[String(r.version),r.created,r.version===info.active.version?'منشور':form([],'استرجاع كمسودة',()=>save({from_version:r.version}))]))));render();
}
const accessGroupTitles={sales:'البيع والطلبات والمرتجعات',collections:'التحصيل والرد النقدي',field:'الزيارات والمتابعات والمواقع',inventory:'المخزون والأصناف',finance:'الخزينة والمصروفات',procurement:'المشتريات والموردون',customers:'بيانات العملاء',notifications:'الإشعارات'};
const restrictedViewTitles={customers:'دليل العملاء (بيانات التواصل)',catalog:'دليل الأصناف وأسعارها',orders:'بنود الطلبات وحالتها',receivables:'أرصدة العملاء فقط'};
async function editAccessConfig(item){
  const path='/master/companies/'+item.id+'/access', info=await api(path);
  const config=JSON.parse(JSON.stringify(info.draft?.config||info.active.config));
  const stage=el('div',{className:'master-access-stage'}),preview=el('div',{});
  const moduleTitles={procurement:'المشتريات والموردون',analytics:'مركز ذكاء الأعمال المتقدم'};
  function check(checked,change){const c=el('input',{type:'checkbox'});c.checked=checked;c.onchange=()=>{change(c.checked);renderPreview();};return c;}
  function renderPreview(){preview.replaceChildren(el('p',{},'الوحدات: '+Object.keys(moduleTitles).map(k=>moduleTitles[k]+': '+(config.modules[k]?'مفعلة':'متوقفة')).join(' · ')),...info.members.map(m=>{const p=config.profiles[config.assignments[m.id]];return el('div',{className:'master-preview-row'},el('div',{},el('strong',{},m.email),el('p',{},p?p.name+' · '+(p.read!=null?'قراءة مقيدة: '+(p.read.map(k=>restrictedViewTitles[k]).join('، ')||'لا بيانات مسموحة'):(p.write.map(k=>accessGroupTitles[k]).join('، ')||'قراءة فقط بالنطاق الأساسي')):'الدور الأساسي دون تقييد إضافي')));}));}
  function render(){
    const profiles=Object.entries(config.profiles).map(([key,p])=>{
      const name=input('profile_name','text',{value:p.name,maxLength:80});name.oninput=()=>{p.name=name.value;renderPreview();};
      const restricted=p.read!=null;
      const mode=check(restricted,on=>{p.write=[];p.read=on?[]:null;render();});
      return el('div',{className:'access-profile'},label('اسم الدور',name),el('p',{},'الدور الأساسي: '+masterRoleTitles[p.base]),label('مساحة قراءة مقيدة (بدون تنفيذ عمليات)',mode),el('p',{className:'empty'},restricted?'تُمنع كل العمليات والتقارير والطباعة غير المصرح بها. اختر البيانات المسموح بعرضها أدناه.':'القراءة تظل حسب الدور الأساسي. يمكنك تقييد تنفيذ العمليات أدناه.'),el('div',{className:'access-checks'},restricted?Object.entries(restrictedViewTitles).map(([g,t])=>label(t,check(p.read.includes(g),on=>{p.read=on?[...p.read,g]:p.read.filter(x=>x!==g);}))):Object.entries(accessGroupTitles).map(([g,t])=>label(t,check(p.write.includes(g),on=>{p.write=on?[...p.write,g]:p.write.filter(x=>x!==g);})))),el('button',{type:'button',className:'secondary',onclick:()=>{delete config.profiles[key];for(const id of Object.keys(config.assignments))if(config.assignments[id]===key)delete config.assignments[id];render();}},'حذف الدور من المسودة'));
    });
    const base=select('base',[['rep','مندوب'],['accountant','محاسب']]);
    const assignments=info.members.map(m=>{const picker=select('profile',[['','الدور الأساسي'],...Object.entries(config.profiles).filter(([,p])=>p.base===m.role).map(([k,p])=>[k,p.name])],config.assignments[m.id]||'');picker.onchange=()=>{if(picker.value)config.assignments[m.id]=picker.value;else delete config.assignments[m.id];renderPreview();};return label(m.email+' · '+masterRoleTitles[m.role],picker);});
    stage.replaceChildren(panel('الوحدات الاختيارية',...Object.entries(moduleTitles).map(([k,t])=>label(t,check(config.modules[k],v=>config.modules[k]=v))),el('p',{className:'empty'},'التعطيل يمنع واجهات API المتخصصة؛ تبقى البيانات المشتركة والتقارير الأساسية متاحة وفق الصلاحيات الأصلية.')),panel('أدوار مخصصة مقيدة',...profiles,label('الدور الأساسي للقالب الجديد',base),el('button',{type:'button',onclick:()=>{let n=1;while(config.profiles['role_'+n])n++;config.profiles['role_'+n]={name:'دور جديد',base:base.value,write:[]};render();}},'إضافة قالب دور')),panel('تعيين الأدوار للمستخدمين',...assignments));renderPreview();
  }
  const saveDraft=async extra=>{await api(path+'/draft',{expected_version:info.active.version,expected_draft:info.draft?.id??null,...extra});await editAccessConfig(item);status('تم حفظ المسودة دون تفعيل.');};
  const save=form([],'حفظ مسودة الصلاحيات',()=>saveDraft({config}));
  const release=info.draft?form([],'نشر المسودة المحفوظة',async()=>{await api(path+'/publish',{draft_id:info.draft.id});await editAccessConfig(item);status('تم نشر إعدادات الوصول.');}):el('p',{},'لا توجد مسودة للنشر.');
  workspace.replaceChildren(masterBack(()=>masterCompany(item)),masterHeading('الوحدات والأدوار · '+item.name,'قوالب تقييد الكتابة أو مساحات قراءة مقيدة دون توسيع نطاق الدور الأساسي.'),el('div',{className:'v2-metrics'},v2Metric('الإصدار المنشور',String(info.active.version),'settings')),el('div',{className:'master-editor-grid'},stage,panel('معاينة الصلاحيات المقترحة',preview)),panel('اعتماد الإعدادات',save,release),panel('سجل النشر',el('p',{className:'empty'},'الاسترجاع ينشئ مسودة بديلة ولا يغير الصلاحيات المنشورة حتى الاعتماد.'),table(['الإصدار','التاريخ','الإجراء'],[...info.history,{version:0,created:'الإعداد الأصلي'}].map(x=>[String(x.version),x.created,x.version===info.active.version?'منشور':form([],'استرجاع كمسودة',()=>saveDraft({from_version:x.version}))]))));render();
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
  const controls=panel('إدارة التكوين',action('دورة البيع','مسودة، معاينة، نشر وسجل إصدارات','bag',()=>editWorkflow(item)),action('الهوية والمطبوعات','الشعار والاسم واللون والتذييل','settings',()=>editBranding(item)),action('مساحة العمل','ترتيب الأقسام وصفحة البداية لكل دور','dashboard',()=>editWorkspaceConfig(item)),action('الوحدات والأدوار','تفعيل الوحدات وقوالب تقييد الكتابة','settings',()=>editAccessConfig(item)));
  const policies=panel('سياسات العمل الميداني',form([label('موقع الزيارة',select('required',[['off','اختياري'],['on','إلزامي · ١٠٠ متر']],item.location_required?'on':'off'))],'حفظ سياسة الزيارة',async fields=>{await api(endpoint+'/visit-location',{required:fields.required==='on'});item.location_required=fields.required==='on';status('تم حفظ إعداد الموقع.');}),form([label('المتابعات التلقائية',select('enabled',[['off','متوقفة'],['on','مفعّلة']],item.automatic_followups?'on':'off'))],'حفظ سياسة المتابعة',async fields=>{await api(endpoint+'/automatic-followups',{enabled:fields.enabled==='on'});item.automatic_followups=fields.enabled==='on';status('تم حفظ إعداد المتابعة.');}),trackingPolicyPanel(item));
  workspace.replaceChildren(masterBack(showMaster),masterHeading(info.branding.public_name,'مركز إعدادات الشركة وإصداراتها'),el('div',{className:'v2-metrics'},v2Metric('إصدار دورة البيع',String(info.workflow.active.version),'settings'),v2Metric('إصدار مساحة العمل',String(info.workspace_version),'dashboard'),v2Metric('المندوبون',String(info.roles.rep),'users'),v2Metric('المحاسبون',String(info.roles.accountant),'users')),el('div',{className:'master-editor-grid'},controls,rolesPanel),monitor,policies,panel('آخر تغييرات التكوين',table(['الإجراء','المرجع','التاريخ'],info.audit.map(a=>[a.action,a.subject,a.created]))));
}
async function showMaster() {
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

function salesReceiptPanel(customers, refresh) {
  if (!customers.length) {
    return {section:panel('تحصيل على حساب عميل',el('p',{className:'empty'},'مفيش عملاء متاحين.'))};
  }
  const available = new Map(customers.map(customer => [customer.id, customer]));
  const customer = select('customer',[['','اختار العميل'],...customers.map(item=>[item.id,item.name])]);
  customer.required = true;
  const payment = amount('amount');
  customer.onchange = () => { payment.value = ''; };
  const controls = form([label('العميل',customer),label('المبلغ بالجنيه',payment)],'تسجيل تحصيل',fields => {
    const account = available.get(fields.customer);
    if (!account) throw new Error('customer_not_found');
    return saveCustomerReceipt(account,fields.amount,refresh);
  });
  const section = panel('تحصيل على حساب عميل',controls);
  return {section, open(customerId) {
    if (customer.value !== customerId) {
      customer.value = customerId;
      customer.onchange();
    }
    section.scrollIntoView({block:'start'});
    payment.focus({preventScroll:true});
  }};
}

function accountsPanel(path, customers, role, cash, refresh, shortcuts, access) {
  const can=k=>access?.write==null||access.write.includes(k);
  const heading=el('h2',{},'ملف العميل');
  const account=el('div',{className:'crm-profile-content'});
  const message=el('div',{className:'crm-dialog-notice'}); message.setAttribute('role','status');
  const close=el('button',{type:'button',className:'secondary crm-close',onclick:()=>dialog.close()},uiIcon('close'));
  close.setAttribute('aria-label','إغلاق ملف العميل');
  const dialog=el('dialog',{className:'crm-dialog'},el('div',{className:'crm-dialog-head'},heading,close),message,account);
  dialog.setAttribute('aria-label','ملف العميل الشامل');
  let requestNumber=0;
  dialog.onclose=()=>{requestNumber++; if(dialog.isConnected) {selectedCustomers.delete(path); customerViews.delete(path);} };
  const action=(title,icon,fn)=>el('button',{type:'button',className:'secondary crm-action',onclick:fn},uiIcon(icon),title);
  function switchTo(fn){dialog.close();selectedCustomers.delete(path);customerViews.delete(path);fn();}
  async function load(customerId,initialView) {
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
      const statementSection=el('div',{},customerStatementPanel(endpoint,data));
      const receipt=el('div',{},el('h3',{},'تحصيل على حساب العميل'),record);
      if(can('collections') && role!=='rep' && data.balance<0){
        const limit=Math.min(-data.balance,cash);
        receipt.append(panel('رد رصيد للعميل',el('p',{},'المتاح للصرف '+money.format(Math.max(0,limit)/100)),limit>0?form([
          label('مبلغ الرد بالجنيه',amount('amount')),label('سبب رد المبلغ',input('reason','text',{maxLength:250}))
        ],'تسجيل رد نقدي من الخزينة',fields=>refresh('/customers/'+customerId+'/refunds',{amount:cents(fields.amount),reason:fields.reason},'تم تسجيل الرد النقدي.',true)):el('p',{className:'empty'},'الخزينة لا تحتوي على رصيد متاح.')));
      }
      const [overview,sales,visits]=customerOverview(path,profile,role,customerId,refresh,can);
      const day=cairoDate.format(new Date());
      const followup=form([label('موعد المتابعة',input('date','date',{min:day,value:day})),label('السبب',select('reason',[['general','متابعة عامة'],['collection','تحصيل'],['visit','زيارة']])),label('البيان',input('note','text',{maxLength:250}))],'إضافة متابعة',fields=>refresh('/followups',{...fields,customer:customerId},'تم حفظ المتابعة.',true));
      const tasks=profile.followups.map(item=>{
        const endpoint=(item.source==='missed_visit'?'/missed-visit-followups/':'/followups/')+item.id;
        const done=form([label('نتيجة المتابعة',input('outcome','text',{maxLength:250}))],'إغلاق المتابعة',fields=>refresh(endpoint+'/complete',fields,'تم إغلاق المتابعة.',true));
        const reschedule=item.source==='manual'?form([label('الموعد الجديد',input('date','date',{min:day}))],'تأجيل',fields=>refresh(endpoint+'/reschedule',fields,'تم تأجيل المتابعة.',true)):'';
        return el('details',{className:'crm-task-detail'},el('summary',{},el('strong',{},item.note),el('small',{},item.due_date+' · '+(item.due_date<day?'متأخرة':item.due_date===day?'اليوم':'قادمة'))),done,reschedule);
      });
      const taskSection=el('div',{},panel('إضافة متابعة',followup),panel('أقرب المتابعات المفتوحة',...tasks.length?tasks:[el('p',{className:'empty'},'لا توجد متابعات مفتوحة.')]),visits);
      const choices=[['overview','نظرة عامة',overview],['sales','المبيعات',sales],['statement','الحساب',statementSection],['tasks','المتابعات والزيارات',can('field')?taskSection:el('div',{},panel('المتابعات',...profile.followups.map(x=>el('p',{},x.note+' · '+x.due_date))),visits)],...(can('collections')?[['receipt','تحصيل',receipt]]:[])];
      const nav=el('div',{className:'crm-tabs'}); const view=el('div',{className:'crm-tab-content'});
      function selectView(key){const choice=choices.find(c=>c[0]===key)||choices[0];customerViews.set(path,choice[0]);for(const btn of nav.children)btn.setAttribute('aria-pressed',String(btn.dataset.view===choice[0]));view.replaceChildren(choice[2]);}
      for(const [key,title] of choices){const btn=el('button',{type:'button',className:'secondary',onclick:()=>selectView(key)},title);btn.dataset.view=key;nav.append(btn);}
      const actions=[...(can('collections')?[action('تحصيل','wallet',()=>selectView('receipt'))]:[]),action('كشف حساب','chart',()=>selectView('statement')),action('متابعة','clock',()=>selectView('tasks'))];
      if(can('sales')&&shortcuts.order)actions.push(action('طلب جديد','bag',()=>switchTo(()=>shortcuts.order(customerId))));
      if(can('sales')&&shortcuts.quote)actions.push(action('عرض سعر','bag',()=>switchTo(()=>shortcuts.quote(customerId))));
      if(can('field')&&shortcuts.visit)actions.push(action('زيارة','pin',()=>switchTo(()=>shortcuts.visit(customerId))));
      if(/^\+?[0-9]{7,15}$/.test(contact.phone)) actions.push(el('a',{className:'crm-action crm-call',href:'tel:'+contact.phone},uiIcon('users'),'اتصال'));
      account.replaceChildren(customerProfileHeader(profile),el('div',{className:'crm-actions'},actions),nav,view);
      selectView(initialView);
    } catch(error){if(ticket===requestNumber && dialog.isConnected)account.replaceChildren(el('p',{className:'empty'},errorMessage(error)),action('إعادة المحاولة','refresh',()=>load(customerId,initialView)));}
  }
  function open(customerId,view='overview'){
    if(!customers.some(c=>c.id===customerId))return;
    selectedCustomers.set(path,customerId);customerViews.set(path,view);
    if(!dialog.open)dialog.showModal();
    load(customerId,view);
  }
  const previous=selectedCustomers.get(path);
  if(previous && companyPages.get(path)==='customers')queueMicrotask(()=>{if(dialog.isConnected)open(previous,customerViews.get(path)||'overview');});
  return {section:dialog,open};
}

function customerStatementPanel(endpoint, full) {
  const labels = {invoice:'فاتورة بيع',receipt:'تحصيل',sale_return:'مرتجع بيع',customer_refund:'رد نقدي للعميل'};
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
      entry.posted_at ? cairoTime.format(new Date(entry.posted_at.replace(' ','T')+'Z')) : '—',
      labels[entry.kind],el('bdi',{title:entry.ref},entry.ref.slice(0,8)),
      entry.debit ? money.format(entry.debit/100) : '—',
      entry.credit ? money.format(entry.credit/100) : '—',
      formatBalance(entry.balance)
    ]));
    results.replaceChildren(el('div',{className:'toolbar'},print),opening,undated,statement,
      el('p',{className:'account-balance'},period ? 'رصيد آخر الفترة ' : 'رصيد العميل الحالي ',
        el('strong',{},formatBalance(data.balance))));
  }

  async function apply(period) {
    const request = ++ticket;
    const data = await api(endpoint+'/statement?'+new URLSearchParams(period));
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
  return el('div',{},el('div',{className:'toolbar'},controls,reset),results);
}

function customerProfileHeader(profile) {
  const {account,contact,latest_receipt:receipt,visits}=profile;
  const metric=(title,value,detail='')=>el('div',{},el('small',{},title),el('strong',{},value),detail?el('small',{},detail):'');
  const missing=[!contact.phone?'الهاتف':null,!contact.address?'العنوان':null].filter(Boolean);
  return el('div',{className:'crm-profile-hero'},el('div',{className:'crm-profile-identity'},el('span',{className:'crm-avatar'},account.customer.name.trim().slice(0,2)),el('div',{},el('strong',{},account.customer.name),el('small',{},[contact.team,contact.rep_email||'بدون تعيين'].filter(Boolean).join(' · ')),el('small',{},contact.phone||'لا يوجد هاتف'))),
    missing.length?el('p',{className:'crm-missing'},'بيانات تحتاج استكمال: '+missing.join('، ')):'',
    el('div',{className:'crm-profile-metrics'},metric('الرصيد الحالي',balanceText(account.balance)),metric('آخر تحصيل',receipt?money.format(receipt.credit/100):'—',receipt?.posted_at?cairoTime.format(new Date(receipt.posted_at.replace(' ','T')+'Z')):''),metric('آخر زيارة',visits[0]?.visit_date||'—'),metric('متابعات مفتوحة',String(profile.open_followup_count))));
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

function customerOverview(path, profile, role, customerId, refresh, can=()=>true) {
  const endpoint = '/customers/' + customerId + '/profile';
  const contact = profile.contact;
  const pricing=role==='owner'?[form([label('نوع تسعير العميل',select('price_tier',[['standard','افتراضي'],['wholesale','جملة'],['retail','تجزئة']],profile.price_tier||'standard'))],'حفظ التسعير',f=>refresh('/customers/'+customerId+'/commercial',f,'تم حفظ نوع التسعير.',true))]:[];
  const details = el('dl',{className:'customer-contact'},
    el('dt',{},'التليفون'),el('dd',{},el('bdi',{},contact.phone || '—')),
    el('dt',{},'العنوان'),el('dd',{},contact.address || '—'));
  const contactForm = role === 'rep' || !can('customers') ? [] : [el('details',{},el('summary',{},'تعديل بيانات التواصل'),
    form([label('رقم التليفون',input('phone','tel',{required:profile.required_contact?.includes('phone')||false,value:contact.phone,maxLength:40,dir:'ltr'})),
      label('العنوان',input('address','text',{required:profile.required_contact?.includes('address')||false,value:contact.address,maxLength:250}))],
    'حفظ', fields => refresh(endpoint,{...fields,revision:contact.revision},'تم حفظ بيانات التواصل.',true)))];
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
  return [el('div',{className:'customer-overview'},panel('بيانات التواصل',details,...contactForm,...pricing,...(role==='owner'?[customerTrackingSites(path,customerId)]:[]))),
    el('div',{},panel('آخر '+profile.feed_limit+' طلبات',orders),panel('آخر عروض الأسعار',quotations)),panel('آخر '+profile.feed_limit+' زيارات',visits)];
}

// V2 finance workspace. The existing write endpoints remain authoritative.
function financialWalletsPanel(path,data,refresh) {
  const section=el('div',{className:'finance-pane'}), content=el('div'), notice=el('p',{className:'stock-hint',role:'status'});
  const canFinance=data.access_config?.write==null||data.access_config.write.includes('finance');
  const canCollect=data.access_config?.write==null||data.access_config.write.includes('collections');
  const fmt=n=>money.format(n/100);
  let ticket=0;
  async function load(){const t=++ticket;notice.textContent='جارٍ تحميل الحسابات…';try{
    const r=await api(path+'/financial-wallets');if(t!==ticket||!section.isConnected)return;
    const choices=r.wallets.map(w=>[w.id,w.name+' · '+fmt(w.balance)]), names=new Map(r.wallets.map(w=>[w.id,w.name]));
    const kinds={cash:'خزينة',bank:'حساب بنكي',wallet:'محفظة إلكترونية'};
    const actions=[];
    const post=(route,body)=>refresh(route,body,'تم الحفظ',true);
    if(canFinance&&data.role==='owner')actions.push(panel('إضافة حساب مالي',form([label('اسم الحساب',input('name','text',{maxLength:80})),label('النوع',select('kind',Object.entries(kinds)))],'إضافة حساب',f=>post('/financial-wallets',f))));
    if(canFinance&&choices.length>1)actions.push(panel('تحويل بين الحسابات',form([label('من',select('source',choices)),label('إلى',select('destination',choices,choices[1][0])),label('المبلغ بالجنيه',amount('amount')),label('السبب',input('reason','text',{maxLength:250}))],'تأكيد التحويل',f=>post('/financial-wallets/transfers',{...f,amount:cents(f.amount)}))));
    if(canFinance&&canCollect&&data.customers.length)actions.push(panel('تحصيل إلى حساب محدد',form([label('العميل',select('customer',data.customers.map(c=>[c.id,c.name]))),label('حساب الاستلام',select('wallet',choices)),label('المبلغ بالجنيه',amount('amount'))],'تسجيل التحصيل',f=>post('/financial-wallets/receipts',{...f,amount:cents(f.amount)}))));
    if(canFinance&&canCollect&&data.customers.length)actions.push(panel('رد رصيد عميل من حساب محدد',form([label('العميل',select('customer',data.customers.map(c=>[c.id,c.name]))),label('حساب الصرف',select('wallet',choices)),label('المبلغ بالجنيه',amount('amount')),label('السبب',input('reason','text',{maxLength:250}))],'تسجيل رد الرصيد',f=>post('/financial-wallets/refunds',{...f,amount:cents(f.amount)}))));
    const pending=data.treasury.handovers.filter(h=>h.status==='pending');
    if(canFinance&&pending.length)actions.push(panel('اعتماد تسليم عهدة إلى حساب',form([label('التسليم',select('handover',pending.map(h=>[h.id,h.email+' · '+fmt(h.amount)]))),label('حساب الاستلام',select('wallet',choices))],'اعتماد الاستلام',f=>post('/financial-wallets/handovers',f))));
    content.replaceChildren(el('div',{className:'stock-metrics'},stockMetric('إجمالي الأموال الموزعة وغير الموزعة',fmt(r.total),'يطابق حساب CASH العام')),
      stockResponsiveTable(['الحساب','النوع','الرصيد'],r.wallets.map(w=>[w.name,kinds[w.kind],fmt(w.balance)]),'الحسابات المالية'),...actions,
      el('h3',{},'آخر 100 حركة توزيع وتحويل'),stockResponsiveTable(['من','إلى','المبلغ','السبب','المستخدم','التاريخ'],r.transfers.map(x=>[names.get(x.source)||x.source,names.get(x.destination)||x.destination,fmt(x.amount),x.reason,x.email,x.created]),'سجل التحويلات'));
    notice.textContent='الأرصدة الحالية · التحويلات الداخلية لا تغير إجمالي الأموال.';
  }catch(e){if(t===ticket&&section.isConnected)notice.textContent=errorMessage(e);}}
  section.append(el('h3',{},'الخزائن والمحافظ والحسابات'),el('p',{className:'stock-hint'},'الحسابات الفرعية لتوزيع الرصيد النقدي المسجل. رد رصيد العميل والتحصيل يمكن تنفيذهما من حساب محدد. المصروفات القديمة تستخدم الخزينة الرئيسية؛ انقل الرصيد إليها قبل الصرف. الجرد الإجمالي موقوف عند وجود أرصدة موزعة لحين دعم جرد كل حساب.'),notice,content);return [section,load];
}
const financeTabs = new Map();
function financeWorkspace(path,data,refresh,accounts,go,panels) {
  const fmt = n => money.format(n/100), admin=data.role!=='rep';
  const section=el('section',{className:'finance-workspace'},el('h2',{},'مركز الحسابات والأواجل'),el('p',{className:'stock-hint'},'الأرصدة الحالية منفصلة عن حركات الفترة.'));
  const nav=el('div',{className:'stock-tabs finance-tabs'}), body=el('div',{className:'finance-body'});
  const overview=el('div',{className:'finance-pane'}), debts=el('div',{className:'finance-pane'}), receipts=el('div',{className:'finance-pane'});
  const period=select('finance_period',[['today','اليوم'],['week','آخر 7 أيام'],['month','الشهر الحالي']]);
  const summary=el('div',{className:'stock-metrics'}), current=el('div',{className:'stock-metrics'}), age=el('div',{className:'finance-age'}), follow=el('div',{className:'stock-metrics'}), team=el('div',{className:'finance-team'});
  const notice=el('p',{className:'stock-hint',role:'status'});
  function range(){const end=cairoDate.format(new Date()), d=new Date(end+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-6);return {from:period.value==='month'?end.slice(0,7)+'-01':period.value==='week'?d.toISOString().slice(0,10):end,to:end};}
  let stamp=0;
  async function loadOverview(){const ticket=++stamp;notice.textContent='جارٍ تحميل الملخص…';summary.replaceChildren();current.replaceChildren();try{const report=await api(path+'/reports?'+new URLSearchParams(range()));if(ticket!==stamp||!section.isConnected)return;const t=report.totals,s=report.snapshot;
    summary.replaceChildren(stockMetric('صافي المبيعات',fmt(report.net_sales),t.invoice.count+' مستند بيع'),stockMetric('التحصيل الفعلي',fmt(t.receipt.amount),t.receipt.count+' حركة تحصيل'),stockMetric('المصروفات المعتمدة',fmt(t.expense.amount)),stockMetric('المرتجعات',fmt(t.sale_return.amount)));
    current.replaceChildren(stockMetric('مستحق على العملاء',fmt(s.due),'الرصيد الحالي'),stockMetric('رصيد لصالح العملاء',fmt(s.credit)),stockMetric(admin?'عهد المناديب':'عهدتي النقدية',fmt(s.custody)),...(admin&&s.cash!==undefined?[stockMetric('الخزينة الرئيسية',fmt(s.cash))]:[]));notice.textContent=report.from+' — '+report.to;
  }catch(e){if(ticket===stamp&&section.isConnected)notice.textContent=errorMessage(e);}}
  period.onchange=loadOverview;
  overview.append(el('div',{className:'finance-heading'},el('h3',{},'حركات الفترة'),period),notice,summary,el('h3',{},'الأرصدة الحالية'),current,el('h3',{},'إجراءات تحتاج مراجعة'),el('div',{className:'finance-quick'},
    el('button',{type:'button',className:'secondary',onclick:()=>activate('cash')},'تسليمات أموال · '+data.treasury.handovers.filter(x=>x.status==='pending').length),el('button',{type:'button',className:'secondary',onclick:()=>activate('expense')},'مصروفات معلقة · '+data.expenses.items.filter(x=>x.status==='pending').length),el('button',{type:'button',className:'secondary',onclick:()=>activate('debts')},'متابعة التحصيل')));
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
    rows.replaceChildren(stockResponsiveTable(['العميل','المستحق','متابعة التحصيل','الإجراءات'],r.items.map(x=>[el('div',{className:'stock-item-name'},el('strong',{},x.name),el('small',{},x.rep_email||'غير موزع')),fmt(x.balance),x.next_followup||'بدون موعد',el('div',{className:'finance-quick'},... [['تحصيل','receipt'],['كشف حساب','statement'],['متابعة','tasks']].map(([title,view])=>el('button',{type:'button',className:'secondary',onclick:()=>{go('customers');accounts.open(x.id,view);}},title))) ]),'العملاء المدينون'));
    const max=Math.max(1,Math.ceil(r.count/r.page_size));pages.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>loadDebtors(page-1)},'السابق'),el('span',{},page+' / '+max),el('button',{type:'button',className:'secondary',disabled:page>=max,onclick:()=>loadDebtors(page+1)},'التالي'));
  }catch(e){if(ticket===listTicket&&section.isConnected)listNotice.textContent=errorMessage(e);}}
  search.oninput=()=>{clearTimeout(timer);++listTicket;timer=setTimeout(()=>loadDebtors(),300);};rep.onchange=followFilter.onchange=()=>loadDebtors();
  debts.append(debtNotice,debtSummary,el('h3',{},'مواعيد متابعة التحصيل'),follow,el('h3',{},'أعمار الأرصدة (تقديري)'),el('p',{className:'stock-hint'},'حسب تاريخ الترحيل، بفرض تسوية الأقدم أولًا لأغراض التحليل فقط؛ ليست أعمار استحقاق تعاقدية.'),age,...(admin?[el('h3',{},'الأواجل حسب المندوب'),team]:[]),el('h3',{},'العملاء المدينون'),el('div',{className:'stock-filters'},label('بحث',search),label('موعد التحصيل',followFilter),...(admin?[label('المندوب',rep)]:[])),listNotice,rows,pages);
  const receiptPeriod=select('receipt_period',[['today','اليوم'],['week','آخر 7 أيام'],['month','الشهر الحالي']]);const receiptRows=el('div'), receiptPages=el('div',{className:'crm-pagination'}), receiptNotice=el('p',{className:'stock-hint',role:'status'});let receiptTicket=0;
  async function loadReceipts(page=1){const ticket=++receiptTicket;const end=cairoDate.format(new Date()),d=new Date(end+'T12:00:00Z');d.setUTCDate(d.getUTCDate()-6);const start=receiptPeriod.value==='month'?end.slice(0,7)+'-01':receiptPeriod.value==='week'?d.toISOString().slice(0,10):end;receiptRows.replaceChildren();receiptPages.replaceChildren();receiptNotice.textContent='جارٍ التحميل…';try{const r=await api(path+'/reports?'+new URLSearchParams({from:start,to:end,kind:'receipt',page:String(page)}));if(ticket!==receiptTicket||!section.isConnected)return;receiptNotice.textContent=r.count+' تحصيل · '+fmt(r.totals.receipt.amount);receiptRows.replaceChildren(stockResponsiveTable(['العميل','المبلغ','وقت الترحيل','المستخدم'],r.operations.map(x=>[x.customer||'—',fmt(x.amount),cairoTime.format(new Date(x.posted_at.replace(' ','T')+'Z')),x.email]),'سجل التحصيلات'));const max=Math.max(1,Math.ceil(r.count/r.page_size));receiptPages.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>loadReceipts(page-1)},'السابق'),el('span',{},page+' / '+max),el('button',{type:'button',className:'secondary',disabled:page>=max,onclick:()=>loadReceipts(page+1)},'التالي'));}catch(e){if(ticket===receiptTicket&&section.isConnected)receiptNotice.textContent=errorMessage(e);}}
  receiptPeriod.onchange=()=>loadReceipts();receipts.append(el('div',{className:'finance-heading'},el('h3',{},'التحصيلات'),receiptPeriod),el('button',{type:'button',onclick:()=>go('sales',panels.receipt)},'تسجيل تحصيل مستقل'),receiptNotice,receiptRows,receiptPages);
  const wallets=admin?financialWalletsPanel(path,data,refresh):null;
  const tabs=[['overview','الملخص',overview,loadOverview],['debts','الأواجل',debts,()=>{loadAge();loadDebtors();}],['receipts','التحصيلات',receipts,()=>loadReceipts()],['cash','الخزينة والعهد',panels.cash],...(wallets?[['wallets','الخزائن والمحافظ',...wallets]]:[]),['expense','المصروفات',panels.expense],...panels.admin];
  const buttons=new Map();let active;
  function activate(key){const tab=tabs.find(x=>x[0]===key)||tabs[0];active=tab[0];financeTabs.set(path,active);for(const [k,b] of buttons)b.setAttribute('aria-pressed',String(k===active));for(const t of tabs)t[2].hidden=t!==tab;if(section.isConnected)tab[3]?.();}
  for(const [key,title,node] of tabs){const btn=el('button',{type:'button',className:'secondary',onclick:()=>activate(key)},title);buttons.set(key,btn);nav.append(btn);node.financeActivate=()=>activate(key);}
  body.append(...tabs.map(t=>t[2]));section.append(nav,body);activate(financeTabs.get(path)||'overview');
  queueMicrotask(()=>{if(section.isConnected)tabs.find(t=>t[0]===active)?.[3]?.();});
  return section;
}

function treasuryPanel(treasury, role, refresh) {
  const isRep = role === 'rep';
  const balance = treasury.balances[0];
  const cash = value => money.format(value / 100);
  const totals = isRep
    ? el('p', {className:'account-balance'}, 'عهدتك الحالية ', el('strong', {}, cash(balance.custody)),
         ' · المتاح للتسليم ', el('strong', {}, cash(balance.custody - balance.pending)))
    : el('p', {className:'account-balance'}, 'رصيد الخزينة ', el('strong', {}, cash(treasury.cash)));
  const balances = isRep ? [] : [stockResponsiveTable(['المندوب','العهدة الحالية','مبلغ محجوز للمراجعة','المتاح للتسليم'],
    treasury.balances.map(item => [item.email,cash(item.custody),cash(item.pending),cash(item.custody-item.pending)]))];
  const request = isRep && balance.custody > balance.pending
    ? [form([label('مبلغ التسليم بالجنيه', amount('amount'))], 'طلب تسليم',
        data => refresh('/handovers', {amount:cents(data.amount)}, 'تم تسجيل طلب تسليم العهدة.', true))]
    : [];
  const decisions = {pending:'قيد المراجعة', approved:'معتمد', rejected:'مرفوض'};
  const headers = isRep ? ['المبلغ','الحالة','راجع الطلب'] : ['المندوب','المبلغ','الحالة','راجع الطلب','الإجراء'];
  const records = treasury.handovers.map(item => {
    const details = [cash(item.amount), el('span', {className:'badge'}, decisions[item.status]), item.reviewer || '—'];
    if (isRep) return details;
    let actions = '—';
    if (item.status === 'pending') {
      const endpoint = '/handovers/' + item.id;
      actions = el('div', {className:'toolbar'},
        form([], 'اعتماد الاستلام', () => refresh(endpoint + '/approve', {}, 'تم استلام المبلغ في الخزينة.', true)),
        form([], 'رفض', () => refresh(endpoint + '/reject', {}, 'تم رفض طلب التسليم.', true)));
    }
    return [item.email, ...details, actions];
  });
  return panel(isRep ? 'عهدة التحصيل' : 'الخزينة وعهد المناديب', totals,
    ...balances, ...request, el('h3', {}, 'طلبات تسليم العهدة'), stockResponsiveTable(headers, records,'طلبات تسليم العهدة'));
}

function returnsPanel(path, records, role, locations, refresh) {
  const states = {pending:'بانتظار الاعتماد', approved:'بانتظار الاستلام', rejected:'مرفوض', received:'تم الاستلام'};
  return panel('مرتجعات البيع', table(['مرجع البيع','العميل','الصنف','الكمية','صالح للبيع','تالف','مكان الاستلام','القيمة','الحالة','الإجراء'],
    records.map(record => {
      const actions = [];
      const endpoint = '/returns/' + record.id;
      if (record.status === 'received') actions.push(documentLink(path,'returns',record.id,'طباعة المرتجع'));
      const act = (action, label, message) => form([], label, () => refresh(endpoint + '/' + action, {}, message, true));
      if (role !== 'rep') {
        if (record.status === 'pending') {
          actions.push(act('approve', 'اعتماد', 'تم الاعتماد. الأثر يظهر عند استلام البضاعة.'));
        }
        if (record.status === 'approved') {
          const qty = input('sellable_qty','number',{min:0,max:record.qty,step:1,value:String(record.qty)});
          const destination = select('stock_destination',locations,record.stock_rep);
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
    })));
}

function expensesPanel(data, role, refresh) {
  const {categories, items} = data;
  const options = categories.map(category => [category.id,category.path]);
  const categoryNames = new Map(options);
  const admin = role !== 'rep';
  const statuses = {pending:'بانتظار المراجعة', approved:'معتمد', rejected:'مرفوض'};
  const blocks = [];
  if (role === 'owner') {
    const controls = [
      label('اسم التصنيف', input('name','text',{maxLength:100})),
      label('التصنيف الأعلى', select('parent', [['','تصنيف رئيسي'], ...options]))
    ];
    blocks.push(panel('إضافة تصنيف مصروف', form(controls, 'حفظ التصنيف', fields =>
      refresh('/expense-categories',{name:fields.name,parent:fields.parent || null},'تم حفظ التصنيف.',true))));
  }
  if (options.length) {
    const controls = [
      label('التصنيف', select('category', options)),
      label('المبلغ بالجنيه', amount('amount')),
      label('البيان', input('note','text',{maxLength:250}))
    ];
    blocks.push(panel(admin ? 'مصروف من الخزينة' : 'مصروف من العهدة',
      form(controls, admin ? 'تسجيل الصرف' : 'إرسال للمراجعة', fields =>
        refresh('/expenses',{category:fields.category,amount:cents(fields.amount),note:fields.note},
          admin ? 'تم تسجيل المصروف من الخزينة.' : 'تم إرسال المصروف للمراجعة.',true))));
  } else {
    blocks.push(el('p', {className:'empty'}, 'إضافة مصروف تتطلب تصنيفًا متاحًا.'));
  }
  const headers = ['التصنيف','البيان','المبلغ','المصدر','الحالة'];
  if (admin) headers.push('سجّله','الإجراء');
  const rows = items.map(item => {
    const values = [categoryNames.get(item.category),item.note,money.format(item.amount / 100),
      item.source === 'cash' ? 'الخزينة' : 'عهدة المندوب', el('span', {className:'badge'}, statuses[item.status])];
    if (admin) {
      const endpoint = '/expenses/' + item.id;
      const action = item.status === 'pending' ? el('div', {className:'toolbar'},
        form([], 'اعتماد', () => refresh(endpoint + '/approve', {}, 'تم اعتماد المصروف وخصمه من العهدة.',true)),
        form([], 'رفض', () => refresh(endpoint + '/reject', {}, 'تم رفض المصروف.',true))) : '—';
      values.push(item.email,action);
    }
    return values;
  });
  return panel('المصروفات', el('div', {className:'grid'}, blocks), stockResponsiveTable(headers,rows,'سجل المصروفات'));
}

const reportKinds = {
  invoice:'المبيعات', sale_return:'المرتجعات', receipt:'التحصيلات',
  customer_refund:'الرد النقدي للعملاء', expense:'المصروفات', handover:'تسليم العهد', visit:'زيارة',
  cash_shortage:'تسوية عجز الخزينة', cash_surplus:'تسوية زيادة الخزينة',supplier_invoice:'فاتورة مورد',supplier_payment:'دفعة لمورد',supplier_return:'مرتجع لمورد',supplier_refund:'استرداد من مورد'
};
const cairoDate = new Intl.DateTimeFormat('en-CA', {timeZone:'Africa/Cairo',year:'numeric',month:'2-digit',day:'2-digit'});
const cairoTime = new Intl.DateTimeFormat('ar-EG', {timeZone:'Africa/Cairo',dateStyle:'short',timeStyle:'short'});

function businessIntelligencePanel(path,role,legacy) {
  const today=cairoDate.format(new Date()), admin=role!=='rep';
  const shift=(d,n)=>{const t=new Date(d+'T12:00:00Z');t.setUTCDate(t.getUTCDate()+n);return t.toISOString().slice(0,10);};
  const from=input('from','date',{value:shift(today,-6)}),to=input('to','date',{value:today});
  const dim=select('dimension',[['day','الأيام'],['actor','المستخدمون'],['team','فرق البيع'],['product','الأصناف'],['customer','العملاء']]);
  const notice=el('p',{className:'bi-notice',role:'status'}), output=el('div',{className:'bi-output'});
  const details=el('div',{className:'bi-details'}), legacyBody=el('div',{className:'bi-legacy',hidden:true},legacy);
  const section=el('section',{className:'bi-workspace'});
  const presets=el('div',{className:'bi-presets'});
  let selected=null,kind=null,page=1,ticket=0,tab='overview';
  const fmt=n=>n===null||n===undefined?'—':money.format(n/100);
  const integer=n=>String(n);
  const name={invoice:'فاتورة بيع',sale_return:'مرتجع بيع',receipt:'تحصيل',expense:'مصروف'};
  const dimensions={day:'اليوم',actor:'المستخدم',team:'الفريق',product:'الصنف',customer:'العميل'};
  function reset(){selected=null;kind=null;page=1;return load();}
  for(const [title,start,end] of [['اليوم',today,today],['أمس',shift(today,-1),shift(today,-1)],['آخر 7 أيام',shift(today,-6),today],['هذا الشهر',today.slice(0,7)+'-01',today]]) presets.append(el('button',{type:'button',className:'secondary',onclick:()=>{from.value=start;to.value=end;reset();}},title));
  const controls=el('div',{className:'bi-controls'},label('من',from),label('إلى',to),label('التحليل حسب',dim),el('button',{type:'button',onclick:reset},'تطبيق'));
  dim.onchange=reset;
  const content=el('div',{className:'bi-content'},presets,controls,notice,output,details);
  const tabs=el('div',{className:'crm-tabs'});
  for(const [key,title] of [['overview','مركز التحليلات'],['legacy','التقارير التفصيلية والرقابية']]){const b=el('button',{type:'button',className:'secondary',onclick:()=>{tab=key;content.hidden=key!=='overview';legacyBody.hidden=key!=='legacy';Array.from(tabs.children).forEach(x=>x.setAttribute('aria-pressed',String(x===b)));}} ,title);b.setAttribute('aria-pressed',String(key===tab));tabs.append(b);}
  section.append(el('div',{className:'v2-section-head'},el('div',{},el('h2',{},'ذكاء الأعمال والتقارير'),el('small',{},'تحليل الأداء من الحركات المرحلة · بتوقيت القاهرة'))),tabs,content,legacyBody);
  function drill(id,k){selected=id;kind=k;page=1;load(true);}
  function metric(title,key,icon,r,filter=null){const v=r.current[key],p=r.previous[key];let note=p===null||p===undefined?'لا توجد مقارنة':p===0?'الفترة السابقة: '+fmt(p):'الفترة السابقة: '+fmt(p)+' · '+((v-p)/Math.abs(p)*100).toFixed(1)+'%';if(v===null||v===undefined)note='لا توجد تكلفة مرجعية';return v2Metric(title,fmt(v),icon,filter===false?null:()=>drill(null,filter),note);}
  function render(r){
    const c=r.current;
    const metrics=[metric('صافي المبيعات','net_sales','chart',r,false),metric('إجمالي الفواتير','sales','bag',r,'invoice'),metric('المرتجعات','returns','box',r,'sale_return'),metric('التحصيلات','collections','wallet',r,'receipt'),metric('المصروفات','expenses','wallet',r,'expense'),v2Metric('عدد الفواتير',integer(c.invoices),'bag',()=>drill(null,'invoice'),'مستندات موحدة + فواتير قديمة')];
    if(admin)metrics.push(metric('هامش مرجعي (تقديري)','margin','chart',r,false));
    const cards=el('div',{className:'v2-metrics bi-metrics'},metrics);
    const caveat=admin?el('p',{className:'bi-note'},c.missing_cost?'الهامش يغطي الحركات ذات التكلفة فقط؛ '+c.missing_cost+' بندًا بلا تكلفة مرجعية.':'الهامش مرجعي وليس صافي الربح المحاسبي.'):'';
    const rows=r.groups, max=Math.max(1,...rows.flatMap(x=>[Math.abs(x.net_sales),x.collections]));
    const ranking=el('div',{className:'bi-ranking'},rows.slice(0,12).map(x=>el('button',{type:'button',className:'bi-rank',onclick:()=>drill(x.id,null)},el('div',{className:'bi-rank-label'},el('strong',{},x.label),el('bdi',{},fmt(x.net_sales))),el('div',{className:'bi-track'},el('span',{className:x.net_sales<0?'bi-negative':'',style:'width:'+Math.abs(x.net_sales)/max*100+'%'})),!['team','product'].includes(r.dimension)?el('div',{className:'bi-rank-label'},el('small',{},'تحصيل'),el('small',{},fmt(x.collections))):'',!['team','product'].includes(r.dimension)?el('div',{className:'bi-track bi-collection'},el('span',{style:'width:'+x.collections/max*100+'%'})):'',)));
    const grouped=stockResponsiveTable([dimensions[r.dimension],'صافي المبيعات','الفواتير',...(r.dimension==='product'?['صافي القطع']:[]),...(!['team','product'].includes(r.dimension)?['التحصيل']:[]),...(admin?['الهامش المرجعي']:[]),'التفاصيل'],rows.map(x=>[x.label,fmt(x.net_sales),integer(x.invoices),...(r.dimension==='product'?[integer(x.qty)]:[]),...(!['team','product'].includes(r.dimension)?[fmt(x.collections)]:[]),...(admin?[fmt(x.margin)]:[]),el('button',{type:'button',className:'secondary',onclick:()=>drill(x.id,null)},'عرض')]),'تفاصيل المقارنة');
    output.replaceChildren(el('p',{className:'bi-period'},r.from_date+' — '+r.to_date+' · مقارنة مع '+r.previous_from+' — '+r.previous_to),cards,caveat,el('div',{className:'bi-analysis'},el('div',{className:'bi-block'},el('h3',{},'مقارنة '+dimensions[r.dimension]),el('p',{className:'bi-note'},r.dimension==='team'?'الفريق المثبت وقت إنشاء الطلب، للمبيعات والمرتجعات فقط.':r.dimension==='actor'?'البيع والمرتجع لصاحب الطلب الأصلي، والتحصيل والمصروف لمسجل الحركة.':r.dimension==='product'?'صافي الكمية يشمل البونص والمرتجعات. الفاتورة متعددة الأصناف تظهر في كل صنف معني؛ لا تجمع أعدادها.':'المؤشرات حسب نطاق صلاحيات الحساب.'),rows.length?ranking:el('p',{className:'empty'},'لا توجد حركات في الفترة.'),rows.length>12?el('small',{},'أول 12 مجموعة من '+r.group_count):''),el('div',{className:'bi-block'},el('h3',{},'جدول التحليل'),rows.length?grouped:el('p',{className:'empty'},'لا توجد نتائج.'),r.group_count>rows.length?el('p',{className:'bi-note'},'عرض أول '+rows.length+' مجموعة فقط؛ استخدم التقارير التفصيلية للباقي.'):'')));
    const source=x=>x.kind==='invoice'?documentLink(path,x.document?'sales-documents':'orders',x.document||x.ref,x.document?'M-'+x.number:'فتح الفاتورة'):x.kind==='sale_return'?documentLink(path,'returns',x.ref,'فتح المرتجع'):x.customer_id?documentLink(path,'customers',x.customer_id,'كشف الحساب'):'—';
    const title=(selected?r.groups.find(x=>x.id===selected)?.label||'المجموعة المختارة':'كل الحركات')+(kind?' · '+name[kind]:'');
    const detailRows=r.items.map(x=>[cairoTime.format(new Date(x.posted_at.replace(' ','T')+'Z')),name[x.kind],x.customer||'—',x.product_name||'—',x.email,fmt(x.amount),el('bdi',{title:x.ref},x.ref.slice(0,8)),source(x)]);
    details.replaceChildren(el('div',{className:'v2-section-head'},el('h3',{},'الحركات الأصلية · '+title),el('button',{type:'button',className:'secondary',onclick:reset},'إلغاء التصفية')),el('p',{className:'bi-note'},r.count+' بند حركة مرحل · قد تتكرر الفاتورة الموحدة حسب أصنافها.'),detailRows.length?stockResponsiveTable(['الوقت','الحركة','العميل','الصنف','المستخدم','القيمة','المرجع','المصدر'],detailRows,'الحركات الأصلية'):el('p',{className:'empty'},'لا توجد حركات مطابقة.'),el('div',{className:'crm-pagination'},el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>{page--;load(true);}},'السابق'),el('span',{},page+' / '+Math.max(1,Math.ceil(r.count/r.page_size))),el('button',{type:'button',className:'secondary',disabled:page*r.page_size>=r.count,onclick:()=>{page++;load(true);}},'التالي')));
  }
  async function load(scroll=false){const t=++ticket;notice.textContent='جارٍ تحميل التحليلات…';output.setAttribute('aria-busy','true');try{const q=new URLSearchParams({from:from.value,to:to.value,dimension:dim.value,page:String(page)});if(selected!==null)q.set('group',selected);if(kind)q.set('kind',kind);const r=await api(path+'/business-intelligence?'+q);if(t!==ticket||!section.isConnected)return;render(r);notice.textContent='';if(scroll)details.scrollIntoView({block:'start'});}catch(e){if(t===ticket&&section.isConnected){notice.textContent=errorMessage(e);output.replaceChildren();details.replaceChildren();}}finally{if(t===ticket)output.removeAttribute('aria-busy');}}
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
    const report = await api(path + '/reports?' + query);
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

function cashCountsPanel(path, role, refresh) {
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
    if (role !== 'owner') return 'بانتظار المراجعة';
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
      const report = await api(path+route+'?page='+page);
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
  return panel('جرد الخزينة',snapshot,reload,entry,el('h3',{},'سجل الجرد'),history);
}

function postingPeriodPanel(path, role, refresh) {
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
      if (role === 'owner') {
        const reason = () => label('السبب',input('reason','text',{maxLength:250}));
        if (state.closed_through !== state.today) {
          elements.push(el('details',{},el('summary',{},'إقفال حتى تاريخ'),
            el('p',{},'لو اخترت تاريخ النهارده، أي ترحيل جديد هيتوقف لحد بداية بكرة أو إعادة الفتح.'),
            form([label('آخر يوم مقفول',input('through','date',{max:state.today,value:state.today})),reason()],
              'تأكيد الإقفال',fields=>refresh('/posting-period/close',
                {...fields,revision:state.revision},'تم إقفال الترحيل لغاية التاريخ المحدد.'))));
        }
        if (state.closed_through) {
          elements.push(el('details',{},el('summary',{},'رفع الإقفال'),
            el('p',{},'إعادة الفتح ترفع الإقفال الحالي عن كل الأيام اللي بيغطيها.'),
            form([reason()],'تأكيد إعادة الفتح',fields=>refresh('/posting-period/reopen',
              {...fields,revision:state.revision},'تم فتح الترحيل.'))));
        }
      }
      result.replaceChildren(...elements);
    } catch (error) {
      if (result.isConnected) status(errorMessage(error),true);
    }
  });
  return panel('إقفال الفترات التشغيلية',result);
}

function chartAccountsPanel(path, role, refresh) {
  const result = el('div');
  const editable = role === 'owner';
  const categories = {asset:'أصل',liability:'التزام',revenue:'إيراد',contra_revenue:'حساب مقابل للإيراد',expense:'مصروف'};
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
            {...fields,revision:account.revision},'تم حفظ اسم الحساب.'));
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
          return [reportKinds[row.kind],el('bdi',{},row.ref),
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
      const ledger = await api(path+'/account-ledger?'+query);
      if (!section.isConnected || request !== ticket) return;
      const metric = (label,value) => el('div',{},el('span',{},label),el('strong',{},value));
      const summary = el('div',{className:'report-metrics'},
        metric('رصيد أول الفترة',balance(ledger.opening)),
        metric('حركة مدين',format(ledger.debit)),metric('حركة دائن',format(ledger.credit)),
        metric('رصيد آخر الفترة',balance(ledger.closing)));
      const rows = ledger.entries.map(entry => [
        cairoTime.format(new Date(entry.posted_at.replace(' ','T')+'Z')),
        reportKinds[entry.kind],entry.customer || '—',entry.other_name,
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
    const balance = await api(path+'/trial-balance?'+query);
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
    analysis.replaceChildren(el('p',{},'جارٍ تحميل التحليل…'));
    try {
      const data = await api(endpoint + '/' + item.id + '/analysis');
      if (ticket !== analysisRequest || !analysis.isConnected) return;
      analysis.replaceChildren(panel('تحليل جلسة العمل',
        el('p',{},el('bdi',{},item.rep_email),' · ',trackingTime(item.started_at)),
        trackingRoutePanel(endpoint + '/' + item.id + '/route'), ...trackingAnalysisView(data,names)));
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
    listing.replaceChildren();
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
      listing.replaceChildren((typeof stockResponsiveTable==='function'?stockResponsiveTable:table)(['المندوب','بدأت','انتهت','الجلسة','حالة التتبع','آخر التقاط','استلام آخر حدث','الإجراء'],records),
        ...(records.length || data.page > 1 ? [pages] : []));
    } catch (error) {
      if (ticket === listingRequest && listing.isConnected) message.textContent = errorMessage(error);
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
  const details = el('details',{},el('summary',{},'متابعة الجلسات الميدانية'),filter,message,listing,analysis);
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
const performanceWeeks=new Map();
function performancePanel(path,role,members,refresh){
  const result=el('div',{}), choose=input('week','date',{value:performanceWeeks.get(path)||cairoDate.format(new Date())});
  const labels={visits:'الزيارات',sales:'صافي المبيعات',collections:'التحصيلات',customers:'عملاء تم اكتسابهم'};
  let requestNumber=0;
  const digits=new Intl.NumberFormat(document.documentElement.lang==='ar'?'ar-EG':'en-US');
  const fmt=(k,v)=>k==='sales'||k==='collections'?formatPiastres(v):digits.format(v);
  function render(data){
    const editable=role==='owner'&&data.end>=data.today;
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
    const regions=panel('المناطق وتوزيع المسؤولية',el('p',{className:'stock-hint'},'مناطق مسماة وليست حدوداً على الخريطة. العدد يطابق اسم المنطقة في سجل العملاء المحتملين؛ التوزيع لا يغير ملكية العملاء تلقائياً.'),...(role==='owner'?[el('details',{className:'stock-action-box'},el('summary',{},'تعيين منطقة لمندوب'),form([label('اسم المنطقة',input('name','text',{maxLength:100})),label('المندوب المسؤول',select('rep',[['','غير موزع'],...reps.map(r=>[r.id,r.email])]))],'حفظ المنطقة',f=>{performanceWeeks.set(path,data.week);return refresh('/field-territories',{name:f.name,rep:f.rep||null},'تم حفظ المنطقة.',true);}))]:[]),stockResponsiveTable(['المنطقة','المسؤول','العملاء المحتملون'],data.territories.map(t=>[t.name,t.email||'غير موزع',t.prospects]),'توزيع المناطق'));
    result.replaceChildren(el('div',{className:'field-period'},el('strong',{},data.week+' — '+data.end),el('small',{},'تقديرات للمراجعة وليست مستحقات مالية معتمدة')),metrics,config,el('p',{className:'stock-hint'},'المبيعات الصافية تنسب لمن أنشأ الطلب وتخصم المرتجعات في تاريخ ترحيلها. التحصيل ينسب لمن سجل الإيصال. الزيارات المسجلة لا تشمل GPS التلقائي.'),cards,regions);
  }
  async function load(week){const ticket=++requestNumber;const data=await api(path+'/field-performance?'+new URLSearchParams({week}));if(ticket===requestNumber&&result.isConnected)render(data);}
  queueMicrotask(()=>load(choose.value).catch(e=>{result.replaceChildren(el('p',{className:'error'},errorMessage(e)));}));
  return panel('الأداء والمستهدفات',form([label('الأسبوع',choose)],'عرض الأداء',f=>{performanceWeeks.set(path,f.week);return load(f.week);}),result);
}

function fieldWorkspace(path, field, followup, tracking, growth, performance) {
  const section=el('section',{className:'field-workspace'}), tabs=el('div',{className:'stock-tabs field-tabs'}), body=el('div',{className:'field-body'});
  const entries=[['plan','الزيارات والخطط',field.section],['followups','المتابعات',followup],['growth','اكتساب العملاء',growth],['performance','الأداء والمستهدفات',performance],...(tracking?[['gps','جلسات GPS',tracking]]:[])];
  const buttons=new Map();
  function activate(key){if(!entries.some(e=>e[0]===key))key='plan';fieldTabs.set(path,key);for(const [id,title,node] of entries){node.hidden=id!==key;buttons.get(id).setAttribute('aria-pressed',String(id===key));}if(key==='gps'&&tracking)tracking.open=true;}
  for(const [key,title,node] of entries){const button=el('button',{type:'button',className:'secondary',onclick:()=>activate(key)},title);buttons.set(key,button);tabs.append(button);body.append(node);node.fieldActivate=()=>activate(key);}
  section.append(tabs,body);activate(fieldTabs.get(path)||'plan');return section;
}
function growthPanel(path,role,members,refresh){
  const result=el('div',{}), filter=input('q','search',{placeholder:'بحث بالاسم أو المنطقة',required:false});
  const labels={new:'جديد',contacted:'تم التواصل',qualified:'مؤهل',lost:'غير مستمر',converted:'تحول لعميل'};
  const states=select('stage',[['','كل المراحل'],...Object.entries(labels)]);
  let records=[];
  function grouped(key){const groups=new Map();for(const r of records){const name=r[key];if(!groups.has(name))groups.set(name,{total:0,converted:0,qualified:0});const g=groups.get(name);g.total++;if(r.status==='converted')g.converted++;if(r.status==='qualified')g.qualified++;}return [...groups].sort((a,b)=>b[1].total-a[1].total).map(([name,g])=>[name,g.total,g.qualified,g.converted,Math.round(g.converted/g.total*100)+'%']);}
  function draw(){const visible=records.filter(r=>(!states.value||r.status===states.value)&&[r.name,r.region,r.phone].some(v=>v.toLowerCase().includes(filter.value.trim().toLowerCase())));result.replaceChildren(el('div',{className:'stock-metrics'},...Object.keys(labels).map(k=>stockMetric(labels[k],records.filter(r=>r.status===k).length,'إجمالي السجلات'))),stockResponsiveTable(['العميل المحتمل','المنطقة','المندوب','الهاتف','المرحلة','ملاحظات','الإجراءات'],visible.map(r=>{const next={new:['contacted','lost'],contacted:['qualified','lost'],qualified:role==='owner'?['converted','lost']:['lost'],lost:[],converted:[]}[r.status];return [r.name,r.region,r.email,r.phone||'—',labels[r.status],r.note||'—',el('div',{},...((role==='owner'||role==='rep')?next.map(k=>form([],labels[k],()=>refresh('/field-prospects/'+r.id+'/advance',{status:k},'تم تحديث المرحلة.',true))):[]))];}),'العملاء المحتملون'),panel('التوزيع حسب المنطقة المسجلة',stockResponsiveTable(['المنطقة','الإجمالي','مؤهل','تم التحويل','نسبة التحويل'],grouped('region'),'التوزيع الجغرافي')),...(role==='rep'?[]:[panel('أداء اكتساب العملاء حسب المندوب',stockResponsiveTable(['المندوب','الإجمالي','مؤهل','تم التحويل','نسبة التحويل'],grouped('email'),'أداء الاكتساب'))]));}
  filter.oninput=draw;states.onchange=draw;
  const controls=[label('اسم العميل المحتمل',input('name')),label('المنطقة',input('region')),label('الهاتف',input('phone','tel',{required:false,maxLength:16})),label('ملاحظات',input('note','text',{required:false,maxLength:250}))];
  if(role==='owner')controls.push(label('المندوب',select('rep',members.filter(m=>m.role==='rep').map(m=>[m.id,m.email]))));
  const create=(role==='rep'||role==='owner')?el('details',{className:'stock-action-box'},el('summary',{},'إضافة عميل محتمل'),form(controls,'حفظ العميل المحتمل',fields=>refresh('/field-prospects',fields,'تم إضافة العميل المحتمل.',true))):'';
  const section=panel('اكتساب العملاء',create,el('div',{className:'field-filter'},label('البحث',filter),label('المرحلة',states)),result);
  queueMicrotask(async()=>{try{records=(await api(path+'/field-prospects')).prospects;draw();}catch(e){result.replaceChildren(el('p',{className:'error'},errorMessage(e)));}});return section;
}
function fieldworkPanel(path, role, customers, refresh, members=[]) {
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
    if (isRep && plan.status === 'draft' && plan.items.length) controls.push(form([], 'إرسال الخطة للاعتماد', () => refresh(endpoint + '/submit',{},'تم إرسال الخطة للاعتماد.',true)));
    if (!isRep && plan.status === 'submitted') controls.push(el('div', {className:'toolbar'},form([], 'اعتماد الخطة', () => refresh(endpoint + '/approve',{},'تم اعتماد الخطة.',true)),form([label('التعديل المطلوب',input('note','text',{maxLength:250}))], 'إرجاع للتعديل', fields => refresh(endpoint + '/revise',fields,'تم إرجاع الخطة للمندوب.',true))));
    const items = stockResponsiveTable(['العميل','التاريخ','الزيارة','الإجراء'], plan.items.map(item => {
      let action = '—';
      if (isRep && plan.status === 'draft') action = form([], 'حذف من المسودة', () => refresh('/weekly-plan-items/' + item.id + '/remove',{},'تم حذف الموعد من المسودة.',true));
      else if (isRep && plan.status === 'approved' && item.visit_date === data.today && !item.visit_id) action = el('details',{className:'stock-action-box'},el('summary',{},'تسجيل الزيارة المخططة'),form([notesField()], 'تأكيد الزيارة', fields => recordVisit({plan_item:item.id,notes:fields.notes},data.location_required,'تم تسجيل الزيارة على الخطة.')));
      const state=item.visit_id?'تمت':plan.status!=='approved'?'غير معتمدة':item.visit_date<data.today?'فات موعدها':item.visit_date===data.today?'اليوم':'قادمة';
      return [item.customer,item.visit_date,state,action];
    }),'بنود الخطة');
    return el('article',{className:'field-plan'},el('div',{className:'v2-section-head'},el('strong',{},isRep?'خطتك الأسبوعية':plan.email),el('span',{className:'badge'},statuses[plan.status])),el('small',{},'مخطط '+plan.items.length+' · منفذ '+plan.completed),...controls,items);
  }
  function render(raw){
    const data=selectedRep?{...raw,plans:raw.plans.filter(p=>p.rep===selectedRep),visits:raw.visits.filter(v=>v.rep===selectedRep)}:raw;
    const relevant=isRep?[]:reps.filter(r=>!selectedRep||r.id===selectedRep);
    const progress=fieldProgress(data,relevant);
    const target=isRep?data.target:progress.target;
    const pct=target?Math.round(progress.actual/target*100):null;
    const controls=[]; const plan=data.plans[0];
    if(isRep&&customers.length&&(!plan||plan.status==='draft')&&data.end>=data.today){const first=data.today>data.week?data.today:data.week;controls.push(el('details',{className:'stock-action-box'},el('summary',{},'إضافة زيارة للخطة'),form([picker('العميل'),label('تاريخ الزيارة',input('date','date',{value:first,min:first,max:data.end}))],'إضافة للخطة',fields=>refresh('/weekly-plan-items',clean(fields),'تمت إضافة الزيارة للخطة.',true))));}
    if(isRep&&customers.length&&data.today>=data.week&&data.today<=data.end)controls.push(el('details',{className:'stock-action-box'},el('summary',{},'تسجيل زيارة خارج الخطة'),form([picker('العميل'),notesField()],'تسجيل زيارة خارج الخطة',fields=>recordVisit(fields,data.location_required,'تم تسجيل الزيارة.'))));
    if(role==='owner'&&data.end>=data.today){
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
  async function load(selected){const ticket=++requestNumber;const data=await api(path+'/fieldwork?'+new URLSearchParams({week:selected}));if(ticket!==requestNumber||!result.isConnected)return;cached=data;render(data);}
  const filterForm=form([label('الأسبوع',choose)],'عرض الأسبوع',async fields=>{await load(fields.week);fieldWeeks.set(path,fields.week);});filterForm.className='report-filters';
  queueMicrotask(()=>load(week).catch(error=>{if(result.isConnected)result.replaceChildren(el('p',{className:'error'},errorMessage(error)));}));
  return {section:panel('مركز الزيارات',el('div',{className:'field-filter'},filterForm,...(!isRep?[label('المندوب',repFilter)]:[])),result),async openToday(){const day=cairoDate.format(new Date());choose.value=day;await load(day);fieldWeeks.set(path,day);}};
}

function followupsPanel(path, customers, refresh) {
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
    if (!item.completed_at) {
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
    const data = await api(path + '/followups?' + new URLSearchParams({status:filter}));
    if (ticket !== requestNumber || !result.isConnected) return;
    result.replaceChildren(stockResponsiveTable(['العميل','الموعد','السبب','البيان','المصدر','الحالة','النتيجة','الإجراء'],
      data.items.map(item => row(item,data))));
  }

  const controls = customers.length ? [form([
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

function receivablesPanel(path, role, accounts, refresh, members, config, access) {
  const canCollect=access?.write==null||access.write.includes('collections');
  const required=config?.settings?.required_contact||[];
  const saved=receivableFilters.get(path)||{status:'all',search:'',rep:'',contact:'all'};
  const query=input('search','search',{required:false,value:saved.search||'',maxLength:120,placeholder:'الاسم، الهاتف، العنوان أو الكود'});query.setAttribute('aria-label','بحث العملاء');
  const balance=select('status',[['all','كل الأرصدة'],['due','مستحق عليهم'],['credit','لصالحهم'],['zero','رصيد صفر']],saved.status);
  const contact=select('contact',[['all','كل البيانات'],['missing','بيانات ناقصة'],['complete','هاتف وعنوان مكتملان']],saved.contact||'all');
  const activity=select('activity',[['all','كل العملاء'],['inactive','لم يشتروا منذ الفترة'],['recent','اشتروا خلال الفترة'],['never','بدون فاتورة بيع سابقة']],saved.activity||'all');
  const days=select('days',[['30','30 يومًا'],['60','60 يومًا'],['90','90 يومًا'],['180','180 يومًا']],saved.days||'30');
  const reps=select('rep',[['','كل المناديب']]);
  const metrics=el('div',{className:'crm-metrics'}), result=el('div',{className:'crm-results'}), footer=el('div',{className:'crm-pagination'});
  const count=el('p',{className:'crm-count'}); count.setAttribute('role','status');
  let requestNumber=0,timer,page=1,repValue=saved.rep||'';
  const section=el('section',{className:'crm-directory'});
  const quick=(title,icon,fn)=>el('button',{type:'button',className:'secondary crm-action',onclick:fn},uiIcon(icon),title);
  const refreshButton=quick('تحديث','refresh',()=>load(page));
  const create=role==='owner'?el('details',{className:'crm-create'},el('summary',{},uiIcon('plus'),'إضافة عميل'),form([label('اسم العميل',input('name')),label('رقم الهاتف',input('phone','tel',{required:required.includes('phone'),maxLength:40})),label('العنوان',input('address','text',{required:required.includes('address'),maxLength:250})),label('المندوب',select('rep',[['','بدون تعيين'],...members.filter(m=>m.role==='rep').map(m=>[m.id,m.email])]))],'حفظ العميل',fields=>refresh('/customers',fields,'تم تسجيل العميل.'))):'';
  const importBox=role==='owner'?(()=>{
    const text=el('textarea',{rows:4,placeholder:'اسم العميل\tالهاتف\tالعنوان',maxLength:8000});
    const file=input('workbook','file',{required:false,accept:'.xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
    const sheet=select('sheet',[]), nameCol=select('name_column',[]), phoneCol=select('phone_column',[]), addressCol=select('address_column',[]);
    const mapping=el('div',{hidden:true,className:'crm-filters'},label('ورقة العمل',sheet),label('عمود الاسم',nameCol),label('عمود الهاتف',phoneCol),label('عمود العنوان',addressCol));
    const rep=select('import_rep',[['','بدون تعيين'],...members.filter(m=>m.role==='rep').map(m=>[m.id,m.email])]);
    const preview=el('div',{}),msg=el('small',{className:'stock-hint'});msg.setAttribute('role','status');
    let items=[], sourceRows=[], workbook=null, encoded='', revision=0, loading=false;
    const submit=el('button',{type:'button',disabled:true,onclick:async()=>{submit.disabled=true;prepare.disabled=true;try{await refresh('/customers/import',{items,rep:rep.value||null},'تم استيراد العملاء.',true);}catch(e){msg.textContent=errorMessage(e);prepare.disabled=false;items=[];}}},'اعتماد الاستيراد');
    const invalidate=()=>{revision++;items=[];preview.replaceChildren();submit.disabled=true;msg.textContent=''};
    function display(rows, issues=new Map()){
      const printable=v=>v===null?'قيمة غير نصية':v||'—';
      preview.replaceChildren(stockResponsiveTable(['الصف','الاسم','الهاتف','العنوان','التحقق'],rows.map((x,i)=>[String(sourceRows[i]),printable(x.name),printable(x.phone),printable(x.address),issues.get(i)||'—']),'معاينة العملاء'));
    }
    function choose(control,headers,optional,aliases){
      const choices=headers.map((header,i)=>[String(i),String(i+1)+' · '+(header||'بدون عنوان')]);
      control.replaceChildren(el('option',{value:''},optional?'بدون عمود':'اختر العمود'),...choices.map(([v,t])=>el('option',{value:v},t)));
      const match=headers.findIndex(h=>typeof h==='string'&&aliases.includes(h.trim().toLowerCase()));
      if(match>=0)control.value=String(match);
    }
    async function loadSheet(index){
      invalidate();workbook=null;mapping.hidden=true;loading=true;prepare.disabled=true;
      const ticket=revision;msg.textContent='جارٍ قراءة ملف Excel…';
      try{
        const result=await api(path+'/customers/import/workbook',{file:encoded,sheet:index});
        if(ticket!==revision)return;
        workbook=result;sheet.replaceChildren(...result.sheets.map((title,i)=>el('option',{value:String(i)},title)));sheet.value=String(index);
        choose(nameCol,result.headers,false,['اسم العميل','الاسم','العميل','name','customer','customer name']);
        choose(phoneCol,result.headers,true,['الهاتف','رقم الهاتف','الموبايل','رقم الموبايل','phone','mobile']);
        choose(addressCol,result.headers,true,['العنوان','address']);
        mapping.hidden=false;msg.textContent=result.rows.length+' صف — اختر الأعمدة ثم اعرض المعاينة.';
      }catch(e){if(ticket===revision)msg.textContent=errorMessage(e);}
      finally{if(ticket===revision){loading=false;prepare.disabled=false;}}
    }
    file.onchange=async()=>{
      invalidate();workbook=null;encoded='';mapping.hidden=true;text.value='';loading=false;prepare.disabled=false;
      const selected=file.files[0];if(!selected)return;
      if(!selected.name.toLowerCase().endsWith('.xlsx')||selected.size>512*1024){msg.textContent=errors.invalid_customer_workbook;return;}
      const ticket=revision;loading=true;prepare.disabled=true;
      try{const bytes=new Uint8Array(await selected.arrayBuffer());if(ticket!==revision)return;encoded=btoa(Array.from(bytes,b=>String.fromCharCode(b)).join(''));await loadSheet(0);}
      catch(e){if(ticket===revision){msg.textContent=errors.invalid_customer_workbook;loading=false;prepare.disabled=false;}}
    };
    sheet.onchange=()=>loadSheet(Number(sheet.value));
    nameCol.onchange=phoneCol.onchange=addressCol.onchange=rep.onchange=()=>{if(!loading)invalidate();};
    text.oninput=()=>{invalidate();file.value='';encoded='';workbook=null;mapping.hidden=true;loading=false;prepare.disabled=false;};
    const prepare=el('button',{type:'button',className:'secondary',onclick:async()=>{
      invalidate();if(loading)return;let data;
      if(workbook){
        const columns=[nameCol.value,phoneCol.value,addressCol.value];const mapped=columns.filter(v=>v!=='');
        if(!columns[0]||new Set(mapped).size!==mapped.length){msg.textContent='اختر عمود الاسم وأعمدة مختلفة لباقي الحقول.';return;}
        sourceRows=workbook.rows.map(r=>r.row);
        data=workbook.rows.map(r=>Object.fromEntries(['name','phone','address'].map((key,i)=>[key,columns[i]===''?'':r.cells[Number(columns[i])]])));
      }else{
        const rows=text.value.replace(/\r/g,'').split('\n').filter(x=>x.trim()).map(x=>x.split('\t').map(c=>c.trim()));
        if(!rows.length||rows.length>20||rows.some(x=>x.length!==3||!x[0])){msg.textContent='انسخ من 1 إلى 20 صفًا: الاسم، الهاتف، العنوان.';return;}
        sourceRows=rows.map((_,i)=>i+1);data=rows.map(([name,phone,address])=>({name,phone,address}));
      }
      display(data);const ticket=revision;msg.textContent='جارٍ التحقق من الصفوف والتكرار…';
      try{
        const result=await api(path+'/customers/import/preview',{items:data,rep:rep.value||null});
        if(ticket!==revision)return;
        const issues=new Map(result.errors.map(e=>[e.index,errors[e.error]||'راجع قيمة الحقل: '+e.error]));
        display(data,issues);msg.textContent=result.valid_count+' صالح من '+result.count+' — '+(issues.size?'صحّح الأخطاء قبل الاعتماد. لن يتم حفظ أي صف.':'تم التحقق، يمكنك الاعتماد.');
        if(!issues.size){items=data;submit.disabled=false;}
      }catch(e){if(ticket===revision)msg.textContent=errorMessage(e);}
    }},'معاينة قبل الحفظ');
    return el('details',{className:'crm-create'},el('summary',{},'استيراد عملاء من Excel'),el('p',{className:'stock-hint'},'ارفع XLSX حتى 512 كيلوبايت، 100 عميل و30 عمودًا. الصف الأول عناوين، والهاتف يجب أن يكون نصًا للحفاظ على الأصفار. لا تُقرأ المعادلات. أو انسخ حتى 20 صفًا دون عناوين.'),label('ملف Excel',file),mapping,label('البيانات المنسوخة',text),label('المندوب',rep),el('div',{className:'toolbar'},prepare,submit),msg,preview);
  })():'';
  function render(data){
    const summary=data.summary;
    const metric=(title,value,status,detail)=>el('button',{type:'button',className:'crm-metric',onclick:()=>{balance.value=status;load(1);}},el('small',{},title),el('strong',{},value),el('small',{},detail));
    metrics.replaceChildren(metric('العملاء',String(summary.all_count),'all','ضمن البحث والفلاتر'),metric('مستحق على العملاء',money.format(summary.due/100),'due',summary.due_count+' عميل'),metric('رصيد لصالح العملاء',money.format(summary.credit/100),'credit',summary.credit_count+' عميل'),metric('بلا رصيد',String(summary.zero_count),'zero','عميل'));
    count.textContent=data.count+' نتيجة · '+(data.count?((data.page-1)*data.page_size+1)+'–'+Math.min(data.page*data.page_size,data.count):'0');
    result.replaceChildren(...(data.items.length?data.items.map(item=>{
      const missing=[!item.phone?'الهاتف':null,!item.address?'العنوان':null].filter(Boolean);
      const name=el('button',{type:'button',className:'crm-name',onclick:()=>accounts.open(item.id)},item.name,uiIcon('arrow'));
      const ident=el('div',{className:'crm-ident'},el('span',{className:'crm-avatar'},item.name.trim().slice(0,2)),el('div',{},name,el('small',{},item.rep_email||'بدون تعيين'),el('small',{},item.address||'العنوان غير مسجل')));
      const info=el('div',{className:'crm-row-info'},el('small',{},'الهاتف'),el('bdi',{},item.phone||'—'),el('small',{},'آخر زيارة: '+(item.last_visit||'—')),el('small',{},'آخر بيع: '+(item.last_purchase?cairoDate.format(new Date(item.last_purchase.replace(' ','T')+'Z')):'لا توجد فاتورة')) ,item.last_receipt_at?el('small',{},'آخر تحصيل: '+money.format(item.last_receipt_amount/100)+' · '+cairoDate.format(new Date(item.last_receipt_at.replace(' ','T')+'Z'))):'',missing.length?el('small',{className:'crm-missing'},'ناقص: '+missing.join('، ')):'');
      const debt=el('div',{className:'crm-debt'},el('small',{},item.balance>0?'مستحق عليه':item.balance<0?'رصيد لصالحه':'الرصيد'),el('strong',{className:item.balance>0?'crm-due':''},money.format(Math.abs(item.balance)/100)),el('small',{},'متابعة تحصيل: '+(item.next_followup||'—')));
      return el('article',{className:'crm-customer-row'},ident,info,debt,el('div',{className:'crm-row-actions'},quick('الملف','users',()=>accounts.open(item.id)),...(canCollect?[quick('تحصيل','wallet',()=>accounts.open(item.id,'receipt'))]:[]),quick('كشف حساب','chart',()=>accounts.open(item.id,'statement'))));
    }):[el('div',{className:'crm-empty'},uiIcon('users'),el('strong',{},'لا توجد نتائج مطابقة'),el('small',{},'غيّر البحث أو الفلاتر.'),quick('مسح الفلاتر','refresh',reset))]));
    const pages=Math.max(1,Math.ceil(data.count/data.page_size));
    footer.replaceChildren(el('button',{type:'button',className:'secondary',disabled:page<=1,onclick:()=>load(page-1)},'السابق'),el('span',{},'صفحة '+page+' من '+pages),el('button',{type:'button',className:'secondary',disabled:page>=pages,onclick:()=>load(page+1)},'التالي'));
  }
  function reset(){query.value='';balance.value='all';contact.value='all';activity.value='all';days.value='30';repValue='';reps.value='';load(1);}
  async function load(destination=1){
    clearTimeout(timer);const ticket=++requestNumber;
    const fields={status:balance.value,search:query.value,contact:contact.value,rep:repValue,activity:activity.value,days:days.value};
    const params=new URLSearchParams({status:fields.status,search:fields.search,contact:fields.contact,activity:fields.activity,days:fields.days,page:String(destination)});if(role!=='rep'&&fields.rep)params.set('rep',fields.rep);
    count.textContent='جارٍ تحميل العملاء…';result.setAttribute('aria-busy','true');footer.replaceChildren();
    try{const data=await api(path+'/receivables?'+params);if(ticket!==requestNumber||!section.isConnected)return;page=data.page;reps.replaceChildren(el('option',{value:''},'كل المناديب'),...data.reps.map(rep=>el('option',{value:rep.id},rep.email)));reps.value=repValue;receivableFilters.set(path,fields);filterDetails.querySelector('summary').textContent='الفلاتر'+((fields.status!=='all'||fields.contact!=='all'||fields.activity!=='all'||fields.rep)?' • نشطة':'');render(data);}
    catch(error){if(ticket===requestNumber&&section.isConnected){count.textContent=errorMessage(error);metrics.replaceChildren();result.replaceChildren(quick('إعادة المحاولة','refresh',()=>load(destination)));}}
    finally{if(ticket===requestNumber)result.removeAttribute('aria-busy');}
  }
  query.oninput=()=>{clearTimeout(timer);requestNumber++;timer=setTimeout(()=>load(1),300);};balance.onchange=contact.onchange=activity.onchange=days.onchange=()=>load(1);reps.onchange=()=>{repValue=reps.value;load(1);};
  const filterDetails=el('details',{className:'crm-filter-details',open:!!(saved.status!=='all'||saved.contact&&saved.contact!=='all'||saved.activity&&saved.activity!=='all'||saved.rep)},el('summary',{},'الفلاتر'),el('div',{className:'crm-filters'},label('الرصيد',balance),label('اكتمال التواصل',contact),label('نشاط الشراء',activity),label('فترة نشاط الشراء',days),...(role!=='rep'?[label('المندوب',reps)]:[]),quick('مسح','close',reset)));
  section.append(el('div',{className:'crm-title'},el('div',{},el('h2',{},'دليل العملاء'),el('small',{},'العملاء والأرصدة والمتابعات في مكان واحد')),refreshButton),el('div',{className:'crm-searchbar'},label('بحث العملاء',query),filterDetails),role==='owner'?el('div',{className:'crm-create-actions'},create,importBox):'',metrics,count,result,footer,accounts.section);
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

function salesComposer(path,data,locations,refresh,kind) {
  const quote=kind==='quotations', products=data.products.filter(p=>p.active), basket=new Map();
  const section=el('section',{className:'sales-composer'});
  if(!data.customers.length||!products.length){section.append(el('h2',{},quote?'عرض سعر جديد':'طلب جديد'),el('p',{className:'empty'},'أضف عميلًا وصنفًا نشطًا ضمن صلاحياتك أولًا.'));return section;}
  const customer=select('customer',data.customers.map(c=>[c.id,c.name]));
  const customerSearch=input('customer_search','search',{required:false,placeholder:'بحث باسم العميل'});
  const source=select('stock_source',locations);
  const date=quote?input('valid_until','date',{required:false,min:cairoDate.format(new Date())}):input('expected_delivery_on','date',{required:false});
  const search=input('product_search','search',{required:false,placeholder:'ابحث باسم الصنف أو المعرّف'});
  const category=select('category',[['all','كل التصنيفات'],['none','بدون تصنيف'],...(data.product_categories||[]).map(c=>[c.id,c.name])]);
  const catalog=el('div',{className:'sale-catalog'}), cart=el('div',{className:'sale-cart'}), totals=el('div',{className:'sale-totals'});
  const summary=el('div',{className:'sale-summary'}), message=el('p',{className:'sale-message'});message.setAttribute('role','status');
  const review=el('dialog',{className:'sale-review'}); const reviewBody=el('div',{className:'sale-review-body'});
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
  const subtotal=()=>Array.from(basket.values()).reduce((sum,x)=>sum+lineValue(x),0);
  const total=()=>subtotal()-docValue();
  const btn=(title,fn,cls='secondary')=>el('button',{type:'button',className:cls,onclick:fn},title);
  let pending=null,busy=false;
  function productList(){
    const q=orderSearchText(search.value), cat=category.value;
    const matching=products.filter(p=>(cat==='all'||(cat==='none'?!p.category:p.category===cat))&&orderSearchText([p.name,p.id].join(' ')).includes(q));
    catalog.replaceChildren(...(matching.length?matching.slice(0,60).map(p=>{
      const stock=available(p);const add=btn(basket.has(p.id)?'مضاف ✓':'+ إضافة',()=>{if(!basket.has(p.id)&&basket.size<30){basket.set(p.id,{p,qty:1,discount:0,unit:'piece',bonus:0});renderCart();productList();}});add.disabled=basket.has(p.id)||basket.size>=30||busy;
      return el('div',{className:'sale-product'},el('div',{},el('strong',{},p.name),el('small',{},price(unitPrice(p))+(quote||stock===null?'':' · متاح '+stock))),add);
    }):[el('p',{className:'empty'},'لا توجد أصناف مطابقة')]),...(matching.length>60?[el('small',{},'أول 60 نتيجة؛ استخدم البحث لتضييق القائمة.')]:[]));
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
    const discount=amount('discount',String(x.discount/100));discount.required=false;discount.setAttribute('aria-label','خصم القطعة '+x.p.name);
    function change(){x.qty=qty.valueAsNumber;x.unit=unit.value;x.bonus=bonus.value===''?0:bonus.valueAsNumber;x.discount=discount.value===''?0:discount.checkValidity()?cents(discount.value):NaN;lineTotal.textContent=Number.isFinite(lineValue(x))?price(lineValue(x)):'—';updateTotal();}
    qty.oninput=discount.oninput=bonus.oninput=change;unit.onchange=change;
    const remove=btn('حذف',()=>{basket.delete(x.p.id);renderCart();productList();});remove.disabled=busy;qty.disabled=busy;
    return el('div',{className:'sale-cart-row'},el('div',{},el('strong',{},x.p.name),el('small',{},price(unitPrice(x.p))+' / قطعة')),label('الكمية',qty),label('وحدة البيع',unit),...(canDiscount?[label('خصم القطعة (ج.م)',discount)]:[]),...(canBonus?[label('بونص (قطع)',bonus)]:[]),el('div',{className:'commercial-line-total'},el('small',{},'صافي البند قبل الخصم العام'),lineTotal),remove);
  }):[el('p',{className:'empty'},'اختار الأصناف لإضافتها هنا.') ]));updateTotal();}
  function openReview(){
    if(reviewButton.disabled)return;
    const lines=Array.from(basket.values()).map(x=>({product:x.p.id,qty:x.qty,unit:x.unit,expected_pack_size:x.unit==='carton'?x.p.pack_size:1,bonus_qty:x.bonus,expected_unit_price:unitPrice(x.p),discount_per_unit:x.discount}));
    pending={customer:customer.value,lines,document_discount:docValue()};
    if(quote){if(date.value)pending.valid_until=date.value;}else{pending.stock_source=source.value;if(data.flow.fulfillment&&date.value)pending.expected_delivery_on=date.value;}
    if(direct&&canCollect&&payment.value){if(!payment.checkValidity()||cents(payment.value)<=0){payment.reportValidity();return;}pending.receipt_amount=cents(payment.value);}
    if((quote||data.flow.fulfillment)&&!date.checkValidity()){date.reportValidity();return;}
    const warnings=!quote&&(!data.flow.approval)?Array.from(basket.values()).filter(x=>available(x.p)!==null&&shipped(x)>available(x.p)):[];
    reviewBody.replaceChildren(el('h3',{},data.customers.find(c=>c.id===customer.value)?.name||''),el('p',{},'مستند موحد · '+lines.length+' بند'),...Array.from(basket.values()).map(x=>el('div',{className:'sale-review-line'},el('span',{},x.p.name+' × '+x.qty+(x.unit==='carton'?' كرتونة':' قطعة')+(x.bonus?' + '+x.bonus+' بونص':'')),el('strong',{},price(lineValue(x))))),el('div',{className:'sale-review-line'},el('strong',{},'الصافي بعد خصم المستند'),el('strong',{},price(total()))),...(pending.receipt_amount?[el('p',{},'تحصيل على حساب العميل: '+price(pending.receipt_amount))]:[]),...(warnings.length?[el('p',{className:'error'},'المخزون المتاح غير كافٍ لبعض الأصناف. راجع الكميات.')]:[]));
    confirm.disabled=!!warnings.length;message.textContent='';review.showModal();
  }
  confirm.onclick=async()=>{if(!pending||busy)return;busy=true;confirm.disabled=true;back.disabled=true;message.textContent='جارٍ الحفظ…';
    try{await refresh('/sales-documents/'+kind,pending,'تم حفظ المستند الموحد بنجاح.',true);review.close();basket.clear();pending=null;}
    catch(e){message.textContent=errorMessage(e);confirm.disabled=false;}
    finally{busy=false;back.disabled=false;updateTotal();}
  };
  review.oncancel=e=>{if(busy)e.preventDefault();};
  customerSearch.oninput=()=>{const selected=customer.value,q=orderSearchText(customerSearch.value);const matches=data.customers.filter(c=>orderSearchText(c.name).includes(q)||c.id===selected);customer.replaceChildren(...matches.map(c=>el('option',{value:c.id},c.name)));customer.value=matches.some(c=>c.id===selected&&orderSearchText(c.name).includes(q))?selected:(matches.find(c=>orderSearchText(c.name).includes(q))?.id||'');renderCart();productList();};
  customer.onchange=()=>{renderCart();productList();};docDiscount.oninput=updateTotal;source.onchange=productList;search.oninput=category.onchange=productList;
  summary.append(totals,reviewButton);review.append(el('h2',{},'مراجعة المستند الموحد'),reviewBody,message,el('div',{className:'sale-review-actions'},back,confirm));
  section.append(el('div',{className:'v2-section-head'},el('div',{},el('h2',{},quote?'عرض سعر جديد':'طلب جديد'),el('small',{},'مستند واحد · بنود متعددة'))),el('div',{className:'sale-setup'},label('بحث العميل',customerSearch),label('العميل',customer),...(!quote?[label('مصدر البضاعة',source)]:[]),...(quote||data.flow.fulfillment?[label(quote?'صالح حتى':'ميعاد التسليم',date)]:[])),el('div',{className:'sale-workspace'},el('div',{className:'sale-pane'},el('h3',{},'دليل الأصناف'),el('div',{className:'sale-filters'},label('بحث',search),label('التصنيف',category)),catalog),el('div',{className:'sale-pane'},el('h3',{},'الأصناف المختارة'),cart)),...(canDiscount?[label('خصم إجمالي المستند (ج.م)',docDiscount)]:[]),...(direct&&canCollect?[label('تحصيل مصاحب (ج.م) · اختياري',payment)]:[]),summary,review);
  productList();renderCart();return section;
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
    const actions = [];
    if (quote.status === 'issued') {
      const conversion = [label('مصدر البضاعة',select('stock_source',locations))];
      if (data.flow.fulfillment) conversion.push(deliveryDateField());
      actions.push(form(conversion, 'تحويل لطلب', fields =>
        refresh(endpoint + '/convert',fields,'تم تحويل عرض السعر لطلب بالسعر المعروض.',true)));
    }
    if (quote.status === 'issued' || quote.status === 'expired') {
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
  function render(){const q=orderSearchText(search.value);const filtered=rows.filter((row,i)=>(!state.value||grouped[i].status===state.value)&&orderSearchText(row[1]+' '+row[2]).includes(q));records.replaceChildren(salesRecords(headers,filtered,{title:1,description:2,amount:5,state:7,action:8,details:[0,3,4,6]}));}
  search.oninput=state.onchange=render;render();
  return panel('عروض الأسعار', ...controls,el('h3',{},'سجل عروض الأسعار'),el('div',{className:'sale-filters'},label('بحث',search),label('الحالة',state)), records);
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

function todayPanel(path, shortcuts, refresh, canCollect = true) {
  const result = el('div', {className:'daily-result'});
  const actions = el('div',{className:'v2-quick'},shortcuts.map(([title,open],i) =>
    el('button',{type:'button',className:'secondary',onclick:open},uiIcon(['bag','wallet','pin','clock','box','wallet','wallet'][i]),title)));
  const section = el('section',{className:'v2-daily'},el('div',{className:'v2-section-head'},el('div',{},el('h2',{},'مركز التشغيل الميداني'),el('small',{},'مهامك ومؤشراتك اليوم')),el('button',{type:'button',className:'secondary v2-icon-button',title:'تحديث اليوم',onclick:()=>load().catch(error=>status(errorMessage(error),true))},uiIcon('refresh'))),actions,result);

  async function load() {
    const data = await api(path + '/today');
    if (!result.isConnected) return;
    const metrics=el('div',{className:'v2-metrics'},
      v2Metric('زيارات اليوم',String(data.visits),'pin',shortcuts[2][1],data.completed_planned+' / '+data.planned_count+' من الخطة'),
      v2Metric('تحصيل اليوم',money.format(data.collected/100),'wallet',shortcuts[1][1]),
      v2Metric('متابعات مستحقة',String(data.followups_due),'clock',shortcuts[3][1]),
      v2Metric('العهدة النقدية',money.format(data.custody/100),'wallet',shortcuts[5][1],'المتاح للتسليم: '+money.format(data.available_custody/100)));
    const appointments=el('div',{className:'v2-task-list'},data.pending_planned.length?data.pending_planned.map(item=>v2Task(item.customer,'زيارة','pin',shortcuts[2][1])):el('p',{className:'empty v2-empty'},'لا توجد زيارات مخططة متبقية.'));
    const followups=el('div',{className:'v2-task-list'},data.followup_preview.length?data.followup_preview.map(item=>el('button',{type:'button',className:'v2-task',onclick:shortcuts[3][1]},uiIcon('clock'),el('span',{},item.customer_name,el('small',{},item.note)),el('bdi',{},item.due_date),uiIcon('arrow'))):el('p',{className:'empty v2-empty'},'لا توجد متابعات مستحقة.'));
    const deliveryEditor = el('section',{id:'today-delivery-form',hidden:true,tabIndex:-1});
    let selectedButton;
    function deliveryAction(item) {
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
            deliveryForm(item.id,refresh,canCollect),close);
          deliveryEditor.hidden = false;
        }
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
    result.replaceChildren(el('p',{className:'daily-date'},data.date),metrics,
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

function inboxPanel(path, goTo, setCount) {
  const results = el('div',{className:'inbox-results'});
  const filter = select('status',[['all','كل الإشعارات'],['unread','غير المقروءة']]);
  const markAll = el('button',{type:'button',className:'secondary'},'قراءة الكل');
  let page = 1;
  let serial = 0;

  async function load(destination = 1) {
    const ticket = ++serial;
    const data = await api(path + '/notifications?' + new URLSearchParams({status:filter.value,page:String(destination)}));
    if (ticket !== serial || !results.isConnected) return;
    if (!data.items.length && destination > 1) {
      await load(destination-1);
      return;
    }
    page = destination;
    setCount(data.unread);
    markAll.disabled = !data.unread;
    const rows = data.items.map(item => {
      const [label] = notificationLabels[item.kind];
      const action = item.incident ? (item.kind === 'stock_dispatch.incident_reported' ? 'فتح البلاغ' : 'فتح القرار')
        : (item.transfer ? 'فتح الشحنة' : 'فتح القسم');
      const open = el('button',{type:'button',className:'secondary',onclick:() =>
        change(async () => {
          await openItem(item);
          await load(page);
        })},action);
      const read = !item.read_at ? [el('button',{type:'button',className:'secondary',onclick:() =>
        change(async () => {
          await api(path + '/notifications/' + item.id + '/read',{});
          await load(page);
        })},'تمت القراءة')] : [];
      return [label,item.detail || '—',
        cairoTime.format(new Date(item.created.replace(' ','T')+'Z')),
        item.read_at ? 'مقروء' : el('span',{className:'badge'},'جديد'),el('div',{className:'toolbar'},open,...read)];
    });
    const previous = el('button',{type:'button',className:'secondary',disabled:page<=1,
      onclick:() => change(() => load(page-1))},'السابق');
    const next = el('button',{type:'button',className:'secondary',disabled:page*data.page_size>=data.count,
      onclick:() => change(() => load(page+1))},'التالي');
    const pages = data.count>data.page_size
      ? el('div',{className:'toolbar report-pager'},previous,el('span',{},'صفحة '+page),next) : '';
    results.replaceChildren(table(['الإشعار','التفاصيل','الوقت','الحالة','الإجراء'],rows),pages);
  }

  async function openItem(item) {
    await goTo(notificationLabels[item.kind][1],item);
    if (!item.read_at) {
      try { await api(path + '/notifications/' + item.id + '/read',{}); }
      catch (error) { if (error.message !== 'notification_not_found') throw error; }
    }
  }

  async function change(action) {
    try { await action(); }
    catch (error) { if (results.isConnected) status(errorMessage(error),true); }
  }
  filter.onchange = () => change(() => load());
  markAll.onclick = () => change(async () => {
    await api(path + '/notifications/all/read',{});
    await load();
  });
  const update = el('button',{type:'button',className:'secondary',onclick:() => change(() => load(page))},'تحديث');
  const tools = el('div',{className:'toolbar inbox-tools'},label('عرض',filter),update,markAll);
  queueMicrotask(() => change(() => load()));
  return {
    section:panel('الإشعارات',phoneNotifications(path),tools,results),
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
      const ticket = serial;
      try {
        const data = await api(path+'/notifications?status=unread');
        if (ticket === serial && results.isConnected) setCount(data.unread);
      } catch { /* The manual refresh continues to show connection errors. */ }
    }
  };
}

// Shared V2 workspace shell. Existing panels and authorization stay intact.
const navIcons = {today:'dashboard',reports:'chart',customers:'users',sales:'bag',field:'pin',finance:'wallet',notifications:'bell',inventory:'box',procurement:'truck',settings:'settings'};
const iconPaths = {
 dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 chart:'M3 3v18h18 M7 16v-4 M12 16V7 M17 16V4', users:'M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2 M9.5 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M17 4a4 4 0 0 1 0 7 M21 21v-2a4 4 0 0 0-3-4',
 bag:'M4 7h16l1 14H3z M8 8V6a4 4 0 0 1 8 0v2',pin:'M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z M12 7a3 3 0 1 0 0 6 3 3 0 0 0 0-6',wallet:'M20 7V5H4a2 2 0 0 0-2 2v12h20V9H5 M22 12h-6v4h6',bell:'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9 M10 21h4',box:'M12 2 22 7v10l-10 5-10-5V7z M2 7l10 5 10-5 M12 12v10 M7 4.5l10 5',truck:'M2 5h13v13H2z M15 10h4l3 4v4h-7 M7 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4 M18 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4',settings:'M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2 M12 5a7 7 0 1 0 0 14 7 7 0 0 0 0-14 M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6',menu:'M4 6h16 M4 12h16 M4 18h16',plus:'M12 5v14 M5 12h14',arrow:'M9 18l6-6-6-6',refresh:'M20 10a8 8 0 1 0-2 8 M20 4v6h-6',close:'M6 6l12 12 M6 18 18 6',sun:'M12 3v2 M12 19v2 M3 12h2 M19 12h2 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2 M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10',clock:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18 M12 7v5l3 2'};
function uiIcon(name) {
  const ns='http://www.w3.org/2000/svg';
  const svg=document.createElementNS(ns,'svg');
  for(const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'1.65','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true',class:'v2-icon'})) svg.setAttribute(k,v);
  const path=document.createElementNS(ns,'path'); path.setAttribute('d',iconPaths[name]||iconPaths.dashboard); svg.append(path); return svg;
}
function companyNavigation(path, groups, identity, role, config) {
  if(config?.order) groups=[...groups].sort((a,b)=>config.order.indexOf(a[0])-config.order.indexOf(b[0]));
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
  function drawer(opened) { nav.classList.toggle('is-open',opened); shade.hidden=!opened; drawerToggle.setAttribute('aria-expanded',String(opened)); }
  nav.append(el('div',{className:'v2-sidebar-head'},el('span',{className:'v2-mark'},'M'),el('div',{},el('strong',{},identity.public_name),el('small',{},'MADAR • '+roles[role])),el('button',{type:'button',className:'secondary v2-icon-button v2-menu',onclick:()=>drawer(false),title:'إغلاق القائمة'},uiIcon('close'))));
  nav.append(el('p',{className:'v2-nav-label'},'مساحة العمل'));
  let currentId;
  function open(id,target) {
    if (!pages.has(id)) return;
    const changed=currentId!==id; currentId=id; companyPages.set(path,id);
    heading.textContent=titles.get(id);
    for (const [key,page] of pages) {
      page.hidden=key!==id;
      for(const button of [links.get(key),mobileLinks.get(key)]) if(button) {
        if(key===id) button.setAttribute('aria-current','page'); else button.removeAttribute('aria-current');
      }
    }
    drawer(false);
    if (target) { target.financeActivate?.(); target.fieldActivate?.(); target.tabIndex=-1; target.scrollIntoView({block:'start'}); target.focus({preventScroll:true}); }
    else if(changed && content.isConnected) window.scrollTo({top:0,behavior:'instant'});
  }
  for (const [id,title,sections] of groups) {
    const page=el('div',{id:'workspace-'+id},sections);
    const label=el('span',{},title);
    const button=el('button',{type:'button',className:'secondary v2-nav-link',onclick:()=>open(id)},uiIcon(navIcons[id]),label);
    button.setAttribute('aria-controls',page.id); pages.set(id,page); links.set(id,button);
    // A section index avoids having to scroll through unrelated operational forms.
    if(sections.length>1) {
      const sectionLinks=sections.filter(node=>node.tagName==='SECTION' && node.querySelector('h2')).map(node=>el('button',{type:'button',className:'secondary',onclick:()=>open(id,node)},node.querySelector('h2').textContent));
      if(sectionLinks.length>1) page.prepend(el('div',{className:'v2-section-index'},sectionLinks));
    }
    content.append(page); nav.append(button);
  }
  const noteCount=el('span',{className:'v2-unread',hidden:true});
  const bell=el('button',{type:'button',className:'secondary v2-icon-button v2-bell',onclick:()=>open('notifications')},uiIcon('bell'),noteCount); bell.setAttribute('aria-label','فتح الإشعارات');
  const mobileTitles={today:'يومي',customers:'العملاء',sales:'بيع',inventory:role==='rep'?'عهدتي':'المخزون',field:'الزيارات',finance:'الحسابات',reports:'التقارير',notifications:'التنبيهات',procurement:'المشتريات',settings:'الإعدادات'};
  if(config?.readOnly) Object.assign(mobileTitles,{today:'الرئيسية',sales:'الطلبات',inventory:'الأصناف',finance:'الأرصدة'});
  for(const id of config?.mobile||['today','customers','sales','inventory']) {
    const title=mobileTitles[id];
    if(!pages.has(id)) continue;
    const btn=el('button',{type:'button',className:'v2-bottom-link'+(id==='sales'&&!config?.readOnly?' v2-primary-nav':''),onclick:()=>open(id)},uiIcon(id==='sales'&&!config?.readOnly?'plus':navIcons[id]),el('span',{},title));
    mobileLinks.set(id,btn); mobile.append(btn);
  }
  const more=el('button',{type:'button',className:'v2-bottom-link',onclick:()=>drawer(true)},uiIcon('menu'),el('span',{},'المزيد')); mobile.append(more);
  const head=el('div',{className:'v2-page-head'},el('div',{className:'v2-page-heading'},drawerToggle,el('div',{},trail,heading)),pages.has('notifications')?bell:'');
  const layout=el('div',{className:'v2-shell',onkeydown:event=>{if(event.key==='Escape'&&nav.classList.contains('is-open')){drawer(false);drawerToggle.focus();}}},nav,shade,el('div',{className:'v2-main'},head,content),mobile);
  const current=companyPages.get(path); open(pages.has(current)?current:pages.has(config?.home)?config.home:groups[0][0]);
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

function inventoryCountsPanel(path, role, refresh, onRecord) {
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
  const section = el('div',{hidden:true},heading,el('div',{className:'toolbar'},begin,close),snapshot,entry,history);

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
    if (role !== 'owner') return errors[item.adjustment_block] || 'بانتظار المراجعة';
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

function inventoryValuationPanel(path, role) {
  const result = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  let search = '';
  let ticket = 0;

  async function load(page = 1) {
    const request = ++ticket;
    const query = new URLSearchParams({search,page:String(page)});
    const report = await api(path+'/inventory-valuation?'+query);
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
    if (role === 'owner') headers.push('الإجراء');
    const rows = report.items.map(item => {
      const name = item.active ? item.name : item.name+' (مؤرشف)';
      const values = [name,number.format(item.stock),number.format(item.reserved),
        item.unit_cost === null ? 'غير مسجلة' : formatPiastres(item.unit_cost),
        item.value === null ? '—' : formatPiastres(item.value)];
      if (role === 'owner') {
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

function supplierStatementPanel(path, refresh) {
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
      if (balance > 0n) {
        blocks.push(form([
          label('المبلغ المدفوع بالجنيه',supplierMoneyField('amount')),
          label('ملاحظة',input('note','text',{required:false,maxLength:250}))
        ],'تسجيل دفعة من الخزينة',fields=>refresh(route+'/payments',
          {amount:cents(fields.amount),note:fields.note},'تم تسجيل الدفعة على حساب المورد.',true)));
      } else if (balance < 0n) {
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
  return panel('مستحقات الموردين',controls,results);
}

function purchaseDocumentForm(suppliers, products, refresh) {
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
    const row = el('div',{className:'toolbar'},label('الصنف',product),label('الكمية المطلوبة',qty),remove);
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

function purchaseOrdersPanel(path, suppliers, products, refresh) {
  const result = el('div');
  const number = new Intl.NumberFormat('ar-EG');
  const states = {open:'مفتوح',complete:'مكتمل',cancelled:'أُلغي المتبقي',closed_partial:'مغلق بعد استلام جزئي'};
  const schedules = {late:'متأخر',today:'مستحق النهارده',upcoming:'قادم',unscheduled:'من غير موعد'};
  let filter = purchaseScheduleFilters.get(path) || 'open';
  let ticket = 0;
  const create = suppliers.length && products.length ? purchaseDocumentForm(suppliers,products,refresh)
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

  async function load(page = 1) {
    const request = ++ticket;
    try {
      const query = new URLSearchParams({page:String(page),schedule:filter});
      const orders = await api(path+'/purchase-documents?'+query);
      if (!result.isConnected || request !== ticket) return;
      const blocks = orders.items.map(doc=>{
        const when = doc.expected_on ? ' · '+doc.expected_on : '';
        const caption = schedules[doc.schedule] ? ' · '+schedules[doc.schedule] : '';
        const title = el('summary',{},doc.supplier_name,' · ',el('bdi',{title:doc.id},doc.id.slice(0,8)),
          ' · ',states[doc.status],' · ',number.format(doc.lines.length),' صنف',when,caption);
        const schedule = doc.status === 'open' ? form([
          label('موعد التوريد',input('expected_on','date',{required:false,value:doc.expected_on || ''}))
        ],'حفظ الموعد',fields=>refresh('/purchase-documents/'+doc.id+'/schedule',
          {expected_on:fields.expected_on || null,revision:doc.schedule_revision},'تم تحديث موعد التوريد.',true)) : '';
        const rows = doc.lines.map(item=>[
          item.product_name,number.format(item.qty),number.format(item.received),number.format(item.remaining),
          el('span',{className:'badge'},states[item.status]),actions(item)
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
  queueMicrotask(()=>load());
  return panel('أوامر الشراء',create,label('متابعة التوريد',filterControl),result);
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

function procurementPanel(path, data, refresh) {
  const result = el('div');
  const statement = supplierStatementPanel(path,refresh);
  const number = new Intl.NumberFormat('ar-EG');
  const products = data.products.filter(item=>item.active).map(item=>[item.id,item.name]);

  async function load(page = 1) {
    try {
      const report = await api(path+'/procurement?page='+page);
      if (!result.isConnected) return;
      const suppliers = report.suppliers.map(item=>[item.id,item.name]);
      const blocks = [purchaseOrdersPanel(path,suppliers,products,refresh)];
      if (suppliers.length) blocks.push(supplierInvoicePanel(path,suppliers,refresh));
      if (suppliers.length && products.length) {
        blocks.push(form([
          label('المورد',select('supplier',suppliers)),
          label('الصنف',select('product',products)),
          label('الكمية المستلمة',input('qty','number',{min:1,max:1000000000,step:1})),
          label('تكلفة شراء الوحدة بالجنيه',amount('unit_cost')),
          label('مرجع المورد',input('supplier_ref','text',{required:false,maxLength:120}))
        ],'تأكيد استلام البضاعة',fields=>refresh('/supplier-receipts',
          {...fields,qty:Number(fields.qty),unit_cost:cents(fields.unit_cost)},
          'تم تسجيل الاستلام وإضافة الكمية للمخزون.',true)));
      } else {
        blocks.push(el('p',{},'تسجيل الاستلام يحتاج موردًا وصنفًا نشطًا.'));
      }
      const directory = table(['المورد','الهاتف','الحساب'],report.suppliers.map(item=>{
        const button = el('button',{type:'button',className:'secondary'},'كشف الحساب');
        button.onclick = () => statement.open(item,button);
        return [item.name,item.phone ? el('bdi',{},item.phone) : '—',button];
      }));
      blocks.push(el('details',{},el('summary',{},'دليل الموردين'),directory));
      const rows = report.receipts.map(receipt=>{
        const recorded = receipt.invoice_amount !== null;
        const defaultAmount = BigInt(receipt.invoiceable_cost) <= 10000000000000n
          ? (Number(receipt.invoiceable_cost)/100).toFixed(2) : '';
        const invoice = recorded ? el('div',{},receipt.invoice_ref,
          receipt.invoice_id === receipt.id ? ' · إجمالي '+formatPiastres(receipt.invoice_amount) : '')
          : receipt.invoiceable_qty <= 0 ? 'مرتجع بالكامل' : el('details',{},el('summary',{},'إثبات فاتورة'),
            form([label('رقم فاتورة المورد',input('invoice_ref','text',{maxLength:120})),
              label('قيمة الفاتورة بالجنيه',supplierMoneyField('amount',defaultAmount))],
            'إثبات المستحق',fields=>refresh('/supplier-receipts/'+receipt.id+'/invoice',
              {amount:cents(fields.amount),invoice_ref:fields.invoice_ref},'تم إثبات الفاتورة على حساب المورد.',true)));
        const remaining = receipt.qty-receipt.returned_qty;
        const returnedQuantity = () => label('الكمية المرتجعة',input('qty','number',{min:1,max:remaining,step:1}));
        const returnEndpoint = '/supplier-receipts/'+receipt.id;
        let returnControl = '—';
        if (remaining > 0 && recorded) {
          returnControl = el('details',{},el('summary',{},'مرتجع للمورد'),
            form([returnedQuantity(),label('قيمة إشعار الخصم بالجنيه',supplierMoneyField('amount')),
              label('مرجع إشعار الخصم',input('credit_ref','text',{maxLength:120}))],
            'تأكيد المرتجع',fields=>refresh(returnEndpoint+'/returns',
              {qty:Number(fields.qty),amount:cents(fields.amount),credit_ref:fields.credit_ref},
              'تم تسجيل المرتجع وإشعار الخصم.',true)));
        } else if (remaining > 0) {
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
      blocks.push(el('h3',{},'سجل الاستلام'),table(['وقت الاستلام','المورد','الصنف','الكمية','تكلفة الوحدة',
        'إجمالي تكلفة الاستلام','مرجع المورد','أمر الشراء','المستخدم','الفاتورة','الكمية المرتجعة','المرتجع'],rows));
      if (report.count > report.page_size) {
        const prev = el('button',{type:'button',className:'secondary',disabled:page===1,onclick:()=>load(page-1)},'السابق');
        const next = el('button',{type:'button',className:'secondary',disabled:page*report.page_size>=report.count,
          onclick:()=>load(page+1)},'التالي');
        blocks.push(el('div',{className:'toolbar report-pager'},prev,el('span',{},'صفحة '+page),next));
      }
      result.replaceChildren(...blocks);
    } catch (error) {
      if (result.isConnected) status(errorMessage(error),true);
    }
  }

  const supplierForm = data.role === 'owner' ? form([
    label('اسم المورد',input('name','text',{maxLength:120})),
    label('الهاتف',input('phone','tel',{required:false,maxLength:50,dir:'ltr'}))
  ],'إضافة مورد',fields=>refresh('/suppliers',fields,'تم إضافة المورد.',true)) : '';
  queueMicrotask(()=>load());
  return panel('الموردون واستلام البضاعة',supplierBalancesPanel(path,statement),supplierForm,result,statement.section);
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
  result.querySelectorAll('tbody tr').forEach(tr=>Array.from(tr.cells).forEach((cell,i)=>cell.dataset.label=headers[i]));
  return result;
}
function inventoryPanel(path, data, refresh) {
  const owner = data.role === 'owner';
  const options = data.product_categories.map(item => [item.id,item.name]);
  const categories = new Map(options);
  const filters = el('div',{className:'inventory-filters'});
  const query = input('search','search',{required:false,maxLength:120,placeholder:'اسم الصنف أو المعرّف'});
  const category = select('category',[['','كل التصنيفات'],['none','بدون تصنيف'],...options]);
  const show = select('show',[['','كل الأصناف'],['active','نشطة'],['archived','مؤرشفة']]);
  filters.append(label('بحث',query),label('التصنيف',category),label('حالة الصنف',show));
  const results = el('div',{});
  const unassigned = [['','بدون تصنيف'],...options];
  const ledger = inventoryLedgerPanel(path);
  const counts = inventoryCountsPanel(path,data.role,refresh);
  const headings = ['الصنف','التصنيف','السعر','إجمالي المخزون (يشمل الطريق)','في الطريق','محجوز','متاح','تالف من المرتجعات (تراكمي)','الحالة','الحركة والجرد'];
  if (owner) headings.push('الإجراء');

  function render() {
    const name = query.value.trim().toLocaleLowerCase('ar');
    const items = data.products.filter(item =>
      (item.name.toLocaleLowerCase('ar').includes(name)||String(item.id).toLowerCase().includes(name))
      && (!category.value || (item.category || 'none') === category.value)
      && (!show.value || show.value === (item.active ? 'active' : 'archived')));
    const rows = items.map(item => {
      const values = [item.name,categories.get(item.category) || '—',money.format(item.price/100),stockQuantity(item.stock,item),
        stockQuantity(item.in_transit,item),stockQuantity(item.reserved,item),stockQuantity(item.available,item),stockQuantity(item.damaged,item),
        el('span',{className:'badge'},item.active ? 'نشط' : 'مؤرشف')];
      const movement = el('button',{type:'button',className:'secondary'},'كشف الحركة');
      movement.onclick = () => { counts.hide(); return ledger.open(item,movement); };
      const count = el('button',{type:'button',className:'secondary'},'جرد المخزن الرئيسي');
      count.onclick = () => { ledger.hide(); return counts.open(item,count); };
      values.push(el('div',{className:'toolbar'},movement,count));
      if (owner) {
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
        values.push(el('details',{},el('summary',{},'تعديل'),edit,commercialEdit));
      }
      return values;
    });
    results.replaceChildren(el('small',{className:'stock-result-count'},items.length+' صنف مطابق'),stockResponsiveTable(headings,rows,'دليل الأصناف'));
  }

  query.oninput = render;
  category.onchange = render;
  show.onchange = render;
  render();

  const actions = [];
  if (owner) {
    const pol=data.commercial_policy||{rep_discount_bps:0,rep_bonus_bps:0};
    actions.push(el('details',{},el('summary',{},'سياسة خصم وبونص المناديب'),form([label('أقصى خصم %',input('rep_discount','number',{min:0,max:100,step:0.01,value:String(pol.rep_discount_bps/100)})),label('أقصى بونص % من القطع المدفوعة',input('rep_bonus','number',{min:0,max:100,step:0.01,value:String(pol.rep_bonus_bps/100)}))],'حفظ السياسة',f=>refresh('/commercial-policy',{rep_discount_bps:Math.round(Number(f.rep_discount)*100),rep_bonus_bps:Math.round(Number(f.rep_bonus)*100)},'تم حفظ السياسة.',true))));
    const newCategory = form([label('اسم التصنيف',input('name','text',{maxLength:100}))],
      'إضافة تصنيف',fields => refresh('/product-categories',fields,'تم إضافة تصنيف الصنف.',true));
    const newProduct = form([
      label('الاسم',input('name')),
      label('السعر بالجنيه',amount('price')),
      label('الكمية الافتتاحية',input('stock','number',{min:1,step:1,max:1000000000})),
      label('التصنيف',select('category',unassigned))
    ],'إضافة صنف',fields => refresh('/products',
      {...fields,category:fields.category || null,price:cents(fields.price),stock:Number(fields.stock)},'تم تسجيل الصنف.'));
    actions.push(el('div',{className:'grid'},panel('صنف جديد',newProduct),panel('تصنيف جديد',newCategory)));
  }
  return panel('دليل الأصناف والمخزون',el('p',{className:'stock-hint'},'إجمالي الشركة يشمل الكميات في الطريق؛ التالف هنا مجموع القطع غير الصالحة من المرتجعات المستلمة وليس رصيد مخزن تالف مستقل.'),...(actions.length?[el('details',{className:'stock-action-box'},el('summary',{},'إدارة الأصناف والتصنيفات وسياسات البيع'),actions)]:[]),filters,ledger.section,counts.section,results);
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
  const counts = inventoryCountsPanel(path,data.role,refresh,() => pending?.load());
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
      return [el('div',{className:'stock-item-name'},el('strong',{},product.name),el('small',{},product.active?'نشط':'مؤرشف')),stockQuantity(stock,product),stockQuantity(reserved,product),el('strong',{className:available<=0?'stock-empty':'stock-available'},stockQuantity(available,product)),stockQuantity(transit,product),el('div',{className:'toolbar stock-row-actions'},movement,count)];
    });
    balances.replaceChildren(el('small',{className:'stock-result-count'},filtered.length+' من '+records.length+' صنف'),stockResponsiveTable(['الصنف','الرصيد الفعلي','محجوز','متاح',main?'صادر في الطريق':'وارد في الطريق','الإجراءات'],rows,'أرصدة الموقع'));
  }
  location.onchange=search.oninput=scope.onchange=showBalances;
  showBalances();

  const controls = [];
  if (data.role === 'owner') {
    controls.push(form([label('تنفيذ التحويلات المسجلة من الإدارة',
      select('approval',[['yes','بعد الاعتماد'],['no','مباشر']],approval ? 'yes' : 'no'))],
      'حفظ طريقة الترحيل',fields => refresh('/stock-transfer-settings',{approval:fields.approval === 'yes'},
        'تم حفظ طريقة ترحيل التحويلات.',true)));
  }
  const available = isRep ? data.products.filter(item => item.available > 0) : data.products;
  if (reps.length && available.length) {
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
      label('الصنف',productSelect),label('الوحدة',unit),label('الكمية',qty),hint,
      ...(!isRep ? [dateField] : [])
    ];
    controls.push(form(fields,isRep ? 'طلب رد للمخزن' : 'تسجيل تحويل',values =>
      refresh('/stock-transfers',{
        direction:isRep ? 'return' : values.direction,rep:isRep ? reps[0].id : values.rep,
        product:values.product,qty:Number(values.qty)*(values.transfer_unit==='carton'?Number(available.find(p=>p.id===values.product)?.pack_size||1):1),
        ...(!isRep && values.direction === 'issue' && values.expected_on ? {expected_on:values.expected_on} : {})
      },isRep ? 'تم إرسال طلب الرد للمراجعة.' : 'تم تسجيل التحويل.',true)));
  }

  if(reps.length && available.length && (data.access_config?.write==null || data.access_config.write.includes('inventory'))){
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
      const row=el('div',{className:'stock-batch-line'},label('الصنف',product),label('الوحدة',unit),label('الكمية',qty));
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
    if (!isRep && item.direction === 'issue' && (item.remaining > 0 || item.status === 'pending')) {
      const date = input('expected_on','date',{required:false,value:item.expected_on || ''});
      actions.push(el('details',{},el('summary',{},'تعديل موعد الاستلام'),
        form([label('موعد الاستلام المتوقع',date)],'حفظ الموعد',fields =>
          refresh(endpoint+'/schedule',{expected_on:fields.expected_on || null,revision:item.schedule_revision},
            'تم حفظ موعد الاستلام.',true))));
    }
    if (!isRep && item.status === 'pending') {
      const issue = item.direction === 'issue';
      const choices = [
        ['approve',issue ? 'اعتماد وتسجيل الخروج' : 'اعتماد وترحيل',
          issue ? 'تم تسجيل خروج البضاعة وهي في الطريق.' : 'تم ترحيل الرد للمخزن.'],
        ['reject','رفض','تم رفض التحويل.']
      ];
      actions.push(...choices.map(([action,title,message]) =>
        form([],title,() => refresh(endpoint+'/'+action,{},message,true))));
    }
    if (item.remaining > 0) {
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
    if (item.remaining > 0 && !item.pending_incident) {
      const quantity = input('qty','number',{min:1,max:item.remaining,step:1});
      actions.push(el('details',{},el('summary',{},'بلاغ فرق استلام'),
        form([label('الكمية اللي ماوصلتش',quantity),label('تفاصيل الفرق',input('reason','text',{maxLength:250}))],
          'إرسال البلاغ',fields => refresh(endpoint+'/incidents',{...fields,qty:Number(fields.qty)},
            'تم إرسال البلاغ لمراجعة المالك.',true))));
    }
    if (item.has_incidents || selectedIncident) {
      actions.push(dispatchIncidents(path,endpoint,data.role,refresh,item.pending_incident,selectedIncident));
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
  const transferPane=el('div',{className:'stock-pane'},selected,...controls.map((c,i)=>c.tagName==='DETAILS'?c:el('details',{className:'stock-action-box'},el('summary',{},data.role==='owner'&&i===0?'سياسة اعتماد التحويلات':isRep?'طلب رد للمخزن':'تحويل جديد'),c)),el('div',{className:'stock-filters'},label('الحالة',filter),label('موعد الاستلام',scheduleFilter),label('بلاغات الاستلام',incidentFilter)),metrics,history);
  const definitions=[['balances','الأرصدة',balancePane],['transfers','التحويلات',transferPane]];
  if(pending)definitions.push(['review','فروق الجرد',el('div',{className:'stock-pane'},pending.section)]);
  activate=id=>{stockWorkspaceState.set(path,{...stockWorkspaceState.get(path),tab:id});for(const [key,pane] of panes){pane.hidden=key!==id;buttons.get(key).setAttribute('aria-pressed',String(key===id));}};
  for(const [id,title,pane] of definitions){panes.set(id,pane);const b=el('button',{type:'button',className:'secondary',onclick:()=>activate(id)},title);buttons.set(id,b);tabs.append(b);}
  activate(panes.has(previous.tab)?previous.tab:'balances');
  return {openTransfer,section:panel(isRep?'عهدة الأصناف':'المخزن الرئيسي وعهد الأصناف',tabs,...panes.values())};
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
      const canChange=role==='owner'&&['preparing','ready'].includes(o.stage);
      const action=o.stage==='preparing'?'ready':'ship';
      const actionName=o.stage==='preparing'?'تم التجهيز':'تسجيل الشحن';
      return el('article',{className:'stock-transfer-card'},el('div',{className:'stock-transfer-head'},el('div',{},el('strong',{},o.customer),el('small',{},o.group?'M-'+o.group.number:o.id.slice(0,8))),el('span',{className:'badge'},states.find(([id])=>id===o.stage)[1])),el('small',{},'المصدر: '+(names.get(o.stock_source)||'—')+' · التسليم: '+(o.expected_delivery_on||'غير محدد')),el('ul',{className:'stock-fulfillment-lines'},lines),canChange?form([],actionName,()=>refresh('/orders/'+o.id+'/'+action,{},actionName+' بنجاح.',true)):'');
    }):[el('p',{className:'empty'},'لا توجد طلبات في مراحل التجهيز والشحن المطابقة.')]));
  }
  search.oninput=stage.onchange=render;render();
  return panel('التجهيز والشحن',el('p',{className:'stock-hint'},'الطلبات المعتمدة بدورة التجهيز والتسليم فقط. تسجيل التسليم والفوترة من شاشة المبيعات.'),metrics,el('div',{className:'stock-filters'},label('بحث',search),label('المرحلة',stage)),result);
}

function orderSearchPanel(path, orders, row) {
  const saved = orderFilters.get(path);
  const search = input('order_search','search',{required:false,maxLength:120,value:saved?.query || ''});
  const statuses = ['waiting','preparing','ready','shipped','invoiced','cancelled'];
  const statusFilter = select('order_status',[['','كل الحالات'],...statuses.map(state=>[state,states[state]])],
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
    const matches = indexed.filter(item => (!status || item.status === status)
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
  }

  function applyFilters() {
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
  return panel('الطلبات والفواتير',el('div',{className:'report-filters'},
    label('بحث بالعميل أو الصنف أو مرجع الفاتورة',search),label('الحالة',statusFilter),label('ميعاد التسليم',deliveryFilter),
    label('من تاريخ',from),label('إلى تاريخ',to),
    el('button',{type:'button',className:'secondary',onclick:() => applyDates(cairoDate.format(new Date()))},'النهارده'),
    el('button',{type:'button',className:'secondary',onclick:() => applyDates('')},'كل التواريخ')),
    message,summary,results);
}

function restrictedCompany(path,data){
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
  const keys=groups.map(g=>g[0]);const nav=companyNavigation(path,groups,data.branding,data.role,{home:'today',order:keys,mobile:keys.slice(0,4),readOnly:true});
  document.body.dataset.workspace='company';workspace.replaceChildren(nav.layout);
}

async function showCompany(id, eventId) {
  const version = ++viewVersion;
  clearInterval(notificationTimer);
  company = id;
  const path = '/companies/' + id;
  const data = await api(path);
  if (version !== viewVersion) return;
  setIdentity(data.branding);
  if(data.restricted){restrictedCompany(path,data);return;}
  const refresh = async (suffix, body, message, retryable = false, intent = body) => {
    const pendingKey = retryable ? JSON.stringify([user.email, path + suffix, intent]) : null;
    await api(path + suffix, body, retryable, intent);
    if (company === id) {
      await showCompany(id);
      status(message);
    }
    if (pendingKey) sessionStorage.removeItem(pendingKey);
  };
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
  const salesReceipt = salesReceiptPanel(data.customers,refresh);
  const committed = new Map();
  for (const record of data.sales_returns) {
    if (record.status !== 'rejected') {
      committed.set(record.order_id, (committed.get(record.order_id) || 0) + record.qty);
    }
  }
  const ordersPanel = orderSearchPanel(path,unifiedRows(data.orders,data.sales_documents,'orders'),(order,date) => {
    const endpoint = '/orders/' + order.id;
    const actions = [orderHistoryDetails(path + endpoint)];
    if (!repView && openDelivery(order)) {
      actions.push(el('details',{},el('summary',{},'تعديل ميعاد التسليم'),
        form([deliveryDateField(order.expected_delivery_on || '')],'حفظ الميعاد',fields =>
          refresh(endpoint+'/delivery-schedule',{
            expected_delivery_on:fields.expected_delivery_on || null,revision:order.delivery_schedule_revision
          },'تم حفظ ميعاد التسليم.',true))));
    }
    const step = (path, title, message) => form([], title, () => refresh(endpoint + '/' + path, {}, message, true));
    if (order.status === 'waiting' && !order.stage && data.role !== 'rep') {
      actions.push(step('approve', 'اعتماد', 'تم اعتماد الطلب.'));
    }
    if (order.stage === 'preparing' && data.role === 'owner') {
      actions.push(step('ready', 'تم التجهيز', 'الطلب جاهز للشحن.'));
    }
    if (order.stage === 'ready' && data.role === 'owner') {
      actions.push(step('ship', 'تسجيل الشحن', 'تم تسجيل شحن الطلب.'));
    }
    if (order.stage === 'shipped' && data.role !== 'accountant') {
      actions.push(deliveryForm(order.id,refresh,data.access_config?.write==null||data.access_config.write.includes('collections')));
    }
    if (data.role === 'owner' && order.status === 'waiting' && [null,'preparing','ready'].includes(order.stage)) {
      actions.push(step('cancel', 'إلغاء الطلب', 'تم إلغاء الطلب وتحرير أي مخزون محجوز.'));
    }
    if (order.delivery_recipient || order.delivery_note) {
      const details = el('dl',{className:'customer-contact'});
      if (order.delivery_recipient) details.append(el('dt',{},'اسم المستلم'),el('dd',{},order.delivery_recipient));
      if (order.delivery_note) details.append(el('dt',{},'ملاحظة التسليم'),el('dd',{},order.delivery_note));
      actions.push(el('details',{},el('summary',{},'تفاصيل التسليم'),details));
    }
    if (order.status === 'invoiced') actions.push(
      el('button',{type:'button',className:'secondary',onclick:() => salesReceipt.open(order.customer_id)},'تحصيل للعميل'),
      order.group?documentLink(path,'sales-documents',order.group.id,'طباعة الفاتورة الموحدة'):documentLink(path,'orders',order.id,'طباعة الفاتورة'),
      documentLink(path,'orders',order.id,'فاتورة مع تحصيل اليوم','print-with-receipts')
    );
    for(const line of (order.children||[order])){
      const remaining=line.qty-(committed.get(line.id)||0);
      if(line.status==='invoiced'&&remaining>0){const qty=input('qty','number',{min:1,max:remaining,step:1,value:'1'});actions.push(form([label('كمية مرتجع '+line.product,qty)],'طلب مرتجع',fields=>refresh('/orders/'+line.id+'/returns',{qty:Number(fields.qty)},'تم تسجيل طلب المرتجع.',true)));}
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
  const openSale=(section,customerId)=>{navigation.open('sales',section);const picker=section.querySelector('select[name=customer]');if(picker){picker.value=customerId;picker.dispatchEvent(new Event('change'));}};
  const accounts = accountsPanel(path,data.customers,data.role,data.treasury.cash,refresh,{
    order:activeProducts.length?customerId=>openSale(newOrder,customerId):null,quote:activeProducts.length?customerId=>openSale(quotes,customerId):null},data.access_config);
  const directory=receivablesPanel(path,data.role,accounts,refresh,data.members,data.workspace_config,data.access_config);
  const field = fieldworkPanel(path,data.role,data.customers,refresh,data.members);
  const followup = followupsPanel(path,data.customers,refresh);
  const cash = treasuryPanel(data.treasury,data.role,refresh);
  const expense = expensesPanel(data.expenses,data.role,refresh);
  const finance = financeWorkspace(path,data,refresh,accounts,(...args)=>navigation.open(...args),{cash,expense,receipt:salesReceipt.section,admin:data.role==='rep'?[]:[['counts','جرد الخزينة',cashCountsPanel(path,data.role,refresh)],['chart','دليل الحسابات',chartAccountsPanel(path,data.role,refresh)],['period','الإقفال المالي',postingPeriodPanel(path,data.role,refresh)]]});
  async function openStockTransfer(target) {
    navigation.open('inventory',custody.section);
    await custody.openTransfer(target);
  }
  const reports = [reportPanel(path,data.role),itemMovementPanel(path,data.teams.items)];
  if (data.role !== 'rep') reports.splice(1,0,deliveryPerformancePanel(path),dispatchIncidentReportPanel(path,data,openStockTransfer),
    salesMarginPanel(path),trialBalancePanel(path),reconciliationPanel(path),stockReconciliationPanel(path));
  const returns = returnsPanel(path,data.sales_returns,data.role,locations,refresh);
  const destinations = {orders:['sales',ordersPanel],returns:['sales',returns],field:['field',field.section],
    cash:['finance',cash],expense:['finance',expense]};
  const inbox = inboxPanel(path, async (key,item) => {
    if (key === 'stock-transfer') {
      await openStockTransfer({id:item.transfer,incident:item.incident});
    } else {
      navigation.open(...destinations[key]);
    }
  }, count => navigation.setUnread(count));
  const groups = [
    ['reports','التقارير',data.access_config?.modules.analytics===false?reports:[businessIntelligencePanel(path,data.role,reports)]],
    ['customers','العملاء',[directory]],
    ['sales','المبيعات',[newOrder,salesReceipt.section,quotes,
      ordersPanel,...(repView ? [] : [deliveryOverviewPanel(path)]),returns]],
    ['field','الزيارات والمتابعات',[fieldWorkspace(path,field,followup,data.role === 'owner' ? trackingDashboard(path,data.members,data.customers) : null,growthPanel(path,data.role,data.members,refresh),performancePanel(path,data.role,data.members,refresh))]],
    ['finance','الحسابات والأواجل',[finance]],
    ['notifications','الإشعارات',[inbox.section]]
  ];
  if (data.role !== 'rep') {
    groups.push(['inventory','المخزون',[custody.section,inventoryFulfillmentPanel(path,data,locations,refresh),inventoryPanel(path,data,refresh),inventoryValuationPanel(path,data.role)]]);
    if(data.access_config?.modules.procurement!==false) groups.push(['procurement','الموردون والاستلام',[procurementPanel(path,data,refresh)]]);
    groups.push(['settings','إدارة الشركة',[teamsPanel(data.teams,data.members,data.role,refresh),
      ...(blocks.length ? [el('div',{className:'grid'},blocks)] : [])]]);
  } else {
    groups.push(['inventory','عهدة الأصناف',[custody.section]]);
    const shortcuts = [
      ['طلب جديد', () => navigation.open('sales',newOrder)],
      ['تسجيل تحصيل', () => navigation.open('sales',salesReceipt.section)],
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
    groups.unshift(['today','يومي',[todayPanel(path,shortcuts,refresh,data.access_config?.write==null||data.access_config.write.includes('collections'))]]);
  }
  if (!repView) groups.unshift(['today','مركز التشغيل',[managementToday(path,data,(...args)=>navigation.open(...args),[
    ['طلب جديد','bag',()=>navigation.open('sales',newOrder)],['تحصيل','wallet',()=>navigation.open('sales',salesReceipt.section)],
    ['العملاء','users',()=>navigation.open('customers',directory)],['المتابعات','clock',()=>navigation.open('field',followup)]
  ])]]);
  const navigation = companyNavigation(path,groups,data.branding,data.role,data.workspace_config);
  document.body.dataset.workspace='company';
  notificationTimer = setInterval(inbox.poll,45000);
  if(data.access_config?.profile){navigation.content.prepend(el('p',{className:'access-banner'},'الدور المخصص: '+data.access_config.profile+' · '+(data.access_config.write.length?data.access_config.write.map(k=>accessGroupTitles[k]).join('، '):'قراءة فقط')));}
  workspace.replaceChildren(navigation.layout);
  if (eventId) await inbox.openEvent(eventId);
}

function applyAppearance(settings) {
  const root = document.documentElement;
  if (!settings) {
    delete root.dataset.theme;
    delete root.dataset.font;
    return;
  }
  root.dataset.theme = settings.mode === 'dark' ? settings.dark_theme : settings.light_theme;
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
    const mode = current.mode === 'dark' ? 'light' : 'dark';
    const toggle = el('button',{type:'button',className:'secondary',onclick:async () => {
      toggle.disabled = true;
      try {
        await save({...current, mode});
      } catch (error) {
        if (user === activeUser) status(errorMessage(error),true);
      } finally {
        toggle.disabled = false;
      }
    }},uiIcon('sun'));
    toggle.setAttribute('aria-label',mode === 'dark' ? 'الوضع الداكن' : 'الوضع الفاتح');
    toggle.title=mode === 'dark' ? 'الوضع الداكن' : 'الوضع الفاتح';
    const fields = [
      label('المظهر الفاتح المفضّل',select('light_theme',[['classic','مدار كلاسيك'],['cloud','فاتح ناعم']],current.light_theme)),
      label('المظهر الداكن المفضّل',select('dark_theme',[['navy','كحلي داكن'],['graphite','جرافيت داكن']],current.dark_theme)),
      label('حجم الخط',select('font_size',[['normal','عادي'],['large','كبير']],current.font_size))
    ];
    const options = form(fields,'حفظ المظهر',values =>
      save({...values,mode:current.mode,revision:current.revision}));
    const settings = el('details',{className:'appearance-settings'},el('summary',{},'المظهر'),
      el('div',{className:'appearance-popover'},options));
    element.replaceChildren(toggle,settings);
  }

  render();
  return element;
}

function showLogin() {
  delete document.body.dataset.workspace;
  setIdentity(null);
  applyAppearance(null);
  session.replaceChildren();
  const signIn = form([
    label('البريد', input('email','email',{autocomplete:'username',dir:'ltr'})),
    label('كلمة المرور', input('password','password',{autocomplete:'current-password',dir:'ltr'}))
  ], 'دخول', async data => {
    await api('/login', data);
    await start();
  });
  workspace.replaceChildren(el('div',{className:'login v2-login'},el('div',{className:'v2-login-brand'},el('span',{className:'v2-mark'},'M'),el('span',{},'MADAR OS')),el('h1',{},'مرحبًا بك في مدار'),el('p',{className:'empty'},'مساحة واحدة لإدارة أعمالك.'),panel('تسجيل الدخول',signIn)));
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
      const subscription = await currentPushSubscription().catch(() => null);
      await api('/logout', subscription ? {push_endpoint:subscription.endpoint} : {});
      if (subscription) subscription.unsubscribe().catch(() => {});
      viewVersion++;
      user = null;
      company = null;
      clearInterval(notificationTimer);
      selectedCustomers.clear();
      customerViews.clear();
      customerStatementPeriods.clear();
      orderFilters.clear();
      reportFilters.clear();
      itemFilters.clear();
      fieldWeeks.clear(); fieldTabs.clear(); performanceWeeks.clear();
      followupFilters.clear();
      receivableFilters.clear();
      companyPages.clear();
      stockTransferFilters.clear();
      dispatchIncidentFilters.clear();
      selectedStockTransfers.clear();
      status();
      showLogin();
    } catch (error) {
      status(errorMessage(error), true);
    }
  }}, 'خروج');
  applyAppearance(user.appearance);
  session.replaceChildren(el('bdi', {className:'v2-account-email'}, user.email), appearanceControls(user), logout);
  if (user.master) {
    await showMaster();
  } else if (user.companies.length) {
    const launch = new URLSearchParams(window.location.search);
    const inbox = launch.get('inbox');
    const eventId = launch.get('event');
    const companyId = user.companies.find(item => item.id === inbox)?.id || user.companies[0].id;
    if (companyId === inbox) {
      companyPages.set('/companies/' + companyId,'notifications');
      history.replaceState(null,'','/');
    }
    if (user.companies.length > 1) {
      const picker = select('company',user.companies.map(item => [item.id,item.name]),companyId);
      picker.setAttribute('aria-label','الشركة');
      picker.onchange = async () => {
        status();
        try { await showCompany(picker.value); }
        catch (error) { status(errorMessage(error), true); }
      };
      session.insertBefore(picker, logout);
    }
    await showCompany(companyId, companyId === inbox && /^[0-9]{1,18}$/.test(eventId || '') ? eventId : null);
  } else {
    workspace.replaceChildren(el('p', {}, 'مفيش شركة مرتبطة بحسابك.'));
  }
}

start().catch(error => status(errorMessage(error), true));
