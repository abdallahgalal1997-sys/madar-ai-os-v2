package com.madar.field;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Base64;
import java.io.IOException;
import java.util.UUID;

/** One encrypted, immutable pending command per server/account/company. No background writes. */
final class ReturnPendingStore {
    private static final Object LOCK=new Object();
    private final SharedPreferences prefs;
    ReturnPendingStore(Context context){prefs=context.getSharedPreferences("madar_return_pending_v1",Context.MODE_PRIVATE);}
    private ReturnCommand.Pending readLocked(ReturnCommand.Scope scope)throws Exception{
        String raw=prefs.getString(scope.slot(),null);if(raw==null)return null;
        byte[] clear=TrackingQueue.cipher().open(scope.company,scope.account,scope.origin,ReturnCommand.SLOT,Base64.decode(raw,Base64.NO_WRAP));
        return ReturnCommand.Pending.decode(scope,clear);
    }
    private void saveLocked(ReturnCommand.Pending pending)throws Exception{
        ReturnCommand.Scope scope=pending.command.scope;
        byte[] boxed=TrackingQueue.cipher().seal(scope.company,scope.account,scope.origin,ReturnCommand.SLOT,pending.encode());
        if(!prefs.edit().putString(scope.slot(),Base64.encodeToString(boxed,Base64.NO_WRAP)).commit())throw new IOException("return_store_write_failed");
    }
    ReturnCommand.Pending read(ReturnCommand.Scope scope)throws Exception{synchronized(LOCK){return readLocked(scope);}}
    void saveNew(ReturnCommand command)throws Exception{synchronized(LOCK){
        if(readLocked(command.scope)!=null)throw new IllegalStateException("return_pending_exists");
        saveLocked(new ReturnCommand.Pending(command,0));
    }}
    ReturnCommand.Pending beginAttempt(ReturnCommand.Scope scope,UUID key)throws Exception{synchronized(LOCK){
        ReturnCommand.Pending p=readLocked(scope);if(p==null||!p.command.key.equals(key))throw new IllegalStateException("return_pending_changed");
        p=p.nextAttempt();saveLocked(p);return p;
    }}
    void resolve(ReturnCommand.Scope scope,UUID key)throws Exception{synchronized(LOCK){
        ReturnCommand.Pending p=readLocked(scope);if(p==null||!p.command.key.equals(key))throw new IllegalStateException("return_pending_changed");
        if(!prefs.edit().remove(scope.slot()).commit())throw new IOException("return_store_write_failed");
    }}
}
