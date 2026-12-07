import hmac
import secrets
from time import time

from madar import core, master_access, web_push

DELAY = 15
COOLDOWN = 60
LIFETIME = 900
MAX_ATTEMPTS = 3


def start(db, company, user, token, data, secure):
    availability = web_push.worker_status(db, secure)
    if availability == 'disabled':
        raise core.Problem(409, 'web_push_unavailable')
    if availability != 'ready':
        raise core.Problem(503, 'push_worker_unavailable')
    subscription = core.one(db, """SELECT id FROM web_push_subscriptions
                                  WHERE company=? AND user_id=? AND session_hash=? AND endpoint=?""",
                            company, user['id'], core.digest(token), core.field(data, 'endpoint', 2100))
    if subscription is None:
        raise core.Problem(409, 'push_test_subscription')
    now = int(time())
    previous = core.one(db, 'SELECT created FROM web_push_tests WHERE subscription=?', subscription['id'])
    if previous and previous['created'] + COOLDOWN > now:
        raise core.Problem(429, 'push_test_cooldown')
    test_id = core.identifier()
    db.execute('DELETE FROM web_push_tests WHERE subscription=?', (subscription['id'],))
    db.execute("""INSERT INTO web_push_tests (subscription,id,ack_token,created,retry_at) VALUES (?,?,?,?,?)""",
               (subscription['id'], test_id, secrets.token_urlsafe(32), now, now + DELAY))
    return {'id': test_id, 'status': 'queued', 'delay': DELAY}


def status(db, company, user, token, test_id):
    test = core.one(db, """SELECT t.status,t.created,t.shown_at FROM web_push_tests t
                          JOIN web_push_subscriptions s ON s.id=t.subscription
                          WHERE t.id=? AND s.company=? AND s.user_id=? AND s.session_hash=?""",
                    test_id, company, user['id'], core.digest(token))
    if test is None:
        raise core.Problem(404, 'not_found')
    state = test['status']
    if test['shown_at'] is not None:
        state = 'shown'
    elif state in ('queued', 'accepted') and test['created'] + LIFETIME <= int(time()):
        state = 'expired'
    return {'id': test_id, 'status': state}


def acknowledge(db, test_id, data, secure):
    token = data.get('token')
    if not secure or not web_push.decodes_to(token, 32):
        raise core.Problem(404, 'not_found')
    now = int(time())
    test = core.one(db, """SELECT ack_token FROM web_push_tests
                          WHERE id=? AND created>? AND attempts>0""",
                    test_id, now - LIFETIME)
    if test is None or not hmac.compare_digest(test['ack_token'], token):
        raise core.Problem(404, 'not_found')
    db.execute('UPDATE web_push_tests SET shown_at=COALESCE(shown_at,?) WHERE id=?', (now, test_id))
    return {'ok': True}


def deliver(db, send, *, clock=time):
    now = int(clock())
    due = core.rows(db, """SELECT id FROM web_push_tests
                          WHERE status='queued' AND shown_at IS NULL AND retry_at<=? AND created>?
                          ORDER BY retry_at LIMIT 100""", now, now - LIFETIME)
    for item in due:
        now = int(clock())
        with core.write(db):
            task = core.one(db, """SELECT s.*,m.role,t.ack_token,t.attempts,t.created FROM web_push_tests t
                                   JOIN web_push_subscriptions s ON s.id=t.subscription
                                   JOIN sessions l ON l.token_hash=s.session_hash AND l.user_id=s.user_id
                                   JOIN members m ON m.company=s.company AND m.user_id=s.user_id
                                   WHERE t.id=? AND t.status='queued' AND t.shown_at IS NULL
                                     AND t.retry_at<=? AND t.created>? AND l.expires>?""",
                            item['id'], now, now - LIFETIME, now)
            if task is None or not master_access.allows_notification_read(
                    db, task['company'], task['user_id'], task['role']):
                continue
            if task['attempts'] >= MAX_ATTEMPTS:
                db.execute("UPDATE web_push_tests SET status='failed' WHERE id=?", (item['id'],))
                continue
            attempts = task['attempts'] + 1
            db.execute('UPDATE web_push_tests SET attempts=?,retry_at=? WHERE id=?',
                       (attempts, now + 90, item['id']))
        payload = {'id': item['id'], 'token': task['ack_token']}
        code = send(task, item['id'], test=payload, ttl=max(0, task['created'] + LIFETIME - int(clock())))
        retry_at = int(clock()) + 30 * attempts
        if 200 <= code < 300:
            state = 'accepted'
        elif (code in (0, 429) or 500 <= code < 600) and attempts < MAX_ATTEMPTS:
            state = 'queued'
        else:
            state = 'failed'
        with core.write(db):
            db.execute("""UPDATE web_push_tests SET status=?,retry_at=?
                          WHERE id=? AND attempts=?""",
                       (state, retry_at, item['id'], attempts))
