"""Native push lifecycle and provider-independent delivery in isolated staging.
No real provider is started here. Accepted by transport is NOT device delivery.
"""
import base64
import logging
import os
import re
from contextlib import closing
from datetime import datetime,timezone
from time import time
from uuid import UUID

from madar import core, master_access, notifications, procurement_storage as st
from madar import postgres_storage as pg, postgres_transactions as tx, postgres_write

MAX_ATTEMPTS=5
BATCH=50
TOKEN_PATTERN=re.compile(r'[A-Za-z0-9_:\-.]{20,4096}\Z')


def _scope(dsn,schema):
    from tools.run_staging_acceptance import preflight
    preflight();tx._test_scope(dsn,schema)
    if not schema.startswith('madar_pilot_c14_'):
        raise ValueError('Native push requires isolated C14 staging.')


def _cipher():
    # The key is an external secret, never committed or exported with a backup.
    raw=os.environ.get('MADAR_NATIVE_PUSH_KEY','')
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}',raw):raise ValueError()
        key=base64.urlsafe_b64decode(raw+'=')
        if len(key)!=32:raise ValueError()
        return AESGCM(key)
    except (ImportError,ValueError,TypeError):
        raise core.Problem(503,'native_push_key_unavailable') from None


def _uuid(value):
    try:
        if not isinstance(value,str) or str(UUID(value))!=value:raise ValueError()
    except (ValueError,TypeError,AttributeError):
        raise core.Problem(400,'invalid_native_push_device') from None
    return value


def _require(db):
    if not pg.native_push_available(db):raise core.Problem(503,'native_push_unavailable')


def _lock(db):
    db.execute('LOCK TABLE native_push_devices,native_push_tokens,native_push_deliveries IN SHARE ROW EXCLUSIVE MODE')


def _access(db,company,actor):
    role=postgres_write._require_member(db,company,actor,'owner','accountant','rep')
    if tx.effective_access(db,company,actor,role)['read'] is not None:
        raise core.Problem(403,'profile_read_denied')
    return role


def _aad(company,device,actor,revision):
    return ('MADAR-native-push-v1:'+company+':'+device+':'+actor+':'+str(revision)).encode()


def _cancel(db,company,device,revision):
    db.execute("UPDATE native_push_deliveries SET status='cancelled' WHERE company=%s AND device=%s AND revision=%s AND status='pending'",
               (company,device,revision))


def _revoke(db,company,device,revision):
    _cancel(db,company,device,revision)
    db.execute('UPDATE native_push_devices SET revoked_at=COALESCE(revoked_at,CURRENT_TIMESTAMP) WHERE company=%s AND id=%s',(company,device))
    db.execute('DELETE FROM native_push_tokens WHERE company=%s AND device=%s',(company,device))


def register(db,company,actor,session,data):
    _require(db);_access(db,company,actor)
    if not isinstance(data,dict) or set(data)!={'installation','token'}:
        raise core.Problem(400,'invalid_native_push_registration')
    install=_uuid(data['installation']);token=data['token']
    if not isinstance(token,str) or not TOKEN_PATTERN.fullmatch(token):
        raise core.Problem(400,'invalid_native_push_token')
    cipher=_cipher();digest=core.digest(token)
    # No account can replace another account's registered token.
    _lock(db)
    existing=pg.one(db,'''SELECT d.id,d.revision,d.revoked_at,t.token_hash,t.session_hash
              FROM native_push_devices d LEFT JOIN native_push_tokens t ON t.company=d.company AND t.device=d.id
              WHERE d.company=%s AND d.user_id=%s AND d.installation=%s''',company,actor,install)
    if pg.one(db,'''SELECT 1 FROM native_push_tokens t JOIN native_push_devices d ON d.company=t.company AND d.id=t.device
        WHERE token_hash=%s AND (d.user_id<>%s OR d.installation<>%s) LIMIT 1''',digest,actor,install):
        raise core.Problem(409,'native_push_token_conflict')
    if existing and existing['token_hash']==digest and existing['session_hash']==session and existing['revoked_at'] is None:
        return {'device':existing['id'],'revision':existing['revision'],'status':'registered'}
    high=pg.one(db,'SELECT COALESCE(MAX(id),0) AS n FROM audit WHERE company=%s',company)['n']
    if existing:
        device=existing['id'];revision=existing['revision']+1
        _cancel(db,company,device,existing['revision'])
        db.execute('UPDATE native_push_devices SET revision=%s,starts_after=%s,revoked_at=NULL WHERE company=%s AND id=%s',(revision,high,company,device))
    else:
        device=core.identifier();revision=1
        db.execute('INSERT INTO native_push_devices(company,id,user_id,installation,revision,starts_after) VALUES (%s,%s,%s,%s,%s,%s)',(company,device,actor,install,revision,high))
    nonce=os.urandom(12);sealed=nonce+cipher.encrypt(nonce,token.encode(),_aad(company,device,actor,revision))
    db.execute('''INSERT INTO native_push_tokens(company,device,session_hash,token_hash,token_cipher)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT(company,device) DO UPDATE SET session_hash=EXCLUDED.session_hash,
        token_hash=EXCLUDED.token_hash,token_cipher=EXCLUDED.token_cipher''',(company,device,session,digest,sealed))
    core.audit(db,company,actor,'native_push.registered',device,backend=pg)
    return {'device':device,'revision':revision,'status':'registered'}


