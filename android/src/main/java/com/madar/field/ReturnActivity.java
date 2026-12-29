package com.madar.field;

import android.app.Activity;
import android.app.AlertDialog;
import android.text.InputType;
import android.widget.ArrayAdapter;
import android.widget.Spinner;
import java.util.UUID;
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

/** Scoped online return journey. Financial effects require an exact server acknowledgement. */
public final class ReturnActivity extends Activity {
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private String company;
    private int generation;
    private boolean visible,showInvoices,busy,canRequest,canReview;
    private ReturnCommand.Scope scope;
    private ReturnCommand.Pending pending;
    private String role="",notice="";
    private List<Location> locations=new ArrayList<>();
    private AlertDialog confirmation;
    private static final class Location {
        final String id,label;
        Location(String id,String label){this.id=id;this.label=label;}
    }
    private MadarUnityUi unity;
    private LinearLayout area,result;
    private List<Item> invoices=new ArrayList<>(),returns=new ArrayList<>();
    private EditText search;
    private int shown=20;
    private String query="";
    private static final class Item {
        final String title,sub,detail,ref,status;
        final long qty,amount;
        final boolean custody;
        Item(String title,String sub,String detail,String ref,String status,long qty,long amount,boolean custody){
            this.title=title;this.sub=sub;this.detail=detail;this.ref=ref;this.status=status;this.qty=qty;this.amount=amount;this.custody=custody;
        }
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
        visible=false;generation++;invoices.clear();returns.clear();locations.clear();
        if(confirmation!=null){confirmation.dismiss();confirmation=null;}
        scope=null;pending=null;role="";canRequest=false;canReview=false;busy=false;notice="";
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
    private JSONObject context(FieldApi api,JSONObject p,String role)throws Exception{
        String cookie=p.getString("cookie");
        JSONObject data=api.request(ReturnWorkspace.path(company,role),null,cookie,null).body;
        if(!ReturnWorkspace.matches(company,p.getString("account_id"),role,data.getString("company"),
                data.getString("account_id"),data.getString("role"))||data.getInt("limit")!=ReturnWorkspace.LIMIT)
            throw new IllegalStateException("return_scope_denied");
        return data;
    }
    private ReturnCommand.Scope scope(FieldApi api,JSONObject p)throws Exception{
        return new ReturnCommand.Scope(api.origin.toString(),p.getString("account_id"),company);
    }
    private void refresh(){
        final int request=++generation;
        invoices.clear();returns.clear();result=null;search=null;query="";shown=20;busy=true;
        message("جارٍ تحميل المرتجعات من الخادم…",false);
        io.execute(()->{
            JSONObject p=null;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));
                JSONObject m=member(api,p);String role=m.getString("role");
                JSONObject data=context(api,p,role);
                List<Item> ii=parseInvoices(data.getJSONArray("invoices")),rr=parseReturns(data.getJSONArray("returns"));
                final boolean requestAllowed=data.getBoolean("can_request"),reviewAllowed=data.getBoolean("can_review");
                List<Location> ll=parseLocations(data.getJSONArray("locations"),reviewAllowed);
                ReturnCommand.Scope currentScope=scope(api,p);
                ReturnCommand.Pending currentPending=new ReturnPendingStore(this).read(currentScope);
                JSONObject latest=member(api,p);
                if(!role.equals(latest.getString("role"))||!same(p,profile()))throw new IllegalStateException("account_changed");
                String companyName=latest.getString("name");
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation){
                    invoices=ii;returns=rr;locations=ll;scope=currentScope;pending=currentPending;
                    this.role=role;canRequest=requestAllowed;canReview=reviewAllowed;busy=false;render(companyName);
                }});
            }catch(Exception error){
                if(p!=null&&error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401)
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                final String msg=error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401?
                    "انتهت صلاحية الجلسة. ارجع لتسجيل الدخول.":
                    error instanceof IllegalStateException||(error instanceof FieldApi.Failure&&
                    (((FieldApi.Failure)error).status==403||((FieldApi.Failure)error).status==404))?
                    "المرتجعات غير متاحة لهذا الحساب أو هذه البيئة. راجع الصلاحيات.":
                    "تعذر تحميل بيانات المرتجعات. تحقق من الاتصال وأعد المحاولة.";
                runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation){busy=false;message(msg,true);}});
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
                        "الكمية المتاحة للرد: "+remaining,row.getString("id"),"eligible",remaining,-1,false));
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
                    ReturnWorkspace.status(status)+" · مرجع بند "+original.substring(0,8),detail,row.getString("id"),status,qty,amount,row.getBoolean("custody_source")));
        }return items;
    }
    private static List<Location> parseLocations(JSONArray array,boolean review)throws Exception{
        if(array.length()>100||(!review&&array.length()!=0))throw new IllegalArgumentException("invalid_return_locations");
        List<Location> items=new ArrayList<>();
        for(int i=0;i<array.length();i++){
            JSONObject row=array.getJSONObject(i);items.add(new Location(BusinessIntent.canonical(row.getString("id")).toString(),row.getString("email")));
        }return items;
    }
    private void render(String name){
        shell();line(area,name);
        unity.status(line(area,"أحدث 100 مرتجع وبند فاتورة متاح · بيانات مباشرة من الخادم."));
        if(!notice.isEmpty())unity.status(line(area,notice));
        if(pending!=null){
            unity.status(line(area,"عملية "+label(pending.command.kind)+" محفوظة بانتظار تأكيد الخادم. لا تبدأ عملية جديدة قبل حسمها."));
            if(pending.command.allowed(role,canRequest,canReview))
                button(area,"إعادة إرسال العملية نفسها",false,()->submit(pending.command,true));
            else line(area,"لا تسمح صلاحيتك الحالية بإعادة الإرسال. راجع الإدارة.");
        }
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
            if(!busy&&pending==null&&scope!=null){
                if("eligible".equals(item.status)&&canRequest)button(c,"طلب مرتجع",false,()->confirm(item,"request"));
                if(canReview&&"pending".equals(item.status))button(c,"اعتماد الطلب",false,()->confirm(item,"approve"));
                if(canReview&&"approved".equals(item.status))button(c,"استلام البضاعة",false,()->confirm(item,"receive"));
                if(canReview&&("pending".equals(item.status)||"approved".equals(item.status)))button(c,"رفض الطلب",true,()->confirm(item,"reject"));
            }
        }
        if(matching.size()>shown)button(result,"عرض المزيد",true,()->{shown+=20;renderResults();});
    }
    private static String label(String kind){
        switch(kind){case "request":return "طلب مرتجع";case "approve":return "اعتماد المرتجع";case "reject":return "رفض المرتجع";default:return "استلام وترحيل المرتجع";}
    }
    private void confirm(Item item,String kind){
        if(busy||pending!=null||scope==null||!visible)return;
        final int confirmedGeneration=generation;
        final ReturnCommand.Scope confirmedScope=scope;
        LinearLayout form=new LinearLayout(this);form.setOrientation(LinearLayout.VERTICAL);
        int pad=unity.dp(20);form.setPadding(pad,pad,pad,pad);
        line(form,item.title);line(form,item.sub);
        boolean request="request".equals(kind),receive="receive".equals(kind);
        final EditText qty=new EditText(this);final Spinner destination=new Spinner(this);
        final List<Location> choices=new ArrayList<>();
        if(request||receive){
            line(form,request?"كمية الرد (1 إلى "+Math.min(item.qty,10000)+")":"الكمية الصالحة للبيع (0 إلى "+item.qty+")");
            qty.setInputType(InputType.TYPE_CLASS_NUMBER);qty.setSingleLine(true);unity.input(qty);
            qty.setText(request?"1":Long.toString(item.qty));form.addView(qty);
        }
        if(receive){
            line(form,"جهة الاستلام");
            if(item.custody)choices.add(new Location("","العهدة الأصلية"));
            choices.add(new Location("main","المخزن الرئيسي"));
            if(item.custody)choices.addAll(locations);
            ArrayList<String> labels=new ArrayList<>();for(Location location:choices)labels.add(location.label);
            ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_item,labels);
            adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);destination.setAdapter(adapter);form.addView(destination);
            line(form,"سيعيد الخادم الصالح للبيع إلى المخزون ويرحّل القيمة الثابتة "+OfficeWorkspace.money(item.amount)+" ج.م إلى حساب العميل عند نجاح الاستلام.");
        }else line(form,request?"سيحسب الخادم قيمة المرتجع من الفاتورة الأصلية. لا ترحيل مالي عند الطلب.":
                "لا يترتب على هذا الإجراء ترحيل مالي أو حركة مخزون.");
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(label(kind)).setView(form)
                .setNegativeButton("إلغاء",null).setPositiveButton("تأكيد",null).create();
        confirmation=dialog;dialog.setOnDismissListener(d->{if(confirmation==dialog)confirmation=null;});dialog.show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v->{
            if(!visible||generation!=confirmedGeneration||!confirmedScope.same(scope)){dialog.dismiss();return;}
            try{
                long amount=-1;String location="";
                if(request||receive){
                    amount=Long.parseLong(qty.getText().toString().trim());
                    if(request?(amount<1||amount>Math.min(item.qty,10000)):(amount<0||amount>item.qty))throw new IllegalArgumentException();
                }
                if(receive)location=choices.get(destination.getSelectedItemPosition()).id;
                ReturnCommand cmd=new ReturnCommand(confirmedScope,UUID.randomUUID(),kind,item.ref,amount,request?-1:item.amount,location);
                dialog.dismiss();submit(cmd,false);
            }catch(RuntimeException invalid){qty.setError("أدخل كمية صحيحة ضمن الحد المتاح");}
        });
    }
    private void submit(ReturnCommand command,boolean retry){
        if(!visible||busy||scope==null||!scope.same(command.scope)||!command.allowed(role,canRequest,canReview)||
                (retry?(pending==null||!pending.command.key.equals(command.key)):pending!=null))return;
        final int request=++generation;final String confirmedRole=role;
        busy=true;notice="";message("جارٍ التحقق وتنفيذ "+label(command.kind)+"…",false);
        io.execute(()->{
            JSONObject p=null;ReturnCommand.Pending attempt=null;
            ReturnPendingStore store=new ReturnPendingStore(this);
            String outcome;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));String cookie=p.getString("cookie");
                if(!command.scope.same(scope(api,p)))throw new IllegalStateException("account_changed");
                String currentRole=member(api,p).getString("role");
                JSONObject data=context(api,p,currentRole);
                if(!confirmedRole.equals(currentRole)||!command.allowed(currentRole,data.getBoolean("can_request"),data.getBoolean("can_review"))||
                        !same(p,profile()))throw new IllegalStateException("return_scope_denied");
                if(!retry)store.saveNew(command);
                attempt=store.beginAttempt(command.scope,command.key);
                if(!same(p,profile()))throw new IllegalStateException("account_changed");
                JSONObject ack=api.request(command.path(),new JSONObject(command.body()),cookie,null,command.key.toString()).body;
                Long sellable=ack.isNull("sellable_qty")?null:ReturnWorkspace.amount(ack.get("sellable_qty"));
                if(!command.accepts(ack.getString("id"),ack.getString("status"),ReturnWorkspace.amount(ack.get("amount")),sellable))
                    throw new IllegalStateException("return_ack_mismatch");
                store.resolve(command.scope,command.key);
                outcome="أكد الخادم "+label(command.kind)+"؛ راجع الحالة المحدثة.";
            }catch(Exception failure){
                boolean rejected=false;
                if(failure instanceof FieldApi.Failure){
                    FieldApi.Failure f=(FieldApi.Failure)failure;
                    if(p!=null&&f.status==401)try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                    if(attempt!=null&&ReturnCommand.definiteRejection(attempt.attempts,f.status,f.code))
                        try{store.resolve(command.scope,command.key);rejected=true;}catch(Exception ignored){}
                }
                outcome=rejected?"رفض الخادم العملية دون تنفيذ. راجع الحالة والكمية.":
                        "لم يصل تأكيد صالح. إن كانت العملية محفوظة، أعد إرسالها بنفس المرجع بعد التحقق من الاتصال.";
            }
            final String resultNotice=outcome;
            runOnUiThread(()->{if(visible&&!isDestroyed()&&request==generation){
                busy=false;notice=resultNotice;refresh();
            }});
        });
    }

}
