package com.madar.field;

import android.content.Context;
import androidx.annotation.NonNull;
import androidx.work.*;
import org.json.JSONObject;
import java.util.concurrent.TimeUnit;
import java.io.IOException;

/** Network-constrained, at-least-once delivery using the immutable central command key. */
public final class BusinessSyncWorker extends Worker {
    private static final String NAME="madar-business-sync";
    private static final java.util.concurrent.atomic.AtomicBoolean RUNNING=new java.util.concurrent.atomic.AtomicBoolean();
    public BusinessSyncWorker(@NonNull Context c,@NonNull WorkerParameters p){super(c,p);}
    static void enqueue(Context c){
        Constraints network=new Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build();
        OneTimeWorkRequest request=new OneTimeWorkRequest.Builder(BusinessSyncWorker.class).setConstraints(network)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL,30,TimeUnit.SECONDS).build();
        WorkManager.getInstance(c).enqueueUniqueWork(NAME,ExistingWorkPolicy.APPEND_OR_REPLACE,request);
        PeriodicWorkRequest recovery=new PeriodicWorkRequest.Builder(BusinessSyncWorker.class,15,TimeUnit.MINUTES).setConstraints(network).build();
        WorkManager.getInstance(c).enqueueUniquePeriodicWork(NAME+"-recovery",ExistingPeriodicWorkPolicy.KEEP,recovery);
    }
    @NonNull @Override public Result doWork(){
        if(!RUNNING.compareAndSet(false,true))return Result.retry();
        FieldState state=new FieldState(getApplicationContext());
        try(BusinessQueue queue=new BusinessQueue(getApplicationContext())){
            JSONObject auth=state.read();
            String server=auth.optString("origin"),account=auth.optString("account_id"),cookie=auth.optString("cookie");
            if(account.isEmpty()||!FieldApi.isToken(cookie))return Result.success();
            FieldApi api=new FieldApi(server);
            for(int n=0;n<20&&!isStopped();n++){
                JSONObject current=state.read();
                if(!server.equals(current.optString("origin"))||!account.equals(current.optString("account_id"))||!cookie.equals(current.optString("cookie")))return Result.success();
                BusinessQueue.Entry e=queue.next(server,account);
                if(e==null||"REVIEW".equals(e.state))return Result.success();
                queue.attempted(e.intent);
                try {
                    JSONObject ack=api.request("/companies/"+e.intent.company+"/mobile/business-command",e.envelope,cookie,null,e.intent.operation.toString()).body;
                    if(!e.intent.accepts(ack.optString("status"),ack.optString("operation_id"),ack.optString("account_id"),ack.optString("company"),ack.optString("kind"),ack.optString("result_id"))){
                        queue.review(e.intent,"invalid_ack");return Result.success();
                    }
                    queue.acknowledge(e.intent,ack.getString("result_id"));
                }catch(FieldApi.Failure err){
                    String disposition=BusinessIntent.disposition(err.status);
                    if("AUTH".equals(disposition)){state.clearAuthentication(cookie);return Result.success();}
                    if("PENDING".equals(disposition))return Result.retry();
                    queue.review(e.intent,"HTTP "+err.status+" "+err.code);return Result.success();
                }catch(IOException err){return Result.retry();}
                catch(org.json.JSONException err){queue.review(e.intent,"invalid_ack");return Result.success();}
            }
            return Result.retry();
        }catch(Exception err){return Result.retry();}finally{RUNNING.set(false);}
    }
}
