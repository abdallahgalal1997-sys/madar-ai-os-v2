"""Company owner view of field sessions without raw GPS or device data."""

import json
from datetime import datetime, time, timedelta
from uuid import UUID

from madar import core, location, reports

PAGE_SIZE = 25
MAX_DAYS = 31
MAX_PAGE = 1000


def criteria(query, now):
    try:
        fields = reports.query_fields(query, ('from', 'to', 'rep', 'state', 'page'))
        today = datetime.fromtimestamp(now / 1000, location.CAIRO).date().isoformat()
        first = reports.date_option(fields.get('from', fields.get('to', today)))
        last = reports.date_option(fields.get('to', first.isoformat()))
        rep, state = fields.get('rep', ''), fields.get('state', '')
        page = int(fields.get('page', '1'))
        if (not 0 <= (last - first).days < MAX_DAYS or not 1 <= page <= MAX_PAGE
                or (rep and str(UUID(rep)) != rep) or state not in ('', 'active', 'closed')):
            raise ValueError()
        start, end = (int(datetime.combine(day, time.min, location.CAIRO).timestamp() * 1000)
                      for day in (first, last + timedelta(days=1)))
    except (OverflowError, ValueError, OSError):
        raise core.Problem(400, 'invalid_tracking_filter') from None
    return first.isoformat(), last.isoformat(), rep, state, page, start, end


def fix_state(row, now):
    if not row['active']:
        return 'closed'
    if row['last_event_at'] is None:
        return 'waiting'
    settings = json.loads(row['settings'])
    if now - row['last_event_at'] > 3 * settings['moving_seconds'] * 1000:
        return 'stale'
    if row['kind'] in ('gps_disabled', 'permission_lost'):
        return 'interrupted'
    if row['kind'] != 'point':
        return 'waiting'
    if row['mock'] or row['accuracy'] > settings['target_accuracy']:
        return 'low_confidence'
    return 'recent'


def sessions(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner')
    now = location.now_ms()
    first, last, rep, state, page, start, end = criteria(query, now)
    filters = ['s.company=:company', 's.started_at>=:start', 's.started_at<:end']
    if rep:
        filters.append('s.rep=:rep')
    if state == 'active':
        filters.append('s.ended_at IS NULL AND s.expires_at>:now')
    elif state == 'closed':
        filters.append('(s.ended_at IS NOT NULL OR s.expires_at<=:now)')
    params = dict(company=company, start=start, end=end, now=now, rep=rep, limit=PAGE_SIZE+1,
                  offset=(page-1)*PAGE_SIZE)
    sql = '''
        WITH page AS (
            SELECT s.id,s.company,s.rep,s.started_at,s.expires_at,s.ended_at,s.policy_version
            FROM tracking_sessions s
            WHERE ''' + ' AND '.join(filters) + '''
            ORDER BY s.started_at DESC,s.id DESC LIMIT :limit OFFSET :offset
        )
        SELECT p.id,u.email AS rep_email,p.started_at,p.ended_at,p.expires_at,
               CASE WHEN p.ended_at IS NULL AND p.expires_at>:now THEN 1 ELSE 0 END AS active,
               e.captured_at AS last_event_at,e.received_at AS last_event_received_at,e.kind,e.mock,e.accuracy,
               policy.settings
        FROM page p JOIN users u ON u.id=p.rep
        JOIN location_policies policy ON policy.company=p.company AND policy.version=p.policy_version
        LEFT JOIN location_events e ON e.company=p.company AND e.id=(
            SELECT last.id FROM location_events last
            WHERE last.company=p.company AND last.session=p.id
              AND last.captured_at<COALESCE(p.ended_at,p.expires_at)
            ORDER BY last.captured_at DESC,last.id DESC LIMIT 1)
        ORDER BY p.started_at DESC,p.id DESC
    '''
    from madar import procurement_storage as st
    rows=st.rows(db,sql,params,postgres=postgres)
    items = [{
        'id': row['id'], 'rep_email': row['rep_email'], 'started_at': row['started_at'],
        'ended_at': None if row['active'] else (
            row['expires_at'] if row['ended_at'] is None else row['ended_at']),
        'active': bool(row['active']), 'fix_state': fix_state(row, now),
        'last_event_at': row['last_event_at'], 'last_event_received_at': row['last_event_received_at'],
    } for row in rows[:PAGE_SIZE]]
    return {'from': first, 'to': last, 'page':page, 'as_of':now, 'items':items,
            'has_next': len(rows) > PAGE_SIZE and page < MAX_PAGE}
