package com.madar.field;

/** Default credential-free build has no FCM SDK or provider registration. */
final class NativePushBridge {
    static boolean available(){return false;}
    static String token() {throw new IllegalStateException("FCM configuration unavailable");}
}
