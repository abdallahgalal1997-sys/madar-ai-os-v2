# Acceptance and gaps | 2026-12-08

## اختبار محلي فعلي
على نسخة مستخرجة من MADAR AI OS Dev.27 (وليس المستودع البعيد):
`PYTHONPATH=.:tests python -m unittest test_business_intelligence test_commercial test_financial_wallets test_growth test_integration_v2 test_master_access test_master_workspace test_restricted_views`

النتيجة: 34 tests in 38.960s — OK; exit 0. هذه مجموعة انتقائية وليست full regression أو browser/device acceptance. استخدمت اختبارات المشروع المحلية؛ لم تشغّل اختبارات النسختين TypeScript ولم تنفذ دمجًا أو تعدل مصدرًا.

## موانع الإصدار من docs/V2_ACCEPTANCE_DEV27.md
- Dev.27 partial quality release, commercial acceptance BLOCKED. SQLite schema 55. اختبار PostgreSQL حقيقي غير مثبت؛ native relational runtime parity وترحيل/عزل/تزامن/تسويات مطلوب.
- APK غير مبني في التقرير؛ Gradle/Android SDK والجهاز غير مؤكدين، native business push pending. يجب اختبار screen locked، offline sync، permission revocation، restart، work-hours cutoff.
- Full regression ثابت على إصدار نهائي، HTTPS، backup/restore، أداء على مضيف فعلي.
- full read/write role matrix، stock warehouses/damage/full count، unified transfers، bonus-only invoices، financial adjustments/opening balances، payment-method policies. لا تعتبر مكتملة من وجود ملفات أو اختبارات جزئية.
- browser and physical device acceptance owner/accountant/warehouse/sales/delivery مع اختبار الأدوار الفعلية. يجب عدم اختراع role جديد لمجرد ظهوره في وثائق المتطلبات.

## ملاحظات أدلة الكود
- `madar/master_access.py` يعرّف MODULES=procurement/analytics وGROUPS=sales/collections/field/inventory/finance/procurement/customers/notifications. BASES=rep/accountant؛ restricted read profile read-only على customers/catalog/orders/receivables؛ owner ليس مقيدًا بنفس overlay. الـguard يضيق صلاحية الدور ولا يوسعها. لا يوجد إثبات لصلاحيات granular لكل زر من هذا وحده. استخدم قواعد handler وownership وstate؛ الملاحظات في CSV ليست allowlist.
- `madar/server.py` write_api يتحقق من collections منفصلة عند receipt_amount مع sales-documents/orders أو deliver، وكذلك financial-wallets/receipts. آخر الدالة core.command يستخدم Idempotency-Key؛ بعض branches المبكرة لا تمر عبره، افحص كل إجراء.
- `madar/business_intelligence.py` workspace يرجع current/previous/groups/items؛ dimensions day/actor/team/product/customer؛ rep scoped. margin مبني على reference cost للسطور المغطاة، مع missing_cost؛ ليس صافي ربح كامل.
- `web/app.js` موجود فيه accountsPanel وopenSale وtodayPanel وbusinessIntelligencePanel، لذلك لا حاجة لتكرار وظائفها. لا نفترض أن شكلها الحالي يحقق LUXE.
- `Al-Faris-V2-v22/app/api/platform/route.ts` في المصدر يرجع 404 لكلا GET وPOST. لا تعتمد على save_features أو إدارة المنصة من المسار لمجرد ذكرها في docs/FEATURE_ACTIVATION_REPORT.md. التقرير نفسه يصرح أن التحقق التفاعلي لم يكتمل.
- `server-source-v40/lib/workflow-action-registry.ts` يستخدم Zod، permissions، role checks وrequestId؛ مفيد كنمط عقد، لكن لا يتم ترحيل permission IDs كما هي. MFA موجودة كملفات مرجعية لا كميزة مثبتة في Dev.27.
