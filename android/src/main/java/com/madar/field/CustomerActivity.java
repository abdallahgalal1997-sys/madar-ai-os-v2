package com.madar.field;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.HashSet;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Real company-scoped customer directory and server ledger; no storage or invented balances. */
public final class CustomerActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private LinearLayout area;
    private MadarUnityUi unity;
    private String company,selected=null,query="",tab="overview";
    private String boundOrigin,boundAccount;
    private int generation,shown=50,statementShown=30;
    private boolean visible;

    @Override protected void onCreate(Bundle saved){
        super.onCreate(saved);
        try{company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString();}
        catch(RuntimeException invalid){finish();}
    }
    @Override protected void onResume(){super.onResume();visible=true;if(company!=null)load();}
    @Override protected void onPause(){
        visible=false;generation++;
        if(area!=null)area.removeAllViews();
        if(unity!=null)unity.clearNavigation();
        super.onPause();
    }
    @Override protected void onDestroy(){io.shutdownNow();super.onDestroy();}
    @Override public void onBackPressed(){if(selected!=null){directory();}else super.onBackPressed();}
    private void directory(){selected=null;tab="overview";statementShown=30;load();}
    private void choose(String id){selected=id;tab="overview";statementShown=30;load();}
    private void shell(String title,String subtitle){
        unity=new MadarUnityUi(this);area=new LinearLayout(this);unity.screen(new ScrollView(this),area);unity.brand(area);
        TextView heading=unity.label(area,title,false);unity.title(heading);
        if(subtitle!=null&&!subtitle.isEmpty())unity.label(area,subtitle,true);
    }
    private void back(){unity.action(area,selected==null?"مساحة العمل":"قائمة العملاء","",selected==null?this::finish:this::directory);}
    private void status(String message,boolean retry,boolean pending){
        shell(selected==null?"العملاء":"ملف العميل","");
        TextView t=unity.label(area,message,false);unity.status(t);t.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if(pending){ProgressBar p=new ProgressBar(this);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(unity.dp(24),unity.dp(24));lp.gravity=android.view.Gravity.CENTER_HORIZONTAL;area.addView(p,lp);}
        if(retry)unity.action(area,"إعادة المحاولة","قراءة آمنة من الخادم",this::load);
        back();
    }
    private JSONObject profile()throws Exception{
        JSONObject p=new FieldState(this).read();
        if(!FieldApi.isToken(p.optString("cookie"))||p.optString("account_id").isEmpty())throw new IllegalStateException("auth_required");
        if(boundAccount!=null&&(!boundAccount.equals(p.getString("account_id"))||!boundOrigin.equals(p.getString("origin"))))
            throw new IllegalStateException("account_changed");
        return p;
    }
    private JSONObject membership(FieldApi api,JSONObject p)throws Exception{
        JSONObject me=api.request("/me",null,p.getString("cookie"),null).body;
        if(!p.getString("account_id").equals(me.getString("account_id")))throw new IllegalStateException("account_changed");
        JSONArray companies=me.getJSONArray("companies");
        for(int i=0;i<companies.length();i++){
            JSONObject item=companies.getJSONObject(i);
            if(company.equals(item.getString("id"))&&CustomerWorkspace.supports(item.getString("role")))return item;
        }
        throw new IllegalStateException("customer_scope_denied");
    }
    private static String rep(JSONObject row){return row.isNull("rep")?"":row.optString("rep","");}
    private static long minor(JSONObject row,String key)throws Exception{return OfficeWorkspace.minor(row.get(key));}
    private void validateList(JSONArray rows,String role,String account)throws Exception{
        Set<String> seen=new HashSet<>();
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);String id=row.getString("id");
            CustomerWorkspace.requireCustomer(id,id,role,rep(row),account);
            if(!seen.add(id)||row.getString("name").trim().isEmpty())throw new IllegalArgumentException("invalid_customer_list");
        }
    }
    private void validateAccount(JSONObject detail,String id,String role,String account)throws Exception{
        JSONObject statement=detail.getJSONObject("account"),customer=statement.getJSONObject("customer");
        CustomerWorkspace.requireCustomer(id,customer.getString("id"),role,rep(customer),account);
        if(customer.getString("name").trim().isEmpty())throw new IllegalArgumentException("invalid_customer");
        JSONArray entries=statement.getJSONArray("entries");
        long before=0;
        for(int i=0;i<entries.length();i++){
            JSONObject row=entries.getJSONObject(i);
            row.getString("ref");row.getString("kind");
            before=CustomerWorkspace.next(before,minor(row,"debit"),minor(row,"credit"),minor(row,"balance"));
        }
        CustomerWorkspace.closing(before,minor(statement,"balance"));
        JSONArray orders=detail.getJSONArray("orders");
        for(int i=0;i<orders.length();i++){
            JSONObject row=orders.getJSONObject(i);row.getString("id");row.getString("product");row.getString("status");row.getLong("qty");minor(row,"total");
        }
        if(!detail.isNull("contact"))detail.getJSONObject("contact");
    }
    private Set<String> actions(FieldApi api,JSONObject profile,String role,String id)throws Exception{
        Set<String> allowed=new HashSet<>();
        if(!"rep".equals(role))return allowed;
        JSONObject ctx=api.request(CustomerWorkspace.businessContext(company,role),null,profile.getString("cookie"),null).body;
        if(!company.equals(ctx.getString("company"))||!profile.getString("account_id").equals(ctx.getString("account_id")))
            throw new IllegalStateException("context_mismatch");
        JSONArray customers=ctx.getJSONArray("customers");
        boolean found=false;
        for(int i=0;i<customers.length();i++)if(id.equals(customers.getJSONObject(i).getString("id")))found=true;
        if(!found)return allowed;
        JSONArray operations=ctx.getJSONArray("operations");
        for(int i=0;i<operations.length();i++){
            String op=operations.getString(i);
            if(CustomerWorkspace.contextual(op)&&(!"order".equals(op)||ctx.getJSONArray("products").length()>0))allowed.add(op);
        }
        return allowed;
    }
    private void load(){
        final int request=++generation;final String target=selected;
        status(target==null?"جارٍ تحميل العملاء…":"جارٍ تحميل حساب العميل…",false,true);
        io.execute(()->{
            JSONObject p=null;
            try{
                p=profile();
                if(boundAccount==null){boundOrigin=p.getString("origin");boundAccount=p.getString("account_id");}
                FieldApi api=new FieldApi(p.getString("origin"));JSONObject member=membership(api,p);
                String role=member.getString("role"),cookie=p.getString("cookie"),actor=p.getString("account_id");
                JSONArray directory=null;JSONObject detail=null;Set<String> available=new HashSet<>();
                boolean actionUnavailable=false;
                if(target==null){directory=api.customerDirectory(company,role,cookie);validateList(directory,role,actor);}
                else{
                    detail=api.request(CustomerWorkspace.account(company,role,target),null,cookie,null).body;
                    validateAccount(detail,target,role,actor);
                    try{available=actions(api,p,role,target);}
                    catch(FieldApi.Failure e){
                        if(e.status==401)throw e;actionUnavailable=true;
                        if(e.status==403||e.status==404){
                            detail=api.request(CustomerWorkspace.account(company,role,target),null,cookie,null).body;
                            validateAccount(detail,target,role,actor);
                        }
                    }
                    catch(java.io.IOException e){actionUnavailable=true;}
                }
                JSONObject latest=membership(api,p);
                JSONObject check=profile();
                if(!role.equals(latest.getString("role"))||!OfficeWorkspace.same(p.getString("origin"),actor,cookie,check.getString("origin"),check.getString("account_id"),check.getString("cookie")))
                    throw new IllegalStateException("account_changed");
                final JSONArray rows=directory;final JSONObject data=detail;final Set<String> ops=available;final boolean limited=actionUnavailable;
                runOnUiThread(()->{
                    if(!visible||isDestroyed()||request!=generation)return;
                    try{if(target==null)renderList(latest,rows);else renderAccount(latest,data,ops,limited);}
                    catch(Exception invalid){status("تعذر عرض البيانات كاملةً. لم تُعرض قيم تقديرية.",true,false);}
                });
            }catch(Exception error){
                if(p!=null&&error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401){
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                }
                String message="تعذر تحميل البيانات كاملةً، تحقق من الاتصال ثم حاول مجدداً.";
                if(error instanceof FieldApi.Failure){
                    int code=((FieldApi.Failure)error).status;
                    if(code==401)message="انتهت صلاحية تسجيل الدخول. ارجع إلى مساحة العمل.";
                    else if(code==403||code==404)message="البيانات غير متاحة ضمن صلاحياتك الحالية.";
                }else if(error instanceof IllegalStateException)message="تغيّرت الجلسة أو الصلاحية. ارجع إلى مساحة العمل.";
                else if("response_too_large".equals(error.getMessage()))message="عدد الحركات أو العملاء أكبر من حد القراءة الآمنة. لن تُعرض بيانات ناقصة.";
                final String msg=message;
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation)status(msg,true,false);});
            }
        });
    }
    private void renderList(JSONObject member,JSONArray rows)throws Exception{
        shell("العملاء",member.getString("name"));
        EditText input=new EditText(this);input.setSingleLine(true);input.setHint("بحث باسم العميل");input.setContentDescription("بحث باسم العميل");unity.input(input);input.setText(query);area.addView(input);
        LinearLayout results=new LinearLayout(this);results.setOrientation(LinearLayout.VERTICAL);area.addView(results);
        int request=generation;
        final Runnable[] draw={null};draw[0]=()->{
            if(!visible||request!=generation)return;
            try{
                results.removeAllViews();int matches=0,visibleRows=0;
                for(int i=0;i<rows.length();i++){
                    JSONObject row=rows.getJSONObject(i);String name=row.getString("name");
                    if(!NativeWorkspacePresentation.matches(name,query))continue;
                    matches++;if(visibleRows++>=shown)continue;
                    String id=row.getString("id");
                    unity.action(results,name,CustomerWorkspace.tier(row.optString("price_tier","")),()->{if(visible&&request==generation)choose(id);});
                }
                if(matches==0)unity.label(unity.panel(results),rows.length()==0?"لا يوجد عملاء مصرح بهم.":"لا توجد نتائج مطابقة.",true);
                else{unity.label(results,"عرض "+Math.min(matches,shown)+" من "+matches,true);if(matches>shown)unity.action(results,"تحميل المزيد","",()->{shown+=50;draw[0].run();});}
            }catch(Exception invalid){status("تعذر تحميل قائمة العملاء.",true,false);}
        };
        input.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){query=s.toString();shown=50;draw[0].run();}
            public void afterTextChanged(Editable s){}
        });
        draw[0].run();unity.action(area,"تحديث العملاء","قراءة جديدة من الخادم",this::load);back();
    }
    private void startOperation(String operation,String customer){
        if(!visible||!CustomerWorkspace.contextual(operation)||!customer.equals(selected))return;
        Intent intent=new Intent(this,BusinessActivity.class);
        intent.putExtra("customer_company",company);intent.putExtra("customer_id",customer);intent.putExtra("customer_operation",operation);
        startActivity(intent);
    }
    private String money(JSONObject row,String key)throws Exception{return CustomerWorkspace.signedMoney(minor(row,key));}
    private String date(JSONObject row){return CustomerWorkspace.date(row.isNull("posted_at")?null:row.optString("posted_at"));}
    private void renderAccount(JSONObject member,JSONObject detail,Set<String> ops,boolean limited)throws Exception{
        JSONObject statement=detail.getJSONObject("account"),customer=statement.getJSONObject("customer");
        String id=customer.getString("id");long balance=minor(statement,"balance");
        shell(customer.getString("name"),member.getString("name")+" • ملف العميل");
        unity.hero(area,CustomerWorkspace.direction(balance),CustomerWorkspace.absoluteMoney(balance),"آخر كشف حساب من الخادم");
        if("overview".equals(tab)){
            unity.section(area,"معلومات العميل");LinearLayout contact=unity.panel(area);
            JSONObject info=detail.optJSONObject("contact");
            String phone=info==null?"":info.optString("phone",""),address=info==null?"":info.optString("address","");
            unity.row(contact,"الهاتف",phone.isEmpty()?"غير مسجل":phone);
            unity.row(contact,"العنوان",address.isEmpty()?"غير مسجل":address);
            unity.action(area,"كشف الحساب","الحركات والأرصدة قبل وبعد كل حركة",()->switchTab("statement",member,detail,ops,limited));
            unity.action(area,"آخر بنود المبيعات","الكميات والمبالغ وحالة الطلب",()->switchTab("orders",member,detail,ops,limited));
            if(!ops.isEmpty()){
                unity.section(area,"عمليات العميل");
                if(ops.contains("order"))unity.action(area,"طلب بيع","إنشاء عملية للعميل المحدد",()->startOperation("order",id));
                if(ops.contains("collection"))unity.action(area,"تحصيل","على حساب العميل المحدد",()->startOperation("collection",id));
                if(ops.contains("followup"))unity.action(area,"متابعة","تسجيل متابعة للعميل المحدد",()->startOperation("followup",id));
            }else if(limited)unity.label(area,"تعذر التحقق من الإجراءات المتاحة. حدّث ملف العميل.",true);
        }else if("statement".equals(tab)){
            unity.section(area,"كشف الحساب");
            JSONArray entries=statement.getJSONArray("entries");
            unity.label(area,"جميع الحركات المسجلة • الأحدث أولاً",true);
            if(entries.length()==0)unity.label(unity.panel(area),"لا توجد حركات حساب.",true);
            for(int i=entries.length()-1;i>=Math.max(0,entries.length()-statementShown);i--){
                JSONObject row=entries.getJSONObject(i);LinearLayout card=unity.panel(area);
                unity.label(card,CustomerWorkspace.entryKind(row.getString("kind")),false).setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
                unity.label(card,date(row),true);
                unity.row(card,"مرجع الحركة",row.getString("ref"));
                unity.row(card,"الرصيد قبل الحركة",CustomerWorkspace.signedMoney(CustomerWorkspace.preceding(minor(row,"balance"),minor(row,"debit"),minor(row,"credit"))));
                unity.row(card,"مدين",money(row,"debit"));unity.row(card,"دائن",money(row,"credit"));
                unity.row(card,"الرصيد بعد الحركة",money(row,"balance"));
            }
            if(entries.length()>statementShown)unity.action(area,"عرض حركات أقدم","",()->{statementShown+=30;switchTab("statement",member,detail,ops,limited);});
        }else{
            unity.section(area,"آخر بنود المبيعات");
            JSONArray orders=detail.getJSONArray("orders");
            if(orders.length()==0)unity.label(unity.panel(area),"لا توجد بنود مبيعات متاحة.",true);
            for(int i=0;i<orders.length();i++){
                JSONObject row=orders.getJSONObject(i);LinearLayout card=unity.panel(area);
                unity.label(card,row.getString("product"),false).setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
                unity.row(card,"الكمية",Long.toString(row.getLong("qty")));unity.row(card,"القيمة",money(row,"total"));
                unity.row(card,"الحالة",saleState(row.getString("status")));if(!row.isNull("stage"))unity.row(card,"المرحلة",saleState(row.optString("stage")));
            }
        }
        unity.action(area,"تحديث الملف","قراءة الحساب الحالي من الخادم",this::load);back();
        String[] tabs={"overview","statement","orders"};
        int at="statement".equals(tab)?1:"orders".equals(tab)?2:0;int request=generation;
        unity.navigation(new String[]{"نظرة عامة","كشف الحساب","المبيعات"},new String[]{"home","finance","sales"},at,index->{
            if(visible&&request==generation&&index!=at)switchTab(tabs[index],member,detail,ops,limited);
        });
    }
    private void switchTab(String target,JSONObject member,JSONObject detail,Set<String> ops,boolean limited){
        if(!visible)return;tab=target;
        try{renderAccount(member,detail,ops,limited);}catch(Exception invalid){status("تعذر عرض الملف.",true,false);}
    }
    private static String saleState(String value){
        switch(value){case "delivered":return "تم التسليم";case "invoiced":return "تمت الفوترة";case "waiting":return "بانتظار الاعتماد";case "approved":return "معتمد";case "preparing":return "قيد التجهيز";case "ready":return "جاهز";case "shipped":return "تم الشحن";case "rejected":return "مرفوض";case "cancelled":return "ملغى";default:return value;}
    }
}
