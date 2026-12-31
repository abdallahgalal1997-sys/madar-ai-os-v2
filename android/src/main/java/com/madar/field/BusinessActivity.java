package com.madar.field;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.widget.*;
import android.view.View;
import android.graphics.Color;
import org.json.JSONArray;
import org.json.JSONObject;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

/** Native offline draft capture. Server alone accepts an order, receipt or follow-up. */
public final class BusinessActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private LinearLayout area;
    private TextView info;
    private MadarUnityUi unity;
    private boolean busy;
    private JSONObject profile;
    private List<JSONObject> contexts=new ArrayList<>();
    private List<String> history=new ArrayList<>();
    private String customerCompany,customerId,customerOperation;
    private boolean contextualPending;
    @Override protected void onCreate(Bundle b){
        super.onCreate(b);
        String requested=getIntent().getStringExtra("customer_operation");
        if(requested!=null){
            try{
                if(!CustomerWorkspace.contextual(requested))throw new IllegalArgumentException("invalid_operation");
                customerCompany=BusinessIntent.canonical(getIntent().getStringExtra("customer_company")).toString();
                customerId=BusinessIntent.canonical(getIntent().getStringExtra("customer_id")).toString();customerOperation=requested;
                contextualPending=true;
            }catch(RuntimeException invalid){finish();return;}
        }
        // A contextual operation requires fresh scoped context, never a fallback to a different company/customer.
        load(contextualPending);
    }
    @Override protected void onDestroy(){io.shutdown();super.onDestroy();}
    private interface Job {void run()throws Exception;}
    private void work(Job j){
        if(busy||isDestroyed())return;
        busy=true;
        io.execute(()->{
            String error=null;
            try{j.run();}catch(Exception e){error="تعذر التنفيذ. البيانات المحفوظة لم تُحذف. راجع الاتصال والصلاحيات.";}
            final String message=error;
            runOnUiThread(()->{busy=false;if(!isDestroyed()){if(message!=null){if(info==null){if(contextualPending)contexts=new ArrayList<>();draw();}info.setText(message);}else draw();}});
        });
    }
    private JSONObject auth()throws Exception{
        JSONObject current=new FieldState(this).read();
        if(!FieldApi.isToken(current.optString("cookie"))||current.optString("account_id").isEmpty())
            throw new IllegalStateException("auth_required");
        return current;
    }
    private boolean same(JSONObject a,JSONObject b){
        return a.optString("origin").equals(b.optString("origin"))&&a.optString("account_id").equals(b.optString("account_id"))&&a.optString("cookie").equals(b.optString("cookie"));
    }
    private void load(boolean refresh){
        work(()->{
            if(contextualPending)contexts=new ArrayList<>();
            profile=auth();
            try(BusinessQueue q=new BusinessQueue(this)){
                String server=profile.getString("origin"),account=profile.getString("account_id");
                if(refresh){
                    FieldApi api=new FieldApi(server);String cookie=profile.getString("cookie");
                    JSONObject me=api.request("/me",null,cookie,null).body;
                    if(!account.equals(me.optString("account_id")))throw new IllegalStateException("account_changed");
                    JSONArray companies=me.getJSONArray("companies");
                    List<JSONObject> fresh=new ArrayList<>();
                    for(int n=0;n<companies.length();n++){
                        JSONObject company=companies.getJSONObject(n);
                        if(!"rep".equals(company.optString("role")))continue;
                        String id=BusinessIntent.canonical(company.getString("id")).toString();
                        try{
                            JSONObject context=api.request("/companies/"+id+"/mobile/business-context",null,cookie,null).body;
                            if(!id.equals(context.optString("company"))||!account.equals(context.optString("account_id")))throw new IllegalStateException("context_mismatch");
                            context.put("label",company.optString("name",id));
                            fresh.add(context);
                        }catch(FieldApi.Failure e){if(e.status!=403&&e.status!=404)throw e;}
                    }
                    if(!same(profile,auth()))throw new IllegalStateException("account_changed");
                    q.clearCache(server,account);
                    for(JSONObject context:fresh)q.cache(server,account,context);
                }
                contexts=q.snapshots(server,account);history=q.summary(server,account);
            }
            BusinessSyncWorker.enqueue(this);
        });
    }
    private TextView text(String value){TextView t=new TextView(this);t.setText(value);unity.text(t);area.addView(t);return t;}
    private Button button(String label,Runnable action){Button b=new Button(this);b.setText(label);unity.button(b);b.setOnClickListener(v->{if(!busy){unity.feedback(v);action.run();}});area.addView(b);return b;}
    private EditText input(String label,String value,int type){text(label);EditText e=new EditText(this);e.setInputType(type);e.setText(value);unity.input(e);area.addView(e);return e;}
    private Spinner spinner(List<String> labels){Spinner s=new MadarSearchSpinner(this);ArrayAdapter<String> adapter=new ArrayAdapter<String>(this,android.R.layout.simple_spinner_dropdown_item,labels){
        @Override public View getView(int position,View convert,android.view.ViewGroup parent){View v=super.getView(position,convert,parent);if(v instanceof TextView)unity.text((TextView)v);return v;}
        @Override public View getDropDownView(int position,View convert,android.view.ViewGroup parent){View v=super.getDropDownView(position,convert,parent);if(v instanceof TextView){unity.text((TextView)v);v.setBackgroundColor(unity.palette.surface(unity.dark));}return v;}
    };s.setAdapter(adapter);unity.spinner(s);area.addView(s);return s;}
    private static List<JSONObject> rows(JSONArray a)throws Exception{List<JSONObject> result=new ArrayList<>();for(int i=0;i<a.length();i++)result.add(a.getJSONObject(i));return result;}
    private static List<String> labels(List<JSONObject> values,String key){List<String> result=new ArrayList<>();for(JSONObject v:values)result.add(v.optString(key));return result;}
    private void draw(){
        ScrollView scroll=new ScrollView(this);area=new LinearLayout(this);unity=new MadarUnityUi(this);unity.screen(scroll,area);unity.brand(area);
        unity.title(text("يومي | العمليات الميدانية"));
        info=text("البيانات المحفوظة قد تكون قديمة. العملية تنتظر اعتماد الخادم، ولا تعتبر تحصيلاً أو فاتورة معتمدة.");unity.status(info);
        if(contextualPending){
            for(JSONObject ctx:contexts){
                if(!customerCompany.equals(ctx.optString("company")))continue;
                if(!CustomerWorkspace.contextual(customerOperation))break;
                JSONArray available=ctx.optJSONArray("operations"),customers=ctx.optJSONArray("customers");
                boolean allowed=false,found=false;
                if(available!=null)for(int i=0;i<available.length();i++)if(customerOperation.equals(available.optString(i)))allowed=true;
                if(customers!=null)for(int i=0;i<customers.length();i++){
                    JSONObject row=customers.optJSONObject(i);if(row!=null&&customerId.equals(row.optString("id")))found=true;
                }
                if(allowed&&found&&(!"order".equals(customerOperation)||(ctx.optJSONArray("products")!=null&&ctx.optJSONArray("products").length()>0))){
                    contextualPending=false;
                    form(ctx,customerId,customerOperation);
                    return;
                }
            }
            info.setText("العميل أو العملية غير متاحين في البيانات المصرح بها حاليًا. لم يتم اختيار عميل بديل.");
            unity.action(area,"إعادة تحميل الصلاحيات","",()->load(true));
            unity.action(area,"الرجوع إلى ملف العميل","",this::finish);return;
        }
        unity.section(area,"العمليات");
        if(!contexts.isEmpty()){
            Spinner companies=spinner(labels(contexts,"label"));
            button("إنشاء عملية للشركة المحددة",()->{
                int index=companies.getSelectedItemPosition();
                if(index>=0)form(contexts.get(index));
            });
        }else text("لا توجد بيانات شركة محفوظة. اتصل بالخادم أولاً.");
        unity.action(area,"تحديث العملاء والأسعار","تحميل البيانات المصرح بها من الخادم",()->load(true));
        unity.section(area,"المزامنة والمراجعة");
        unity.action(area,"تحديث العمليات","إرسال المعلق ومراجعة الحالة",()->load(false));
        button("إعادة محاولة أول عملية قيد المراجعة (نفس الرقم)",()->new AlertDialog.Builder(this)
                .setMessage("ستعيد إرسال نفس العملية دون تعديل السعر أو المبلغ. إذا استمر الرفض راجع الإدارة.")
                .setNegativeButton("إلغاء",null).setPositiveButton("إعادة المحاولة",(d,w)->work(()->{
                    JSONObject current=auth();
                    try(BusinessQueue q=new BusinessQueue(this)){
                        BusinessQueue.Entry e=q.next(current.getString("origin"),current.getString("account_id"));
                        if(e!=null&&"REVIEW".equals(e.state)&&e.envelope!=null)q.retryReview(e.intent);
                        history=q.summary(current.getString("origin"),current.getString("account_id"));
                    }
                    BusinessSyncWorker.enqueue(this);
                })).show());
        button("إغلاق المراجعة محلياً بعد المطابقة المركزية",()->new AlertDialog.Builder(this)
                .setMessage("راجع رقم العملية في النظام المركزي أولاً. الإغلاق المحلي لا يلغي طلباً أو تحصيلاً على الخادم، ولن يعيد إنشاء العملية. احتفظ بسجل المراجعة.")
                .setNegativeButton("إلغاء",null).setPositiveButton("تمت المطابقة المركزية",(d,w)->work(()->{
                    JSONObject current=auth();
                    try(BusinessQueue q=new BusinessQueue(this)){
                        BusinessQueue.Entry e=q.next(current.getString("origin"),current.getString("account_id"));
                        if(e!=null&&"REVIEW".equals(e.state))q.closeReview(e.intent);
                        history=q.summary(current.getString("origin"),current.getString("account_id"));
                    }
                    BusinessSyncWorker.enqueue(this);
                })).show());
        unity.section(area,"آخر العمليات");
        if(history.isEmpty())unity.label(unity.panel(area),"لا توجد عمليات محفوظة لهذا الحساب.",true);
        else for(String entry:history)unity.label(unity.panel(area),entry,false);
        unity.section(area,"الإعدادات");
        unity.action(area,"المظهر","الألوان والوضع الفاتح أو الداكن",()->unity.appearance(this::draw));
        unity.action(area,"مساحة العمل","الرجوع إلى يومي",this::finish);
    }
    private static final class OrderLine {
        Spinner product,unit;EditText qty,discount,bonus;
    }
    private void addOrderLine(LinearLayout host,List<OrderLine> lines,List<JSONObject> products){
        if(lines.size()>=30)return;
        LinearLayout row=new LinearLayout(this);row.setOrientation(LinearLayout.VERTICAL);row.setPadding(unity.dp(12),unity.dp(8),unity.dp(12),unity.dp(8));row.setBackground(unity.surface(unity.palette.surface(unity.dark),unity.divider(),16));host.addView(row);
        LinearLayout prior=area;area=row;
        OrderLine line=new OrderLine();lines.add(line);
        text("الصنف");line.product=spinner(labels(products,"name"));
        text("الوحدة");line.unit=spinner(java.util.Arrays.asList("قطعة","كرتونة"));
        line.qty=input("الكمية","1",android.text.InputType.TYPE_CLASS_NUMBER);
        line.discount=input("خصم للوحدة الأساسية بالجنيه","0",android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
        line.bonus=input("بونص بالقطع","0",android.text.InputType.TYPE_CLASS_NUMBER);
        button("حذف الصنف",()->{if(lines.size()>1){lines.remove(line);host.removeView(row);}});
        area=prior;
    }
    private static long money(EditText value){return new BigDecimal(value.getText().toString()).movePointRight(2).longValueExact();}
    private void form(JSONObject ctx){form(ctx,null,null);}
    private void form(JSONObject ctx,String boundCustomer,String boundOperation){
        final boolean contextual=boundCustomer!=null;
        try{
            if(!same(profile,auth()))throw new IllegalStateException("account_changed");
            area.removeAllViews();unity.brand(area);unity.title(text("عملية جديدة"));
            info=text("عملية جديدة · "+ctx.optString("label")+" · البيانات المحفوظة ليست تأكيداً للسعر أو المخزون");
            if(ctx.optBoolean("truncated"))text("القائمة المحفوظة محدودة بأول 200 سجل.");
            List<JSONObject> customers=rows(ctx.getJSONArray("customers"));
            List<JSONObject> products=rows(ctx.getJSONArray("products"));
            List<JSONObject> plans=ctx.optJSONArray("planned_visits")==null?new ArrayList<>():rows(ctx.getJSONArray("planned_visits"));
            JSONArray allowed=ctx.getJSONArray("operations");
            List<String> kinds=new ArrayList<>(),kindLabels=new ArrayList<>();
            for(int n=0;n<allowed.length();n++){
                String kind=allowed.getString(n);
                if(kind.equals("order")&&products.isEmpty())continue;
                if(!kind.equals("prospect")&&customers.isEmpty()&&!(kind.equals("visit")&&!plans.isEmpty()))continue;
                kinds.add(kind);kindLabels.add(kind.equals("order")?"طلب بيع متعدد الأصناف":kind.equals("collection")?"تحصيل مستقل":kind.equals("prospect")?"عميل محتمل":kind.equals("visit")?"زيارة مرتبطة بنقطة GPS":"متابعة عميل");
            }
            if(kinds.isEmpty()){text("لا توجد عمليات أو عملاء مصرح بهم في البيانات المحفوظة.");button("رجوع",this::draw);return;}
            TextView custLabel=text("العميل");Spinner customer=spinner(labels(customers,"name"));
            text("نوع العملية");Spinner kind=spinner(kindLabels);
            if(contextual){
                int found=-1;
                for(int i=0;i<customers.size();i++)if(boundCustomer.equals(customers.get(i).getString("id")))found=i;
                int op=kinds.indexOf(boundOperation);
                if(found<0||op<0||!customerCompany.equals(ctx.getString("company")))throw new IllegalStateException("context_mismatch");
                customer.setSelection(found,false);customer.setEnabled(false);
                kind.setSelection(op,false);kind.setEnabled(false);
            }
            LinearLayout fields=new LinearLayout(this);fields.setOrientation(LinearLayout.VERTICAL);area.addView(fields);
            // Rebuild only the form fields when the type changes; avoid periodic screen replacement.
            final LinearLayout original=area;
            final EditText[] amount={null},date={null},note={null},leadName={null},region={null},phone={null},documentDiscount={null};
            final Spinner[] planChoice={null},stockChoice={null};
            final List<OrderLine> orderLines=new ArrayList<>();
            kind.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
                public void onNothingSelected(AdapterView<?> parent){}
                public void onItemSelected(AdapterView<?> parent,View view,int position,long id){
                    fields.removeAllViews();area=fields;
                    String selected=kinds.get(position);
                    customer.setVisibility(selected.equals("prospect")?View.GONE:View.VISIBLE);custLabel.setVisibility(customer.getVisibility());
                    if(selected.equals("order")){
                        orderLines.clear();
                        text("مصدر المخزون");stockChoice[0]=spinner(java.util.Arrays.asList("مخزن رئيسي","عهدة المندوب"));
                        LinearLayout host=new LinearLayout(BusinessActivity.this);host.setOrientation(LinearLayout.VERTICAL);fields.addView(host);
                        addOrderLine(host,orderLines,products);
                        button("إضافة صنف",()->addOrderLine(host,orderLines,products));
                        documentDiscount[0]=input("خصم إجمالي بالجنيه","0",android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
                        text("السعر والمخزون والخصومات والبونص تخضع للتحقق المركزي.");
                    }else if(selected.equals("collection"))amount[0]=input("المبلغ بالجنيه","",android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
                    else if(selected.equals("visit")){
                        List<String> options=new ArrayList<>();options.add("زيارة مستقلة للعميل المحدد");
                        for(JSONObject plan:plans)options.add(plan.optString("visit_date")+" · "+plan.optString("customer_name"));
                        planChoice[0]=spinner(options);
                        note[0]=input("ملاحظة الزيارة","",android.text.InputType.TYPE_CLASS_TEXT);text("الزيارة المخططة تستخدم العميل في الخطة، وتتطلب نقطة GPS حديثة وموقعاً مرجعياً سابقاً.");
                    }
                    else if(selected.equals("prospect")){leadName[0]=input("اسم العميل المحتمل","",1);region[0]=input("المنطقة","",1);phone[0]=input("الهاتف","",android.text.InputType.TYPE_CLASS_PHONE);note[0]=input("ملاحظة","",1);}
                    else {date[0]=input("تاريخ المتابعة YYYY-MM-DD",LocalDate.now().toString(),android.text.InputType.TYPE_CLASS_TEXT);note[0]=input("ملاحظة المتابعة","",android.text.InputType.TYPE_CLASS_TEXT);}
                    area=original;
                }
            });
            if(contextual)kind.post(()->{
                if(fields.getChildCount()==0&&kind.getSelectedItemPosition()>=0&&kind.getOnItemSelectedListener()!=null)
                    kind.getOnItemSelectedListener().onItemSelected(kind,null,kind.getSelectedItemPosition(),kind.getSelectedItemId());
            });
            button("حفظ العملية محلياً",()->{
                try{
                    int ci=customer.getSelectedItemPosition(),ki=kind.getSelectedItemPosition();
                    String selected=kinds.get(ki);
                    boolean plannedVisit=selected.equals("visit")&&planChoice[0]!=null&&planChoice[0].getSelectedItemPosition()>0;
                    JSONObject customerRow=selected.equals("prospect")||plannedVisit?null:customers.get(ci);
                    if(contextual){
                        if(customerRow==null)throw new IllegalStateException("context_mismatch");
                        CustomerWorkspace.requirePreset(customerCompany,ctx.getString("company"),boundCustomer,customerRow.getString("id"),boundOperation,selected);
                    }
                    JSONObject data=new JSONObject();if(customerRow!=null)data.put("customer",customerRow.getString("id"));
                    String detail;
                    if(selected.equals("order")){
                        JSONArray lines=new JSONArray();java.util.Set<String> seen=new java.util.HashSet<>();
                        String tier=customerRow.optString("price_tier","standard");
                        for(OrderLine line:orderLines){
                            JSONObject p=products.get(line.product.getSelectedItemPosition());
                            String id=p.getString("id");if(!seen.add(id))throw new IllegalArgumentException("duplicate_product");
                            int qty=Integer.parseInt(line.qty.getText().toString()),bonus=Integer.parseInt(line.bonus.getText().toString());
                            long discount=money(line.discount),price=p.getLong("price");
                            if(("retail".equals(tier)||"wholesale".equals(tier))&&!p.isNull(tier+"_price"))price=p.getLong(tier+"_price");
                            boolean carton=line.unit.getSelectedItemPosition()==1;int pack=carton?p.optInt("pack_size",1):1;
                            if(qty<1||bonus<0||discount<0||discount>=price||(carton&&pack<=1)||(long)qty*pack+bonus>10000)throw new IllegalArgumentException();
                            JSONObject item=new JSONObject().put("product",id).put("qty",qty).put("expected_unit_price",price).put("unit",carton?"carton":"piece").put("discount_per_unit",discount).put("bonus_qty",bonus);
                            if(carton)item.put("expected_pack_size",pack);
                            lines.put(item);
                        }
                        long dd=money(documentDiscount[0]);if(dd<0||lines.length()<1)throw new IllegalArgumentException();
                        data.put("lines",lines).put("document_discount",dd);
                        if(stockChoice[0].getSelectedItemPosition()==1)data.put("stock_source",profile.getString("account_id"));
                        detail="طلب "+lines.length()+" صنف · خصم إجمالي "+BigDecimal.valueOf(dd,2);
                    }else if(selected.equals("collection")){
                        long minor=new BigDecimal(amount[0].getText().toString()).movePointRight(2).longValueExact();
                        if(minor<1||minor>10_000_000_000_000L)throw new IllegalArgumentException();
                        data.put("amount",minor);detail="تحصيل مستقل "+BigDecimal.valueOf(minor,2);
                    }else if(selected.equals("visit")){
                        String memo=note[0].getText().toString().trim();if(memo.length()>250)throw new IllegalArgumentException();
                        data.put("notes",memo);
                        if(plannedVisit){JSONObject plan=plans.get(planChoice[0].getSelectedItemPosition()-1);data.put("plan_item",plan.getString("id"));detail="زيارة مخططة "+plan.getString("customer_name")+" · "+plan.getString("visit_date");}
                        else detail="زيارة تعتمد على نقطة التتبع عند الحفظ، لا تُعتمد قبل تحقق الخادم.";
                    }else if(selected.equals("prospect")){
                        String name=leadName[0].getText().toString().trim(),place=region[0].getText().toString().trim(),tel=phone[0].getText().toString().trim(),memo=note[0].getText().toString().trim();
                        if(name.isEmpty()||name.length()>120||place.isEmpty()||place.length()>120||tel.length()>30||memo.length()>250)throw new IllegalArgumentException();
                        data.put("name",name).put("region",place).put("phone",tel).put("note",memo);detail="عميل محتمل "+name+" (ليس عميلاً معتمداً)";
                    }else{
                        String due=LocalDate.parse(date[0].getText().toString()).toString();
                        String memo=note[0].getText().toString().trim();if(memo.isEmpty()||memo.length()>250)throw new IllegalArgumentException();
                        data.put("date",due).put("reason","general").put("note",memo);detail="متابعة "+due;
                    }
                    new AlertDialog.Builder(this).setMessage((customerRow==null?(plannedVisit?"زيارة مخططة":"عميل محتمل"):customerRow.getString("name"))+"\n"+detail+"\nسيتم الحفظ كمعلق وليس كعملية معتمدة.")
                        .setNegativeButton("إلغاء",null).setPositiveButton("حفظ",(dlg,w)->work(()->{
                            JSONObject current=auth();if(!same(profile,current)||!current.getString("account_id").equals(ctx.getString("account_id")))throw new IllegalStateException("account_changed");
                            String server=current.getString("origin"),account=current.getString("account_id");
                            String operation=UUID.randomUUID().toString();
                            if(selected.equals("visit")){
                                if(!current.has("started")||current.has("cutoff")||"review".equals(current.optString("status"))||!ctx.getString("company").equals(current.optString("company")))
                                    throw new IllegalStateException("tracking_session_required");
                                try(TrackingQueue tracking=new TrackingQueue(this)){
                                    TrackingQueue.VisitPoint point=tracking.recentVisitPoint(FieldState.scope(current),android.os.SystemClock.elapsedRealtime());
                                    if(point==null)throw new IllegalStateException("fresh_location_required");
                                    operation=point.event;data.put("session",current.getString("session")).put("event",point.event).put("captured_at",point.captured);
                                }
                            }
                            BusinessIntent intent=new BusinessIntent(server,account,ctx.getString("company"),operation,selected);
                            JSONObject envelope=new JSONObject().put("operation_id",intent.operation.toString()).put("account_id",account).put("kind",selected).put("data",data);
                            try(BusinessQueue queue=new BusinessQueue(this)){BusinessQueue.Entry head=queue.next(server,account);if(head!=null&&"REVIEW".equals(head.state))throw new IllegalStateException("review_pending");queue.enqueue(intent,envelope);history=queue.summary(server,account);}
                            if(selected.equals("visit"))FieldSyncWorker.enqueue(this);
                            BusinessSyncWorker.enqueue(this);
                        })).show();
                }catch(Exception error){info.setText("راجع القيم المدخلة قبل الحفظ.");}
            });
            button("رجوع",contextual?this::finish:this::draw);
        }catch(Exception e){if(contextual)contextualPending=true;drawContextError(contextual);}
    }
    private void drawContextError(boolean contextual){
        if(!contextual){draw();info.setText("تعذر فتح البيانات المحفوظة.");return;}
        ScrollView scroll=new ScrollView(this);area=new LinearLayout(this);unity=new MadarUnityUi(this);unity.screen(scroll,area);unity.brand(area);
        unity.title(text("عملية العميل"));info=text("تعذر فتح العملية للعميل المحدد. لم يتم إنشاء عملية.");unity.status(info);
        unity.action(area,"إعادة تحميل البيانات","",()->load(true));unity.action(area,"رجوع","",this::finish);
    }
}



