package com.madar.field;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.UUID;

/** A single encrypted profile per installation. Mutations are synchronous and scoped to the session ID. */
final class FieldState {
    private static final Object LOCK = new Object();
    private static final UUID PROFILE_CONTEXT = UUID.fromString("52703890-5c24-4d38-acde-4eb27634aa57");
    private final SharedPreferences store;

    FieldState(Context context) {
        store = context.getSharedPreferences("field_encrypted_profile", Context.MODE_PRIVATE);
    }

    JSONObject read() throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            String saved = store.getString("profile", null);
            if (saved == null) {
                return new JSONObject();
            }
            byte[] plaintext = TrackingQueue.cipher().open(PROFILE_CONTEXT, PROFILE_CONTEXT, PROFILE_CONTEXT,
                    PROFILE_CONTEXT, Base64.decode(saved, Base64.NO_WRAP));
            return new JSONObject(new String(plaintext, StandardCharsets.UTF_8));
        }
    }

    private void write(JSONObject profile) throws IOException, GeneralSecurityException {
        byte[] record = TrackingQueue.cipher().seal(PROFILE_CONTEXT, PROFILE_CONTEXT, PROFILE_CONTEXT,
                PROFILE_CONTEXT, profile.toString().getBytes(StandardCharsets.UTF_8));
        if (!store.edit().putString("profile", Base64.encodeToString(record, Base64.NO_WRAP)).commit()) {
            throw new IOException("local_save_failed");
        }
    }

    void authenticate(String origin, String email, String cookie, String accountId)
            throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            boolean same = origin.equals(profile.optString("origin")) && email.equals(profile.optString("email"));
            if (same && profile.has("account_id") && !profile.optString("account_id").equals(accountId)) same=false;
            if (!same && profile.has("session")) {
                throw new IllegalStateException("pending_session");
            }
            if (!same) {
                profile = new JSONObject();
            }
            if (!"review".equals(profile.optString("status"))) profile.remove("status");
            profile.remove("account_id");
            if (accountId != null && !accountId.isEmpty()) profile.put("account_id",UUID.fromString(accountId).toString());
            write(profile.put("origin", origin).put("email", email).put("cookie", cookie));
        }
    }

    void clearAuthentication(String expected) throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (expected.equals(profile.optString("cookie"))) {
                profile.remove("cookie");
                write(profile.put("status", "auth"));
            }
        }
    }

    void enroll(UUID company, String label, UUID device, String credential)
            throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (profile.has("session")) {
                throw new IllegalStateException("pending_session");
            }
            JSONObject bindings = profile.optJSONObject("bindings");
            if (bindings == null) {
                bindings = new JSONObject();
            }
            bindings.put(company.toString(), new JSONObject().put("device", device.toString())
                    .put("credential", credential).put("label", label));
            write(profile.put("bindings", bindings));
        }
    }

    JSONObject prepare(UUID company) throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (profile.has("session")) {
                if (!company.toString().equals(profile.getString("company")) || profile.has("started")) {
                    throw new IllegalStateException("pending_session");
                }
                return profile;
            }
            profile.getJSONObject("bindings").getJSONObject(company.toString());
            profile.remove("status");
            write(profile.put("company", company.toString()).put("session", UUID.randomUUID().toString()));
            return profile;
        }
    }

    boolean activate(String session, long started, long expires)
            throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (!owns(profile, session) || profile.has("cutoff") || profile.has("started")) {
                return false;
            }
            write(profile.put("started", started).put("expires", expires));
            return true;
        }
    }

    void finish(String session, long cutoff) throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (!owns(profile, session) || !profile.has("started") || profile.has("cutoff")) {
                return;
            }
            if (cutoff < profile.getLong("started") || cutoff > profile.getLong("expires")) {
                throw new IllegalArgumentException("invalid_local_cutoff");
            }
            write(profile.put("cutoff", cutoff));
        }
    }

    void status(String session, String status) throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (owns(profile, session)) {
                write(profile.put("status", status));
            }
        }
    }

    void synchronizedAt(String session, String expectedCookie, long timestamp)
            throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (owns(profile, session) && expectedCookie.equals(profile.optString("cookie"))) {
                write(profile.put("last_sync_at", timestamp));
            }
        }
    }

    void closed(String session) throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (owns(profile, session) && profile.has("cutoff")) {
                write(profile.put("stop_ack", true));
            }
        }
    }

    boolean clearSession(String session, boolean preparedOnly)
            throws IOException, GeneralSecurityException, JSONException {
        synchronized (LOCK) {
            JSONObject profile = read();
            if (!owns(profile, session) || (preparedOnly ? profile.has("started") : !profile.optBoolean("stop_ack"))) {
                return false;
            }
            for (String key : new String[]{"company", "session", "started", "expires", "cutoff", "stop_ack", "status"}) {
                profile.remove(key);
            }
            write(profile);
            return true;
        }
    }

    static boolean owns(JSONObject profile, String session) {
        return session.equals(profile.optString("session"));
    }

    static JSONObject binding(JSONObject profile) throws JSONException {
        return profile.getJSONObject("bindings").getJSONObject(profile.getString("company"));
    }

    static TrackingQueue.Scope scope(JSONObject profile) throws JSONException {
        return new TrackingQueue.Scope(UUID.fromString(profile.getString("company")),
                UUID.fromString(binding(profile).getString("device")), UUID.fromString(profile.getString("session")));
    }
}
