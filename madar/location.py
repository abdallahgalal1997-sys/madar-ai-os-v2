"""Field tracking over the existing tenant, authentication and audit services."""

import hmac
import json
import re
import secrets
from datetime import datetime, timedelta
from time import time_ns
from uuid import UUID
from zoneinfo import ZoneInfo

from madar import core, visit_location, procurement_storage as st

CAIRO = ZoneInfo('Africa/Cairo')
DEFAULTS = {'enabled': False, 'work_days': [0, 1, 2, 3, 5, 6]}
# Default, minimum and maximum.
POLICY_NUMBERS = {
    'work_start_minute': (480, 0, 1439), 'work_end_minute': (1080, 1, 1440),
    'moving_seconds': (30, 5, 900), 'near_customer_seconds': (15, 5, 900),
    'target_accuracy': (30, 1, 1000), 'entry_radius': (100, 10, 1000),
    'exit_radius': (150, 11, 2000), 'stop_seconds': (120, 15, 1800),
    'departure_seconds': (60, 15, 1800), 'minimum_visit_seconds': (300, 30, 3600),
    'extended_visit_seconds': (3600, 60, 28800), 'offline_hours': (168, 1, 168),
    'raw_retention_days': (30, 7, 365),
}
DEFAULTS.update({key: limits[0] for key, limits in POLICY_NUMBERS.items()})
KINDS = ('point', 'gps_disabled', 'permission_lost', 'tracking_resumed', 'restarted')
POINT_FIELDS = ('latitude', 'longitude', 'accuracy', 'mock')


def now_ms():
    return time_ns() // 1_000_000


def uuid_field(data, key):
    value = core.field(data, key, 36)
    try:
        if str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise core.Problem(400, 'invalid_' + key)


def number(value, minimum, maximum):
    return type(value) in (int, float) and minimum <= value <= maximum


def coordinates(data):
    latitude, longitude = data.get('latitude'), data.get('longitude')
    if not number(latitude, -90, 90) or not number(longitude, -180, 180):
        raise core.Problem(400, 'invalid_location_coordinates')
    return latitude, longitude


def policy(db, company, *, postgres=False):
    row=st.one(db,'SELECT version,settings FROM location_policies WHERE company=? ORDER BY version DESC LIMIT 1',(company,),postgres=postgres)
    if row is None:
        return {'version': 0, **DEFAULTS}
    return {'version': row['version'], **json.loads(row['settings'])}


def _one(db,sql,*params,postgres=False):
    return st.one(db,sql,params,postgres=postgres)

def _rows(db,sql,*params,postgres=False):
    return st.rows(db,sql,params,postgres=postgres)

def _execute(db,sql,params,*,postgres=False):
    if postgres:sql=sql.replace('MIN(expires_at,MAX(started_at,?))','LEAST(expires_at,GREATEST(started_at,?))')
    return st.execute(db,sql,params,postgres=postgres)


def master_policy(db, company, user, *, postgres=False):
    core.require_master(user)
    if not _one(db, 'SELECT 1 FROM companies WHERE id=?', company,postgres=postgres):
        raise core.Problem(404, 'company_not_found')
    return policy(db, company,postgres=postgres)


def set_policy(db, company, user, data, *, postgres=False):
    previous = master_policy(db, company, user,postgres=postgres)
    if not (data.keys() & DEFAULTS.keys()) or set(data) - (DEFAULTS.keys() | {'version'}):
        raise core.Problem(400, 'invalid_tracking_policy')
    settings = {key: data.get(key, previous[key]) for key in DEFAULTS}
    for key, (_, low, high) in POLICY_NUMBERS.items():
        if type(settings[key]) is not int or not low <= settings[key] <= high:
            raise core.Problem(400, 'invalid_' + key)
    days = settings['work_days']
    if (type(settings['enabled']) is not bool or not isinstance(days, list) or not 1 <= len(days) <= 7
            or any(type(day) is not int or not 0 <= day <= 6 for day in days) or len(set(days)) != len(days)
            or settings['work_start_minute'] >= settings['work_end_minute']
            or settings['entry_radius'] >= settings['exit_radius']
            or settings['near_customer_seconds'] > settings['moving_seconds']
            or settings['minimum_visit_seconds'] < settings['stop_seconds']
            or settings['extended_visit_seconds'] <= settings['minimum_visit_seconds']):
        raise core.Problem(400, 'invalid_tracking_policy')
    expected = data.get('version', previous['version'])
    if type(expected) is not int or expected < 0:
        raise core.Problem(400, 'invalid_tracking_policy')
    settings['work_days'] = sorted(days)
    changes = {key for key in settings if settings[key] != previous[key]}
    if not changes:
        return previous
    if expected != previous['version']:
        raise core.Problem(409, 'tracking_policy_changed')
    version = previous['version'] + 1
    _execute(db,'INSERT INTO location_policies VALUES (?,?,?)', (company, version, json.dumps(settings, sort_keys=True)),postgres=postgres)
    if changes & {'enabled', 'work_days', 'work_start_minute', 'work_end_minute'}:
        _execute(db,'UPDATE tracking_sessions SET ended_at=MIN(expires_at,MAX(started_at,?)) '
                   'WHERE company=? AND ended_at IS NULL', (now_ms(), company),postgres=postgres)
    st.audit(db, company, user, 'location.policy_changed', company, {'version': version},postgres=postgres)
    return {'version': version, **settings}


