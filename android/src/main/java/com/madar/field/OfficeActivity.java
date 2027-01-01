package com.madar.field;

import android.app.Activity;
import android.os.Bundle;
import android.content.Intent;
import android.widget.EditText;
import android.text.TextWatcher;
import android.text.Editable;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Online, read-only native owner/accountant workspace, reauthorized on every refresh. */
public final class OfficeActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private LinearLayout area;
    private MadarUnityUi unity;
    private String company;
    private int generation;
    private boolean visible;
    private int page=0;
    private String salesQuery="", stockQuery="";

    @Override protected void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        try { company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString(); }
        catch (RuntimeException invalid) { finish(); }
    }
    @Override protected void onResume() {
        super.onResume();visible=true;
        if(company!=null) refresh();
    }
    @Override protected void onPause() {
        visible=false;generation++;
        // No prior company's figures survive a pause, failed refresh or role transition.
        if(area!=null)area.removeAllViews();
        if(unity!=null)unity.clearNavigation();
        super.onPause();
    }
    @Override protected void onDestroy() { io.shutdownNow();super.onDestroy(); }

    private TextView line(LinearLayout parent,String value) {
        TextView view=new TextView(this);view.setText(value);unity.text(view);parent.addView(view);return view;
    }
    private void button(String label,Runnable action) {
        Button b=new Button(this);b.setText(label);unity.button(b);
        b.setOnClickListener(v->{unity.feedback(v);action.run();});area.addView(b);
    }
    private void shell(String title) {
        unity=new MadarUnityUi(this);
        area=new LinearLayout(this);
        unity.screen(new ScrollView(this),area);unity.brand(area);
        unity.title(line(area,title));
    }
    private LinearLayout card(String title) {
        LinearLayout card=unity.panel(area);
        TextView heading=unity.label(card,title,false);heading.setTypeface(android.graphics.Typeface.create("sans-serif-medium",1));heading.setTextSize(16);
        return card;
    }
    private void message(String text,boolean retry) {
        shell("مدار | مساحة العمل");
        unity.status(line(area,text));
        if(retry)button("إعادة المحاولة",this::refresh);
        button("رجوع",this::finish);
    }
    private JSONObject profile()throws Exception {
        JSONObject p=new FieldState(this).read();
        if(!FieldApi.isToken(p.optString("cookie"))||p.optString("account_id").isEmpty())
            throw new IllegalStateException("auth_required");
        return p;
    }
    private static boolean same(JSONObject a,JSONObject b) {
        return OfficeWorkspace.same(a.optString("origin"),a.optString("account_id"),a.optString("cookie"),
                b.optString("origin"),b.optString("account_id"),b.optString("cookie"));
    }
    private JSONObject membership(FieldApi api,JSONObject profile)throws Exception {
        JSONObject me=api.request("/me",null,profile.getString("cookie"),null).body;
        if(!profile.getString("account_id").equals(me.getString("account_id")))
            throw new IllegalStateException("account_changed");
        JSONArray companies=me.getJSONArray("companies");
        for(int i=0;i<companies.length();i++){
            JSONObject item=companies.getJSONObject(i);
            if(company.equals(item.getString("id"))&&WarehouseWorkspace.office(item.getString("role"),item.optString("workspace")))return item;
        }
        throw new IllegalStateException("office_scope_denied");
    }
    private void refresh() {
        final int request=++generation;
        message("جارٍ تحميل بيانات الشركة من الخادم…",false);
        io.execute(()->{
            JSONObject p=null;
            try{
                p=profile();
                FieldApi api=new FieldApi(p.getString("origin"));
                JSONObject member=membership(api,p);
                String role=member.getString("role"), cookie=p.getString("cookie");
                JSONObject sales=api.request(OfficeWorkspace.path(company,role,"/live-summary"),null,cookie,null).body;
                JSONObject finance=api.request(OfficeWorkspace.path(company,role,"/finance-receivables"),null,cookie,null).body;
                // A membership can change while the requests are running; do not display a stale role.
                JSONObject latest=membership(api,p);
                if(!role.equals(latest.getString("role"))||!same(p,profile()))throw new IllegalStateException("account_changed");
                // Reject incomplete responses rather than substituting financial zeroes.
                sales.getJSONArray("orders");sales.getJSONArray("inventory");sales.getLong("notifications_unread");
                OfficeWorkspace.minor(finance.get("due"));OfficeWorkspace.minor(finance.get("credit"));finance.getLong("due_count");
                finance.getString("as_of");finance.getJSONObject("followups");
                runOnUiThread(()->{
                    if(visible&&!isDestroyed()&&request==generation){
                        try{render(latest,sales,finance);}catch(Exception invalid){message("تعذر قراءة بيانات الشركة. أعد المحاولة.",true);}
                    }
                });
            }catch(Exception error){
                if(p!=null&&error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401){
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                }
                final String msg=error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401?
                        "انتهت صلاحية الجلسة. ارجع لتسجيل الدخول.":
                        (error instanceof FieldApi.Failure&&(((FieldApi.Failure)error).status==403||((FieldApi.Failure)error).status==404))
                        ||error instanceof IllegalStateException?
                        "مساحة العمل غير متاحة لهذا الحساب أو تغيّرت الصلاحيات. راجع الإدارة.":
                        "تعذر جلب البيانات. لا تُعرض بيانات قديمة أو تقديرية. تحقق من الاتصال.";
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation)message(msg,true);});
            }
        });
    }
    private String amount(JSONObject data,String key)throws Exception {
        return OfficeWorkspace.money(OfficeWorkspace.minor(data.get(key)))+" ج.م";
    }
    private void finance(JSONObject data)throws Exception {
        unity.section(area,"أرصدة العملاء");
        unity.metrics(area,"إجمالي المستحق",amount(data,"due"),"أرصدة دائنة",amount(data,"credit"));
        JSONObject f=data.getJSONObject("followups");
        unity.metrics(area,"عملاء عليهم مستحقات",Long.toString(data.getLong("due_count")),"متابعات متأخرة",Long.toString(f.getLong("overdue")));
        LinearLayout panel=card("متابعة التحصيل");
        unity.row(panel,"متابعات اليوم",Long.toString(f.getLong("today")));
        unity.row(panel,"تاريخ التقرير",data.getString("as_of"));
        unity.action(area,"العملاء وكشوف الحسابات","بحث وعرض أرصدة وحركات العميل",()->open(CustomerActivity.class));
    }
    private interface Filter {void apply(String query)throws Exception;}
    private void search(String hint,String initial,Filter filter){
        EditText field=new EditText(this);field.setSingleLine(true);field.setHint(hint);field.setContentDescription(hint);unity.input(field);field.setText(initial);
        area.addView(field);field.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){try{filter.apply(s.toString());}catch(Exception invalid){message("تعذر عرض البيانات. أعد المحاولة.",true);}}
            public void afterTextChanged(Editable s){}
        });
    }
    private boolean match(String text,String query){return NativeWorkspacePresentation.matches(text,query);}
    private void sales(JSONObject data)throws Exception {
        unity.section(area,"آخر مستندات المبيعات");
        unity.label(area,"آخر 10 مستندات متاحة لحسابك",true);
        LinearLayout results=new LinearLayout(this);results.setOrientation(LinearLayout.VERTICAL);
        JSONArray orders=data.getJSONArray("orders");
        Filter redraw=query->{
            salesQuery=query;results.removeAllViews();int count=0;
            for(int i=0;i<orders.length();i++){
                JSONObject item=orders.getJSONObject(i);
                String number=item.getString("number"),name=item.getString("customer_name"),state=state(item.getString("state"));
                if(!match(number+" "+name+" "+state,query))continue;
                LinearLayout card=unity.panel(results);
                TextView customer=unity.label(card,name,false);customer.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
                unity.row(card,"المستند",number);unity.row(card,"القيمة",amount(item,"total"));unity.row(card,"الحالة",state);count++;
            }
            if(count==0){LinearLayout empty=unity.panel(results);unity.label(empty,orders.length()==0?"لا توجد مستندات مبيعات متاحة.":"لا توجد نتائج مطابقة.",true);}
        };
        if(orders.length()>0)search("بحث برقم المستند أو العميل",salesQuery,redraw);
        area.addView(results);redraw.apply(salesQuery);
    }
    private static String state(String state){
        switch(state){
            case "delivered":return "تم التسليم";
            case "invoiced":return "تمت الفوترة";
            case "mixed":return "حالات مختلفة داخل المستند";
            case "waiting":return "بانتظار الموافقة";
            case "approved":return "معتمد";
            case "preparing":return "قيد التجهيز";
            case "ready":return "جاهز";
            case "shipped":return "تم الشحن";
            case "rejected":return "مرفوض";
            case "cancelled":return "ملغى";
            default:return state;
        }
    }
    private void inventory(JSONObject data)throws Exception {
        unity.section(area,"المخزون الرئيسي");
        unity.label(area,"حتى 10 أصناف متاحة لحسابك",true);
        JSONArray rows=data.getJSONArray("inventory");
        LinearLayout results=new LinearLayout(this);results.setOrientation(LinearLayout.VERTICAL);
        Filter redraw=query->{
            stockQuery=query;results.removeAllViews();int count=0;
            for(int i=0;i<rows.length();i++){
                JSONObject item=rows.getJSONObject(i);
                if(!match(item.getString("name"),query))continue;
                LinearLayout card=unity.panel(results);TextView name=unity.label(card,item.getString("name"),false);name.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
                unity.row(card,"إجمالي الكمية",Long.toString(item.getLong("stock")));unity.row(card,"المحجوز",Long.toString(item.getLong("reserved")));count++;
            }
            if(count==0)unity.label(unity.panel(results),rows.length()==0?"لا توجد بيانات مخزون متاحة.":"لا توجد نتائج مطابقة.",true);
        };
        if(rows.length()>0)search("بحث باسم الصنف",stockQuery,redraw);
        area.addView(results);redraw.apply(stockQuery);
    }
    private void open(Class<?> target){
        if(!visible)return;
        Intent intent=new Intent(this,target);intent.putExtra("company",company);startActivity(intent);
    }
    private void operations(boolean owner){
        unity.section(area,"عمليات ومتابعة");
        unity.action(area,"العملاء","دليل العملاء والملفات وكشف الحساب",()->open(CustomerActivity.class));
        unity.action(area,"مرتجعات البيع","الفواتير المؤهلة والطلبات وحالة الاستلام",()->open(ReturnActivity.class));
        unity.action(area,"العهدة والتسليم","عهدة المخزون وتسليم النقدية",()->open(CustodyActivity.class));
        if(owner)unity.action(area,"متابعة فريق العمل","جلسات ومواقع المناديب المصرح بها",()->open(GpsActivity.class));
    }
    private void render(JSONObject member,JSONObject data,JSONObject finance)throws Exception {
        boolean owner="owner".equals(member.getString("role"));
        String role=member.getString("role");
        String[] labels=NativeWorkspacePresentation.labels(role);
        String[] icons=NativeWorkspacePresentation.sections(role);
        if(page<0||page>=labels.length)page=0;
        shell(page==0?(owner?"إدارة الشركة":"مساحة المحاسب"):labels[page]);
        TextView companyName=unity.label(area,member.getString("name"),true);companyName.setPadding(0,0,0,unity.dp(10));
        if(page==0){
            unity.hero(area,"المستحق على العملاء",amount(finance,"due"),"حتى "+finance.getString("as_of"));
            unity.metrics(area,"متابعات اليوم",Long.toString(finance.getJSONObject("followups").getLong("today")),"متابعات متأخرة",Long.toString(finance.getJSONObject("followups").getLong("overdue")));
            if(owner)unity.metrics(area,"إشعارات غير مقروءة",Long.toString(data.getLong("notifications_unread")),"مستندات معروضة",Integer.toString(data.getJSONArray("orders").length()));
            else unity.metrics(area,"أرصدة دائنة",amount(finance,"credit"),"عملاء عليهم مستحقات",Long.toString(finance.getLong("due_count")));
            operations(owner);
            unity.action(area,"تحديث البيانات","آخر قراءة من الخادم",this::refresh);
            unity.label(area,"المؤشرات للقراءة؛ الإجراءات تخضع لصلاحية الحساب.",true);
        }else if("sales".equals(icons[page]))sales(data);
        else if("finance".equals(icons[page]))finance(finance);
        else if("stock".equals(icons[page]))inventory(data);
        else{
            operations(owner);
            unity.section(area,"الحساب والإعدادات");
            unity.action(area,"تحديث البيانات","قراءة الحديث من الخادم",this::refresh);
            unity.action(area,"ألوان ومظهر مدار","الألوان والوضع الفاتح أو الداكن",()->unity.appearance(this::refresh));
            unity.action(area,"تبديل مساحة العمل","العودة إلى الحساب والشركات",this::finish);
        }
        final int selectedGeneration=generation;
        unity.navigation(labels,icons,page,index->{
            if(!visible||selectedGeneration!=generation||index==page)return;
            page=index;
            // The visible snapshot has already been reauthorized. Refresh/onResume rechecks membership;
            // changing tabs never posts a command or exposes another company's data.
            try{render(member,data,finance);}catch(Exception invalid){message("تعذر عرض البيانات. أعد المحاولة.",true);}
        });
    }
}


