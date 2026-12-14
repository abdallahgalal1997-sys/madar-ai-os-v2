package com.madar.field;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import androidx.annotation.NonNull;
import androidx.work.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.TimeUnit;

/** Scoped, network-constrained registration / delivery. No FCM dependency in default build. */
public final class NativePushWorker extends Worker {
    private static final String CHANNEL="madar-business-alerts";
    private static final String PREF="native_push_preferences";
    public NativePushWorker(@NonNull Context c,@NonNull WorkerParameters p){super(c,p);}
    static boolean optedIn(Context c){return c.getSharedPreferences(PREF,Context.MODE_PRIVATE).getBoolean("enabled",false);}
    static void setEnabled(Context c,boolean enabled){
        c.getSharedPreferences(PREF,Context.MODE_PRIVATE).edit().putBoolean("enabled",enabled).commit();
        if(enabled)register(c);else{
            enqueue(c,"madar-native-push-revoke",new Data.Builder().putString("action","revoke").build());
            clearAlerts(c);
        }
    }
    static void clearAlerts(Context c){
        NotificationManager nm=c.getSystemService(NotificationManager.class);
        if(nm!=null)for(android.service.notification.StatusBarNotification n:nm.getActiveNotifications())
            if(CHANNEL.equals(n.getNotification().getChannelId()))nm.cancel(n.getTag(),n.getId());
    }
    static void register(Context c){
        if(!NativePushBridge.available()||!optedIn(c))return;
        enqueue(c,"madar-native-push-register",new Data.Builder().putString("action","register").build());
    }
    static void receive(Context c,Map<String,String> data){
        if(!optedIn(c))return;
        try{
            NativePushEnvelope p=new NativePushEnvelope(data);
            Data input=new Data.Builder().putString("action","deliver").putString("company",p.company)
                .putString("device",p.device).putString("revision",Long.toString(p.revision)).putString("event_id",Long.toString(p.event)).build();
            enqueue(c,"madar-push-"+p.identity(),input);
        }catch(RuntimeException ignored){} // malformed provider message; never show
    }
    private static void enqueue(Context c,String name,Data input){
        Constraints constraints=new Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build();
        OneTimeWorkRequest request=new OneTimeWorkRequest.Builder(NativePushWorker.class).setInputData(input)
            .setConstraints(constraints).setBackoffCriteria(BackoffPolicy.EXPONENTIAL,30,TimeUnit.SECONDS).build();
        WorkManager.getInstance(c).enqueueUniqueWork(name,ExistingWorkPolicy.APPEND_OR_REPLACE,request);
    }
    static boolean permitted(Context c){
        NotificationManager nm=c.getSystemService(NotificationManager.class);
        return nm!=null&&nm.areNotificationsEnabled()&&(Build.VERSION.SDK_INT<33||c.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)==PackageManager.PERMISSION_GRANTED);
    }
    private static boolean same(JSONObject old,JSONObject current){
        return old.optString("origin").equals(current.optString("origin"))&&old.optString("account_id").equals(current.optString("account_id"))&&old.optString("cookie").equals(current.optString("cookie"));
    }
    private static String install(Context c){
        SharedPreferences prefs=c.getSharedPreferences(PREF,Context.MODE_PRIVATE);
        synchronized(NativePushWorker.class){
            String id=prefs.getString("installation",null);
            if(id==null){id=UUID.randomUUID().toString();if(!prefs.edit().putString("installation",id).commit())throw new IllegalStateException("local_save_failed");}
            return id;
        }
    }
    private static String base(String company){return "/companies/"+company+"/mobile/native-push";}
    @NonNull @Override public Result doWork(){
        Context context=getApplicationContext();FieldState state=new FieldState(context);
        try{
            JSONObject auth=state.read();String cookie=auth.optString("cookie"),account=auth.optString("account_id");
            if(account.isEmpty()||!FieldApi.isToken(cookie))return Result.success();
            FieldApi api=new FieldApi(auth.getString("origin"));
            String action=getInputData().getString("action");
            if("register".equals(action)||"revoke".equals(action)){
                boolean revoke="revoke".equals(action);
                if(!revoke&&(!NativePushBridge.available()||!optedIn(context)||!permitted(context)))return Result.success();
                JSONObject me=api.request("/me",null,cookie,null).body;
                if(!account.equals(me.optString("account_id")))return Result.success();
                JSONArray companies=me.getJSONArray("companies");
                String token=revoke?null:NativePushBridge.token();
                for(int i=0;i<companies.length()&&!isStopped();i++){
                    if(!same(auth,state.read())||(!revoke&&!optedIn(context)))return Result.success();
                    String company=BusinessIntent.canonical(companies.getJSONObject(i).getString("id")).toString();
                    try{
                        if(revoke){
                            JSONArray devices=api.request(base(company),null,cookie,null).body.getJSONArray("devices");
                            // Only revoke this installation's registration (server status exposes its ID).
                            for(int j=0;j<devices.length();j++){
                                JSONObject d=devices.getJSONObject(j);
                                if(install(context).equals(d.optString("installation")))
                                    api.request(base(company)+"/revoke",new JSONObject().put("device",d.getString("device")),cookie,null);
                            }
                        }else{
                            api.request(base(company)+"/register",new JSONObject().put("installation",install(context)).put("token",token),cookie,null);
                        }
                    }catch(FieldApi.Failure e){
                        if(e.status==401){state.clearAuthentication(cookie);return Result.success();}
                        if(e.retryable())return Result.retry();
                        // Restricted companies do not block the other memberships.
                    }
                }
                return Result.success();
            }
            if(!"deliver".equals(action)||!optedIn(context)||!permitted(context))return Result.success();
            Map<String,String> map=new HashMap<>();
            for(String k:new String[]{"company","device","revision","event_id"})map.put(k,getInputData().getString(k));
            NativePushEnvelope payload=new NativePushEnvelope(map);
            JSONObject status=api.request(base(payload.company),null,cookie,null).body;
            boolean bound=false;JSONArray devices=status.getJSONArray("devices");
            for(int i=0;i<devices.length();i++){
                JSONObject d=devices.getJSONObject(i);
                if(payload.device.equals(d.optString("device"))&&payload.revision==d.optLong("revision")&&install(context).equals(d.optString("installation")))bound=true;
            }
            if(!bound)return Result.success();
            String delivery=null;JSONArray records=status.getJSONArray("deliveries");
            for(int i=0;i<records.length();i++){
                JSONObject r=records.getJSONObject(i);
                if(payload.device.equals(r.optString("device"))&&payload.revision==r.optLong("revision")&&payload.event==r.optLong("event_id"))delivery=r.optString("status");
            }
            if("acknowledged".equals(delivery))return Result.success();
            if(delivery==null||"pending".equals(delivery))return getRunAttemptCount()<5?Result.retry():Result.success();
            if(!"accepted".equals(delivery))return Result.success();
            JSONObject event=api.request("/companies/"+payload.company+"/notifications/"+payload.event,null,cookie,null).body;
            if(event.optLong("id")!=payload.event||!event.optBoolean("active")||!event.isNull("read_at"))return Result.success();
            if(!same(auth,state.read())||!optedIn(context)||!permitted(context))return Result.success();
            NotificationManager manager=context.getSystemService(NotificationManager.class);
            NotificationChannel channel=new NotificationChannel(CHANNEL,"MADAR",NotificationManager.IMPORTANCE_DEFAULT);
            channel.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);manager.createNotificationChannel(channel);
            if(manager.getNotificationChannel(CHANNEL).getImportance()==NotificationManager.IMPORTANCE_NONE)return Result.success();
            String tag=payload.scopedIdentity(auth.getString("origin"),account);
            // Deterministic tag replaces the same event after process death, rather than piling alerts.
            Intent open=new Intent(context,NativeNoticeActivity.class).putExtra("company",payload.company).putExtra("event",payload.event)
                .setData(android.net.Uri.parse("madar-notice://event/"+payload.company+"/"+payload.event+"/"+payload.device+"/"+payload.revision));
            PendingIntent click=PendingIntent.getActivity(context,tag.hashCode(),open,PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE);
            Notification notice=new Notification.Builder(context,CHANNEL).setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("MADAR").setContentText("لديك إشعار جديد في مدار").setVisibility(Notification.VISIBILITY_PRIVATE)
                .setAutoCancel(true).setContentIntent(click).setOnlyAlertOnce(true).build();
            manager.notify(tag,1,notice);
            // Device reports notification posted, not user read. If ACK is lost, same OS tag is reused.
            api.request(base(payload.company)+"/ack",new JSONObject().put("device",payload.device).put("revision",payload.revision).put("event_id",payload.event),cookie,null);
            return Result.success();
        }catch(FieldApi.Failure error){
            return error.retryable()?Result.retry():Result.success();
        }catch(Exception error){return getRunAttemptCount()<5?Result.retry():Result.success();}
    }
}
