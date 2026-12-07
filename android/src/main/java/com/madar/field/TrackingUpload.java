package com.madar.field;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

/** Uploads a bounded batch and only acknowledges an exact match from MADAR. */
final class TrackingUpload {
    static boolean send(FieldApi api, TrackingQueue queue, TrackingQueue.Scope scope, String cookie, String deviceKey)
            throws GeneralSecurityException, IOException, JSONException {
        List<TrackingQueue.Entry> pending = queue.pending(scope);
        if (pending.isEmpty()) {
            return false;
        }
        JSONArray events = new JSONArray();
        Set<UUID> submitted = new HashSet<>();
        JSONObject request = new JSONObject().put("device", scope.device.toString()).put("events", events);
        for (TrackingQueue.Entry entry : pending) {
            int index = events.length();
            events.put(new JSONObject(new String(entry.payload, StandardCharsets.UTF_8)));
            if (request.toString().getBytes(StandardCharsets.UTF_8).length > FieldApi.MAX_BATCH_BYTES) {
                events.remove(index);
                break;
            }
            submitted.add(entry.id);
        }
        if (submitted.isEmpty()) {
            throw new JSONException("request_too_large");
        }
        JSONArray reply = api.request(FieldApi.scope(scope.company) + "/sessions/" + scope.session + "/events",
                request, cookie, deviceKey).body.getJSONArray("events");
        Set<UUID> accepted = new HashSet<>();
        for (int index = 0; index < reply.length(); index++) {
            JSONObject item = reply.getJSONObject(index);
            UUID event = UUID.fromString(item.getString("id"));
            String result = item.getString("status");
            if (!submitted.contains(event) || !accepted.add(event)
                    || !("accepted".equals(result) || "duplicate".equals(result))) {
                throw new JSONException("invalid_acknowledgement");
            }
        }
        if (!accepted.equals(submitted)) {
            throw new JSONException("incomplete_acknowledgement");
        }
        queue.acknowledge(scope, accepted);
        return true;
    }
}