def enroll(db, company, user, role, data, *, postgres=False):
    core.require_role(role, 'rep')
    if data:
        raise core.Problem(400, 'invalid_device_fields')
    if not policy(db, company,postgres=postgres)['enabled']:
        raise core.Problem(403, 'tracking_disabled')
    device, credential = core.identifier(), secrets.token_urlsafe(32)
    _execute(db,'INSERT INTO location_devices(company,id,rep,credential_hash) VALUES (?,?,?,?)',
               (company, device, user['id'], core.digest(credential)),postgres=postgres)
    st.audit(db, company, user, 'location.device_enrolled', device,postgres=postgres)
    return {'id': device, 'credential': credential}


def revoke(db, company, user, role, device, data, *, postgres=False):
    core.require_role(role, 'owner', 'rep')
    if data:
        raise core.Problem(400, 'invalid_device_fields')
    row = _one(db, 'SELECT rep,revoked_at FROM location_devices WHERE company=? AND id=?', company, device,postgres=postgres)
    if row is None or (role == 'rep' and row['rep'] != user['id']):
        raise core.Problem(404, 'location_device_not_found')
    if row['revoked_at'] is None:
        now = now_ms()
        _execute(db,'UPDATE location_devices SET revoked_at=? WHERE company=? AND id=?', (now, company, device),postgres=postgres)
        _execute(db,'UPDATE tracking_sessions SET ended_at=MIN(expires_at,MAX(started_at,?)) '
                   'WHERE company=? AND device=? AND ended_at IS NULL', (now, company, device),postgres=postgres)
        st.audit(db, company, user, 'location.device_revoked', device,postgres=postgres)
    return {'id': device, 'revoked': True}


