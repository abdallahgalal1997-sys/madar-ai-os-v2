package com.madar.field;

import android.app.Activity;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Real scoped PostgreSQL return reads. No local estimate, cache or mutation. */
public final class ReturnActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private String company;
    private int generation;
    private boolean visible,showInvoices;
    private MadarUnityUi unity;
    private LinearLayout area,result;
    private List<Item> invoices=new ArrayList<>(),returns=new ArrayList<>();
    private EditText search;
    private int shown=20;
    private String query="";
    private static final class Item {
        final String title,sub,detail;
        Item(String title,String sub,String detail){this.title=title;this.sub=sub;this.detail=detail;}
        boolean matches(String q){return ReturnWorkspace.includes(q,title+" "+sub+" "+detail);}
    }
    @Override protected void onCreate(Bundle saved){
        super.onCreate(saved);
        if(getActionBar()!=null)getActionBar().hide();
        try{company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString();}
        catch(RuntimeException invalid){finish();}
    }
    @Override protected void onResume(){super.onResume();visible=true;if(company!=null)refresh();}
    @Override protected void onPause(){
        visible=false;generation++;invoices.clear();returns.clear();
        if(area!=null)area.removeAllViews();
        search=null;result=null;query="";super.onPause();
    }
    @Override protected void onDestroy(){io.shutdownNow();super.onDestroy();}
    private TextView line(LinearLayout parent,String value){
        TextView text=new TextView(this);text.setText(value);unity.text(text);parent.addView(text);return text;
    }
    private Button button(LinearLayout parent,String label,boolean secondary,Runnable action){
        Button b=new Button(this);b.setText(label);
        if(secondary)unity.secondary(b);else unity.button(b);
        b.setOnClickListener(v->{unity.feedback(v);action.run();});parent.addView(b);return b;
    }
    private void shell(){
        unity=new MadarUnityUi(this);area=new LinearLayout(this);unity.screen(new ScrollView(this),area);
        unity.brand(area);unity.title(line(area,"مرتجعات البيع"));
    }
    private void message(String value,boolean retry){
        shell();TextView t=line(area,value);unity.status(t);t.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if(retry)button(area,"إعادة المحاولة",false,this::refresh);
        else {ProgressBar p=new ProgressBar(this);LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(unity.dp(28),unity.dp(28));
            lp.gravity=android.view.Gravity.CENTER_HORIZONTAL;area.addView(p,lp);}
        button(area,"رجوع",true,this::finish);
    }
    private JSONObject profile()throws Exception{
        JSONObject p=new FieldState(this).read();
        if(!FieldApi.isToken(p.optString("cookie"))||p.optString("account_id").isEmpty())
            throw new IllegalStateException("auth_required");
        return p;
    }
    private JSONObject member(FieldApi api,JSONObject profile)throws Exception{
        JSONObject me=api.request("/me",null,profile.getString("cookie"),null).body;
        if(!profile.getString("account_id").equals(me.getString("account_id")))throw new IllegalStateException("account_changed");
        JSONArray companies=me.getJSONArray("companies");
        for(int i=0;i<companies.length();i++){
            JSONObject m=companies.getJSONObject(i);
            if(company.equals(m.getString("id"))&&ReturnWorkspace.supports(m.getString("role")))return m;
        }
        throw new IllegalStateException("return_scope_denied");
    }
    private static boolean same(JSONObject a,JSONObject b){
        return OfficeWorkspace.same(a.optString("origin"),a.optString("account_id"),a.optString("cookie"),
                b.optString("origin"),b.optString("account_id"),b.optString("cookie"));
    }
    private void refresh(){
        final int request=++generation;
        invoices.clear();returns.clear();result=null;search=null;query="";shown=20;
        message("جارٍ تحميل المرتجعات من الخادم…",false);
        io.execute(()->{
            JSONObject p=null;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));
                JSONObject m=member(api,p);String role=m.getString("role"),cookie=p.getString("cookie");
                JSONObject data=api.request(ReturnWorkspace.path(company,role),null,cookie,null).body;
                if(!ReturnWorkspace.matches(company,p.getString("account_id"),role,data.getString("company"),
                        data.getString("account_id"),data.getString("role"))||data.getInt("limit")!=ReturnWorkspace.LIMIT)
                    throw new IllegalStateException("return_scope_denied");
                List<Item> ii=parseInvoices(data.getJSONArray("invoices")),rr=parseReturns(data.getJSONArray("returns"));
                JSONObject latest=member(api,p);
                if(!role.equals(latest.getString("role"))||!same(p,profile()))throw new IllegalStateException("account_changed");
                String companyName=latest.getString("name");
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation){invoices=ii;returns=rr;render(companyName);}});
            }catch(Exception error){
                if(p!=null&&error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401)
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                final String msg=error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401?
                    "انتهت صلاحية الجلسة. ارجع لتسجيل الدخول.":
                    error instanceof IllegalStateException||(error instanceof FieldApi.Failure&&
                    (((FieldApi.Failure)error).status==403||((FieldApi.Failure)error).status==404))?
                    "المرتجعات غير متاحة لهذا الحساب أو هذه البيئة. راجع الصلاحيات.":
                    "تعذر تحميل بيانات المرتجعات. تحقق من الاتصال وأعد المحاولة.";
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation)message(msg,true);});
            }
        });
    }
    private static List<Item> parseInvoices(JSONArray array)throws Exception{
        List<Item> items=new ArrayList<>();
        if(array.length()>ReturnWorkspace.LIMIT)throw new IllegalArgumentException("return_limit");
        for(int i=0;i<array.length();i++){
            JSONObject doc=array.getJSONObject(i);BusinessIntent.canonical(doc.getString("id"));
            JSONArray lines=doc.getJSONArray("returnable");
            for(int j=0;j<lines.length();j++){
                JSONObject row=lines.getJSONObject(j);BusinessIntent.canonical(row.getString("id"));
                long remaining=ReturnWorkspace.quantity(row.get("remaining"));
                items.add(new Item(doc.getString("customer_name"),"فاتورة "+doc.getString("number")+" · "+row.getString("product"),
                        "الكمية المتاحة للرد: "+remaining));
                if(items.size()>ReturnWorkspace.LIMIT)throw new IllegalArgumentException("return_limit");
            }
        }return items;
    }
    private static List<Item> parseReturns(JSONArray array)throws Exception{
        if(array.length()>ReturnWorkspace.LIMIT)throw new IllegalArgumentException("return_limit");
        List<Item> items=new ArrayList<>();
        for(int i=0;i<array.length();i++){
            JSONObject row=array.getJSONObject(i);
            BusinessIntent.canonical(row.getString("id"));String original=BusinessIntent.canonical(row.getString("order_id")).toString();
            String status=row.getString("status");
            long qty=ReturnWorkspace.quantity(row.get("qty")),amount=ReturnWorkspace.amount(row.get("amount"));
            String detail=ReturnWorkspace.effect(status)+": "+OfficeWorkspace.money(amount)+" ج.م"+"\nالكمية: "+qty;
            if("received".equals(status)){
                long sellable=ReturnWorkspace.sellable(row.get("sellable_qty"),qty);
                String loc=row.optString("stock_rep","");
                String destination="main".equals(loc)?"المخزن الرئيسي":row.isNull("stock_rep")?"غير متاح":"عهدة مندوب";
                detail+=" · صالح للبيع: "+sellable+" · تالف: "+(qty-sellable)+"\nجهة الاستلام: "+destination;
            }
            items.add(new Item(row.getString("customer")+" · "+row.getString("product"),
                    ReturnWorkspace.status(status)+" · مرجع بند "+original.substring(0,8),detail));
        }return items;
    }
    private void render(String name){
        shell();line(area,name);
        unity.status(line(area,"قراءة مباشرة من الخادم · حتى 100 بند ضمن أحدث الفواتير و100 مرتجع. لا اعتماد أو تعديل من هذه الشاشة."));
        LinearLayout tabs=new LinearLayout(this);tabs.setOrientation(LinearLayout.HORIZONTAL);
        area.addView(tabs);
        Button existing=button(tabs,"المرتجعات",showInvoices,()->{showInvoices=false;shown=20;render(name);});
        Button eligible=button(tabs,"متاح للرد",!showInvoices,()->{showInvoices=true;shown=20;render(name);});
        LinearLayout.LayoutParams lp1=new LinearLayout.LayoutParams(0,-2,1);lp1.setMarginEnd(unity.dp(4));existing.setLayoutParams(lp1);
        LinearLayout.LayoutParams lp2=new LinearLayout.LayoutParams(0,-2,1);lp2.setMarginStart(unity.dp(4));eligible.setLayoutParams(lp2);
        existing.setSelected(!showInvoices);eligible.setSelected(showInvoices);
        search=new EditText(this);search.setSingleLine(true);search.setHint("بحث بالعميل أو الصنف أو المرجع");
        search.setContentDescription("بحث في السجلات المعروضة");search.setText(query);unity.input(search);area.addView(search);
        result=new LinearLayout(this);result.setOrientation(LinearLayout.VERTICAL);area.addView(result);
        search.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){query=s.toString();shown=20;renderResults();}
            public void afterTextChanged(Editable s){}
        });
        renderResults();
        button(area,"تحديث",true,this::refresh);
        button(area,"رجوع",true,this::finish);
    }
    private void renderResults(){
        result.removeAllViews();String q=search.getText().toString();
        List<Item> matching=new ArrayList<>();
        for(Item i:showInvoices?invoices:returns)if(i.matches(q))matching.add(i);
        line(result,"النتائج ضمن السجلات المعروضة: "+matching.size());
        if(matching.isEmpty())line(result,q.trim().isEmpty()?"لا توجد سجلات في النطاق المتاح.":"لا توجد نتائج مطابقة للبحث.");
        for(int i=0;i<Math.min(shown,matching.size());i++){
            Item item=matching.get(i);
            LinearLayout c=new LinearLayout(this);c.setOrientation(LinearLayout.VERTICAL);
            int pad=unity.dp(14);c.setPadding(pad,pad,pad,pad);
            c.setBackground(unity.surface(unity.palette.surface(unity.dark),0,18));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=unity.dp(10);result.addView(c,lp);
            TextView heading=line(c,item.title);heading.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
            line(c,item.sub);line(c,item.detail);
        }
        if(matching.size()>shown)button(result,"عرض المزيد",true,()->{shown+=20;renderResults();});
    }
}
