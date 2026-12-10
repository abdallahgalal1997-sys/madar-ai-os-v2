import argparse
import base64
import binascii
import json
import os
import re
import signal
from contextlib import closing
from pathlib import Path
from threading import Event
from time import monotonic, time

from madar import core, notifications, storage, master_access

TTL = 12 * 3600
MAX_ATTEMPTS = 5
HEARTBEAT_INTERVAL = 15
HEARTBEAT_TIMEOUT = 60
ENDPOINT = re.compile(r'https://fcm\.googleapis\.com/fcm/send/[A-Za-z0-9_:.-]{1,2048}\Z')


def b64(value):
    return base64.urlsafe_b64encode(value).decode().rstrip('=')


def decodes_to(value, size):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',value):
        return False
    try:
        return len(base64.urlsafe_b64decode(value + '='*(-len(value)%4))) == size
    except (ValueError,binascii.Error):
        return False


def trusted_endpoint(value):
    return isinstance(value,str) and ENDPOINT.fullmatch(value) is not None


def public_key():
    value = os.environ.get('MADAR_WEB_PUSH_PUBLIC_KEY','')
    return value if decodes_to(value,65) else ''


def worker_status(db, secure, *, now=None):
    key = public_key() if secure else ''
    if not key:
        return 'disabled'
    now = int(time()) if now is None else now
    worker = core.one(db, 'SELECT key_hash,checked_at FROM web_push_worker WHERE id=1')
    if worker is None:
        return 'worker_unavailable'
    key_hash, checked_at = worker
    if not now - HEARTBEAT_TIMEOUT < checked_at <= now or key_hash != core.digest(key):
        return 'worker_unavailable'
    return 'ready'


def record_heartbeat(db, key_hash, *, now=None):
    now = int(time()) if now is None else now
    with core.write(db):
        db.execute("""INSERT INTO web_push_worker VALUES (1,?,?)
                      ON CONFLICT(id) DO UPDATE SET key_hash=excluded.key_hash,checked_at=excluded.checked_at""",
                   (key_hash, now))


def settings(db, company, user, token, secure):
    key = public_key() if secure else ''
    row = core.one(db, """SELECT id FROM web_push_subscriptions
                           WHERE company=? AND user_id=? AND session_hash=?""",company,user['id'],core.digest(token))
    return {'key':key,'enabled':bool(key and row)}


def subscribe(db, company, user, token, data, secure):
    if not secure or not public_key():
        raise core.Problem(409,'web_push_unavailable')
    keys = data.get('keys')
    endpoint = data.get('endpoint')
    if (not trusted_endpoint(endpoint) or not isinstance(keys,dict)
            or not decodes_to(keys.get('p256dh'),65) or not decodes_to(keys.get('auth'),16)):
        raise core.Problem(400,'invalid_push_subscription')
    previous = core.one(db,'SELECT id,company,user_id,session_hash FROM web_push_subscriptions WHERE endpoint=?',endpoint)
    digest = core.digest(token)
    if previous and (previous['company'],previous['user_id']) == (company,user['id']):
        if previous['session_hash'] != digest:
            db.execute('DELETE FROM web_push_tests WHERE subscription=?', (previous['id'],))
        db.execute("""UPDATE web_push_subscriptions SET session_hash=?,p256dh=?,auth=? WHERE id=?""",
                   (digest,keys['p256dh'],keys['auth'],previous['id']))
    else:
        if previous:
            db.execute('DELETE FROM web_push_subscriptions WHERE id=?',(previous['id'],))
        latest = db.execute('SELECT COALESCE(MAX(id),0) FROM audit').fetchone()[0]
        db.execute('INSERT INTO web_push_subscriptions VALUES (?,?,?,?,?,?,?,?)',
                   (core.identifier(),company,user['id'],digest,endpoint,keys['p256dh'],keys['auth'],latest))
    return {'enabled':True}