def session_row(db, company, user, role, session, device, credential, *, postgres=False):
    core.require_role(role, 'rep')
    known = _one(db, 'SELECT credential_hash FROM location_devices '
                     'WHERE company=? AND id=? AND rep=? AND revoked_at IS NULL', company, device, user['id'],postgres=postgres)
    if (known is None or not isinstance(credential, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', credential)
            or not hmac.compare_digest(known['credential_hash'], core.digest(credential))):
        raise core.Problem(403, 'invalid_location_device')
    return _one(db, 'SELECT id,policy_version,started_at,expires_at,ended_at FROM tracking_sessions '
                    'WHERE company=? AND id=? AND rep=? AND device=?', company, session, user['id'], device,postgres=postgres)


def session_policy(db, company, row, *, postgres=False):
    saved = _one(db, 'SELECT settings FROM location_policies WHERE company=? AND version=?',
                     company, row['policy_version'],postgres=postgres)
    return json.loads(saved['settings'])


def session_state(db, company, row, now, *, postgres=False):
    return {**dict(row), 'active': row['ended_at'] is None and now < row['expires_at'],
            'server_time': now, 'policy': session_policy(db, company, row,postgres=postgres)}


def start(db, company, user, role, data, credential, *, postgres=False):
    if set(data) != {'device', 'session'}:
        raise core.Problem(400, 'invalid_tracking_session')
    device, session = (uuid_field(data, key) for key in ('device', 'session'))
    existing = session_row(db, company, user, role, session, device, credential,postgres=postgres)
    now = now_ms()
    if existing is not None:
        return session_state(db, company, existing, now,postgres=postgres)
    current = policy(db, company,postgres=postgres)
    if not current['enabled']:
        raise core.Problem(403, 'tracking_disabled')
    local = datetime.fromtimestamp(now / 1000, CAIRO)
    minute = local.hour * 60 + local.minute
    if local.weekday() not in current['work_days'] or not current['work_start_minute'] <= minute < current['work_end_minute']:
        raise core.Problem(403, 'outside_tracking_work_hours')
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    expires = int((midnight + timedelta(minutes=current['work_end_minute'])).timestamp() * 1000)
    if expires <= now:
        raise core.Problem(403, 'outside_tracking_work_hours')
    _execute(db,'UPDATE tracking_sessions SET ended_at=expires_at WHERE company=? AND rep=? '
               'AND ended_at IS NULL AND expires_at<=?', (company, user['id'], now),postgres=postgres)
    if _one(db, 'SELECT 1 FROM tracking_sessions WHERE company=? AND '
                '(id=? OR (rep=? AND ended_at IS NULL))', company, session, user['id'],postgres=postgres):
        raise core.Problem(409, 'tracking_session_conflict')
    _execute(db,'INSERT INTO tracking_sessions VALUES (?,?,?,?,?,?,?,NULL)',
               (company, session, user['id'], device, current['version'], now, expires),postgres=postgres)
    st.audit(db, company, user, 'location.session_started', session,postgres=postgres)
    row = {'id': session, 'started_at': now, 'expires_at': expires, 'ended_at': None,
           'policy_version': current['version']}
    return session_state(db, company, row, now,postgres=postgres)


def scoped_session(db, company, user, role, session, data, credential, *, postgres=False):
    row = session_row(db, company, user, role, session, uuid_field(data, 'device'), credential,postgres=postgres)
    if row is None:
        raise core.Problem(404, 'tracking_session_not_found')
    return row


def stop(db, company, user, role, session, data, credential, *, postgres=False):
    if set(data) - {'device', 'stopped_at'}:
        raise core.Problem(400, 'invalid_tracking_session')
    row = scoped_session(db, company, user, role, session, data, credential,postgres=postgres)
    now = now_ms()
    stopped = data.get('stopped_at', now)
    if type(stopped) is not int or not row['started_at'] <= stopped <= now:
        raise core.Problem(400, 'invalid_tracking_stop')
    ended = row['ended_at']
    if ended is None:
        ended = min(stopped, row['expires_at'])
        if _one(db, 'SELECT 1 FROM location_events WHERE company=? AND session=? AND captured_at>=? LIMIT 1',
                    company, session, ended,postgres=postgres):
            raise core.Problem(409, 'tracking_stop_precedes_uploaded_events')
        _execute(db,'UPDATE tracking_sessions SET ended_at=? WHERE company=? AND id=?', (ended, company, session),postgres=postgres)
        st.audit(db, company, user, 'location.session_ended', session,postgres=postgres)
    return {'id': session, 'ended_at': ended, 'active': False}


def event_values(event):
    if not isinstance(event, dict) or event.get('kind') not in KINDS:
        raise core.Problem(400, 'invalid_location_event')
    event_id, kind = uuid_field(event, 'id'), event['kind']
    fields = {'id', 'captured_at', 'elapsed_ms', 'kind'}
    if kind == 'point':
        fields.update(POINT_FIELDS)
    if set(event) - fields:
        raise core.Problem(400, 'invalid_location_event')
    captured, elapsed = event.get('captured_at'), event.get('elapsed_ms')
    if type(captured) is not int or not 0 <= captured < 2**63:
        raise core.Problem(400, 'invalid_location_capture')
    if elapsed is not None and (type(elapsed) is not int or not 0 <= elapsed < 2**63):
        raise core.Problem(400, 'invalid_location_elapsed')
    if kind != 'point':
        return event_id, (captured, elapsed, kind, None, None, None, None)
    latitude, longitude = coordinates(event)
    accuracy, mock = event.get('accuracy'), event.get('mock')
    if not number(accuracy, 0, 10000) or accuracy == 0 or type(mock) is not bool:
        raise core.Problem(400, 'invalid_location_accuracy_or_mock_flag')
    return event_id, (captured, elapsed, kind, latitude, longitude, accuracy, int(mock))


def ingest(db, company, user, role, session, data, credential, *, postgres=False):
    events = data.get('events')
    if set(data) != {'device', 'events'} or not isinstance(events, list) or not 1 <= len(events) <= 50:
        raise core.Problem(400, 'invalid_location_batch')
    row = scoped_session(db, company, user, role, session, data, credential,postgres=postgres)
    now = now_ms()
    end = row['ended_at'] if row['ended_at'] is not None else row['expires_at']
    offline_ms = session_policy(db, company, row,postgres=postgres)['offline_hours'] * 3_600_000
    accepted = []
    for event in events:
        event_id, values = event_values(event)
        captured = values[0]
        if not row['started_at'] <= captured < end or captured >= now:
            raise core.Problem(400, 'location_outside_session')
        existing = _one(db, 'SELECT session,captured_at,elapsed_ms,kind,latitude,longitude,accuracy,mock '
                            'FROM location_events WHERE company=? AND id=?', company, event_id,postgres=postgres)
        if existing is not None:
            if tuple(existing[k] for k in ('session','captured_at','elapsed_ms','kind','latitude','longitude','accuracy','mock')) != (session, *values):
                raise core.Problem(409, 'location_event_conflict')
            accepted.append({'id': event_id, 'status': 'duplicate'})
            continue
        if now - captured > offline_ms:
            raise core.Problem(409, 'location_offline_window_expired')
        _execute(db,'INSERT INTO location_events(company,id,session,received_at,captured_at,elapsed_ms,'
                   'kind,latitude,longitude,accuracy,mock) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                   (company, event_id, session, now, *values),postgres=postgres)
        accepted.append({'id': event_id, 'status': 'accepted'})
    return {'events': accepted}


LATEST_SITES = """
    SELECT s.* FROM customer_tracking_sites s
    WHERE s.company=? AND NOT EXISTS (
        SELECT 1 FROM customer_tracking_sites n WHERE n.company=s.company AND n.customer=s.customer
        AND n.id=s.id AND n.version>s.version)
"""


def customer_sites(db, company, user, role, customer, *, postgres=False):
    core.require_role(role, 'owner', 'rep')
    core.permitted_customer(db, company, user, role, customer,postgres=postgres)
    scope = 'WHERE company=? AND customer=?'
    reference = _one(db, 'SELECT latitude,longitude FROM customer_visit_sites ' + scope, company, customer,postgres=postgres)
    fields = 'id,version,label,latitude,longitude,active'
    access = ' AND active=1' if role == 'rep' else ''
    active = _rows(db, 'SELECT ' + fields + ' FROM (' + LATEST_SITES
                       + ') WHERE customer=?' + access + ' ORDER BY id LIMIT 101', company, customer,postgres=postgres)
    history = []
    if role == 'owner':
        history = _rows(db, 'SELECT ' + fields + ',reason,actor,changed_at FROM customer_tracking_sites '
                            + scope + ' ORDER BY changed_at DESC,id,version DESC LIMIT 101', company, customer,postgres=postgres)
    return {'manual_visit_reference': dict(reference) if reference else None, 'sites': active[:100],
            'history': history[:100], 'truncated': len(history) > 100 or len(active) > 100}


def save_site(db, company, user, role, customer, data, *, postgres=False):
    core.require_role(role, 'owner')
    core.permitted_customer(db,company,user,role,customer,postgres=postgres)
    if set(data) != {'id', 'version', 'label', 'latitude', 'longitude', 'active', 'reason'}:
        raise core.Problem(400, 'invalid_customer_site')
    site, expected = uuid_field(data, 'id'), data['version']
    if type(expected) is not int or expected < 0 or type(data['active']) is not bool:
        raise core.Problem(400, 'invalid_customer_site')
    lat, lon = coordinates(data)
    fields = (core.field(data, 'label'), lat, lon, int(data['active']), core.field(data, 'reason', 250))
    previous = st.one(db, 'SELECT version,label,latitude,longitude,active,reason FROM customer_tracking_sites '
                        'WHERE company=? AND customer=? AND id=? ORDER BY version DESC LIMIT 1',
                        (company,customer,site),postgres=postgres)
    version = previous['version'] if previous else 0
    if expected == version:
        version += 1
        st.execute(db,'INSERT INTO customer_tracking_sites(company,customer,id,version,label,latitude,longitude,'
                   'active,reason,actor,changed_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                   (company, customer, site, version, *fields, user['id'],now_ms()),postgres=postgres)
        st.audit(db,company,user,'location.customer_site_changed',customer,{'site':site,'version':version},postgres=postgres)
    elif not (previous and expected + 1 == version and tuple(previous[k] for k in ('label','latitude','longitude','active','reason')) == fields):
        raise core.Problem(409, 'customer_site_changed')
    overlaps = []
    if data['active']:
        radius = policy(db,company,postgres=postgres)['entry_radius']
        delta = 2 * radius / 110_000
        candidates = st.execute(db,LATEST_SITES + ' AND s.active=1 AND s.latitude BETWEEN ? AND ? '
                                'AND (s.customer<>? OR s.id<>?) ORDER BY s.customer,s.id',
                                (company,lat-delta,lat+delta,customer,site),postgres=postgres)
        for other in candidates:
            if visit_location.distance_meters(lat, lon, other) <= 2 * radius:
                overlaps.append({'customer': other['customer'], 'id': other['id']})
                if len(overlaps) == 51:
                    break
    return {'id': site, 'version': version, 'overlaps': overlaps[:50], 'overlaps_truncated': len(overlaps) > 50}
