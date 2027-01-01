package com.madar.field;

import org.json.JSONException;
import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import javax.net.ssl.HttpsURLConnection;

final class FieldApi {
    static final int MAX_BATCH_BYTES = 16_384;
    private static final int RESPONSE_LIMIT = 512 * 1024;
    final URI origin;

    FieldApi(String origin) {
        URI uri = URI.create(origin.trim());
        if (!"https".equalsIgnoreCase(uri.getScheme()) || uri.getHost() == null || uri.getRawUserInfo() != null
                || uri.getRawQuery() != null || uri.getRawFragment() != null
                || !(uri.getPath().isEmpty() || "/".equals(uri.getPath()))
                || uri.getPort() == 0 || uri.getPort() > 65535) {
            throw new IllegalArgumentException("invalid_origin");
        }
        this.origin = URI.create("https://" + uri.getRawAuthority().toLowerCase(java.util.Locale.ROOT));
    }

    static String scope(UUID company) {
        return "/companies/" + company + "/location";
    }

    static boolean isToken(String value) {
        return value != null && value.matches("[A-Za-z0-9_-]{43}");
    }

    static final class Failure extends IOException {
        final int status;
        final String code;

        Failure(int status, String code) {
            super(code);
            this.status = status;
            this.code = code;
        }

        boolean retryable() {
            return status == 408 || status == 429 || status >= 500;
        }
    }

    static final class Reply {
        final JSONObject body;
        final String cookie;

        Reply(JSONObject body, String cookie) {
            this.body = body;
            this.cookie = cookie;
        }
    }

    Reply request(String path, JSONObject body, String cookie, String deviceKey) throws IOException, JSONException {
        return request(path,body,cookie,deviceKey,null);
    }

    Reply request(String path, JSONObject body, String cookie, String deviceKey, String command)
            throws IOException, JSONException {
        return requestInternal(path,body,cookie,deviceKey,command,null);
    }

    // The only typed query transport: owner session list, canonical company, date and bounded page.
    Reply ownerGpsSessions(String company,String role,java.time.LocalDate date,int page,String cookie)
            throws IOException, JSONException {
        return requestInternal(GpsWorkspace.sessionsPath(company,role),null,cookie,null,null,GpsWorkspace.query(date,page));
    }

    Reply warehousePage(String company,String section,int page,String search,String cookie)
            throws IOException,JSONException {
        return requestInternal(WarehouseWorkspace.path(company),null,cookie,null,null,
                WarehouseWorkspace.query(section,page,search));
    }

    // The existing directory contract returns a JSON array, unlike all ordinary FieldApi object replies.
    JSONArray customerDirectory(String company,String role,String cookie) throws IOException,JSONException {
        return requestInternal(CustomerWorkspace.directory(company,role),null,cookie,null,null,null,true).body.getJSONArray("items");
    }

    private Reply requestInternal(String path, JSONObject body, String cookie, String deviceKey,
                                  String command, String query) throws IOException, JSONException {
        return requestInternal(path,body,cookie,deviceKey,command,query,false);
    }
    private Reply requestInternal(String path, JSONObject body, String cookie, String deviceKey,
                                  String command, String query, boolean arrayReply) throws IOException, JSONException {
        if (command != null && !UUID.fromString(command).toString().equals(command))
            throw new IllegalArgumentException("invalid_command");
        if (!path.matches("/[a-z0-9/-]+") || (cookie != null && !isToken(cookie))
                || (deviceKey != null && !isToken(deviceKey))) {
            throw new IllegalArgumentException("invalid_request");
        }
        URI endpoint = origin.resolve("/api/v1" + path + (query==null?"":"?"+query));
        HttpsURLConnection connection = (HttpsURLConnection) endpoint.toURL().openConnection();
        try {
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(10_000);
            connection.setReadTimeout(10_000);
            connection.setRequestProperty("Accept", "application/json");
            if (cookie != null) {
                connection.setRequestProperty("Cookie", "madar=" + cookie);
            }
            if (command != null) connection.setRequestProperty("Idempotency-Key",command);
            if (deviceKey != null) {
                connection.setRequestProperty("X-Madar-Device", deviceKey);
            }
            if (body != null) {
                byte[] bytes = body.toString().getBytes(StandardCharsets.UTF_8);
                if (bytes.length > MAX_BATCH_BYTES) {
                    throw new IllegalArgumentException("request_too_large");
                }
                connection.setRequestMethod("POST");
                connection.setRequestProperty("Content-Type", "application/json");
                connection.setDoOutput(true);
                connection.setFixedLengthStreamingMode(bytes.length);
                try (OutputStream stream = connection.getOutputStream()) {
                    stream.write(bytes);
                }
            }
            int status = connection.getResponseCode();
            if (status != 200) {
                String code = "request_failed";
                try (InputStream stream = connection.getErrorStream()) {
                    if (stream != null) {
                        code = readObject(stream).optString("error", code);
                    }
                } catch (IOException | JSONException ignored) {
                    // HTTP status is authoritative even if a proxy returns a non-JSON error.
                }
                throw new Failure(status, code);
            }
            try (InputStream stream = connection.getInputStream()) {
                JSONObject reply=arrayReply?new JSONObject().put("items",new JSONArray(readText(stream))):readObject(stream);
                return new Reply(reply, receivedCookie(connection.getHeaderFields()));
            }
        } finally {
            connection.disconnect();
        }
    }

    private static String receivedCookie(Map<String, List<String>> headers) {
        for (Map.Entry<String, List<String>> header : headers.entrySet()) {
            if (!"Set-Cookie".equalsIgnoreCase(header.getKey())) {
                continue;
            }
            for (String value : header.getValue()) {
                String[] parts = value.split(";", 2);
                if (parts[0].startsWith("madar=")) {
                    String candidate = parts[0].substring(6);
                    if (isToken(candidate)) {
                        return candidate;
                    }
                }
            }
        }
        return null;
    }

    private static JSONObject readObject(InputStream stream) throws IOException, JSONException {
        return new JSONObject(readText(stream));
    }
    private static String readText(InputStream stream) throws IOException {
        ByteArrayOutputStream body = new ByteArrayOutputStream();
        byte[] buffer = new byte[4096];
        for (int size = stream.read(buffer); size != -1; size = stream.read(buffer)) {
            if (body.size() + size > RESPONSE_LIMIT) {
                throw new IOException("response_too_large");
            }
            body.write(buffer, 0, size);
        }
        return new String(body.toByteArray(), StandardCharsets.UTF_8);
    }
}


