package com.madar.field;

/** Presentation decisions only: no authentication, network or profile mutations. */
final class LoginExperience {
    private LoginExperience() {}
    static String origin(boolean tied, String profile, String configured) {
        if (tied) return clean(profile);
        return clean(configured).isEmpty() ? clean(profile) : clean(configured);
    }
    /** A build-time endpoint is only a first-connection fallback, never a session migration. */
    static String origin(boolean tied, String profile, String configured, String previewDefault) {
        String existing = origin(tied, profile, configured);
        if (tied || ready(existing)) return existing;
        return clean(previewDefault);
    }
    static String clean(String value) { return value == null ? "" : value.trim(); }
    static boolean ready(String origin) { return !clean(origin).isEmpty(); }
    static boolean mayConfigure(boolean tied) { return !tied; }
    static boolean isManagedPreview(String selected, String previewDefault) {
        return ready(previewDefault) && clean(previewDefault).equals(clean(selected));
    }
    /** Never migrate an existing work session. Switching another origin requires an explicit tap. */
    static boolean mayUseManagedPreview(boolean tied, String selected, String previewDefault) {
        return !tied && ready(previewDefault) && !isManagedPreview(selected, previewDefault);
    }
    static String missing(String email, String password) {
        if (clean(email).isEmpty()) return "أدخل البريد الإلكتروني.";
        if (password == null || password.isEmpty()) return "أدخل كلمة المرور.";
        return "";
    }
    static String connection(ConnectionState.Link link, boolean network) {
        switch (link) {
            case ONLINE: return "متصل بمدار";
            case OFFLINE: return network ? "تعذر الوصول إلى مدار. حاول مرة أخرى." : "أنت غير متصل بالإنترنت.";
            case AUTH_REQUIRED: return "سجّل الدخول للمتابعة.";
            case SYNC_ERROR: return "الاتصال بمدار يحتاج إلى مراجعة.";
            default: return "لم يتم التحقق من الاتصال بعد.";
        }
    }
    static String queue(ConnectionState.Queue state) {
        switch (state) {
            case CLEAR: return "تمت المزامنة";
            case PENDING: return "في انتظار المزامنة";
            case SYNCING: return "جارٍ المزامنة";
            case SYNC_ERROR: return "تحتاج المزامنة إلى مراجعة";
            default: return "لم يتم التحقق من المزامنة";
        }
    }
}