def unsubscribe(db, company, user, data):
    endpoint = data.get('endpoint')
    if not trusted_endpoint(endpoint):
        raise core.Problem(400,'invalid_push_subscription')
    db.execute('DELETE FROM web_push_subscriptions WHERE company=? AND user_id=? AND endpoint=?',
               (company,user['id'],endpoint))
    return {'enabled':False}


def revoke_session(db, token, endpoint=None):
    digest = core.digest(token)
    if trusted_endpoint(endpoint):
        db.execute("""DELETE FROM web_push_subscriptions WHERE endpoint=? AND user_id=(
                          SELECT user_id FROM sessions WHERE token_hash=? AND expires>?)""",
                   (endpoint,digest,int(time())))
    db.execute('DELETE FROM web_push_subscriptions WHERE session_hash=?',(digest,))


def claim(db, device_id, now):
    with core.write(db):
        device = core.one(db, """SELECT s.*,m.role FROM web_push_subscriptions s JOIN members m
                          ON s.company=m.company AND s.user_id=m.user_id WHERE s.id=?""",device_id)
        if not device:
            return None
        # Restricted read-only profiles cannot access the inbox or receive its events.
        if master_access.effective(db,device['company'],{'id':device['user_id']},device['role'])['read'] is not None:
            return None
        params = dict(device=device_id, company=device['company'],user=device['user_id'],role=device['role'],
                      after=device['starts_after'],now=now,cutoff=now-TTL,attempts=MAX_ATTEMPTS)
        event = db.execute(notifications.INBOX + """
            SELECT v.id,COALESCE(d.attempts,0) AS attempts FROM visible v LEFT JOIN web_push_deliveries d
              ON d.subscription=:device AND d.event_id=v.id
             WHERE v.active AND v.id>:after AND v.read_at IS NULL AND unixepoch(v.created)>=:cutoff
               AND (d.event_id IS NULL OR (d.status='pending' AND d.retry_at<=:now AND d.attempts<:attempts))
             ORDER BY v.id LIMIT 1""",params).fetchone()
        if event is None:
            return None
        attempts = event['attempts']+1
        db.execute("""INSERT INTO web_push_deliveries VALUES (?,?,?,?,'pending')
                     ON CONFLICT(subscription,event_id) DO UPDATE SET attempts=excluded.attempts,retry_at=excluded.retry_at""",
                   (device_id,event['id'],attempts,now+90))
        return device,event['id'],attempts


def deliver(db, send, *, clock=time):
    accepted = 0
    device_ids = [row['id'] for row in core.rows(db,'SELECT id FROM web_push_subscriptions')]
    for device_id in device_ids:
        for _ in range(20):
            task = claim(db,device_id,int(clock()))
            if task is None:
                break
            device,event,attempts = task
            code = send(device,event)
            with core.write(db):
                if code in (404,410):
                    db.execute('DELETE FROM web_push_subscriptions WHERE id=?',(device_id,))
                    break
                if 200 <= code < 300:
                    state = 'sent'
                    accepted += 1
                elif (code in (0,429) or 500 <= code < 600) and attempts < MAX_ATTEMPTS:
                    state = 'pending'
                else:
                    state = 'failed'
                db.execute("""UPDATE web_push_deliveries SET status=?,retry_at=?
                              WHERE subscription=? AND event_id=? AND attempts=?""",
                           (state,int(clock())+60*2**(attempts-1),device_id,event,attempts))
    return accepted


