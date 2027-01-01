package com.madar.field;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Bundle;
import android.text.InputFilter;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Native warehouse-only task surface; existing custody engine and single encrypted pending slot. */
public final class WarehouseActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private String company,companyName="",notice="",productId="",productName="",repId="",repName="";
    private final String[] queries={"","",""};
    private final int[] pages={1,1,1};
    private long selectedAvailable=0;
    private int tab=0,generation=0;
    private boolean visible,busy,hasMore;
    private MadarUnityUi unity;
    private LinearLayout area;
    private AlertDialog dialog;
    private ReturnCommand.Scope scope,draftScope;
    private CustodyCommand.Pending pending;
    private Set<String> actions=new HashSet<>();
    private JSONArray items=new JSONArray();
    @Override protected void onCreate(Bundle b){
        super.onCreate(b);if(getActionBar()!=null)getActionBar().hide();
        try{company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString();}
        catch(RuntimeException invalid){finish();}
    }
    @Override protected void onResume(){super.onResume();visible=true;if(company!=null)refresh();}
    @Override protected void onPause(){
        visible=false;generation++;if(dialog!=null)dialog.dismiss();busy=false;
        clearRead();if(area!=null)area.removeAllViews();if(unity!=null)unity.clearNavigation();super.onPause();
    }
    @Override protected void onDestroy(){io.shutdownNow();super.onDestroy();}
    private void clearRead(){scope=null;pending=null;actions=new HashSet<>();items=new JSONArray();companyName="";hasMore=false;}
    private void clearDraft(){productId=productName=repId=repName="";selectedAvailable=0;draftScope=null;notice="";}
    private boolean current(int request){return visible&&!isDestroyed()&&generation==request;}
    private JSONObject profile()throws Exception{
        JSONObject p=new FieldState(this).read();
        if(!FieldApi.isToken(p.optString("cookie")))throw new IllegalStateException("auth_required");
        BusinessIntent.canonical(p.getString("account_id"));return p;
    }
    private static boolean same(JSONObject a,JSONObject b){
        return OfficeWorkspace.same(a.optString("origin"),a.optString("account_id"),a.optString("cookie"),
            b.optString("origin"),b.optString("account_id"),b.optString("cookie"));
    }
    private JSONObject member(FieldApi api,JSONObject p)throws Exception{
        JSONObject me=api.request("/me",null,p.getString("cookie"),null).body;
        if(!p.getString("account_id").equals(me.getString("account_id")))throw new IllegalStateException("account_changed");
        JSONArray list=me.getJSONArray("companies");
        for(int i=0;i<list.length();i++){
            JSONObject m=list.getJSONObject(i);
            if(company.equals(m.getString("id"))&&WarehouseWorkspace.supports(m.getString("role"),m.optString("workspace")))return m;
        }
        throw new IllegalStateException("warehouse_scope_denied");
    }
    private static long quantity(JSONObject r,String key)throws Exception{
        long q=OfficeWorkspace.minor(r.get(key));if(q<0)throw new IllegalArgumentException("warehouse_quantity");return q;
    }
    private static void keys(JSONObject r,String... expected){
        Set<String> actual=new HashSet<>();java.util.Iterator<String> it=r.keys();while(it.hasNext())actual.add(it.next());
        if(!actual.equals(new HashSet<>(Arrays.asList(expected))))throw new IllegalArgumentException("warehouse_projection");
    }
    private Set<String> validate(JSONObject d,String account,String section,int page)throws Exception{
        keys(d,"company","account_id","role","workspace","access_version","limit","actions","items","page","has_more","section");
        if(!WarehouseWorkspace.matches(company,account,d.getString("company"),d.getString("account_id"),d.getString("role"),d.getString("workspace"))
                ||d.getInt("limit")!=WarehouseWorkspace.LIMIT||d.getInt("page")!=page||!section.equals(d.getString("section"))||d.getLong("access_version")<0)
            throw new IllegalArgumentException("warehouse_scope");
        JSONArray a=d.getJSONArray("actions");Set<String> permits=new HashSet<>();
        for(int i=0;i<a.length();i++)if(!permits.add(a.getString(i)))throw new IllegalArgumentException("duplicate_warehouse_action");
        if(!WarehouseWorkspace.actions(permits))throw new IllegalArgumentException("warehouse_actions");
        JSONArray rows=d.getJSONArray("items");
        if(rows.length()>WarehouseWorkspace.LIMIT||(d.getBoolean("has_more")&&rows.length()!=WarehouseWorkspace.LIMIT))throw new IllegalArgumentException("warehouse_limit");
        for(int i=0;i<rows.length();i++){
            JSONObject r=rows.getJSONObject(i);BusinessIntent.canonical(r.getString("id"));
            switch(section){
                case "stock":
                    keys(r,"id","name","stock","reserved","available");r.getString("name");
                    WarehouseWorkspace.available(quantity(r,"stock"),quantity(r,"reserved"),quantity(r,"available"));break;
                case "reps":keys(r,"id","email");r.getString("email");break;
                case "transfers":
                    keys(r,"id","rep","product","product_name","rep_email","direction","qty","received","remaining","status");
                    BusinessIntent.canonical(r.getString("rep"));BusinessIntent.canonical(r.getString("product"));
                    r.getString("product_name");r.getString("rep_email");
                    if(!Arrays.asList("issue","return").contains(r.getString("direction")))throw new IllegalArgumentException("warehouse_direction");
                    WarehouseWorkspace.status(r.getString("status"));
                    long total=quantity(r,"qty"),received=quantity(r,"received"),remaining=quantity(r,"remaining");
                    if(total<1||received>total||remaining>total-received)throw new IllegalArgumentException("warehouse_progress");break;
                default:throw new IllegalArgumentException("warehouse_section");
            }
        }
        return permits;
    }
    private void refresh(){
        final int request=++generation,selectedTab=tab,page=pages[tab];
        final String section=WarehouseWorkspace.section(tab),search=queries[tab];
        clearRead();message("جارٍ تحديث بيانات المخزن…",false);
        io.execute(()->{
            JSONObject p=null;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));member(api,p);
                String account=p.getString("account_id");
                JSONObject d=api.warehousePage(company,section,page,search,p.getString("cookie")).body;
                Set<String> offered=validate(d,account,section,page);
                ReturnCommand.Scope verified=new ReturnCommand.Scope(api.origin.toString(),account,company);
                CustodyCommand.Pending saved=new CustodyPendingStore(this).read(verified);
                JSONObject latest=member(api,p);
                if(!same(p,profile()))throw new IllegalStateException("account_changed");
                JSONArray rows=d.getJSONArray("items");boolean more=d.getBoolean("has_more");String name=latest.getString("name");
                runOnUiThread(()->{if(current(request)&&tab==selectedTab){
                    if(!verified.same(draftScope))clearDraft();
                    draftScope=scope=verified;pending=saved;actions=offered;items=rows;hasMore=more;companyName=name;
                    if(!actions.contains("stock_issue"))clearSelection();
                    try{render();}catch(Exception invalid){clearRead();clearDraft();message("تعذر قراءة بيانات المخزن.",true);}
                }});
            }catch(Exception failure){
                if(p!=null&&failure instanceof FieldApi.Failure&&((FieldApi.Failure)failure).status==401)
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                runOnUiThread(()->{if(current(request)){clearRead();clearDraft();message("المخزن غير متاح. تحقق من الاتصال أو الصلاحيات.",true);}});
            }
        });
    }
    private void clearSelection(){productId=productName=repId=repName="";selectedAvailable=0;}
    private TextView line(LinearLayout parent,String value){TextView v=new TextView(this);v.setText(value);unity.text(v);parent.addView(v);return v;}
    private void button(LinearLayout parent,String label,boolean secondary,Runnable task){
        Button b=new Button(this);b.setText(label);if(secondary)unity.secondary(b);else unity.button(b);
        b.setOnClickListener(v->{unity.feedback(v);task.run();});parent.addView(b);
    }
    private void shell(){
        unity=new MadarUnityUi(this);area=new LinearLayout(this);unity.screen(new ScrollView(this),area);
        unity.brand(area);unity.title(line(area,"أمين المخزن"));
    }
    private void message(String text,boolean retry){
        shell();TextView t=line(area,text);unity.status(t);t.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if(retry)button(area,"إعادة المحاولة",false,this::refresh);button(area,"رجوع",true,this::finish);
    }
    private boolean can(String kind){return visible&&!busy&&scope!=null&&pending==null&&actions.contains(kind);}
    private void rerender(){try{render();}catch(Exception invalid){clearRead();clearDraft();message("تعذر قراءة بيانات المخزن.",true);}}
    private void render()throws Exception{
        shell();unity.section(area,companyName);
        if(!notice.isEmpty())unity.status(line(area,notice));
        if(pending!=null){
            unity.status(line(area,"توجد حركة محفوظة لم يصل تأكيدها. لا تبدأ حركة أخرى."));
            if(pending.command.allowed("accountant",actions))button(area,"إعادة إرسال نفس الحركة",false,()->submit(pending.command,true));
            else line(area,"صلاحية إعادة الإرسال غير متاحة. الحركة محفوظة ولم تُحذف.");
        }else if(actions.isEmpty())unity.status(line(area,"عرض فقط · تنفيذ الحركات غير متاح"));
        else{
            LinearLayout selection=unity.panel(area);
            unity.row(selection,"الصنف",productName.isEmpty()?"اختر من المخزون":productName);
            unity.row(selection,"المندوب",repName.isEmpty()?"اختر من المندوبين":repName);
            if(can("stock_issue")&&!productId.isEmpty()&&!repId.isEmpty()&&selectedAvailable>0)
                button(selection,"طلب صرف بضاعة",false,()->confirm("stock_issue",null));
            if(!productId.isEmpty()||!repId.isEmpty())button(selection,"مسح الاختيار",true,()->{clearSelection();rerender();});
        }
        int currentTab=tab;
        String hint=tab==0?"بحث باسم الصنف":tab==1?"بحث ببريد المندوب":"بحث بالصنف أو المندوب";
        EditText search=new EditText(this);search.setSingleLine(true);search.setHint(hint);search.setContentDescription(hint);
        search.setFilters(new InputFilter[]{new InputFilter.LengthFilter(120)});search.setText(queries[tab]);unity.input(search);area.addView(search);
        button(area,"بحث",true,()->{queries[currentTab]=search.getText().toString().trim();pages[currentTab]=1;refresh();});
        unity.section(area,new String[]{"أرصدة المخزن","المندوبون","تحويلات العهدة"}[tab]);
        if(items.length()==0)line(area,"لا توجد نتائج.");
        for(int i=0;i<items.length();i++){
            JSONObject r=items.getJSONObject(i);LinearLayout card=unity.panel(area);
            if(tab==0){
                String id=r.getString("id"),name=r.getString("name");long available=quantity(r,"available");
                unity.section(card,name);unity.row(card,"الرصيد",Long.toString(quantity(r,"stock")));
                unity.row(card,"المحجوز",Long.toString(quantity(r,"reserved")));unity.row(card,"المتاح",Long.toString(available));
                if(can("stock_issue")&&available>0)button(card,id.equals(productId)?"الصنف محدد":"اختيار الصنف",true,()->{
                    productId=id;productName=name;selectedAvailable=available;rerender();
                });
            }else if(tab==1){
                String id=r.getString("id"),email=r.getString("email");unity.section(card,email);
                if(can("stock_issue"))button(card,id.equals(repId)?"المندوب محدد":"اختيار المندوب",true,()->{repId=id;repName=email;rerender();});
            }else{
                unity.section(card,r.getString("product_name"));unity.row(card,"المندوب",r.getString("rep_email"));
                unity.row(card,"نوع الحركة","issue".equals(r.getString("direction"))?"صرف":"رد للمخزن");
                unity.row(card,"الحالة",WarehouseWorkspace.status(r.getString("status")));
                unity.row(card,"الكمية / المستلم / المتبقي",quantity(r,"qty")+" / "+quantity(r,"received")+" / "+quantity(r,"remaining"));
                if("pending".equals(r.getString("status"))){
                    if(can("stock_approve"))button(card,"اعتماد الحركة",false,()->confirm("stock_approve",r));
                    if(can("stock_reject"))button(card,"رفض الحركة",true,()->confirm("stock_reject",r));
                }
            }
        }
        unity.caption(line(area,"صفحة "+pages[tab]));
        if(pages[tab]>1)button(area,"الصفحة السابقة",true,()->{pages[tab]--;refresh();});
        if(hasMore&&pages[tab]<10000)button(area,"الصفحة التالية",true,()->{pages[tab]++;refresh();});
        button(area,"تحديث البيانات",true,this::refresh);button(area,"رجوع",true,this::finish);
        unity.navigation(new String[]{"المخزون","المندوبون","التحويلات"},new String[]{"stock","customers","sales"},tab,index->{
            queries[currentTab]=search.getText().toString().trim();if(index!=tab){tab=index;refresh();}
        });
    }
    private String label(String kind){return kind.equals("stock_issue")?"طلب الصرف":kind.equals("stock_approve")?"اعتماد الحركة":"رفض الحركة";}
    private void confirm(String kind,JSONObject row){
        if(!can(kind))return;
        boolean issue=kind.equals("stock_issue");long max=WarehouseWorkspace.maxIssue(selectedAvailable);
        if(issue&&(max==0||productId.isEmpty()||repId.isEmpty()))return;
        ReturnCommand.Scope requestedScope=scope;int epoch=generation;
        String chosenProduct=productId,chosenRep=repId;
        LinearLayout content=new LinearLayout(this);content.setOrientation(LinearLayout.VERTICAL);int pad=unity.dp(20);content.setPadding(pad,pad,pad,pad);
        EditText qty=new EditText(this);
        if(issue){
            line(content,productName+" · "+repName);line(content,"الكمية (1 إلى "+max+")");
            qty.setInputType(InputType.TYPE_CLASS_NUMBER);qty.setSingleLine(true);unity.input(qty);content.addView(qty);
        }else line(content,row.optString("product_name")+" · "+row.optString("rep_email")+" · "+row.optString("qty"));
        line(content,"تُحدَّث الكميات بعد تأكيد الخادم فقط.");
        AlertDialog c=new AlertDialog.Builder(this).setTitle(label(kind)).setView(content).setNegativeButton("إلغاء",null).setPositiveButton("تأكيد",null).create();
        dialog=c;c.setOnDismissListener(x->{if(dialog==c)dialog=null;});c.show();
        c.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
            if(!current(epoch)||!requestedScope.same(scope)||!can(kind)){c.dismiss();return;}
            try{
                long value=issue?Long.parseLong(qty.getText().toString().trim()):-1;
                if(issue&&(value<1||value>max)){qty.setError("راجع الكمية المتاحة");return;}
                CustodyCommand cmd=new CustodyCommand(requestedScope,UUID.randomUUID(),kind,issue?"":row.getString("id"),issue?chosenRep:"",issue?chosenProduct:"",value,"");
                c.dismiss();submit(cmd,false);
            }catch(Exception invalid){if(issue)qty.setError("أدخل كمية صحيحة");else c.dismiss();}
        });
    }
    private static Long optionalAmount(JSONObject r,String key)throws Exception{return r.isNull(key)?null:quantity(r,key);}
    private void submit(CustodyCommand command,boolean retry){
        if(!visible||busy||scope==null||!scope.same(command.scope)||!command.allowed("accountant",actions)
                ||(retry?(pending==null||!pending.command.key.equals(command.key)):pending!=null))return;
        final int request=++generation;busy=true;message("جارٍ التحقق وتنفيذ "+label(command.kind)+"…",false);
        io.execute(()->{
            JSONObject p=null;CustodyCommand.Pending attempt=null;CustodyPendingStore store=new CustodyPendingStore(this);String outcome;
            boolean confirmed=false;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));String account=p.getString("account_id"),cookie=p.getString("cookie");
                if(!command.scope.same(new ReturnCommand.Scope(api.origin.toString(),account,company)))throw new IllegalStateException("account_changed");
                member(api,p);
                JSONObject d=api.warehousePage(company,"stock",1,"",cookie).body;
                if(!command.allowed("accountant",validate(d,account,"stock",1))||!same(p,profile()))throw new IllegalStateException("warehouse_scope");
                if(!retry)store.saveNew(command);attempt=store.beginAttempt(command.scope,command.key);
                if(!same(p,profile()))throw new IllegalStateException("account_changed");
                JSONObject ack=api.request(command.path(),new JSONObject(command.body()),cookie,null,command.key.toString()).body;
                if(!command.accepts(ack.getString("id"),ack.getString("status"),optionalAmount(ack,"received"),optionalAmount(ack,"recovered"),optionalAmount(ack,"remaining")))
                    throw new IllegalStateException("warehouse_ack_mismatch");
                store.resolve(command.scope,command.key);confirmed=true;outcome="أكد الخادم "+label(command.kind)+".";
            }catch(Exception failure){
                boolean rejected=false;
                if(failure instanceof FieldApi.Failure){
                    FieldApi.Failure f=(FieldApi.Failure)failure;
                    if(p!=null&&f.status==401)try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                    if(attempt!=null&&CustodyCommand.definiteRejection(attempt.attempts,f.status,f.code))
                        try{store.resolve(command.scope,command.key);rejected=true;}catch(Exception ignored){}
                }
                outcome=rejected?"رفض الخادم الحركة دون تنفيذ. راجع البيانات.":"لم يصل تأكيد صالح. الحركة المحفوظة تُعاد بنفس المرجع فقط.";
            }
            String result=outcome;boolean success=confirmed;
            runOnUiThread(()->{if(current(request)){busy=false;if(success)clearSelection();notice=result;draftScope=command.scope;refresh();}});
        });
    }
}
