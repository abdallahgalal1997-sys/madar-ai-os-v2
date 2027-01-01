package com.madar.field;

import android.app.Activity;
import android.app.AlertDialog;
import android.text.InputType;
import android.widget.EditText;
import android.widget.Spinner;
import android.widget.ArrayAdapter;
import java.math.BigDecimal;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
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

/** Live scoped custody actions. No optimistic financial or inventory writes. */
public final class CustodyActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private String company;
    private int generation;
    private boolean visible,stock=true;
    private MadarUnityUi unity;
    private LinearLayout area;
    private List<String> positions=new ArrayList<>(),transfers=new ArrayList<>(),balances=new ArrayList<>(),handovers=new ArrayList<>();
    private String name="",cash="";
    private boolean stockAvailable,busy;
    private String role="",notice="";
    private ReturnCommand.Scope commandScope,noticeScope;
    private CustodyCommand.Pending pending;
    private Set<String> actions=new HashSet<>();
    private JSONArray positionRows,transferRows,balanceRows,handoverRows,products;
    private AlertDialog confirmation;
    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        if(getActionBar()!=null)getActionBar().hide();
        try{company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString();}
        catch(RuntimeException bad){finish();}
    }
    @Override protected void onResume(){super.onResume();visible=true;if(company!=null)refresh();}
    @Override protected void onPause(){visible=false;generation++;if(confirmation!=null)confirmation.dismiss();notice="";noticeScope=null;busy=false;clear();if(area!=null)area.removeAllViews();super.onPause();}
    @Override protected void onDestroy(){io.shutdownNow();super.onDestroy();}
    private void clear(){positions.clear();transfers.clear();balances.clear();handovers.clear();cash="";name="";stockAvailable=false;role="";commandScope=null;pending=null;actions=new HashSet<>();positionRows=transferRows=balanceRows=handoverRows=products=null;}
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
            if(company.equals(m.getString("id"))&&ReturnWorkspace.supports(m.getString("role"))&&m.optString("workspace").isEmpty())return m;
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
                ReturnCommand.Scope currentScope=new ReturnCommand.Scope(api.origin.toString(),account,company);
                Set<String> offered=offered(d);CustodyCommand.Pending saved=new CustodyPendingStore(this).read(currentScope);
                JSONArray catalog=d.optJSONArray("issue_products");if(catalog==null)catalog=new JSONArray();
                if(catalog.length()>100)throw new IllegalArgumentException("custody_limit");
                for(int i=0;i<catalog.length();i++){BusinessIntent.canonical(catalog.getJSONObject(i).getString("id"));catalog.getJSONObject(i).getString("name");}
                final JSONArray issueCatalog=catalog;
                boolean available=d.getBoolean("stock_available");
                JSONArray ps=rows(d,"positions"),ts=rows(d,"transfers"),bs=rows(d,"balances"),hs=rows(d,"handovers");
                if(!available&&(ps.length()!=0||ts.length()!=0))throw new IllegalArgumentException("custody_scope");
                List<String> pp=new ArrayList<>(),tt=new ArrayList<>(),bb=new ArrayList<>(),hh=new ArrayList<>();
                for(int i=0;i<ps.length();i++){
                    JSONObject r=ps.getJSONObject(i);scope(r,role,account);BusinessIntent.canonical(r.getString("rep"));BusinessIntent.canonical(r.getString("product"));
                    long total=amount(r,"stock"),reserved=amount(r,"reserved");
                    if(total<0||reserved<0||reserved>total)throw new IllegalArgumentException("invalid_stock");
                    pp.add(r.getString("product_name")+" · "+r.getString("email")+"\nعهدة "+total+" | محجوز "+reserved+" | متاح "+(total-reserved));
                }
                for(int i=0;i<ts.length();i++){
                    JSONObject r=ts.getJSONObject(i);scope(r,role,account);BusinessIntent.canonical(r.getString("id"));
                    String direction=r.getString("direction");if(!"issue".equals(direction)&&!"return".equals(direction))throw new IllegalArgumentException("direction");
                    tt.add(r.getString("product_name")+" · "+("issue".equals(direction)?"صرف":"رد للمخزن")+" · "+status(r.getString("status"))+
                        "\nالكمية "+amount(r,"qty")+" | مستلم "+amount(r,"received")+" | متبقٍ "+amount(r,"remaining"));
                }
                for(int i=0;i<bs.length();i++){
                    JSONObject r=bs.getJSONObject(i);scope(r,role,account);BusinessIntent.canonical(r.getString("rep"));long held=amount(r,"custody"),pending=amount(r,"pending");
                    bb.add(r.getString("email")+"\nالعهدة "+money(held)+" | بانتظار التسوية "+money(pending)+" | المتاح "+money(Math.subtractExact(held,pending)));
                }
                for(int i=0;i<hs.length();i++){
                    JSONObject r=hs.getJSONObject(i);BusinessIntent.canonical(r.getString("id"));
                    hh.add(r.getString("email")+" · "+status(r.getString("status"))+"\n"+money(amount(r,"amount"))+" · "+r.getString("created"));
                }
                boolean rep="rep".equals(role);
                if(rep&&!d.isNull("cash"))throw new IllegalArgumentException("cash_scope");
                String cc=rep?"":money(amount(d,"cash"));
                JSONObject latest=member(api,p);
                if(!role.equals(latest.getString("role"))||!same(p,profile()))throw new IllegalStateException("account_changed");
                String nm=latest.getString("name");
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation){positions=pp;transfers=tt;balances=bb;handovers=hh;stockAvailable=available;name=nm;cash=cc;this.role=role;commandScope=currentScope;pending=saved;actions=offered;positionRows=ps;transferRows=ts;balanceRows=bs;handoverRows=hs;products=issueCatalog;if(!currentScope.same(noticeScope))notice="";render();}});
            }catch(Exception failure){
                if(p!=null&&failure instanceof FieldApi.Failure&&((FieldApi.Failure)failure).status==401)
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation)message("تعذر عرض العهدة. تحقق من الاتصال والصلاحيات.",true);});
            }
        });
    }
    private static Set<String> offered(JSONObject data)throws Exception{
        Set<String> result=new HashSet<>();JSONArray list=data.optJSONArray("actions");
        if(list==null)return result;
        if(list.length()>9)throw new IllegalArgumentException("unknown_custody_actions");
        for(int i=0;i<list.length();i++){String v=list.getString(i);
            if(!java.util.Arrays.asList("stock_issue","stock_return","stock_receive","stock_recover","stock_approve","stock_reject","cash_request","cash_approve","cash_reject").contains(v))throw new IllegalArgumentException("unknown_custody_action");
            result.add(v);}
        return result;
    }
    private void section(String title,List<String> records){
        unity.title(line(area,title));
        if(records.isEmpty())line(area,"لا توجد سجلات متاحة.");
        for(String record:records)line(area,record);
    }
    private void render(){
        shell();unity.title(line(area,name));unity.status(line(area,"بيانات مباشرة · حتى 100 سجل لكل قائمة"));
        if(!notice.isEmpty())unity.status(line(area,notice));
        if(pending!=null){
            unity.status(line(area,"عملية محفوظة بانتظار تأكيد الخادم. لا تبدأ عملية جديدة قبل حسمها."));
            if(pending.command.allowed(role,actions))button("إعادة إرسال العملية نفسها",false,()->submit(pending.command,true));
            else line(area,"إعادة الإرسال غير متاحة بالصلاحيات الحالية.");
        }
        button(stock?"عرض عهدة النقدية":"عرض عهدة البضاعة",false,()->{stock=!stock;render();});
        if(stock){
            if(!stockAvailable)line(area,"عرض المخزون غير متاح حسب صلاحياتك.");
            else{
                if(can("stock_issue")&&products.length()>0&&balanceRows.length()>0)button("صرف بضاعة لمندوب",false,()->confirm("stock_issue",null,10000));
                records("عهدة البضاعة",positions,positionRows,"position");
                records("حركات صرف واستلام ورد المخزون",transfers,transferRows,"transfer");
            }
        }else{
            if(!cash.isEmpty())line(area,"رصيد الخزينة الرئيسية: "+cash);
            records("عهدة التحصيل",balances,balanceRows,"balance");records("طلبات تسليم النقدية",handovers,handoverRows,"handover");
        }
        button("تحديث البيانات",true,this::refresh);button("رجوع",true,this::finish);
    }

    private boolean can(String kind){return visible&&!busy&&pending==null&&commandScope!=null&&actions.contains(kind);}
    private String label(String kind){
        switch(kind){
            case "stock_issue":return "صرف بضاعة";case "stock_return":return "رد بضاعة للمخزن";
            case "stock_approve":return "اعتماد الحركة";case "stock_reject":return "رفض الحركة";
            case "stock_receive":return "تأكيد الاستلام";case "stock_recover":return "استرداد البضاعة";
            case "cash_request":return "طلب تسليم النقدية";case "cash_approve":return "اعتماد تسليم النقدية";
            default:return "رفض تسليم النقدية";
        }
    }
    private void records(String heading,List<String> labels,JSONArray records,String type){
        unity.title(line(area,heading));if(labels.isEmpty())line(area,"لا توجد سجلات متاحة.");
        for(int i=0;i<labels.size();i++){
            line(area,labels.get(i));JSONObject row=records.optJSONObject(i);if(row==null)continue;
            try{
                String status=row.optString("status");
                if("position".equals(type)){
                    long free=amount(row,"stock")-amount(row,"reserved");
                    if(can("stock_return")&&free>0)button("رد بضاعة",true,()->confirm("stock_return",row,Math.min(free,10000)));
                }else if("transfer".equals(type)){
                    if("pending".equals(status)){
                        if(can("stock_approve"))button("اعتماد الحركة",false,()->confirm("stock_approve",row,-1));
                        if(can("stock_reject"))button("رفض الحركة",true,()->confirm("stock_reject",row,-1));
                    }
                    long remaining=amount(row,"remaining");
                    if("issue".equals(row.getString("direction"))&&remaining>0&&("in_transit".equals(status)||"partial".equals(status))){
                        if(can("stock_receive"))button("تأكيد استلام كمية",false,()->confirm("stock_receive",row,Math.min(remaining,10000)));
                        if(can("stock_recover"))button("استرداد كمية",true,()->confirm("stock_recover",row,Math.min(remaining,10000)));
                    }
                }else if("balance".equals(type)){
                    long free=Math.subtractExact(amount(row,"custody"),amount(row,"pending"));
                    if(can("cash_request")&&free>0)button("تسليم نقدية",false,()->confirm("cash_request",row,Math.min(free,10000000000000L)));
                }else if("handover".equals(type)&&"pending".equals(status)){
                    if(can("cash_approve"))button("اعتماد التسليم",false,()->confirm("cash_approve",row,-1));
                    if(can("cash_reject"))button("رفض التسليم",true,()->confirm("cash_reject",row,-1));
                }
            }catch(Exception bad){/* Malformed action detail cannot enable a write. */}
        }
    }
    private Spinner picker(LinearLayout form,JSONArray rows,String label,String key)throws Exception{
        line(form,label);Spinner picker=new Spinner(this);ArrayList<String> options=new ArrayList<>();
        for(int i=0;i<rows.length();i++)options.add(rows.getJSONObject(i).getString(key));
        ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,options);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);picker.setAdapter(adapter);form.addView(picker);return picker;
    }
    private void confirm(String kind,JSONObject row,long max){
        if(!can(kind))return;
        final ReturnCommand.Scope selectedScope=commandScope;final int epoch=generation;
        final JSONArray catalog=products,reps=balanceRows;
        LinearLayout form=new LinearLayout(this);form.setOrientation(LinearLayout.VERTICAL);int pad=unity.dp(20);form.setPadding(pad,pad,pad,pad);
        final EditText qty=new EditText(this),note=new EditText(this);
        final boolean issue=kind.equals("stock_issue"),money=kind.equals("cash_request"),recover=kind.equals("stock_recover");
        final Spinner productPicker,repPicker;
        try{
            if(issue){productPicker=picker(form,catalog,"الصنف","name");repPicker=picker(form,reps,"المندوب","email");}
            else{productPicker=null;repPicker=null;
                if(row!=null)line(form,row.optString("product_name",row.optString("email")));}
            if(max>0){
                line(form,money?"المبلغ المتاح: "+OfficeWorkspace.money(max)+" ج.م":"الكمية (1 إلى "+max+")");
                qty.setInputType(InputType.TYPE_CLASS_NUMBER|(money?InputType.TYPE_NUMBER_FLAG_DECIMAL:0));
                qty.setSingleLine(true);unity.input(qty);form.addView(qty);
            }
            if(recover){line(form,"سبب الاسترداد (إلزامي)");unity.input(note);form.addView(note);}
            if(kind.startsWith("cash_")&&!money)line(form,"المبلغ: "+OfficeWorkspace.money(amount(row,"amount"))+" ج.م");
            if(kind.equals("stock_approve")||kind.equals("stock_reject"))line(form,"الكمية: "+amount(row,"qty"));
            line(form,"يحدد الخادم النتيجة ويحدّث الأرصدة بعد التأكيد.");
        }catch(Exception invalid){return;}
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(label(kind)).setView(form).setNegativeButton("إلغاء",null).setPositiveButton("تأكيد",null).create();
        confirmation=dialog;dialog.setOnDismissListener(d->{if(confirmation==dialog)confirmation=null;});dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
            if(!visible||generation!=epoch||!selectedScope.same(commandScope)||!can(kind)){dialog.dismiss();return;}
            try{
                long value=max>0?(money?new BigDecimal(qty.getText().toString().trim()).movePointRight(2).longValueExact():Long.parseLong(qty.getText().toString().trim())):-1;
                if(max>0&&(value<1||value>max)){qty.setError("أدخل قيمة صحيحة ضمن الحد المتاح");return;}
                String ref="",rep="",product="",reason="";
                if(issue){
                    rep=reps.getJSONObject(repPicker.getSelectedItemPosition()).getString("rep");
                    product=catalog.getJSONObject(productPicker.getSelectedItemPosition()).getString("id");
                }else if(kind.equals("stock_return")){rep=row.getString("rep");product=row.getString("product");}
                else if(!money)ref=row.getString("id");
                if(recover){reason=note.getText().toString().trim();if(reason.isEmpty()||reason.length()>250){note.setError("أدخل السبب حتى 250 حرفًا");return;}}
                CustodyCommand cmd=new CustodyCommand(selectedScope,UUID.randomUUID(),kind,ref,rep,product,value,reason);
                if(!cmd.allowed(role,actions))throw new IllegalStateException("custody_scope");
                dialog.dismiss();submit(cmd,false);
            }catch(Exception bad){if(max>0)qty.setError("راجع القيمة المدخلة");else dialog.dismiss();}
        });
    }
    private static Long optionalAmount(JSONObject row,String key)throws Exception{return row.isNull(key)?null:amount(row,key);}
    private void submit(CustodyCommand command,boolean retry){
        if(!visible||busy||commandScope==null||!commandScope.same(command.scope)||!command.allowed(role,actions)||
            (retry?(pending==null||!pending.command.key.equals(command.key)):pending!=null))return;
        final int request=++generation;final String originalRole=role;busy=true;notice="";
        message("جارٍ التحقق وتنفيذ "+label(command.kind)+"…",false);
        io.execute(()->{
            JSONObject p=null;CustodyCommand.Pending attempt=null;CustodyPendingStore store=new CustodyPendingStore(this);String outcome;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));String cookie=p.getString("cookie");
                if(!command.scope.same(new ReturnCommand.Scope(api.origin.toString(),p.getString("account_id"),company)))throw new IllegalStateException("account_changed");
                String actualRole=member(api,p).getString("role");
                JSONObject d=api.request("/companies/"+company+"/mobile/custody-context",null,cookie,null).body;
                if(!originalRole.equals(actualRole)||!ReturnWorkspace.matches(company,p.getString("account_id"),actualRole,d.getString("company"),d.getString("account_id"),d.getString("role"))||
                    !command.allowed(actualRole,offered(d))||!same(p,profile()))throw new IllegalStateException("custody_scope");
                if(!retry)store.saveNew(command);
                attempt=store.beginAttempt(command.scope,command.key);
                if(!same(p,profile()))throw new IllegalStateException("account_changed");
                JSONObject ack=api.request(command.path(),new JSONObject(command.body()),cookie,null,command.key.toString()).body;
                if(!command.accepts(ack.getString("id"),ack.getString("status"),optionalAmount(ack,"received"),optionalAmount(ack,"recovered"),optionalAmount(ack,"remaining")))throw new IllegalStateException("custody_ack_mismatch");
                store.resolve(command.scope,command.key);outcome="أكد الخادم "+label(command.kind)+"؛ راجع الحالة المحدثة.";
            }catch(Exception failure){
                boolean rejected=false;
                if(failure instanceof FieldApi.Failure){
                    FieldApi.Failure f=(FieldApi.Failure)failure;
                    if(p!=null&&f.status==401)try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                    if(attempt!=null&&CustodyCommand.definiteRejection(attempt.attempts,f.status,f.code))
                        try{store.resolve(command.scope,command.key);rejected=true;}catch(Exception ignored){}
                }
                outcome=rejected?"رفض الخادم العملية دون تنفيذ. راجع البيانات.":"لم يصل تأكيد صالح. إن كانت العملية محفوظة، أعد إرسالها بنفس المرجع.";
            }
            final String result=outcome;
            runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation){busy=false;notice=result;noticeScope=command.scope;refresh();}});
        });
    }
}

