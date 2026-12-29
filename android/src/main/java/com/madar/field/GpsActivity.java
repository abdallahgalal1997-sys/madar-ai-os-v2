package com.madar.field;

import android.app.Activity;
import android.app.DatePickerDialog;
import android.os.Bundle;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import org.json.JSONArray;
import org.json.JSONObject;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Owner-only, online GPS read surface; no coordinates persisted or shared externally. */
public final class GpsActivity extends Activity {
    private static final ZoneId CAIRO=ZoneId.of("Africa/Cairo");
    private static final DateTimeFormatter TIME=DateTimeFormatter.ofPattern("yyyy-MM-dd  HH:mm:ss");
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private LinearLayout area;
    private MadarUnityUi unity;
    private String company,session,repLabel;
    private LocalDate date=LocalDate.now(CAIRO);
    private int page=1,generation;
    private boolean visible;

    @Override protected void onCreate(Bundle saved){
        super.onCreate(saved);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        try{company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString();}
        catch(RuntimeException invalid){finish();}
    }
    @Override protected void onResume(){super.onResume();visible=true;if(company!=null)refresh();}
    @Override protected void onPause(){
        visible=false;generation++;
        if(area!=null)area.removeAllViews(); // No sensitive route retained in the view hierarchy.
        super.onPause();
    }
    @Override protected void onDestroy(){io.shutdownNow();super.onDestroy();}
    private TextView line(LinearLayout parent,String value){
        TextView t=new TextView(this);t.setText(value);unity.text(t);parent.addView(t);return t;
    }
    private Button button(LinearLayout parent,String label,Runnable action){
        Button b=new Button(this);b.setText(label);unity.button(b);
        b.setOnClickListener(v->{unity.feedback(v);action.run();});parent.addView(b);return b;
    }
    private LinearLayout card(String title){
        LinearLayout c=new LinearLayout(this);c.setOrientation(LinearLayout.VERTICAL);
        c.setPadding(unity.dp(14),unity.dp(9),unity.dp(14),unity.dp(9));
        c.setBackground(unity.surface(unity.palette.surface(unity.dark),unity.palette.focus(unity.dark),16));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=unity.dp(12);area.addView(c,lp);
        TextView head=line(c,title);head.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);return c;
    }
    private void shell(String heading){
        unity=new MadarUnityUi(this);area=new LinearLayout(this);unity.screen(new ScrollView(this),area);
        unity.brand(area);unity.title(line(area,heading));
    }
    private void message(String value,boolean retry){
        shell("مدار | متابعة الميدان");unity.status(line(area,value));
        if(retry)button(area,"إعادة المحاولة",this::refresh);
        button(area,"رجوع",this::back);
    }
    private void back(){
        if(session!=null){session=null;repLabel=null;refresh();}else finish();
    }
    @Override public void onBackPressed(){back();}
    private JSONObject profile()throws Exception{
        JSONObject p=new FieldState(this).read();
        if(!FieldApi.isToken(p.optString("cookie"))||p.optString("account_id").isEmpty())throw new IllegalStateException("auth_required");
        return p;
    }
    private JSONObject owner(FieldApi api,JSONObject p)throws Exception{
        JSONObject me=api.request("/me",null,p.getString("cookie"),null).body;
        if(!p.getString("account_id").equals(me.getString("account_id")))throw new IllegalStateException("account_changed");
        JSONArray companies=me.getJSONArray("companies");
        for(int i=0;i<companies.length();i++){
            JSONObject item=companies.getJSONObject(i);
            if(company.equals(item.getString("id"))&&"owner".equals(item.getString("role")))return item;
        }
        throw new IllegalStateException("owner_gps_only");
    }
    private boolean same(JSONObject p,JSONObject current){
        return OfficeWorkspace.same(p.optString("origin"),p.optString("account_id"),p.optString("cookie"),
          current.optString("origin"),current.optString("account_id"),current.optString("cookie"));
    }
    private void refresh(){
        final int request=++generation;
        final LocalDate requestedDate=date;final int requestedPage=page;
        final String selected=session,label=repLabel;
        message("جارٍ جلب بيانات التتبع من الخادم…",false);
        io.execute(()->{
            JSONObject p=null;
            try{
                p=profile();FieldApi api=new FieldApi(p.getString("origin"));String cookie=p.getString("cookie");
                JSONObject member=owner(api,p);
                JSONObject data=selected==null?api.ownerGpsSessions(company,"owner",requestedDate,requestedPage,cookie).body:
                    api.request(GpsWorkspace.routePath(company,"owner",selected),null,cookie,null).body;
                JSONObject current=owner(api,p);
                if(!same(p,profile())||!company.equals(current.getString("id")))throw new IllegalStateException("account_changed");
                GpsWorkspace.Plot plot=null;
                if(selected==null){
                    if(!requestedDate.toString().equals(data.getString("from"))||!requestedDate.toString().equals(data.getString("to"))||
                      requestedPage!=data.getInt("page")||data.getJSONArray("items").length()>25)throw new IllegalArgumentException("list_mismatch");
                    data.getBoolean("has_next");data.getLong("as_of");
                }else{
                    if(!selected.equals(data.getString("session")))throw new IllegalArgumentException("route_mismatch");
                    plot=parse(data);
                }
                final GpsWorkspace.Plot verifiedPlot=plot;
                runOnUiThread(()->{
                    if(visible&&!isDestroyed()&&generation==request){
                        try{
                            if(selected==null)renderList(member,data,requestedDate,requestedPage);
                            else renderRoute(member,data,verifiedPlot,label);
                        }catch(Exception invalid){message("تعذر التحقق من بيانات الجلسة. حاول مرة أخرى.",true);}
                    }
                });
            }catch(Exception error){
                if(p!=null&&error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401){
                    try{new FieldState(this).clearAuthentication(p.optString("cookie"));}catch(Exception ignored){}
                }
                final String msg=error instanceof IllegalStateException||
                    (error instanceof FieldApi.Failure&&(((FieldApi.Failure)error).status==403||((FieldApi.Failure)error).status==404))?
                    "التتبع الإداري غير متاح لهذا الحساب أو الجلسة. راجع الصلاحيات.":
                    error instanceof FieldApi.Failure&&((FieldApi.Failure)error).status==401?
                    "الجلسة غير صالحة. ارجع وسجل الدخول من جديد.":
                    "تعذر تحميل التتبع. لا نعرض مسارات قديمة على أنها حالية.";
                runOnUiThread(()->{if(visible&&!isDestroyed()&&generation==request)message(msg,true);});
            }
        });
    }
    private static GpsWorkspace.Plot parse(JSONObject data)throws Exception{
        JSONArray segments=data.getJSONArray("segments");
        if(segments.length()>GpsWorkspace.POINT_LIMIT)throw new IllegalArgumentException("route_limit");
        List<List<GpsWorkspace.Point>> source=new ArrayList<>();int count=0;long asOf=data.getLong("as_of");
        for(int i=0;i<segments.length();i++){
            JSONArray part=segments.getJSONArray(i);List<GpsWorkspace.Point> points=new ArrayList<>();
            for(int j=0;j<part.length();j++){
                if(++count>GpsWorkspace.POINT_LIMIT)throw new IllegalArgumentException("route_limit");
                JSONObject p=part.getJSONObject(j);long at=p.getLong("captured_at");
                if(at>asOf)throw new IllegalArgumentException("future_point");
                points.add(new GpsWorkspace.Point(p.getDouble("latitude"),p.getDouble("longitude"),at));
            }
            source.add(points);
        }
        GpsWorkspace.Plot plot=GpsWorkspace.project(source);
        if(plot.count!=data.getInt("displayed_points")||data.getLong("source_points")<plot.count||
            data.getLong("source_segments")<plot.segments.size())throw new IllegalArgumentException("route_count_mismatch");
        data.getJSONObject("incidents");data.getBoolean("active");return plot;
    }
    private static String time(long ms){return Instant.ofEpochMilli(ms).atZone(CAIRO).format(TIME);}
    private static String stamp(JSONObject o,String key)throws Exception{return o.isNull(key)?"غير متاح":time(o.getLong(key));}
    private static String fix(String value){
        switch(value){
            case "recent":return "قراءة حديثة";
            case "stale":return "قراءة قديمة";
            case "waiting":return "في انتظار قراءة";
            case "closed":return "جلسة مغلقة";
            case "interrupted":return "التتبع متوقف أو الإذن مفقود";
            case "low_confidence":return "دقة غير كافية";
            default:return "حالة غير متاحة";
        }
    }
    private void renderList(JSONObject member,JSONObject data,LocalDate requestedDate,int requestedPage)throws Exception{
        shell("متابعة المناديب");line(area,member.getString("name"));
        unity.status(line(area,"آخر تحديث من الخادم: "+time(data.getLong("as_of"))+" بتوقيت القاهرة"));
        button(area,"اليوم: "+requestedDate+" · اختيار تاريخ",()->{
            DatePickerDialog picker=new DatePickerDialog(this,(v,y,m,d)->{date=LocalDate.of(y,m+1,d);page=1;refresh();},
                requestedDate.getYear(),requestedDate.getMonthValue()-1,requestedDate.getDayOfMonth());
            picker.show();
        });
        button(area,"تحديث",this::refresh);
        JSONArray rows=data.getJSONArray("items");
        int active=0,recent=0,attention=0;
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            if(row.getBoolean("active")){active++;if("recent".equals(row.getString("fix_state")))recent++;else attention++;}
        }
        LinearLayout overview=card("ملخص الصفحة "+requestedPage);
        line(overview,"جلسات "+rows.length()+" · مفتوحة "+active);
        line(overview,"قراءة حديثة "+recent+" · تحتاج متابعة "+attention);
        if(rows.length()==0)line(area,"لا توجد جلسات مسجلة لهذا التاريخ والصفحة.");
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            String id=BusinessIntent.canonical(row.getString("id")).toString(),label=row.getString("rep_email");
            LinearLayout item=card(label);
            line(item,fix(row.getString("fix_state"))+" · "+(row.getBoolean("active")?"مفتوحة":"منتهية"));
            line(item,"بدأت: "+stamp(row,"started_at"));line(item,"آخر موقع/حدث: "+stamp(row,"last_event_at"));
            line(item,"آخر استلام على الخادم: "+stamp(row,"last_event_received_at"));
            if(!row.getBoolean("active"))line(item,"انتهت: "+stamp(row,"ended_at"));
            button(item,"عرض المسار المسجل",()->{session=id;repLabel=label;refresh();});
        }
        if(requestedPage>1)button(area,"الصفحة السابقة",()->{page=requestedPage-1;refresh();});
        if(data.getBoolean("has_next")&&requestedPage<1000)button(area,"الصفحة التالية",()->{page=requestedPage+1;refresh();});
        button(area,"رجوع للإدارة",this::finish);
    }
    private void renderRoute(JSONObject member,JSONObject data,GpsWorkspace.Plot plot,String label)throws Exception{
        shell("المسار المسجل");line(area,member.getString("name")+" · "+label);
        unity.status(line(area,"آخر تحديث: "+time(data.getLong("as_of"))+" · "+(data.getBoolean("active")?"جلسة مفتوحة":"جلسة منتهية")));
        LinearLayout detail=card("النقاط المسجلة");
        line(detail,"نقاط صالحة "+data.getLong("source_points")+" · معروضة "+plot.count);
        line(detail,"مقاطع أصلية "+data.getLong("source_segments")+" · معروضة "+plot.segments.size());
        if(plot.count==0)line(detail,"لا توجد نقاط صالحة للرسم في هذه الجلسة.");
        else{
            JSONArray segments=data.getJSONArray("segments");
            JSONArray first=segments.getJSONArray(0),last=segments.getJSONArray(segments.length()-1);
            line(detail,"أول نقطة معروضة: "+time(first.getJSONObject(0).getLong("captured_at")));
            line(detail,"آخر نقطة معروضة: "+time(last.getJSONObject(last.length()-1).getLong("captured_at")));
            line(detail,"شمال ↑ · إسقاط تقريبي للنقاط المرصودة");
            RouteView view=new RouteView(plot);detail.addView(view,new LinearLayout.LayoutParams(-1,unity.dp(290)));
            line(detail,"الخطوط تربط القراءات في نفس المقطع فقط. الدائرة بداية المقطع والمربع نهايته. لا يوجد رسم لطرق الشوارع أو للمسافات المفقودة.");
        }
        JSONObject issues=data.getJSONObject("incidents");long total=0;
        java.util.Iterator<String> keys=issues.keys();while(keys.hasNext()){long n=issues.getLong(keys.next());if(n<0)throw new IllegalArgumentException("invalid_incidents");total=Math.addExact(total,n);}
        line(detail,"انقطاعات وملاحظات جودة من الخادم: "+total);
        button(area,"تحديث المسار",this::refresh);button(area,"رجوع للجلسات",this::back);
    }
    /** No map provider, network, location permission, tile cache or inferred street geometry. */
    private final class RouteView extends View {
        private final GpsWorkspace.Plot plot;private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        RouteView(GpsWorkspace.Plot plot){
            super(GpsActivity.this);this.plot=plot;
            setContentDescription("رسم للمسار المسجل، "+plot.segments.size()+" مقاطع و"+plot.count+" نقطة، بدون طبقة شوارع");
            setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        }
        @Override protected void onDraw(Canvas c){
            super.onDraw(c);
            float padding=unity.dp(20),w=Math.max(1,getWidth()-2*padding),h=Math.max(1,getHeight()-2*padding);
            c.drawColor(unity.palette.canvas(unity.dark));
            double dx=plot.maxEast-plot.minEast,dy=plot.maxNorth-plot.minNorth;
            double scale=Math.min(w/Math.max(12,dx),h/Math.max(12,dy));
            double midE=(plot.maxEast+plot.minEast)/2,midN=(plot.maxNorth+plot.minNorth)/2;
            paint.setColor(unity.palette.focus(unity.dark));paint.setAlpha(34);paint.setStrokeWidth(unity.dp(1));
            for(int i=1;i<4;i++){
                c.drawLine(padding+w*i/4,padding,padding+w*i/4,padding+h,paint);
                c.drawLine(padding,padding+h*i/4,padding+w,padding+h*i/4,paint);
            }
            paint.setAlpha(255);paint.setStrokeWidth(unity.dp(3));paint.setStrokeCap(Paint.Cap.ROUND);paint.setStrokeJoin(Paint.Join.ROUND);
            for(List<GpsWorkspace.XY> segment:plot.segments){
                Path path=new Path();float startX=0,startY=0,endX=0,endY=0;
                for(int k=0;k<segment.size();k++){
                    GpsWorkspace.XY p=segment.get(k);
                    float x=(float)(getWidth()/2.0+(p.east-midE)*scale),y=(float)(getHeight()/2.0-(p.north-midN)*scale);
                    if(k==0){startX=x;startY=y;path.moveTo(x,y);}else path.lineTo(x,y);
                    endX=x;endY=y;
                }
                paint.setStyle(Paint.Style.STROKE);c.drawPath(path,paint);
                paint.setStyle(Paint.Style.FILL);c.drawCircle(startX,startY,unity.dp(5),paint);
                if(segment.size()>1)c.drawRect(endX-unity.dp(3),endY-unity.dp(3),endX+unity.dp(3),endY+unity.dp(3),paint);
            }
        }
    }
}
