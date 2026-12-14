package com.madar.field;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.OptionalLong;
import java.util.UUID;

/** Collects native fixes only for a session started by a visible, authenticated activity. */
public final class TrackingService extends Service implements LocationListener {
    static final String START = "com.madar.field.START";
    static final String STOP = "com.madar.field.STOP";
    private static final String CHANNEL = "madar-tracking";
    private static final int NOTIFICATION = 401;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable check = this::checkWindow;
    private LocationManager location;
    private TrackingQueue queue;
    private TrackingQueue.Scope scope;
    private SessionClock clock;
    private long interval;
    private long latestFix = -1;
    private long lastSync = -60_000;
    private static volatile String runningSession;
    private boolean gpsEnabled;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (intent == null) {
            stopTracking();
            return START_NOT_STICKY;
        }
        if (STOP.equals(intent.getAction())) {
            if (scope == null || scope.session.toString().equals(intent.getStringExtra("session"))) {
                stopTracking();
            }
            return START_NOT_STICKY;
        }
        if (!START.equals(intent.getAction()) || clock != null) {
            if (clock == null) {
                stopTracking();
            }
            return START_NOT_STICKY;
        }
        try {
            scope = new TrackingQueue.Scope(UUID.fromString(intent.getStringExtra("company")),
                    UUID.fromString(intent.getStringExtra("device")), UUID.fromString(intent.getStringExtra("session")));
            JSONObject saved = new FieldState(this).read();
            if (!FieldState.owns(saved, scope.session.toString()) || saved.has("cutoff")
                    || !FieldApi.isToken(saved.optString("cookie")) || "review".equals(saved.optString("status"))
                    || !saved.has("started") || !FieldState.scope(saved).company.equals(scope.company)
                    || !FieldState.scope(saved).device.equals(scope.device)) {
                scope = null;
                stopTracking();
                return START_NOT_STICKY;
            }
            clock = new SessionClock(intent.getLongExtra("server_time", -1),
                    saved.getLong("expires"), intent.getLongExtra("request_elapsed_ms", -1),
                    intent.getLongExtra("response_elapsed_ms", -1));
            int seconds = intent.getIntExtra("moving_seconds", -1);
            if (seconds < 5 || seconds > 900 || !hasFineLocation()
                    || !getSystemService(NotificationManager.class).areNotificationsEnabled()
                    || clock.deadlineElapsed() <= SystemClock.elapsedRealtime()) {
                stopTracking();
                return START_NOT_STICKY;
            }
            interval = seconds * 1000L;
            showNotification();
            runningSession = scope.session.toString();
            queue = new TrackingQueue(this);
            location = getSystemService(LocationManager.class);
            gpsEnabled = location.isProviderEnabled(LocationManager.GPS_PROVIDER);
            location.requestLocationUpdates(LocationManager.GPS_PROVIDER, interval, 0, this, Looper.getMainLooper());
            if (!gpsEnabled) {
                note("gps_disabled");
            }
            checkWindow();
        } catch (IOException | GeneralSecurityException | JSONException | IllegalArgumentException
                 | IllegalStateException | NullPointerException | SecurityException error) {
            stopTracking();
        }
        return START_NOT_STICKY;
    }

    private boolean hasFineLocation() {
        return checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED;
    }

    private boolean trackingNotificationEnabled() {
        NotificationManager manager = getSystemService(NotificationManager.class);
        NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
        return manager.areNotificationsEnabled() && channel != null
                && channel.getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    private void showNotification() {
        NotificationManager notifications = getSystemService(NotificationManager.class);
        notifications.createNotificationChannel(new NotificationChannel(CHANNEL, "تتبع جلسة العمل",
                NotificationManager.IMPORTANCE_LOW));
        NotificationChannel channel = notifications.getNotificationChannel(CHANNEL);
        if (channel.getImportance() == NotificationManager.IMPORTANCE_NONE) {
            throw new IllegalStateException("Tracking notifications are disabled");
        }
        String session = scope.session.toString();
        Intent stopCommand = new Intent(this, TrackingService.class).setAction(STOP)
                .setData(android.net.Uri.parse("madar-field://stop/" + session)).putExtra("session", session);
        PendingIntent stop = PendingIntent.getService(this, 0, stopCommand,
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, FieldActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        startForeground(NOTIFICATION, new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_menu_mylocation)
                .setContentTitle("مدار يتتبع جلسة العمل")
                .setContentText("اضغط لمراجعة حالة التتبع والمزامنة")
                .setContentIntent(open)
                .setOnlyAlertOnce(true)
                .addAction(new Notification.Action.Builder(android.R.drawable.ic_menu_close_clear_cancel, "إنهاء التتبع", stop).build())
                .setOngoing(true)
                .build());
    }

    private void checkWindow() {
        if (clock == null) {
            return;
        }
        long remaining = clock.deadlineElapsed() - SystemClock.elapsedRealtime();
        if (remaining <= 0) {
            stopTracking();
        } else if (!trackingNotificationEnabled()) {
            stopTracking();
        } else if (!hasFineLocation()) {
            note("permission_lost");
            stopTracking();
        } else {
            try {
                JSONObject profile = new FieldState(this).read();
                if (!FieldState.owns(profile, scope.session.toString()) || profile.has("cutoff")
                        || !FieldApi.isToken(profile.optString("cookie"))
                        || "review".equals(profile.optString("status"))) {
                    stopTracking();
                } else {
                    handler.postDelayed(check, Math.min(remaining, 15_000));
                }
            } catch (GeneralSecurityException | IOException | JSONException | IllegalArgumentException error) {
                stopTracking();
            }
        }
    }

    @Override
    public void onLocationChanged(Location fix) {
        if (clock == null || !hasFineLocation() || !fix.hasAccuracy()
                || !(fix.getAccuracy() > 0 && fix.getAccuracy() <= 10_000)) {
            return;
        }
        long observed = SystemClock.elapsedRealtime();
        long captured = fix.getElapsedRealtimeNanos() / 1_000_000;
        if (latestFix >= 0 && captured - latestFix < interval) {
            return;
        }
        OptionalLong capturedAt = clock.capture(captured, observed);
        if (!capturedAt.isPresent()) {
            return;
        }
        try {
            JSONObject event = new JSONObject()
                    .put("latitude", fix.getLatitude())
                    .put("longitude", fix.getLongitude())
                    .put("accuracy", fix.getAccuracy())
                    .put("mock", fix.isFromMockProvider());
            save(event, "point", captured, capturedAt.getAsLong());
            latestFix = captured;
        } catch (JSONException error) {
            stopTracking();
        }
    }

    @Override
    public void onProviderDisabled(String provider) {
        if (LocationManager.GPS_PROVIDER.equals(provider) && gpsEnabled) {
            gpsEnabled = false;
            note("gps_disabled");
        }
    }

    @Override
    public void onProviderEnabled(String provider) {
        if (LocationManager.GPS_PROVIDER.equals(provider) && !gpsEnabled) {
            gpsEnabled = true;
            note("tracking_resumed");
        }
    }

    @Override
    public void onStatusChanged(String provider, int status, android.os.Bundle extras) {
        // GPS availability uses the provider callbacks.
    }

    private void note(String kind) {
        if (clock == null || queue == null) {
            return;
        }
        long elapsed = SystemClock.elapsedRealtime();
        OptionalLong captured = clock.capture(elapsed, elapsed);
        if (captured.isPresent()) {
            save(new JSONObject(), kind, elapsed, captured.getAsLong());
        }
    }

    private void save(JSONObject body, String kind, long elapsed, long captured) {
        try {
            UUID id = UUID.randomUUID();
            body.put("id", id.toString()).put("kind", kind).put("elapsed_ms", elapsed).put("captured_at", captured);
            queue.insert(scope,id,captured,elapsed,"point".equals(kind)&&!body.optBoolean("mock",true)&&body.optDouble("accuracy",999)>0&&body.optDouble("accuracy",999)<=50,body.toString().getBytes(StandardCharsets.UTF_8));
            if (elapsed - lastSync >= 60_000) {
                FieldSyncWorker.enqueue(this);
                lastSync = elapsed;
            }
        } catch (GeneralSecurityException | IOException | JSONException | android.database.sqlite.SQLiteException error) {
            stopTracking();
        }
    }

    static boolean isCollecting(String session) {
        return session.equals(runningSession);
    }

    private void stopTracking() {
        handler.removeCallbacksAndMessages(null);
        SessionClock finished = clock;
        clock = null;
        runningSession = null;
        if (location != null) {
            try {
                location.removeUpdates(this);
            } catch (SecurityException ignored) {
                // The permission may have been revoked while the service was running.
            }
            location = null;
        }
        if (scope != null && finished != null) {
            try {
                FieldState state = new FieldState(this);
                long cutoff = finished.stop(SystemClock.elapsedRealtime());
                if (queue != null) {
                    JSONObject profile = state.read();
                    if (FieldState.owns(profile, scope.session.toString())) {
                        long evidence = SyncOrder.recoveryCutoff(profile.getLong("started"), profile.getLong("expires"),
                                queue.lastCapture(scope));
                        cutoff = Math.max(evidence, cutoff);
                    }
                }
                state.finish(scope.session.toString(), cutoff);
                FieldSyncWorker.enqueue(this);
            } catch (GeneralSecurityException | IOException | JSONException | IllegalArgumentException
                     | android.database.sqlite.SQLiteException error) {
                // Capture stops even if persistence fails; the activity can recover from the last saved fix.
            }
        }
        scope = null;
        if (queue != null) {
            queue.close();
            queue = null;
        }
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    @Override
    public void onDestroy() {
        stopTracking();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
