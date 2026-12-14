package com.madar.field;

import androidx.annotation.NonNull;
import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

/** No direct network or UI from provider callback; hand off to durable work. */
public final class MadarMessagingService extends FirebaseMessagingService {
    @Override public void onNewToken(@NonNull String token){NativePushWorker.register(this);}
    @Override public void onMessageReceived(@NonNull RemoteMessage message){NativePushWorker.receive(this,message.getData());}
    @Override public void onDeletedMessages(){NativePushWorker.register(this);}
}