def _owned(db,company,actor,session,device):
    row=pg.one(db,'''SELECT d.id,d.revision,d.revoked_at,t.session_hash FROM native_push_devices d
        LEFT JOIN native_push_tokens t ON t.company=d.company AND t.device=d.id
        WHERE d.company=%s AND d.id=%s AND d.user_id=%s''',company,_uuid(device),actor)
    if row is None or row['session_hash']!=session or row['revoked_at'] is not None:
        raise core.Problem(404,'native_push_device_not_found')
    return row


def revoke(db,company,actor,session,data):
    _require(db)
    if set(data)!={'device'}:raise core.Problem(400,'invalid_native_push_device')
    _lock(db);row=_owned(db,company,actor,session,data['device'])
    _revoke(db,company,row['id'],row['revision'])
    core.audit(db,company,actor,'native_push.revoked',row['id'],backend=pg)
    return {'status':'revoked'}


def acknowledge(db,company,actor,session,data):
    _require(db);role=_access(db,company,actor)
    if set(data)!={'device','revision','event_id'} or type(data['revision']) is not int or type(data['event_id']) is not int:
        raise core.Problem(400,'invalid_native_push_ack')
    _lock(db);row=_owned(db,company,actor,session,data['device'])
    if row['revision']!=data['revision']:raise core.Problem(409,'native_push_revision_changed')
    notifications.event(db,company,{'id':actor},role,data['event_id'],postgres=True)
    result=db.execute("""UPDATE native_push_deliveries SET status='acknowledged',
        acknowledged_at=COALESCE(acknowledged_at,CURRENT_TIMESTAMP)
        WHERE company=%s AND device=%s AND revision=%s AND event_id=%s
        AND status IN ('accepted','acknowledged')""",(company,row['id'],row['revision'],data['event_id']))
    if result.rowcount!=1:raise core.Problem(409,'native_push_not_accepted')
    return {'status':'acknowledged'}


def status(db,company,actor,session):
    _require(db);_access(db,company,actor)
    return {'devices':pg.rows(db,'''SELECT d.id AS device,d.installation,d.revision,d.created::text AS created FROM native_push_devices d
        JOIN native_push_tokens t ON t.company=d.company AND t.device=d.id
        WHERE d.company=%s AND d.user_id=%s AND d.revoked_at IS NULL AND t.session_hash=%s ORDER BY d.created''',company,actor,session),
        'deliveries':pg.rows(db,'''SELECT l.device,l.revision,l.event_id,l.status,l.attempts,l.accepted_at::text AS accepted_at,l.acknowledged_at::text AS acknowledged_at
        FROM native_push_deliveries l JOIN native_push_devices d ON d.company=l.company AND d.id=l.device
        WHERE d.company=%s AND d.user_id=%s ORDER BY l.event_id DESC LIMIT 50''',company,actor),
        'delivery_runtime':'staging_transport_required'}


def _eligible(db,row,now):
    session=pg.one(db,'SELECT user_id FROM sessions WHERE token_hash=%s AND expires>%s',row['session_hash'],now)
    if session is None or session['user_id']!=row['user_id']:return None
    try:return _access(db,row['company'],row['user_id'])
    except core.Problem:return None