def provider(private_key, subject):
    import requests
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    from py_vapid import Vapid
    from pywebpush import WebPushException, webpush

    key = Vapid.from_string(private_key)
    advertised = public_key()
    if advertised and advertised != b64(key.public_key.public_bytes(Encoding.X962,PublicFormat.UncompressedPoint)):
        raise ValueError('The Web Push public and private keys do not match.')

    class NoRedirectSession(requests.Session):
        def request(self, *args, **kwargs):
            kwargs['allow_redirects'] = False
            return super().request(*args,**kwargs)

    session = NoRedirectSession()
    session.trust_env = False

    def send(device,event,*,test=None,ttl=TTL):
        if not trusted_endpoint(device['endpoint']):
            return 400
        info = {'endpoint':device['endpoint'],'keys':{'p256dh':device['p256dh'],'auth':device['auth']}}
        # No customer name, amount, or workflow details enter the lock-screen payload.
        payload = {'company':device['company'],'event':str(event)}
        topic = 'madar-'+str(event)
        if test is not None:
            payload['test'] = test
            topic = test['id'].replace('-', '')

        try:
            response = webpush(info,json.dumps(payload),vapid_private_key=key,vapid_claims={'sub':subject},
                               ttl=ttl,timeout=10,headers={'Topic':topic},
                               requests_session=session)
            return response.status_code
        except WebPushException as error:
            return error.response.status_code if error.response is not None else 400
        except requests.RequestException:
            return 0
        except (ValueError, TypeError):
            return 400
    return send


def create_keys(destination):
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    key = ec.generate_private_key(ec.SECP256R1())
    private = b64(key.private_numbers().private_value.to_bytes(32,'big'))
    public = b64(key.public_key().public_bytes(Encoding.X962,PublicFormat.UncompressedPoint))
    path = Path(destination)
    with os.fdopen(os.open(path,os.O_WRONLY | os.O_CREAT | os.O_EXCL,0o600),'w') as file:
        file.write(f'MADAR_WEB_PUSH_PUBLIC_KEY={public}\nMADAR_WEB_PUSH_PRIVATE_KEY={private}\n')


def main():
    parser = argparse.ArgumentParser(description='MADAR Web Push')
    actions = parser.add_subparsers(dest='action',required=True)
    keys = actions.add_parser('keys')
    keys.add_argument('destination')
    worker = actions.add_parser('worker')
    worker.add_argument('--database',default=os.environ.get('MADAR_DATABASE','madar.sqlite3'))
    args = parser.parse_args()
    if args.action == 'keys':
        try:
            create_keys(args.destination)
        except (OSError,ImportError) as error:
            parser.exit(1,str(error)+'\n')
        print('MADAR Web Push keys generated.')
        return
    from madar.runtime_policy import require_sqlite_development
    try:
        require_sqlite_development()
    except ValueError as error:
        parser.exit(1, str(error) + '\n')
    key = os.environ.get('MADAR_WEB_PUSH_PRIVATE_KEY','')
    subject = os.environ.get('MADAR_WEB_PUSH_SUBJECT','')
    advertised = public_key()
    if not advertised or not decodes_to(key,32) or not subject.startswith(('mailto:','https://')):
        parser.exit(1,'Configure MADAR_WEB_PUSH_PUBLIC_KEY, MADAR_WEB_PUSH_PRIVATE_KEY and MADAR_WEB_PUSH_SUBJECT.\n')
    try:
        send = provider(key,subject)
    except (ValueError,ImportError) as error:
        parser.exit(1,str(error)+'\n')
    from madar import push_tests

    stop = Event()
    for signum in (signal.SIGINT,signal.SIGTERM):
        signal.signal(signum,lambda *_: stop.set())
    key_hash = core.digest(advertised)
    while not stop.is_set():
        try:
            with closing(core.connect(args.database)) as db:
                record_heartbeat(db, key_hash)
                next_heartbeat = monotonic() + HEARTBEAT_INTERVAL

                def send_with_heartbeat(device, event, **options):
                    nonlocal next_heartbeat
                    if monotonic() >= next_heartbeat:
                        record_heartbeat(db, key_hash)
                        next_heartbeat = monotonic() + HEARTBEAT_INTERVAL
                    return send(device, event, **options)

                push_tests.deliver(db,send_with_heartbeat)
                accepted = deliver(db,send_with_heartbeat)
                if accepted:
                    print(f'Push provider accepted {accepted} notification(s).',flush=True)
        except storage.DatabaseError as error:
            print(f'Push worker database error: {error}',flush=True)
        stop.wait(HEARTBEAT_INTERVAL)


if __name__ == '__main__':
    main()
