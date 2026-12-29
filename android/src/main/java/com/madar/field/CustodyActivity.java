package com.madar.field;

import android.app.Activity;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Live scoped read-only custody. No optimistic financial or inventory writes. */
public final class CustodyActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private String company;
    private int generation;
    private boolean visible,stock=true;
    private MadarUnityUi unity;
    private LinearLayout area;
    private List<String> positions=new ArrayList<>(),transfers=new ArrayList<>(),balances=new ArrayList<>(),handovers=new ArrayList<>();
    private String name="",cash="";
    private boolean stockAvailable;
    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        if(getActionBar()!=null)getActionBar().hide();
        try{company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString();}
        catch(RuntimeException bad){finish();}
    }
    @Override protected void onResume(){super.onResume();visible=true;if(company!=null)refresh();}
    @Override protected void onPause(){visible=false;generation++;clear();if(area!=null)area.removeAllViews();super.onPause();}
    @Override protected void onDestroy(){io.shutdownNow();super.onDestroy();}
    private void clear(){positions.clear();transfers.clear();balances.clear();handovers.clear();cash="";name="";stockAvailable=false;}
    private TextView line(LinearLayout parent,String value){
        TextView t=new TextView(this);t.setText(value);unity.text(t);parent.addView(t);return t;
    }
    private void button(String label,boolean secondary,Runnable action){
        Button b=new Button(this);b.setText(label);if(secondary)unity.secondary(b);else unity.button(b);
        b.setOnClickListener(v->{unity.feedback(v);action.run();});area.addView(b);
    }
    private void shell(){
        unity=new MadarUnityUi(this);area=new LinearLayout(this);unity.screen(new ScrollView(this),area);
        unity.brand(area);unity.title(line(area,"العهدة"));
    }
    private void message(String v,boolean retry){
        shell();TextView t=line(area,v);unity.status(t);t.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if(retry)button("إعادة المحاولة",false,this::refresh);
        button("رجوع",true,this::finish);
    }
    private JSONObject profile()throws Exception{
        JSONObject p=new FieldState(this).read();
        if(!FieldApi.isToken(p.optString("cookie"))||p.optString("account_id").isEmpty())throw new IllegalStateException("auth_required");
        return p;
    }
    private JSONObject member(FieldApi api,JSONObject p)throws Exception{
        JSONObject me=api.request("/me",null,p.getString("cookie"),null).body;
        if(!p.getString("account_id").equals(me.getString("account_id")))throw new IllegalStateException("account_changed");
        JSONArray companies=me.getJSONArray("companies");
        for(int i=0;i<companies.length();i++){
            JSONObject m=companies.getJSONObject(i);
            if(company.equals(m.getString("id"))&&ReturnWorkspace.supports(m.getString("role")))return m;
        }
        throw new IllegalStateException("custody_scope_denied");
    }
    private static boolean same(JSONObject a,JSONObject b){
        return OfficeWorkspace.same(a.optString("origin"),a.optString("account_id"),a.optString("cookie"),
                b.optString("origin"),b.optString("account_id"),b.optString("cookie"));
    }
    private static String status(String value){
        switch(value){
            case "pending":return "بانتظار الاعتماد";
            case "approved":return "معتمد";
            case "posted":return "مرحّل";
            case "rejected":return "مرفوض";
            case "in_transit":return "في الطريق";
            case "partial":return "استلام جزئي";
            case "closed":return "مغلق";
            default:throw new IllegalArgumentException("unknown_custody_status");
        }
    }
    private static long amount(JSONObject r,String key)throws Exception{return OfficeWorkspace.minor(r.get(key));}
    private static String money(long v){return OfficeWorkspace.money(v);}
    private static JSONArray rows(JSONObject d,String key)throws Exception{
        JSONArray a=d.getJSONArray(key);if(a.length()>100)throw new IllegalArgumentException("custody_limit");return a;
    }
    private static void scope(JSONObject row,String role,String account)throws Exception{
        if("rep".equals(role)&&!account.equals(row.getString("rep")))throw new IllegalArgumentException("custody_scope");
    }
    private void refresh(){
        final int request=++generation;clear();message("جارٍ تحميل العهدة من الخادم…",false);
        io.execute(()->{
            JSONObject p=null;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));JSONObject member=member(api,p);
                String role=member.getString("role"),account=p.getString("account_id");
                JSONObject d=api.request("/companies/"+company+"/mobile/custody-context",null,p.getString("cookie"),null).body;
                if(!ReturnWorkspace.matches(company,account,role,d.getString("company"),d.getString("account_id"),d.getString("role"))
                        ||d.getInt("limit")!=100)throw new IllegalArgumentException("custody_scope");
                boolean available=d.getBoolean("stock_available");
                JSONArray ps=rows(d,"positions"),ts=rows(d,"transfers"),bs=rows(d,"balances"),hs=rows(d,"handovers");
                if(!available&&(ps.length()!=0||ts.length()!=0))throw new IllegalArgumentException("custody_scope");
                List<String> pp=new ArrayList<>(),tt=new ArrayList<>(),bb=new ArrayList<>(),hh=new ArrayList<>();
                for(int i=0;i<ps.length();i++){
                    JSONObject r=ps.getJSONObject(i);scope(r,role,account);
                    long total=amount(r,"stock"),reserved=amount(r,"reserved");
                    if(total<0||reserved<0||reserved>total)throw new IllegalArgumentException("invalid_stock");
                    pp.add(r.getString("product_name")+" · "+r.getString("email")+"\nعهدة "+total+" | محجوز "+reserved+" | متاح "+(total-reserved));
                }
                for(int i=0;i<ts.length();i++){
                    JSONObject r=ts.getJSONObject(i);scope(r,role,account);
                    String direction=r.getString("direction");if(!"issue".equals(direction)&&!"return".equals(direction))throw new IllegalArgumentException("direction");
                    tt.add(r.getString("product_name")+" · "+("issue".equals(direction)?"صرف":"رد للمخزن")+" · "+status(r.getString("status"))+
                        "\nالكمية "+amount(r,"qty")+" | مستلم "+amount(r,"received")+" | متبقٍ "+amount(r,"remaining"));
                }
                for(int i=0;i<bs.length();i++){
                    JSONObject r=bs.getJSONObject(i);scope(r,role,account);long held=amount(r,"custody"),pending=amount(r,"pending");
                    bb.add(r.getString("email")+"\nالعهدة "+money(held)+" | بانتظار التسوية "+money(pending)+" | المتاح "+money(Math.subtractExact(held,pending)));
                }
                for(int i=0;i<hs.length();i++){
                    JSONObject r=hs.getJSONObject(i);
                    hh.add(r.getString("email")+" · "+status(r.getString("status"))+"\n"+money(amount(r,"amount"))+" · "+r.getString("created"));
                }
                boolean rep="rep".equals(role);
                if(rep&&!d.isNull("cash"))throw new IllegalArgumentException("cash_scope");
                String cc=rep?"":money(amount(d,"cash"));
                JSONObject latest=member(api,p);
                if(!role.equals(latest.getString("role"))||!same(p,profile()))throw new IllegalStateException("account_changed");
                String nm=latest.getString("name");
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation){positions=pp;transfers=tt;balances=bb;handovers=hh;stockAvailable=available;name=nm;cash=cc;render();}});
            }catch(Exception failure){
                if(p!=null&&failure instanceof FieldApi.Failure&&((FieldApi.Failure)failure).status==401)
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation)message("تعذر عرض العهدة. تحقق من الاتصال والصلاحيات.",true);});
            }
        });
    }
    private void section(String title,List<String> records){
        unity.title(line(area,title));
        if(records.isEmpty())line(area,"لا توجد سجلات متاحة.");
        for(String record:records)line(area,record);
    }
    private void render(){
        shell();unity.title(line(area,name));unity.status(line(area,"قراءة مباشرة · حتى 100 سجل لكل قائمة"));
        button(stock?"عرض عهدة النقدية":"عرض عهدة البضاعة",false,()->{stock=!stock;render();});
        if(stock){
            if(!stockAvailable)line(area,"عرض المخزون غير متاح حسب صلاحياتك.");
            else{section("عهدة البضاعة",positions);section("حركات صرف واستلام ورد المخزون",transfers);}
        }else{
            if(!cash.isEmpty())line(area,"رصيد الخزينة الرئيسية: "+cash);
            section("عهدة التحصيل",balances);section("طلبات تسليم النقدية",handovers);
        }
        button("تحديث البيانات",true,this::refresh);button("رجوع",true,this::finish);
    }
}