def collect_due(dsn,schema,send,*,clock=time,stop=None):
    """Execute a bounded isolated pass. send is deliberately injected.
    Returns counts; never calls a default provider or reports a device shown.
    Holding the session lock during send prevents post-revocation sends.
    """
    _scope(dsn,schema)
    if not callable(send):raise ValueError('Explicit isolated transport required')
    cipher=_cipher();totals={'accepted':0,'retried':0,'failed':0,'cancelled':0}
    with closing(pg.connect(dsn,schema)) as db,pg.read(db):
        _require(db)
        rows=pg.rows(db,'''SELECT d.company,d.id,t.session_hash FROM native_push_devices d
            JOIN native_push_tokens t ON t.company=d.company AND t.device=d.id
            WHERE d.revoked_at IS NULL ORDER BY d.created,d.id''')
    for candidate in rows:
        if stop is not None and stop.is_set():break
        with closing(pg.connect(dsn,schema)) as db,pg.write(db):
            pg.lock_session(db,candidate['session_hash'],shared=True)
            tx._lock_runtime(db,schema);_lock(db)
            row=pg.one(db,'''SELECT d.*,t.session_hash,t.token_cipher FROM native_push_devices d
                JOIN native_push_tokens t ON t.company=d.company AND t.device=d.id
                WHERE d.company=%s AND d.id=%s AND d.revoked_at IS NULL AND t.session_hash=%s''',
                candidate['company'],candidate['id'],candidate['session_hash'])
            if not row:continue
            company,device,actor,rev=(row[k] for k in ('company','id','user_id','revision'))
            now=int(clock());role=_eligible(db,row,now)
            if role is None:
                _revoke(db,company,device,rev);totals['cancelled']+=1;continue
            sealed=bytes(row['token_cipher'])
            try:token=cipher.decrypt(sealed[:12],sealed[12:],_aad(company,device,actor,rev)).decode()
            except Exception:
                _revoke(db,company,device,rev);totals['failed']+=1;continue
            params={'company':company,'user':actor,'role':role,'device':device,'revision':rev,'after':row['starts_after'],'limit':BATCH}
            visible=st.rows(db,notifications.inbox_sql(True)+'''SELECT id FROM visible v WHERE active AND read_at IS NULL AND id>:after
              AND NOT EXISTS(SELECT 1 FROM native_push_deliveries l WHERE l.company=:company AND l.device=:device
                AND l.revision=:revision AND l.event_id=v.id) ORDER BY id LIMIT :limit''',params,postgres=True)
            for event in visible:
                db.execute("""INSERT INTO native_push_deliveries(company,device,revision,event_id,status,retry_at)
                  VALUES (%s,%s,%s,%s,'pending',%s) ON CONFLICT DO NOTHING""",(company,device,rev,event['id'],now))
            due=pg.rows(db,"SELECT event_id,attempts FROM native_push_deliveries WHERE company=%s AND device=%s AND revision=%s AND status='pending' AND retry_at<=%s ORDER BY event_id LIMIT %s",company,device,rev,now,BATCH)
            for task in due:
                if stop is not None and stop.is_set():break
                event_id=task['event_id'];args=(company,device,rev,event_id)
                try:current=notifications.event(db,company,{'id':actor},role,event_id,postgres=True)
                except core.Problem:current=None
                if not current or not current['active'] or current['read_at'] is not None or _eligible(db,row,int(clock())) is None:
                    db.execute("UPDATE native_push_deliveries SET status='cancelled' WHERE company=%s AND device=%s AND revision=%s AND event_id=%s",args)
                    totals['cancelled']+=1;continue
                attempts=task['attempts']+1
                # Data-only, opaque IDs, no customer, order, account or amounts in the alert.
                payload={'company':company,'device':device,'revision':str(rev),'event_id':str(event_id)}
                try:result=send(token,payload)
                except Exception:result={'status':'retry'}
                outcome=result.get('status') if isinstance(result,dict) else 'retry'
                provider=result.get('id') if isinstance(result,dict) else None
                if outcome=='accepted' and isinstance(provider,str) and re.fullmatch(r'[A-Za-z0-9_:/.-]{1,200}',provider):
                    db.execute("""UPDATE native_push_deliveries SET status='accepted',attempts=%s,provider_id=%s,
                        accepted_at=CURRENT_TIMESTAMP WHERE company=%s AND device=%s AND revision=%s AND event_id=%s""",(attempts,provider,*args))
                    totals['accepted']+=1
                elif outcome in ('invalid_token','permanent') or attempts>=MAX_ATTEMPTS:
                    db.execute("UPDATE native_push_deliveries SET status='failed',attempts=%s WHERE company=%s AND device=%s AND revision=%s AND event_id=%s",(attempts,*args));totals['failed']+=1
                    if outcome=='invalid_token':_revoke(db,company,device,rev);break
                else:
                    retry_after=result.get('retry_after',0) if isinstance(result,dict) else 0
                    if type(retry_after) is not int or not 0<=retry_after<=3600:retry_after=0
                    db.execute("UPDATE native_push_deliveries SET attempts=%s,retry_at=%s WHERE company=%s AND device=%s AND revision=%s AND event_id=%s",(attempts,now+max(retry_after,min(3600,30*2**(attempts-1))),*args));totals['retried']+=1
    return totals


def configured_transport(dsn,schema):
    """Fail closed before binding a pilot listener; disabled unless explicitly selected."""
    if os.environ.get('MADAR_STAGING_NATIVE_FCM_PILOT')!='yes':
        return None
    _scope(dsn,schema)
    _cipher()
    with closing(pg.connect(dsn,schema)) as db,pg.read(db):
        _require(db)
    from madar.fcm_transport import FCMTransport
    return FCMTransport.from_environment()


def run(dsn,schema,send,stop,*,interval=5):
    """Opt-in isolated worker. No provider configuration is inferred here."""
    _scope(dsn,schema)
    if not callable(send):raise ValueError('Explicit isolated transport required')
    while not stop.is_set():
        try:
            collect_due(dsn,schema,send,stop=stop)
        except (core.Problem,pg.DatabaseError,RuntimeError):
            # No exception details, URLs, payloads or tokens in worker logs.
            logging.getLogger(__name__).warning('Native push staging pass failed')
        stop.wait(interval)
