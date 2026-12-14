package com.madar.field;

import com.google.firebase.messaging.FirebaseMessaging;
import com.google.android.gms.tasks.Tasks;
import java.util.concurrent.TimeUnit;

/** Compiled only when the matching Firebase project is explicitly configured. */
final class NativePushBridge {
    static boolean available(){return true;}
    static String token() throws Exception {
        return Tasks.await(FirebaseMessaging.getInstance().getToken(),20,TimeUnit.SECONDS);
    }
}
