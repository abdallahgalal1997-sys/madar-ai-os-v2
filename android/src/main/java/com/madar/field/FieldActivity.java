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
    private boolean visible;
    private boolean busy;
    private static final int INK = Color.rgb(232, 242, 249);
    private static final int NAVY = Color.rgb(13, 20, 36);
    private static final int PANEL = Color.rgb(25, 39, 60);
    private static final int TEAL = Color.rgb(115, 213, 203);
    private final Runnable liveRefresh = new Runnable() {
        @Override public void run() {
            if (!visible || isDestroyed()) return;
            if (refreshSession && !busy) perform(FieldActivity.this::readScreen);
            main.postDelayed(this, 10000);
        }
    };
    private boolean refreshSession;
    private boolean internetValidated;
    private ConnectionState.Link link = ConnectionState.Link.UNKNOWN;
    private String runtime = "";
    private String serverTime = "";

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
        area.setOrientation(LinearLayout.VERTICAL);
        area.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        int pad = Math.round(20 * getResources().getDisplayMetrics().density);
        area.setPadding(pad, pad, pad, pad);
        scroll.setBackgroundColor(NAVY);
        scroll.setFillViewport(true);
        if (Build.VERSION.SDK_INT >= 35) {
            scroll.setOnApplyWindowInsetsListener((v, insets) -> {
                android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
                v.setPadding(bars.left, bars.top, bars.right, Math.max(bars.bottom,
                        insets.getInsets(WindowInsets.Type.ime()).bottom));
                return insets;
            });
        }
        TextView title = line(heading);
        title.setTextSize(25);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        status = line("");
        scroll.addView(area);
        setContentView(scroll);
    }

    private TextView line(String text) {
        TextView view = new TextView(this);
        view.setTextSize(16);
        view.setTextColor(INK);
        view.setPadding(0, 10, 0, 10);
        view.setText(text);
        area.addView(view);
        return view;
    }

    private EditText field(String hint, String value, int type) {
        EditText edit = new EditText(this);
        edit.setHint(hint);
        edit.setTextColor(INK);
        edit.setHintTextColor(Color.rgb(163, 180, 197));
        edit.setBackgroundTintList(android.content.res.ColorStateList.valueOf(TEAL));
        edit.setInputType(InputType.TYPE_CLASS_TEXT | type);
        edit.setSingleLine(true);
        edit.setTextDirection(View.TEXT_DIRECTION_LTR);
        edit.setText(value);
        area.addView(edit);
        return edit;
    }

    private void button(String title, Runnable action) {
        Button button = new Button(this);
        button.setText(title);
        button.setAllCaps(false);
        button.setTextColor(TEAL);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(PANEL);
        shape.setCornerRadius(14 * getResources().getDisplayMetrics().density);
        button.setBackground(shape);
        button.setMinHeight(Math.round(48 * getResources().getDisplayMetrics().density));
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(-1, -2);
        layout.bottomMargin = Math.round(8 * getResources().getDisplayMetrics().density);
        button.setLayoutParams(layout);
        button.setOnClickListener(v -> action.run());
        area.addView(button);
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
                main.post(() -> busy = false);
            }
        });
    }

    private void showError(String message) {
        if (isDestroyed()) {
            return;
        }
        if (status == null) {
            draw("مدار الميداني");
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
            case "invalid_origin": return "أدخل عنوان خادم مدار بصيغة HTTPS.";
            default: return "تعذر تنفيذ الإجراء. راجع اتصالك وإعدادات الحساب.";
        }
    }

    private void readScreen() throws Exception {
        JSONObject profile = state.read();
        String cookie = profile.optString("cookie");
        boolean network = validatedNetwork();
        JSONArray companies = new JSONArray();
        ConnectionState.Link current = ConnectionState.Link.UNKNOWN;
        String backend = "", checkedAt = "";
        if (FieldApi.isToken(cookie)) {
            FieldApi api = new FieldApi(profile.getString("origin"));
            try {
                JSONObject heartbeat = api.request("/mobile/status", null, cookie, null).body;
                if (!"ONLINE".equals(heartbeat.getString("status"))
                        || !"v1".equals(heartbeat.getString("api_version"))
                        || !profile.getString("email").equals(heartbeat.getString("account"))) {
                    throw new org.json.JSONException("invalid_heartbeat");
                }
                backend = heartbeat.getString("database_runtime");
                checkedAt = heartbeat.getString("server_time");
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
            backend = ""; checkedAt = "";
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
        final long count = pending;
        final JSONArray authorized = companies;
        final ConnectionState.Link connection = current;
        final String mode = backend, checkTime = checkedAt;
        main.post(() -> {
            internetValidated = network; link = connection; runtime = mode; serverTime = checkTime;
            render(updated, authorized, count);
        });
    }

    private void render(JSONObject profile, JSONArray companies, long pending) {
        if (!visible || isDestroyed()) {
            return;
        }
        int previousScroll = refreshSession && FieldApi.isToken(profile.optString("cookie")) && scrollView != null
                ? scrollView.getScrollY() : 0;
        refreshSession = FieldApi.isToken(profile.optString("cookie"));
        draw("مدار | يومي الميداني");
        line("جلسات العمل • الموقع • المزامنة");
        line("شبكة الجهاز: " + (internetValidated ? "إنترنت متحقق" : "غير متحقق"));
        line("خادم MADAR: " + link.name());
        if (link == ConnectionState.Link.ONLINE) {
            line("بيئة الخادم: " + runtime + " • آخر استجابة: " + serverTime);
        }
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
        if (!FieldApi.isToken(profile.optString("cookie"))) {
            renderLogin(profile);
            return;
        }
        ScrollView currentScroll = scrollView;
        currentScroll.post(() -> currentScroll.scrollTo(0, previousScroll));
        button("فتح مساحة عمل مدار V2", () -> openWorkspace(profile));
        if(NativePushBridge.available()){
            button(NativePushWorker.optedIn(this)?"إيقاف إشعارات الهاتف":"تفعيل إشعارات الهاتف",()->{
                if(NativePushWorker.optedIn(this)){NativePushWorker.setEnabled(this,false);perform(this::readScreen);}
                else if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)!=PackageManager.PERMISSION_GRANTED){
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS},81);
                }else{NativePushWorker.setEnabled(this,true);perform(this::readScreen);}
            });
        }else line("إشعارات FCM: غير مهيأة في نسخة الاختبار الحالية.");
        if (profile.has("account_id")) button("الطلبات والتحصيل والمتابعات · دون اتصال", () -> startActivity(new Intent(this,BusinessActivity.class)));
        if (!profile.has("started")) {
            line("التتبع يبدأ بإذنك أثناء جلسة العمل. يظهر إشعار طوال جمع الموقع.");
            for (int index = 0; index < companies.length(); index++) {
                JSONObject company = companies.optJSONObject(index);
                if (company != null && company.optBoolean("field_allowed")) {
                    button("بدء العمل · " + company.optString("name"), () -> begin(company));
                }
            }
            button("تحديث الشركات", () -> perform(this::readScreen));
            if (!profile.has("session")) {
                button("تسجيل الخروج", () -> perform(() -> signOut(profile)));
            }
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
        EditText server = field("عنوان خادم مدار HTTPS", profile.optString("origin"), InputType.TYPE_TEXT_VARIATION_URI);
        EditText email = field("البريد الإلكتروني", profile.optString("email"), InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS);
        EditText password = field("كلمة المرور", "", InputType.TYPE_TEXT_VARIATION_PASSWORD);
        server.setEnabled(!tied);
        email.setEnabled(!tied);
        button("تسجيل الدخول", () -> {
            if (busy) {
                return;
            }
            String address = server.getText().toString();
            String username = email.getText().toString();
            String secret = password.getText().toString();
            password.setText("");
            perform(() -> login(address, username, secret));
        });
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
        line("حالة المزامنة: " + queueState.name());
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
