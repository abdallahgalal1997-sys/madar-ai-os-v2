package com.madar.field;

import android.content.Context;

import androidx.annotation.NonNull;
import androidx.work.BackoffPolicy;
import androidx.work.Constraints;
import androidx.work.Data;
import androidx.work.ExistingPeriodicWorkPolicy;
import androidx.work.ExistingWorkPolicy;
import androidx.work.NetworkType;
import androidx.work.OneTimeWorkRequest;
import androidx.work.PeriodicWorkRequest;
import androidx.work.WorkManager;
import androidx.work.Worker;
import androidx.work.WorkerParameters;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.concurrent.TimeUnit;

public final class FieldSyncWorker extends Worker {
    private static volatile String runningSession;
    static boolean isSyncing(String session) {
        return session != null && session.equals(runningSession);
    }
    private static final String SYNC = "madar-field-sync";
    private static final Constraints NETWORK = new Constraints.Builder()
            .setRequiredNetworkType(NetworkType.CONNECTED).build();

    public FieldSyncWorker(@NonNull Context context, @NonNull WorkerParameters parameters) {
        super(context, parameters);
    }

    static void enqueue(Context context) {
        OneTimeWorkRequest request = new OneTimeWorkRequest.Builder(FieldSyncWorker.class)
                .setConstraints(NETWORK).setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS).build();
        WorkManager.getInstance(context).enqueueUniqueWork(SYNC, ExistingWorkPolicy.KEEP, request);
    }

    private static String recoveryName(String session) {
        return SYNC + "-recovery-" + session;
    }

    static void recoverPeriodically(Context context, String session) {
        Data input = new Data.Builder().putString("session", session).build();
        PeriodicWorkRequest request = new PeriodicWorkRequest.Builder(Recovery.class, 15, TimeUnit.MINUTES)
                .setInputData(input).setConstraints(NETWORK).build();
        WorkManager.getInstance(context).enqueueUniquePeriodicWork(recoveryName(session),
                ExistingPeriodicWorkPolicy.KEEP, request);
    }

    @NonNull
    @Override
    public Result doWork() {
        FieldState local = new FieldState(getApplicationContext());
        try (TrackingQueue queue = new TrackingQueue(getApplicationContext())) {
            JSONObject profile = local.read();
            if (!profile.has("started") || !FieldApi.isToken(profile.optString("cookie"))
                    || "review".equals(profile.optString("status"))) {
                return Result.success();
            }
            TrackingQueue.Scope scope = FieldState.scope(profile);
            String cookie = profile.getString("cookie");
            String session = scope.session.toString();
            runningSession = session;
            String credential = FieldState.binding(profile).getString("credential");
            FieldApi api = new FieldApi(profile.getString("origin"));
            try {
                // Also validates access when there is no upload pending during periodic recovery.
                JSONObject access = api.request("/companies/" + scope.company + "/mobile/field-access",
                        null, cookie, null).body;
                if (!scope.company.toString().equals(access.getString("company"))
                        || !profile.getString("email").equals(access.getString("account"))
                        || !access.getBoolean("field_allowed")) {
                    local.status(session, "review");
                    return Result.success();
                }
                for (int batches = 0; batches < 20 && !isStopped(); batches++) {
                    profile = local.read();
                    if (!FieldState.owns(profile, session) || !cookie.equals(profile.optString("cookie"))) {
                        return Result.success();
                    }
                    SyncOrder.Step step = SyncOrder.next(profile.has("started"), profile.has("cutoff"),
                            profile.optBoolean("stop_ack"), queue.hasPending(scope));
                    switch (step) {
                        case STOP:
                            JSONObject body = new JSONObject().put("device", scope.device.toString())
                                    .put("stopped_at", profile.getLong("cutoff"));
                            JSONObject reply = api.request(FieldApi.scope(scope.company) + "/sessions/" + session
                                    + "/stop", body, cookie, credential).body;
                            if (!session.equals(reply.getString("id")) || reply.getBoolean("active")
                                    || reply.getLong("ended_at") < profile.getLong("started")) {
                                throw new JSONException("invalid_stop_ack");
                            }
                            local.closed(session);
                            local.synchronizedAt(session, cookie, System.currentTimeMillis());
                            break;
                        case UPLOAD:
                            if (TrackingUpload.send(api, queue, scope, cookie, credential)) {
                                local.synchronizedAt(session, cookie, System.currentTimeMillis());
                            }
                            break;
                        case COMPLETE:
                            if (local.clearSession(session, false)) {
                                queue.clearLedger(scope);
                                WorkManager.getInstance(getApplicationContext()).cancelUniqueWork(recoveryName(session));
                            }
                            return Result.success();
                        case WAIT:
                            return Result.success();
                    }
                }
                return Result.retry();
            } catch (FieldApi.Failure error) {
                if (error.status == 401) {
                    local.clearAuthentication(cookie);
                } else if (error.retryable()) {
                    return Result.retry();
                } else {
                    local.status(session, "review");
                }
            } catch (JSONException | IllegalArgumentException error) {
                local.status(session, "review");
            }
        } catch (IOException error) {
            return Result.retry();
        } catch (GeneralSecurityException | JSONException | IllegalArgumentException error) {
            return Result.failure();
        } finally {
            runningSession = null;
        }
        return Result.success();
    }

    public static final class Recovery extends Worker {
        public Recovery(@NonNull Context context, @NonNull WorkerParameters parameters) {
            super(context, parameters);
        }

        @NonNull
        @Override
        public Result doWork() {
            String session = getInputData().getString("session");
            if (session == null) {
                return Result.failure();
            }
            Context context = getApplicationContext();
            try {
                if (FieldState.owns(new FieldState(context).read(), session)) {
                    enqueue(context);
                } else {
                    WorkManager.getInstance(context).cancelUniqueWork(recoveryName(session));
                }
                return Result.success();
            } catch (IOException error) {
                return Result.retry();
            } catch (GeneralSecurityException | JSONException error) {
                return Result.failure();
            }
        }
    }
}
