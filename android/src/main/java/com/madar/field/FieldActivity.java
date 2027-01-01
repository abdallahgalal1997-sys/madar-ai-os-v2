package com.madar.field;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.view.WindowInsets;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.ProgressBar;
import android.text.TextWatcher;
import android.text.Editable;
import android.text.method.PasswordTransformationMethod;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class FieldActivity extends Activity {
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler main = new Handler(Looper.getMainLooper());
    private FieldState state;
    private LinearLayout area;
    private ScrollView scrollView;
    private TextView status;
    private MadarUnityUi unity;
    private boolean visible;
    private boolean busy;
    private final Runnable liveRefresh = new Runnable() {
        @Override public void run() {
            if (!visible || isDestroyed()) return;
            if (refreshSession && !busy) perform(FieldActivity.this::readScreen);
            main.postDelayed(this, 10000);
        }
    };
    private boolean refreshSession;
    private String openedOfficeAccount="";
    private String fieldHomeScope="";
    private boolean fieldMore, fieldScrollReset;
    private boolean internetValidated;
    private ConnectionState.Link link = ConnectionState.Link.UNKNOWN;
    private boolean configuringOrigin;
    private String emailDraft;
    private String originDraft;
    private Button loginButton;
    private ProgressBar loginProgress;

    private android.content.SharedPreferences connectionSettings() {
        return getSharedPreferences("madar_connection_settings", MODE_PRIVATE);
    }

    private boolean validatedNetwork() {
        ConnectivityManager manager = getSystemService(ConnectivityManager.class);
        if (manager == null) return false;
        android.net.Network network = manager.getActiveNetwork();
        NetworkCapabilities caps = network == null ? null : manager.getNetworkCapabilities(network);
        return caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
    }



    interface Action {
        void run() throws Exception;
    }

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (getActionBar() != null) getActionBar().hide();
        state = new FieldState(getApplicationContext());
    }

    @Override
    protected void onResume() {
        super.onResume();
        visible = true;
        NativePushWorker.register(this);
        main.removeCallbacks(liveRefresh);
        main.postDelayed(liveRefresh, 10000);
        if (!busy) {
            perform(this::readScreen);
        }
    }

    @Override
    protected void onPause() {
        visible = false;
        main.removeCallbacks(liveRefresh);
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        io.shutdown();
        main.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    private void draw(String heading) {
        ScrollView scroll = new ScrollView(this);
        scrollView = scroll;
        area = new LinearLayout(this);
        unity=new MadarUnityUi(this);
        unity.screen(scroll,area);
        unity.brand(area);
        TextView title=line(heading);unity.title(title);
        status=line("");unity.status(status);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        loginButton=null; loginProgress=null;
    }

    private TextView line(String text){
        TextView view=new TextView(this);view.setText(text);unity.text(view);area.addView(view);return view;
    }
    private EditText field(String hint,String value,int type){
        EditText edit=new EditText(this);edit.setHint(hint);edit.setInputType(InputType.TYPE_CLASS_TEXT|type);
        edit.setSingleLine(true);edit.setTextDirection(View.TEXT_DIRECTION_LTR);edit.setText(value);
        unity.input(edit);area.addView(edit);return edit;
    }
    private Button actionButton(String title, boolean secondary, Runnable action) {
        Button b=new Button(this);b.setText(title);
        if (secondary) unity.secondary(b); else unity.button(b);
        b.setOnClickListener(v->{if(busy)return;unity.feedback(v);action.run();});
        area.addView(b);return b;
    }
    private LinearLayout loginCard() {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        int padding=unity.dp(18);
        card.setPadding(padding,padding,padding,padding);
        card.setBackground(unity.surface(unity.palette.surface(unity.dark),0,22));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
        lp.topMargin=unity.dp(12);lp.bottomMargin=unity.dp(12);
        area.addView(card,lp);
        return card;
    }
    private void button(String title,Runnable action){
        Button b=new Button(this);b.setText(title);unity.button(b);
        b.setOnClickListener(v->{unity.feedback(v);action.run();});area.addView(b);
    }

    private void perform(Action action) {
        if (busy || isDestroyed()) {
            return;
        }
        busy = true;
        if (status != null) {
            status.setText("جارٍ التنفيذ…");
        }
        io.execute(() -> {
            try {
                action.run();
            } catch (FieldApi.Failure error) {
                main.post(() -> showError(error.status == 401 ? "بيانات الدخول أو الجلسة غير صالحة."
                        : arabic(error.code)));
            } catch (java.io.IOException error) {
                main.post(() -> showError("تعذر الاتصال أو الحفظ. أعد المحاولة."));
            } catch (Exception error) {
                main.post(() -> showError(arabic(error.getMessage())));
            } finally {
                main.post(() -> {
                    busy = false;
                    if (loginButton != null) {
                        loginButton.setEnabled(true);
                        loginButton.setText("تسجيل الدخول");
                    }
                    if (loginProgress != null) loginProgress.setVisibility(View.GONE);
                });
            }
        });
    }

    private void showError(String message) {
        if (isDestroyed()) {
            return;
        }
        if (status == null) {
            draw("مدار");
            button("إعادة المحاولة", () -> perform(this::readScreen));
        }
        status.setText(message);
    }

    private static String arabic(String reason) {
        if (reason == null) {
            return "تعذر تنفيذ الإجراء.";
        }
        switch (reason) {
            case "tracking_disabled": return "الشركة لم تفعّل التتبع الميداني.";
            case "outside_tracking_work_hours": return "الوقت الحالي خارج ساعات العمل المسجلة.";
            case "tracking_session_conflict": return "فيه جلسة عمل مفتوحة للمندوب.";
            case "pending_session": return "كمّل مزامنة الجلسة الحالية قبل تغيير الحساب أو بدء جلسة جديدة.";
            case "invalid_origin": return "استخدم رابط جهة العمل الآمن الذي يوفره المسؤول.";
            case "invalid_login": return "لم يكتمل تسجيل الدخول. أعد المحاولة.";
            default: return "تعذر تنفيذ الإجراء. راجع اتصالك وإعدادات الحساب.";
        }
    }

    private void readScreen() throws Exception {
        JSONObject profile = state.read();
        String cookie = profile.optString("cookie");
        boolean network = validatedNetwork();
        JSONArray companies = new JSONArray();
        ConnectionState.Link current = ConnectionState.Link.UNKNOWN;
        if (FieldApi.isToken(cookie)) {
            FieldApi api = new FieldApi(profile.getString("origin"));
            try {
                JSONObject heartbeat = api.request("/mobile/status", null, cookie, null).body;
                if (!"ONLINE".equals(heartbeat.getString("status"))
                        || !"v1".equals(heartbeat.getString("api_version"))
                        || !profile.getString("email").equals(heartbeat.getString("account"))) {
                    throw new org.json.JSONException("invalid_heartbeat");
                }
                // Preserve validation of the authenticated heartbeat contract.
                heartbeat.getString("database_runtime");
                heartbeat.getString("server_time");
                companies = heartbeat.getJSONArray("companies");
                current = ConnectionState.link(network, 200, true);
                if (profile.has("started")) {
                    boolean allowed = false;
                    for (int i = 0; i < companies.length(); i++) {
                        JSONObject company = companies.getJSONObject(i);
                        if (profile.getString("company").equals(company.getString("id"))) {
                            allowed = company.getBoolean("field_allowed");
                        }
                    }
                    if (!allowed) state.status(profile.getString("session"), "review");

                }
            } catch (FieldApi.Failure error) {
                current = ConnectionState.link(network, error.status, false);
                if (error.status == 401) state.clearAuthentication(cookie);
            } catch (java.io.IOException error) {
                current = ConnectionState.link(network, -1, false);
            } catch (org.json.JSONException error) {
                current = ConnectionState.link(network, 200, false);
            }
        } else if (!network) {
            current = ConnectionState.Link.OFFLINE;
        } else {
            current = ConnectionState.Link.AUTH_REQUIRED;
        }
        JSONObject updated = state.read();
        // A concurrent worker may have invalidated the credentials during the request.
        if (FieldApi.isToken(cookie) && !cookie.equals(updated.optString("cookie"))) {
            current = ConnectionState.Link.AUTH_REQUIRED;
            companies = new JSONArray();
        }
        if (current != ConnectionState.Link.ONLINE) companies = new JSONArray();
        long pending = -1;
        if (updated.has("started")) {
            try (TrackingQueue queue = new TrackingQueue(this)) {
                pending = queue.pendingCount(FieldState.scope(updated));
            }
            if (current == ConnectionState.Link.ONLINE && !"review".equals(updated.optString("status"))
                    && (pending > 0 || updated.has("cutoff"))) FieldSyncWorker.enqueue(this);
        }
        boolean savedFieldHistory = false;
        if (FieldApi.isToken(updated.optString("cookie")) && !updated.optString("account_id").isEmpty()) {
            // Preserve access to existing review/history after a role change. No queue data is altered.
            try (BusinessQueue queue = new BusinessQueue(this)) {
                savedFieldHistory = !queue.summary(updated.getString("origin"), updated.getString("account_id")).isEmpty();
            } catch (Exception ignored) { /* Existing offline recovery path remains available offline. */ }
        }
        final boolean hasFieldHistory = savedFieldHistory;
        final long count = pending;
        final JSONArray authorized = companies;
        final ConnectionState.Link connection = current;
        main.post(() -> {
            internetValidated = network; link = connection;
            render(updated, authorized, count, hasFieldHistory);
        });
    }

    private void openCompany(Class<?> destination,JSONObject company){
        if(!visible||busy)return;
        Intent next=new Intent(this,destination);
        next.putExtra("company",company.optString("id"));
        startActivity(next);
    }

    private void render(JSONObject profile, JSONArray companies, long pending, boolean hasFieldHistory) {
        if (!visible || isDestroyed()) {
            return;
        }
        int previousScroll = refreshSession && FieldApi.isToken(profile.optString("cookie")) && scrollView != null
                ? scrollView.getScrollY() : 0;
        refreshSession = FieldApi.isToken(profile.optString("cookie"));
        JSONObject single=companies.length()==1?companies.optJSONObject(0):null;
        boolean fieldHome=refreshSession&&single!=null&&NativeWorkspacePresentation.singleFieldHome(
                link==ConnectionState.Link.ONLINE,companies.length(),single.optString("role"),
                profile.optString("account_id"),single.optString("id"),profile.optString("company"));
        // Reset the selected page on account/company/role/connection change; never persist a stale scope.
        String scope=fieldHome?profile.optString("origin")+"|"+profile.optString("account_id")+"|"+single.optString("id"):"";
        if(!scope.equals(fieldHomeScope)){fieldHomeScope=scope;fieldMore=false;fieldScrollReset=true;}
        draw(refreshSession ? (fieldHome?(fieldMore?"المزيد":"يومي"):"مساحة العمل") : "مرحبًا بك في مدار");
        if (!refreshSession) {
            openedOfficeAccount="";
            if (profile.has("started")) renderSession(profile, pending);
            renderLogin(profile);
            return;
        }
        emailDraft=null;originDraft=null;configuringOrigin=false;
        status.setText(LoginExperience.connection(link,internetValidated));
        if(fieldHome){
            renderFieldHome(profile,single,pending,hasFieldHistory);
            final ScrollView current=scrollView;
            final int savedScroll=fieldScrollReset?0:previousScroll;
            fieldScrollReset=false;
            current.post(()->current.scrollTo(0,savedScroll));
            return;
        }
        unity.section(area,"جهات العمل");
        if (profile.has("last_sync_at")) {
            line("آخر إقرار مزامنة على الجهاز: " + java.text.DateFormat.getDateTimeInstance().format(
                    new java.util.Date(profile.optLong("last_sync_at"))));
        }
        for (int index = 0; index < companies.length(); index++) {
            JSONObject company = companies.optJSONObject(index);
            if (company != null && !company.isNull("notifications_unread")) {
                line(company.optString("name") + " · إشعارات غير مقروءة: "
                        + company.optLong("notifications_unread"));
            }
        }
        if (profile.has("started")) {
            renderSession(profile, pending);
        }

        ScrollView currentScroll = scrollView;
        currentScroll.post(() -> currentScroll.scrollTo(0, previousScroll));
        boolean representative = false;
        for(int index=0;index<companies.length();index++){
            JSONObject item=companies.optJSONObject(index);if(item!=null&&"rep".equals(item.optString("role")))representative=true;
        }
        if(representative){
            unity.hero(area,"يومي","العمل الميداني",pending>=0?"قراءات بانتظار المزامنة: "+pending:"متابعة العمل والمزامنة");
            actionButton("عملية جديدة | بيع أو تحصيل أو متابعة",false,()->startActivity(new Intent(this,BusinessActivity.class)));
        }
        for (int index = 0; index < companies.length(); index++) {
            JSONObject company = companies.optJSONObject(index);
            if (company == null) continue;
            String role = company.optString("role");
            if ("rep".equals(role)) {
                representative = true;
                unity.action(area,"عملائي",company.optString("name"), () -> {
                    Intent intent = new Intent(this, CustomerActivity.class);
                    intent.putExtra("company", company.optString("id"));
                    startActivity(intent);
                });
                unity.action(area,"عهدتي",company.optString("name"), () -> {
                    Intent intent = new Intent(this, CustodyActivity.class);
                    intent.putExtra("company", company.optString("id"));
                    startActivity(intent);
                });
                unity.action(area,"مرتجعات البيع",company.optString("name"), () -> {
                    Intent intent = new Intent(this, ReturnActivity.class);
                    intent.putExtra("company", company.optString("id"));
                    startActivity(intent);
                });
            }
            if (WarehouseWorkspace.supports(role,company.optString("workspace"))) {
                unity.action(area,"مساحة أمين المخزن",company.optString("name"),()->{
                    Intent next=new Intent(this,WarehouseActivity.class);
                    next.putExtra("company",company.optString("id"));startActivity(next);
                });
            } else if (WarehouseWorkspace.office(role,company.optString("workspace"))) {
                String label = "owner".equals(role) ? "إدارة الشركة" : "مساحة المحاسب";
                unity.action(area,label,company.optString("name"), () -> {
                    Intent intent = new Intent(this, OfficeActivity.class);
                    intent.putExtra("company", company.optString("id"));
                    startActivity(intent);
                });
            }
        }
        if(companies.length()==0)unity.label(area,"لا توجد شركة مصرح بها حاليًا.",true);
        // Enter the normal office workspace once per authenticated account, not on every refresh/back.
        if(companies.length()==1&&link==ConnectionState.Link.ONLINE&&!profile.has("started")&&!profile.has("session")){
            JSONObject only=companies.optJSONObject(0);String account=profile.optString("account_id");
            if(only!=null&&!account.isEmpty()&&!account.equals(openedOfficeAccount)){
                String role=only.optString("role"),workspace=only.optString("workspace");
                boolean warehouse=WarehouseWorkspace.supports(role,workspace);
                if(warehouse||WarehouseWorkspace.office(role,workspace)){
                    openedOfficeAccount=account;
                    Intent next=new Intent(this,warehouse?WarehouseActivity.class:OfficeActivity.class);
                    next.putExtra("company",only.optString("id"));startActivity(next);return;
                }
            }
        }
        if(representative || hasFieldHistory)unity.section(area,"يومي وعمليات الفريق");
        // Offline field drafts remain recoverable; authorization of every write is unchanged.
        if (profile.has("account_id") && !representative && (hasFieldHistory || link != ConnectionState.Link.ONLINE))
            button("استعادة ومراجعة العمليات الميدانية المحفوظة",
                    () -> startActivity(new Intent(this,BusinessActivity.class)));
        if (!profile.has("started")) {
            if (representative) line("التتبع يبدأ بإذنك أثناء جلسة العمل. يظهر إشعار طوال جمع الموقع.");
            for (int index = 0; index < companies.length(); index++) {
                JSONObject company = companies.optJSONObject(index);
                if (company != null && company.optBoolean("field_allowed")) {
                    button("بدء العمل · " + company.optString("name"), () -> begin(company));
                }
            }
            actionButton("تحديث الشركات", true, () -> perform(this::readScreen));
        }
        renderAccountSettings(profile);
    }

    private void renderFieldHome(JSONObject profile,JSONObject company,long pending,boolean hasFieldHistory){
        String name=company.optString("name");
        unity.label(area,name,true);
        if(fieldMore){
            if(profile.has("started"))unity.action(area,"جلسة العمل والمزامنة","عرض الحالة والإجراءات المتاحة",()->{
                fieldMore=false;fieldScrollReset=true;perform(this::readScreen);
            });
            unity.section(area,"عمليات أخرى");
            unity.action(area,"مرتجعات البيع","الفواتير المؤهلة وحالة المرتجع",()->openCompany(ReturnActivity.class,company));
            if(hasFieldHistory)unity.action(area,"العمليات المحفوظة","متابعة المسودات وحالة الإرسال",()->startActivity(new Intent(this,BusinessActivity.class)));
            renderAccountSettings(profile);
        }else{
            String today=java.time.LocalDate.now(java.time.ZoneId.of("Africa/Cairo")).format(
                    java.time.format.DateTimeFormatter.ofPattern("EEEE، d MMMM",new java.util.Locale("ar","EG")));
            unity.hero(area,today,"العمل الميداني",profile.has("started")?"جلسة عمل مسجلة":"لا توجد جلسة عمل مفتوحة");
            if(!company.isNull("notifications_unread")&&company.has("notifications_unread"))
                unity.label(area,"إشعارات غير مقروءة: "+company.optLong("notifications_unread"),true);
            unity.section(area,"إجراء سريع");
            actionButton("عملية جديدة | بيع أو تحصيل أو متابعة",false,()->startActivity(new Intent(this,BusinessActivity.class)));
            unity.action(area,"مرتجعات البيع","الفواتير المؤهلة وحالة المرتجع",()->openCompany(ReturnActivity.class,company));
            if(hasFieldHistory)unity.action(area,"العمليات المحفوظة","متابعة المسودات وحالة الإرسال",()->startActivity(new Intent(this,BusinessActivity.class)));
            unity.section(area,"العمل والمزامنة");
            if(profile.has("last_sync_at"))line("آخر إقرار مزامنة على الجهاز: "+java.text.DateFormat.getDateTimeInstance().format(new java.util.Date(profile.optLong("last_sync_at"))));
            if(profile.has("started"))renderSession(profile,pending);
            else {
                if(company.optBoolean("field_allowed")){
                    unity.label(area,"يبدأ التتبع بإذنك أثناء جلسة العمل.",true);
                    actionButton("بدء العمل",false,()->begin(company));
                }
                actionButton("تحديث الحالة",true,()->perform(this::readScreen));
            }
        }
        String activeScope=fieldHomeScope;
        unity.navigation(NativeWorkspacePresentation.fieldLabels(),NativeWorkspacePresentation.fieldSections(),fieldMore?4:0,index->{
            if(!visible||busy||!activeScope.equals(fieldHomeScope))return;
            switch(NativeWorkspacePresentation.fieldDestination(index)){
                case "customers":openCompany(CustomerActivity.class,company);break;
                case "sales":startActivity(new Intent(this,BusinessActivity.class));break;
                case "stock":openCompany(CustodyActivity.class,company);break;
                default:
                    boolean nextMore=index==4;
                    if(nextMore!=fieldMore){fieldMore=nextMore;fieldScrollReset=true;perform(this::readScreen);}
            }
        });
    }

    @Override public void onBackPressed(){
        if(fieldMore&&!fieldHomeScope.isEmpty()){
            if(!busy){fieldMore=false;fieldScrollReset=true;perform(this::readScreen);}
            return;
        }
        super.onBackPressed();
    }

    private void renderAccountSettings(JSONObject profile){
        unity.section(area,"الحساب والإعدادات");
        if(NativePushBridge.available()){
            button(NativePushWorker.optedIn(this)?"إيقاف إشعارات الهاتف":"تفعيل إشعارات الهاتف",()->{
                if(NativePushWorker.optedIn(this)){NativePushWorker.setEnabled(this,false);perform(this::readScreen);}
                else if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},81);
                }else{NativePushWorker.setEnabled(this,true);perform(this::readScreen);}
            });
        }else unity.label(area,"إشعارات الهاتف غير متاحة في إصدار المعاينة.",true);
        unity.action(area,"مساحة العمل على الويب","الوظائف المكتبية المتاحة للحساب",() -> openWorkspace(profile));
        unity.action(area,"المظهر","الهوية والألوان والوضع الفاتح أو الداكن",() -> unity.appearance(()->perform(this::readScreen)));
        if (!profile.has("started") && !profile.has("session")) {
            actionButton("تسجيل الخروج", true, () -> perform(() -> signOut(profile)));
        }
    }

    @Override public void onRequestPermissionsResult(int requestCode,String[] permissions,int[] grantResults){
        super.onRequestPermissionsResult(requestCode,permissions,grantResults);
        if(requestCode==81&&grantResults.length>0&&grantResults[0]==PackageManager.PERMISSION_GRANTED){
            NativePushWorker.setEnabled(this,true);perform(this::readScreen);
        }
    }

    private void renderLogin(JSONObject profile) {
        boolean tied = profile.has("session");
        String previewOrigin = BuildConfig.MADAR_PREVIEW_ORIGIN;
        String origin = LoginExperience.origin(tied, profile.optString("origin"),
                connectionSettings().getString("origin", ""), previewOrigin);
        boolean managedPreview = LoginExperience.isManagedPreview(origin, previewOrigin);
        boolean setup = !LoginExperience.ready(origin) || (configuringOrigin && LoginExperience.mayConfigure(tied));
        LinearLayout outer = area;
        if (setup && tied) {
            status.setText("بيانات جهة العمل غير مكتملة. تواصل مع مسؤول النظام لاستعادة الجلسة.");
            actionButton("تحديث الحالة", true, () -> perform(this::readScreen));
            return;
        }
        status.setText(!internetValidated ? "أنت غير متصل بالإنترنت." :
                setup ? "اربط جهة عملك أولًا، ثم سجّل الدخول." :
                tied ? "سجّل الدخول بنفس الحساب لاستكمال جلسة العمل." :
                "سجّل الدخول باستخدام حسابك.");
        area=loginCard();
        if (setup) {
            TextView title=line("ربط جهة العمل");unity.title(title);
            if (LoginExperience.ready(previewOrigin)) {
                line("تقدر ترجع لخادم مدار المجهز تلقائيًا، أو تستخدم رابط جهة عمل مخصصة.");
                actionButton("استخدام خادم مدار",false,()->saveConnectionOrigin(previewOrigin,origin));
            } else {
                line("أدخل الرابط الآمن الذي استلمته من مسؤول مدار.");
            }
            line("رابط جهة العمل");
            EditText server=field("https://", originDraft==null ? origin : originDraft, InputType.TYPE_TEXT_VARIATION_URI);
            server.setSaveEnabled(false);
            server.setContentDescription("رابط جهة العمل");
            server.addTextChangedListener(new TextWatcher() {
                public void beforeTextChanged(CharSequence value,int start,int count,int after) {}
                public void onTextChanged(CharSequence value,int start,int before,int count) { originDraft=value.toString(); }
                public void afterTextChanged(Editable value) {}
            });
            actionButton("متابعة", false, () -> {
                try {
                    String address=new FieldApi(server.getText().toString()).origin.toString();
                    saveConnectionOrigin(address,origin);
                } catch (IllegalArgumentException error) {
                    server.setError("أدخل رابط HTTPS صالحًا من مسؤول مدار.");
                    server.requestFocus();
                }
            });
            if(LoginExperience.ready(origin)) actionButton("إلغاء", true, () -> {
                configuringOrigin=false;originDraft=null;renderLoginPage();
            });
        } else {
            TextView title=line("تسجيل الدخول");unity.title(title);
            if (managedPreview) {
                line("معاينة خاصة — بيانات تجريبية");
            } else {
                line("جهة العمل المخصصة");
            }
            line("البريد الإلكتروني");
            EditText email=field("name@example.com", tied || emailDraft==null ? profile.optString("email") : emailDraft,
                    InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
            email.setEnabled(!tied);
            email.setSaveEnabled(false);
            email.setContentDescription("البريد الإلكتروني");
            email.setAutofillHints(View.AUTOFILL_HINT_EMAIL_ADDRESS);
            email.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_NEXT);
            email.addTextChangedListener(new TextWatcher() {
                public void beforeTextChanged(CharSequence value,int start,int count,int after) {}
                public void onTextChanged(CharSequence value,int start,int before,int count) { emailDraft=value.toString(); }
                public void afterTextChanged(Editable value) {}
            });
            line("كلمة المرور");
            EditText password=field("كلمة المرور", "", InputType.TYPE_TEXT_VARIATION_PASSWORD);
            password.setSaveEnabled(false);
            password.setContentDescription("كلمة المرور");
            password.setAutofillHints(View.AUTOFILL_HINT_PASSWORD);
            CheckBox reveal=new CheckBox(this);
            reveal.setText("إظهار كلمة المرور");reveal.setTextColor(unity.palette.ink(unity.dark));
            reveal.setMinHeight(unity.dp(48));area.addView(reveal);
            reveal.setOnCheckedChangeListener((box,checked)->{
                int cursor=password.getSelectionEnd();
                password.setTransformationMethod(checked?null:PasswordTransformationMethod.getInstance());
                if(cursor>=0) password.setSelection(Math.min(cursor,password.length()));
            });
            loginProgress=new ProgressBar(this);loginProgress.setVisibility(View.GONE);
            LinearLayout.LayoutParams progressParams=new LinearLayout.LayoutParams(unity.dp(28),unity.dp(28));
            progressParams.gravity=android.view.Gravity.CENTER_HORIZONTAL;area.addView(loginProgress,progressParams);
            Runnable submit=()->{
                if(busy)return;
                String username=email.getText().toString().trim();
                String secret=password.getText().toString();
                String missing=LoginExperience.missing(username,secret);
                if(!missing.isEmpty()){
                    EditText invalid=username.isEmpty()?email:password;
                    invalid.setError(missing);invalid.requestFocus();return;
                }
                password.setText("");reveal.setChecked(false);
                loginButton.setEnabled(false);loginButton.setText("جارٍ تسجيل الدخول…");
                loginProgress.setVisibility(View.VISIBLE);
                perform(()->login(origin,username,secret));
            };
            loginButton=actionButton("تسجيل الدخول",false,submit);
            password.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_GO);
            password.setOnEditorActionListener((v,id,event)->{
                if(id==android.view.inputmethod.EditorInfo.IME_ACTION_GO){submit.run();return true;}return false;
            });
            if(LoginExperience.mayConfigure(tied)) {
                if (LoginExperience.mayUseManagedPreview(tied,origin,previewOrigin)) {
                    actionButton("استخدام خادم مدار",true,()->{
                        password.setText("");saveConnectionOrigin(previewOrigin,origin);
                    });
                }
                actionButton("إعدادات الاتصال",true,()->{
                    password.setText("");configuringOrigin=true;renderLoginPage();
                });
            }
        }
        area=outer;
        actionButton("ألوان ومظهر مدار",true,()->unity.appearance(()->renderLoginPage()));
    }

    private void saveConnectionOrigin(String address, String previousOrigin) {
        // An endpoint is configuration, not proof of an authenticated connection.
        // This action is offered only when no work session is tied to the current origin.
        if (!connectionSettings().edit().putString("origin",address).commit()) {
            showError("تعذر حفظ جهة العمل. حاول مرة أخرى.");return;
        }
        configuringOrigin=false;originDraft=null;emailDraft=address.equals(previousOrigin)?emailDraft:"";
        renderLoginPage();
    }

    private void renderLoginPage() {
        // Reload the encrypted profile and pending-session controls; do not overwrite them during setup.
        perform(this::readScreen);
    }

    private void login(String address, String username, String password) throws Exception {
        FieldApi api = new FieldApi(address);
        FieldApi.Reply auth = api.request("/login",
                new JSONObject().put("email", username).put("password", password), null, null);
        if (!FieldApi.isToken(auth.cookie)) {
            throw new IllegalStateException("invalid_login");
        }
        JSONObject me = api.request("/me", null, auth.cookie, null).body;
        state.authenticate(api.origin.toString(), me.getString("email"), auth.cookie,me.optString("account_id"));
        BusinessSyncWorker.enqueue(this);
        NativePushWorker.register(this);
        FieldSyncWorker.enqueue(this);
        readScreen();
    }

    private void signOut(JSONObject profile) throws Exception {
        String cookie = profile.getString("cookie");
        FieldApi api = new FieldApi(profile.getString("origin"));
        try {
            api.request("/logout", new JSONObject(), cookie, null);
        } catch (FieldApi.Failure error) {
            if (error.status != 401) {
                throw error;
            }
        }
        state.clearAuthentication(cookie);
        NativePushWorker.clearAlerts(this);
        readScreen();
    }

    private void openWorkspace(JSONObject profile) {
        try {
            FieldApi api = new FieldApi(profile.getString("origin"));
            // Open the trusted HTTPS origin only. Never pass native session cookies in a URL.
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(api.origin.toString() + "/")));
        } catch (Exception error) {
            showError("تعذر فتح مساحة العمل. راجع عنوان الخادم والمتصفح.");
        }
    }

    private void renderSession(JSONObject profile, long pending) {
        String session = profile.optString("session");
        boolean collecting = TrackingService.isCollecting(session);
        if (pending >= 0) line("قراءات تنتظر المزامنة: " + pending);
        ConnectionState.Queue queueState = ConnectionState.queue(pending,
                profile.has("cutoff") && !profile.optBoolean("stop_ack"),
                "review".equals(profile.optString("status")), FieldSyncWorker.isSyncing(session));
        line("حالة المزامنة: " + LoginExperience.queue(queueState));
        line("نهاية نافذة العمل: " + java.text.DateFormat.getDateTimeInstance(
                java.text.DateFormat.SHORT, java.text.DateFormat.SHORT).format(new java.util.Date(profile.optLong("expires"))));
        if (profile.has("cutoff")) {
            line("جلسة العمل منتهية. المزامنة تشتغل عند توفر الاتصال.");
        } else if (collecting) {
            line("التتبع شغّال أثناء العمل، ويمكن أن يستمر مع إغلاق الشاشة طالما الخدمة نشطة.");
            button("إنهاء جلسة العمل", () -> {
                startService(new Intent(this, TrackingService.class).setAction(TrackingService.STOP).putExtra("session", session));
                refreshSoon();
            });
        } else {
            line("جلسة التتبع توقفت. يمكنك إغلاقها ومزامنة القراءات المحفوظة.");
            button("إنهاء ومزامنة الجلسة", () -> perform(() -> recoverStop(profile)));
        }
        if ("review".equals(profile.optString("status"))) {
            line("توقفت المزامنة لأن الخادم رفض الدفعة أو الجلسة. القراءات ما زالت محفوظة على الجهاز.");
        }
        button("تحديث حالة المزامنة", () -> {
            FieldSyncWorker.enqueue(this);
            refreshSoon();
        });
    }

    private void refreshSoon() {
        main.postDelayed(() -> {
            if (visible) {
                perform(this::readScreen);
            }
        }, 700);
    }

    private void recoverStop(JSONObject profile) throws Exception {
        TrackingQueue.Scope scope = FieldState.scope(profile);
        try (TrackingQueue queue = new TrackingQueue(this)) {
            long cutoff = SyncOrder.recoveryCutoff(profile.getLong("started"), profile.getLong("expires"),
                    queue.lastCapture(scope));
            state.finish(scope.session.toString(), cutoff);
        }
        FieldSyncWorker.enqueue(this);
        readScreen();
    }

    private void begin(JSONObject company) {
        List<String> permissions = new ArrayList<>();
        if (checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) != PackageManager.PERMISSION_GRANTED) {
            permissions.add(Manifest.permission.ACCESS_FINE_LOCATION);
            permissions.add(Manifest.permission.ACCESS_COARSE_LOCATION);
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            permissions.add(Manifest.permission.POST_NOTIFICATIONS);
        }
        if (!permissions.isEmpty()) {
            requestPermissions(permissions.toArray(new String[0]), 1);
            status.setText("بعد السماح بالموقع والإشعارات، اضغط بدء العمل من جديد.");
            return;
        }
        perform(() -> startTracking(company));
    }

    private void startTracking(JSONObject company) throws Exception {
        UUID companyId = UUID.fromString(company.getString("id"));
        JSONObject profile = state.read();
        FieldApi api = new FieldApi(profile.getString("origin"));
        String cookie = profile.getString("cookie");
        JSONObject bindings = profile.optJSONObject("bindings");
        if (bindings == null || !bindings.has(companyId.toString())) {
            JSONObject device = api.request(FieldApi.scope(companyId) + "/devices", new JSONObject(), cookie, null).body;
            String credential = device.getString("credential");
            if (!FieldApi.isToken(credential)) {
                throw new IllegalStateException("invalid_device");
            }
            state.enroll(companyId, company.getString("name"), UUID.fromString(device.getString("id")), credential);
        }
        JSONObject reserved = state.prepare(companyId);
        TrackingQueue.Scope scope = FieldState.scope(reserved);
        String session = scope.session.toString();
        JSONObject payload = new JSONObject().put("device", scope.device.toString()).put("session", session);
        long requestAt = SystemClock.elapsedRealtime();
        JSONObject response;
        try {
            response = api.request(FieldApi.scope(companyId) + "/sessions", payload, cookie,
                    FieldState.binding(reserved).getString("credential")).body;
        } catch (FieldApi.Failure error) {
            if (error.status == 401) {
                state.clearAuthentication(cookie);
                readScreen();
            } else if (!error.retryable()) {
                state.clearSession(session, true);
            }
            throw error;
        }
        long responseAt = SystemClock.elapsedRealtime();
        if (!session.equals(response.getString("id"))) {
            throw new IllegalStateException("invalid_session");
        }
        if (!response.getBoolean("active")) {
            state.clearSession(session, true);
            readScreen();
            return;
        }
        long started = response.getLong("started_at");
        if (!state.activate(session, started, response.getLong("expires_at"))) {
            return;
        }
        Intent command = new Intent(this, TrackingService.class).setAction(TrackingService.START)
                .putExtra("company", companyId.toString()).putExtra("device", scope.device.toString())
                .putExtra("session", session).putExtra("server_time", response.getLong("server_time"))
                .putExtra("request_elapsed_ms", requestAt).putExtra("response_elapsed_ms", responseAt)
                .putExtra("moving_seconds", response.getJSONObject("policy").getInt("moving_seconds"));
        FieldSyncWorker.recoverPeriodically(this, session);
        main.post(() -> {
            if (!visible || isDestroyed()) {
                // The authorized session can be recovered when the user next opens the activity.
                return;
            }
            try {
                startForegroundService(command);
                refreshSoon();
            } catch (IllegalStateException | SecurityException error) {
                showError("تعذر تشغيل إشعار التتبع. افتح التطبيق وراجع صلاحيات الموقع.");
                refreshSoon();
            }
        });
    }
}




