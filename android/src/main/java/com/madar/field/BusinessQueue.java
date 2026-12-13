package com.madar.field;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import org.json.JSONObject;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** Private durable business queue. Customer, amount, order and context payloads are encrypted. */
final class BusinessQueue extends SQLiteOpenHelper {
    private static final UUID SNAPSHOT=UUID.fromString("bfe4b3b5-2bb5-4b23-a1c8-f1fca896f63a");
    BusinessQueue(Context c){super(c,"madar-business-queue.db",null,1);}
    @Override public void onCreate(SQLiteDatabase db){
        db.execSQL("CREATE TABLE operations(sequence INTEGER PRIMARY KEY,origin TEXT NOT NULL,account TEXT NOT NULL,company TEXT NOT NULL,operation TEXT NOT NULL,kind TEXT NOT NULL,payload BLOB NOT NULL,state TEXT NOT NULL CHECK(state IN ('PENDING','REVIEW','ACKNOWLEDGED','CLOSED_LOCAL')),attempts INTEGER NOT NULL DEFAULT 0,reason TEXT NOT NULL DEFAULT '',result TEXT,UNIQUE(origin,account,company,operation))");
        db.execSQL("CREATE INDEX business_order ON operations(origin,account,sequence)");
        db.execSQL("CREATE TABLE snapshots(origin TEXT NOT NULL,account TEXT NOT NULL,company TEXT NOT NULL,payload BLOB NOT NULL,PRIMARY KEY(origin,account,company))");
    }
    @Override public void onUpgrade(SQLiteDatabase db,int old,int next){throw new IllegalStateException("missing_business_migration");}
    static String origin(String server){return UUID.nameUUIDFromBytes(("MADAR-business-origin-v1:"+server).getBytes(StandardCharsets.UTF_8)).toString();}
    private static String[] scope(String server,String account){return new String[]{origin(server),BusinessIntent.canonical(account).toString()};}
    private static String[] companyScope(String server,String account,String company){return new String[]{origin(server),BusinessIntent.canonical(account).toString(),BusinessIntent.canonical(company).toString()};}
    void cache(String server,String account,JSONObject data)throws Exception{
        if (!account.equals(data.getString("account_id"))) throw new IllegalStateException("business_account_mismatch");
        UUID company=BusinessIntent.canonical(data.getString("company"));
        ContentValues v=new ContentValues();
        v.put("origin",origin(server));v.put("account",account);v.put("company",company.toString());
        v.put("payload",TrackingQueue.cipher().seal(company,BusinessIntent.canonical(account),UUID.fromString(origin(server)),SNAPSHOT,data.toString().getBytes(StandardCharsets.UTF_8)));
        getWritableDatabase().insertWithOnConflict("snapshots",null,v,SQLiteDatabase.CONFLICT_REPLACE);
    }
    void clearCache(String server,String account){getWritableDatabase().delete("snapshots","origin=? AND account=?",scope(server,account));}
    List<JSONObject> snapshots(String server,String account)throws Exception{
        List<JSONObject> values=new ArrayList<>();
        try(Cursor c=getReadableDatabase().query("snapshots",new String[]{"company","payload"},"origin=? AND account=?",scope(server,account),null,null,"company")){
            while(c.moveToNext()){
                byte[] plain=TrackingQueue.cipher().open(UUID.fromString(c.getString(0)),UUID.fromString(account),UUID.fromString(origin(server)),SNAPSHOT,c.getBlob(1));
                values.add(new JSONObject(new String(plain,StandardCharsets.UTF_8)));
            }
        }
        return values;
    }
    void enqueue(BusinessIntent intent,JSONObject envelope)throws Exception{
        if (!intent.operation.toString().equals(envelope.getString("operation_id"))||!intent.account.toString().equals(envelope.getString("account_id"))||!intent.kind.equals(envelope.getString("kind")))
            throw new IllegalArgumentException("business_envelope_mismatch");
        byte[] bytes=envelope.toString().getBytes(StandardCharsets.UTF_8);
        if(bytes.length>FieldApi.MAX_BATCH_BYTES) throw new IllegalArgumentException("request_too_large");
        ContentValues v=new ContentValues();
        v.put("origin",intent.origin.toString());v.put("account",intent.account.toString());v.put("company",intent.company.toString());v.put("operation",intent.operation.toString());v.put("kind",intent.kind);
        v.put("payload",TrackingQueue.cipher().seal(intent.company,intent.account,intent.origin,intent.operation,bytes));v.put("state","PENDING");
        getWritableDatabase().insertOrThrow("operations",null,v);
    }
    static final class Entry{
        final BusinessIntent intent;final JSONObject envelope;final String state;final int attempts;
        Entry(BusinessIntent i,JSONObject e,String s,int a){intent=i;envelope=e;state=s;attempts=a;}
    }
    Entry next(String server,String account)throws Exception{
        // Stop at REVIEW, never leapfrog a disputed earlier operation.
        try(Cursor c=getReadableDatabase().query("operations",new String[]{"company","operation","kind","payload","state","attempts"},"origin=? AND account=? AND state IN ('PENDING','REVIEW')",scope(server,account),null,null,"sequence","1")){
            if(!c.moveToFirst())return null;
            BusinessIntent i=new BusinessIntent(server,account,c.getString(0),c.getString(1),c.getString(2));
            try {
                byte[] plain=TrackingQueue.cipher().open(i.company,i.account,i.origin,i.operation,c.getBlob(3));
                return new Entry(i,new JSONObject(new String(plain,StandardCharsets.UTF_8)),c.getString(4),c.getInt(5));
            } catch (java.security.GeneralSecurityException | org.json.JSONException damaged) {
                review(i,"unreadable_local_payload");
                return new Entry(i,null,"REVIEW",c.getInt(5));
            }
        }
    }
    private static String[] args(BusinessIntent i){return new String[]{i.origin.toString(),i.account.toString(),i.company.toString(),i.operation.toString()};}
    private static final String WHERE="origin=? AND account=? AND company=? AND operation=?";
    void attempted(BusinessIntent i){getWritableDatabase().execSQL("UPDATE operations SET attempts=attempts+1 WHERE "+WHERE+" AND state='PENDING'",args(i));}
    void review(BusinessIntent i,String reason){ContentValues v=new ContentValues();v.put("state","REVIEW");v.put("reason",reason);getWritableDatabase().update("operations",v,WHERE+" AND state='PENDING'",args(i));}
    void acknowledge(BusinessIntent i,String result){ContentValues v=new ContentValues();v.put("state","ACKNOWLEDGED");v.put("result",result);getWritableDatabase().update("operations",v,WHERE+" AND state='PENDING'",args(i));}
    void retryReview(BusinessIntent i){ContentValues v=new ContentValues();v.put("state","PENDING");v.put("reason","");getWritableDatabase().update("operations",v,WHERE+" AND state='REVIEW'",args(i));}
    // Preserve the intent for audit; resolving locally is not a server-side cancellation.
    void closeReview(BusinessIntent i){ContentValues v=new ContentValues();v.put("state","CLOSED_LOCAL");v.put("reason","user_verified_central_record");getWritableDatabase().update("operations",v,WHERE+" AND state='REVIEW'",args(i));}
    List<String> summary(String server,String account){
        List<String> list=new ArrayList<>();
        try(Cursor c=getReadableDatabase().query("operations",new String[]{"kind","state","attempts","reason","operation","result"},"origin=? AND account=?",scope(server,account),null,null,"sequence DESC","100")){
            while(c.moveToNext()) list.add(c.getString(0)+" · "+c.getString(1)+" · "+c.getInt(2)+" · "+c.getString(3)+"\n"+c.getString(4)+(c.isNull(5)?"":" → "+c.getString(5)));
        }
        return list;
    }
}
