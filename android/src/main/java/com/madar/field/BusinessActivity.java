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
    private boolean busy;
    private JSONObject profile;
    private List<JSONObject> contexts=new ArrayList<>();
    private List<String> history=new ArrayList<>();
    @Override protected void onCreate(Bundle b){super.onCreate(b);load(false);}
    @Override protected void onDestroy(){io.shutdown();super.onDestroy();}
    private interface Job {void run()throws Exception;}
    private void work(Job j){
        if(busy||isDestroyed())return;
        busy=true;
        io.execute(()->{
            String error=null;
            try{j.run();}catch(Exception e){error="تعذر التنفيذ. البيانات المحفوظة لم تُحذف. راجع الاتصال والصلاحيات.";}
            final String message=error;
            runOnUiThread(()->{busy=false;if(!isDestroyed()){if(message!=null){if(info==null)draw();info.setText(message);}else draw();}});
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
    private TextView text(String value){TextView t=new TextView(this);t.setText(value);t.setTextSize(16);t.setPadding(0,9,0,9);t.setTextColor(Color.BLACK);area.addView(t);return t;}
    private Button button(String label,Runnable action){Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setOnClickListener(v->{if(!busy)action.run();});area.addView(b);return b;}
    private EditText input(String label,String value,int type){text(label);EditText e=new EditText(this);e.setInputType(type);e.setText(value);area.addView(e);return e;}
    private Spinner spinner(List<String> labels){Spinner s=new Spinner(this);ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,labels);s.setAdapter(adapter);area.addView(s);return s;}
    private static List<JSONObject> rows(JSONArray a)throws Exception{List<JSONObject> result=new ArrayList<>();for(int i=0;i<a.length();i++)result.add(a.getJSONObject(i));return result;}
    private static List<String> labels(List<JSONObject> values,String key){List<String> result=new ArrayList<>();for(JSONObject v:values)result.add(v.optString(key));return result;}
    private void draw(){
        ScrollView scroll=new ScrollView(this);area=new LinearLayout(this);area.setOrientation(LinearLayout.VERTICAL);area.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);area.setPadding(24,24,24,24);scroll.addView(area);setContentView(scroll);
        text("MADAR | عمليات ميدانية دون اتصال").setTextSize(23);
        info=text("البيانات المحفوظة قد تكون قديمة. العملية تظل PENDING حتى يقرها الخادم. لا تعتبر تحصيلاً أو فاتورة معتمدة.");
        button("تحديث بيانات العملاء والأسعار من الخادم",()->load(true));
        button("تحديث حالة العمليات وإرسال المعلق",()->load(false));
        if(!contexts.isEmpty()){
            Spinner companies=spinner(labels(contexts,"label"));
            button("إنشاء عملية للشركة المحددة",()->{
                int index=companies.getSelectedItemPosition();
                if(index>=0)form(contexts.get(index));
            });
        }else text("لا توجد بيانات شركة محفوظة. اتصل بالخادم أولاً.");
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
        text("آخر العمليات (100 كحد أقصى)");
        for(String entry:history)text(entry);
        button("رجوع",this::finish);
    }
    private void form(JSONObject ctx){
        try{
            if(!same(profile,auth()))throw new IllegalStateException("account_changed");
            area.removeAllViews();
            info=text("عملية جديدة · "+ctx.optString("label")+" · البيانات المحفوظة ليست تأكيداً للسعر أو المخزون");
            if(ctx.optBoolean("truncated"))text("القائمة المحفوظة محدودة بأول 200 سجل.");
            List<JSONObject> customers=rows(ctx.getJSONArray("customers"));
            List<JSONObject> products=rows(ctx.getJSONArray("products"));
            JSONArray allowed=ctx.getJSONArray("operations");
            List<String> kinds=new ArrayList<>(),kindLabels=new ArrayList<>();
            for(int n=0;n<allowed.length();n++){
                String kind=allowed.getString(n);
                if(kind.equals("order")&&products.isEmpty())continue;
                if(!kind.equals("prospect")&&customers.isEmpty())continue;
                kinds.add(kind);kindLabels.add(kind.equals("order")?"طلب بيع (صنف واحد)":kind.equals("collection")?"تحصيل مستقل":kind.equals("prospect")?"عميل محتمل":kind.equals("visit")?"زيارة مرتبطة بنقطة GPS":"متابعة عميل");
            }
            if(kinds.isEmpty()){text("لا توجد عمليات أو عملاء مصرح بهم في البيانات المحفوظة.");button("رجوع",this::draw);return;}
            TextView custLabel=text("العميل");Spinner customer=spinner(labels(customers,"name"));
            text("نوع العملية");Spinner kind=spinner(kindLabels);
            LinearLayout fields=new LinearLayout(this);fields.setOrientation(LinearLayout.VERTICAL);area.addView(fields);
            // Rebuild only the form fields when the type changes; avoid periodic screen replacement.
            final LinearLayout original=area;
            final EditText[] quantity={null},amount={null},date={null},note={null},leadName={null},region={null},phone={null};
            final Spinner[] product={null};
            kind.setOnItemSelectedListener(new android.widget.AdapterView.OnItemSelectedListener(){
                public void onNothingSelected(AdapterView<?> parent){}
                public void onItemSelected(AdapterView<?> parent,View view,int position,long id){
                    fields.removeAllViews();area=fields;
                    String selected=kinds.get(position);
                    customer.setVisibility(selected.equals("prospect")?View.GONE:View.VISIBLE);custLabel.setVisibility(customer.getVisibility());
                    if(selected.equals("order")){
                        text("الصنف");product[0]=spinner(labels(products,"name"));quantity[0]=input("الكمية (قطعة)","1",android.text.InputType.TYPE_CLASS_NUMBER);
                        text("السعر حسب شريحة العميل المحفوظة؛ يعاد التحقق منه عند المزامنة. مخزن رئيسي.");
                    }else if(selected.equals("collection"))amount[0]=input("المبلغ بالجنيه","",android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_DECIMAL);
                    else if(selected.equals("visit")){note[0]=input("ملاحظة الزيارة","",android.text.InputType.TYPE_CLASS_TEXT);text("تتطلب جلسة تتبع نشطة ونقطة دقيقة وحديثة؛ موقع مرجعي سابق مطلوب.");}
                    else if(selected.equals("prospect")){leadName[0]=input("اسم العميل المحتمل","",1);region[0]=input("المنطقة","",1);phone[0]=input("الهاتف","",android.text.InputType.TYPE_CLASS_PHONE);note[0]=input("ملاحظة","",1);}
                    else {date[0]=input("تاريخ المتابعة YYYY-MM-DD",LocalDate.now().toString(),android.text.InputType.TYPE_CLASS_TEXT);note[0]=input("ملاحظة المتابعة","",android.text.InputType.TYPE_CLASS_TEXT);}
                    area=original;
                }
            });
            button("حفظ العملية محلياً",()->{
                try{
                    int ci=customer.getSelectedItemPosition(),ki=kind.getSelectedItemPosition();
                    String selected=kinds.get(ki);
                    JSONObject customerRow=selected.equals("prospect")?null:customers.get(ci);
                    JSONObject data=new JSONObject();if(customerRow!=null)data.put("customer",customerRow.getString("id"));
                    String detail;
                    if(selected.equals("order")){
                        JSONObject p=products.get(product[0].getSelectedItemPosition());
                        int qty=Integer.parseInt(quantity[0].getText().toString());
                        if(qty<1||qty>10000)throw new IllegalArgumentException();
                        String tier=customerRow.optString("price_tier","standard");
                        long price=p.getLong("price");
                        if(("retail".equals(tier)||"wholesale".equals(tier))&&!p.isNull(tier+"_price"))price=p.getLong(tier+"_price");
                        data.put("lines",new JSONArray().put(new JSONObject().put("product",p.getString("id")).put("qty",qty).put("expected_unit_price",price)));
                        detail=p.getString("name")+" × "+qty+" · سعر محفوظ "+BigDecimal.valueOf(price,2);
                    }else if(selected.equals("collection")){
                        long minor=new BigDecimal(amount[0].getText().toString()).movePointRight(2).longValueExact();
                        if(minor<1||minor>10_000_000_000_000L)throw new IllegalArgumentException();
                        data.put("amount",minor);detail="تحصيل مستقل "+BigDecimal.valueOf(minor,2);
                    }else if(selected.equals("visit")){
                        String memo=note[0].getText().toString().trim();if(memo.length()>250)throw new IllegalArgumentException();
                        data.put("notes",memo);detail="زيارة تعتمد على نقطة التتبع عند الحفظ، لا تُعتمد قبل تحقق الخادم.";
                    }else if(selected.equals("prospect")){
                        String name=leadName[0].getText().toString().trim(),place=region[0].getText().toString().trim(),tel=phone[0].getText().toString().trim(),memo=note[0].getText().toString().trim();
                        if(name.isEmpty()||name.length()>120||place.isEmpty()||place.length()>120||tel.length()>30||memo.length()>250)throw new IllegalArgumentException();
                        data.put("name",name).put("region",place).put("phone",tel).put("note",memo);detail="عميل محتمل "+name+" (ليس عميلاً معتمداً)";
                    }else{
                        String due=LocalDate.parse(date[0].getText().toString()).toString();
                        String memo=note[0].getText().toString().trim();if(memo.isEmpty()||memo.length()>250)throw new IllegalArgumentException();
                        data.put("date",due).put("reason","general").put("note",memo);detail="متابعة "+due;
                    }
                    new AlertDialog.Builder(this).setMessage((customerRow==null?"عميل محتمل":customerRow.getString("name"))+"\n"+detail+"\nسيتم الحفظ كمعلق وليس كعملية معتمدة.")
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
            button("رجوع",this::draw);
        }catch(Exception e){draw();info.setText("تعذر فتح البيانات المحفوظة.");}
    }
}
