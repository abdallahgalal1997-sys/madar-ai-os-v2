package com.madar.field;

import android.app.Activity;
import android.os.Bundle;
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
        LinearLayout card=new LinearLayout(this);card.setOrientation(LinearLayout.VERTICAL);
        card.setPadding(unity.dp(14),unity.dp(9),unity.dp(14),unity.dp(9));
        card.setBackground(unity.surface(unity.palette.surface(unity.dark),unity.palette.focus(unity.dark),16));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=unity.dp(12);area.addView(card,lp);
        TextView heading=line(card,title);heading.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);return card;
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
            if(company.equals(item.getString("id"))&&OfficeWorkspace.supports(item.getString("role")))return item;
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
    private void finance(JSONObject data)throws Exception {
        LinearLayout card=card("الأرصدة والتحصيل");
        line(card,"إجمالي المستحق على العملاء: "+OfficeWorkspace.money(OfficeWorkspace.minor(data.get("due")))+" ج.م");
        line(card,"أرصدة دائنة للعملاء: "+OfficeWorkspace.money(OfficeWorkspace.minor(data.get("credit")))+" ج.م");
        line(card,"عملاء عليهم مستحقات: "+data.getLong("due_count"));
        JSONObject followups=data.getJSONObject("followups");
        line(card,"متابعات التحصيل المتأخرة: "+followups.getLong("overdue")+" · اليوم: "+followups.getLong("today"));
        line(card,"تاريخ التقرير: "+data.getString("as_of"));
    }
    private void sales(JSONObject data)throws Exception {
        LinearLayout card=card("آخر مستندات المبيعات · حتى 10");
        JSONArray orders=data.getJSONArray("orders");
        if(orders.length()==0)line(card,"لا توجد مستندات في البيانات المتاحة.");
        for(int i=0;i<orders.length();i++){
            JSONObject item=orders.getJSONObject(i);
            line(card,item.getString("number")+" · "+item.getString("customer_name"));
            line(card,OfficeWorkspace.money(OfficeWorkspace.minor(item.get("total")))+" ج.م · "+state(item.getString("state")));
        }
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
        LinearLayout card=card("المخزون الرئيسي · حتى 10 أصناف");
        JSONArray rows=data.getJSONArray("inventory");
        if(rows.length()==0)line(card,"لا توجد بيانات مخزون متاحة لهذا الحساب.");
        for(int i=0;i<rows.length();i++){
            JSONObject item=rows.getJSONObject(i);
            line(card,item.getString("name")+" · إجمالي "+item.getLong("stock")+" · محجوز "+item.getLong("reserved"));
        }
    }
    private void render(JSONObject member,JSONObject data,JSONObject finance)throws Exception {
        boolean owner="owner".equals(member.getString("role"));
        shell(owner?"مدار | إدارة الشركة":"مدار | مساحة المحاسب");
        unity.title(line(area,member.getString("name")));
        unity.status(line(area,"قراءة مباشرة عند التحديث • لا اعتماد أو تعديل مالي من هذه الشاشة"));
        if(owner){
            line(area,"إشعارات غير مقروءة: "+data.getLong("notifications_unread"));
            button("متابعة المناديب ومسارات العمل",()->{
                android.content.Intent intent=new android.content.Intent(this,GpsActivity.class);
                intent.putExtra("company",company);startActivity(intent);
            });
            sales(data);finance(finance);inventory(data);
        }else{finance(finance);sales(data);}
        button("مرتجعات البيع والفواتير المتاحة للرد",()->{
            android.content.Intent intent=new android.content.Intent(this,ReturnActivity.class);
            intent.putExtra("company",company);startActivity(intent);
        });
        button("العهدة المخزنية وتسليم النقدية",()->{
            android.content.Intent intent=new android.content.Intent(this,CustodyActivity.class);
            intent.putExtra("company",company);startActivity(intent);
        });
        button("تحديث البيانات",this::refresh);
        button("ألوان ومظهر مدار",()->unity.appearance(this::refresh));
        button("رجوع",this::finish);
    }
}
