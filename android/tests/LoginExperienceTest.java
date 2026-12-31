package com.madar.field;

public final class LoginExperienceTest {
    private static void eq(Object actual, Object expected) {
        if (!expected.equals(actual)) throw new AssertionError(actual + " != " + expected);
    }
    public static void main(String[] args) {
        eq(LoginExperience.ready(LoginExperience.origin(false, "", "")), false);
        eq(LoginExperience.origin(false, "https://old.example", " https://new.example "), "https://new.example");
        eq(LoginExperience.origin(false, "https://old.example", ""), "https://old.example");
        eq(LoginExperience.origin(true, "https://old.example", "https://new.example"), "https://old.example");
        eq(LoginExperience.mayConfigure(true), false);
        eq(LoginExperience.mayConfigure(false), true);
        eq(LoginExperience.missing(" ", "x"), "أدخل البريد الإلكتروني.");
        eq(LoginExperience.missing("u@example.test", ""), "أدخل كلمة المرور.");
        eq(LoginExperience.missing("u@example.test", " "), "");
        eq(LoginExperience.connection(ConnectionState.Link.ONLINE, true), "متصل بمدار");
        eq(LoginExperience.connection(ConnectionState.Link.AUTH_REQUIRED, true), "سجّل الدخول للمتابعة.");
        eq(LoginExperience.connection(ConnectionState.Link.OFFLINE, false), "أنت غير متصل بالإنترنت.");
        eq(LoginExperience.connection(ConnectionState.Link.OFFLINE, true), "تعذر الوصول إلى مدار. حاول مرة أخرى.");
        eq(LoginExperience.queue(ConnectionState.Queue.CLEAR), "تمت المزامنة");
        eq(LoginExperience.queue(ConnectionState.Queue.PENDING), "في انتظار المزامنة");
        eq(LoginExperience.origin(false, "", "", "https://preview.example"), "https://preview.example");
        eq(LoginExperience.origin(false, "", "https://chosen.example", "https://preview.example"), "https://chosen.example");
        eq(LoginExperience.origin(false, "https://old.example", "", "https://preview.example"), "https://old.example");
        eq(LoginExperience.origin(true, "https://old.example", "https://chosen.example", "https://preview.example"), "https://old.example");
        eq(LoginExperience.origin(true, "", "", "https://preview.example"), "");
        eq(LoginExperience.origin(false, "", "", ""), "");
        eq(LoginExperience.isManagedPreview("https://preview.example", "https://preview.example"), true);
        eq(LoginExperience.isManagedPreview("https://other.example", "https://preview.example"), false);
        eq(LoginExperience.isManagedPreview("", ""), false);
        eq(LoginExperience.mayUseManagedPreview(false, "https://other.example", "https://preview.example"), true);
        eq(LoginExperience.mayUseManagedPreview(true, "https://other.example", "https://preview.example"), false);
        eq(LoginExperience.mayUseManagedPreview(false, "https://preview.example", "https://preview.example"), false);
        eq(LoginExperience.mayUseManagedPreview(false, "", ""), false);
        System.out.println("Login experience: 28 checks passed");
    }
}
