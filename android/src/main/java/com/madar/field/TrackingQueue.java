package com.madar.field;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

import java.io.IOException;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;

/** Private SQLite queue. Plaintext event payloads only exist in memory. */
final class TrackingQueue extends SQLiteOpenHelper {
    private static final String STORE = "AndroidKeyStore";
    private static final String KEY_ALIAS = "madar.field.queue.v1";

    TrackingQueue(Context context) {
        super(context, "madar-field-queue.db", null, 3);
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE pending (sequence INTEGER PRIMARY KEY, company TEXT NOT NULL, "
                + "device TEXT NOT NULL, session TEXT NOT NULL, event TEXT NOT NULL, payload BLOB NOT NULL, "
                + "UNIQUE(company,device,session,event))");
        db.execSQL("CREATE INDEX pending_scope_order ON pending(company,device,session,sequence)");
        createCaptureLedger(db);
        createVisitPoint(db);
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldVersion, int newVersion) {
        if(oldVersion==1){createCaptureLedger(db);oldVersion=2;}
        if(oldVersion==2 && newVersion==3){createVisitPoint(db);return;}
        throw new IllegalStateException("Missing offline queue migration");
    }

    private static void createCaptureLedger(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE capture_ledger (company TEXT NOT NULL, device TEXT NOT NULL, "
                + "session TEXT NOT NULL, captured INTEGER NOT NULL, PRIMARY KEY(company,device,session))");
    }

    private static void createVisitPoint(SQLiteDatabase db){
        db.execSQL("CREATE TABLE visit_point(company TEXT NOT NULL,device TEXT NOT NULL,session TEXT NOT NULL,event TEXT NOT NULL,captured INTEGER NOT NULL,elapsed INTEGER NOT NULL,PRIMARY KEY(company,device,session))");
    }
    static final class VisitPoint {
        final String event;final long captured,elapsed;
        VisitPoint(String e,long c,long l){event=e;captured=c;elapsed=l;}
    }
    VisitPoint recentVisitPoint(Scope scope,long nowElapsed){
        try(Cursor c=getReadableDatabase().query("visit_point",new String[]{"event","captured","elapsed"},Scope.WHERE,scope.args(),null,null,null)){
            if(!c.moveToFirst())return null;
            long age=nowElapsed-c.getLong(2);
            if(age<0||age>120000)return null;
            return new VisitPoint(c.getString(0),c.getLong(1),c.getLong(2));
        }
    }

    synchronized void insert(Scope scope, UUID event, long captured, long elapsed, boolean usablePoint, byte[] payload) throws GeneralSecurityException, IOException {
        ContentValues values = new ContentValues();
        values.put("company", scope.company.toString());
        values.put("device", scope.device.toString());
        values.put("session", scope.session.toString());
        values.put("event", event.toString());
        values.put("payload", cipher().seal(scope.company, scope.device, scope.session, event, payload));
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            db.insertOrThrow("pending", null, values);
            db.execSQL("INSERT OR IGNORE INTO capture_ledger VALUES (?,?,?,?)",
                    new Object[]{scope.company.toString(), scope.device.toString(), scope.session.toString(), captured});
            db.execSQL("UPDATE capture_ledger SET captured=MAX(captured,?) WHERE " + Scope.WHERE,
                    new Object[]{captured, scope.company.toString(), scope.device.toString(), scope.session.toString()});
            db.delete("visit_point",Scope.WHERE,scope.args());
            if(usablePoint){
                ContentValues proof=new ContentValues();
                proof.put("company",scope.company.toString());proof.put("device",scope.device.toString());proof.put("session",scope.session.toString());
                proof.put("event",event.toString());proof.put("captured",captured);proof.put("elapsed",elapsed);
                db.insertOrThrow("visit_point",null,proof);
            }
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
    }

    synchronized List<Entry> pending(Scope scope) throws GeneralSecurityException, IOException {
        List<Entry> entries = new ArrayList<>();
        try (Cursor cursor = getReadableDatabase().query(
                "pending", new String[]{"event", "payload"}, Scope.WHERE, scope.args(), null, null, "sequence", "50")) {
            QueueCipher cipher = cipher();
            while (cursor.moveToNext()) {
                UUID event = UUID.fromString(cursor.getString(0));
                byte[] payload = cipher.open(scope.company, scope.device, scope.session, event, cursor.getBlob(1));
                entries.add(new Entry(event, payload));
            }
        }
        return entries;
    }

    /** Only call after validating the server acknowledgements against the submitted batch. */
    synchronized void acknowledge(Scope scope, Set<UUID> events) {
        SQLiteDatabase db = getWritableDatabase();
        db.beginTransaction();
        try {
            String[] args = {scope.company.toString(), scope.device.toString(), scope.session.toString(), ""};
            for (UUID event : events) {
                args[3] = event.toString();
                db.delete("pending", Scope.WHERE + " AND event=?", args);
            }
            db.setTransactionSuccessful();
        } finally {
            db.endTransaction();
        }
    }

    long pendingCount(Scope scope) {
        return android.database.DatabaseUtils.queryNumEntries(getReadableDatabase(), "pending", Scope.WHERE, scope.args());
    }

    boolean hasPending(Scope scope) {
        try (Cursor cursor = getReadableDatabase().query("pending", new String[]{"sequence"},
                Scope.WHERE, scope.args(), null, null, null, "1")) {
            return cursor.moveToFirst();
        }
    }

    long lastCapture(Scope scope) {
        try (Cursor cursor = getReadableDatabase().query(
                "capture_ledger", new String[]{"captured"}, Scope.WHERE, scope.args(), null, null, null)) {
            return cursor.moveToFirst() ? cursor.getLong(0) : -1;
        }
    }

    void clearLedger(Scope scope) {
        getWritableDatabase().delete("capture_ledger", Scope.WHERE, scope.args());
        getWritableDatabase().delete("visit_point", Scope.WHERE, scope.args());
    }

    static synchronized QueueCipher cipher() throws GeneralSecurityException, IOException {
        KeyStore keys = KeyStore.getInstance(STORE);
        keys.load(null);
        SecretKey key = (SecretKey) keys.getKey(KEY_ALIAS, null);
        if (key == null) {
            KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, STORE);
            generator.init(new KeyGenParameterSpec.Builder(KEY_ALIAS,
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setKeySize(256)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                    .build());
            key = generator.generateKey();
        }
        return new QueueCipher(key);
    }

    static final class Scope {
        static final String WHERE = "company=? AND device=? AND session=?";
        final UUID company;
        final UUID device;
        final UUID session;

        Scope(UUID company, UUID device, UUID session) {
            this.company = company;
            this.device = device;
            this.session = session;
        }

        String[] args() {
            return new String[]{company.toString(), device.toString(), session.toString()};
        }
    }

    static final class Entry {
        final UUID id;
        final byte[] payload;

        Entry(UUID id, byte[] payload) {
            this.id = id;
            this.payload = payload;
        }
    }
}
