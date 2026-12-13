"""Read-only interpretation of scoped tracking observations; no operational visits are posted."""

from collections import Counter, defaultdict
from math import floor

from madar import core, location
from madar.visit_location import distance_meters

MAX_EVENTS = 25_000
MAX_SITE_REVISIONS = 20_000
MAX_INCIDENT_EXAMPLES = 100
LATITUDE_BANDS_PER_DEGREE = 100


def distance(point, other):
    return distance_meters(point['latitude'], point['longitude'], other)


def invalid_reason(point, settings):
    if point['kind'] != 'point':
        return point['kind']
    if point['mock']:
        return 'mock_location'
    if point['accuracy'] > settings['target_accuracy']:
        return 'low_accuracy'
    return None


def compare_points(previous, point, settings):
    gap = point['captured_at'] - previous['captured_at']
    if gap > 3 * settings['moving_seconds'] * 1000:
        return 'tracking_gap', None
    old, new = previous['elapsed_ms'], point['elapsed_ms']
    if old is not None and new is not None and (new < old or abs((new - old) - gap) > 30_000):
        return 'clock_discontinuity', None
    effective_distance = max(0, distance(point, previous) - point['accuracy'] - previous['accuracy'])
    if effective_distance > (gap / 1000) * 45:
        return 'implausible_movement', None
    return None, 'moving' if gap and effective_distance > (gap / 1000) * 0.6 else 'idle'


class SiteTimeline:
    """Resolve each site's revision at capture time, indexing currently active latitude bands."""

    def __init__(self, revisions):
        self.pending = iter(revisions)
        self.next_revision = next(self.pending, None)
        self.active = {}
        self.bands = defaultdict(dict)

    @staticmethod
    def band(latitude):
        return floor(latitude * LATITUDE_BANDS_PER_DEGREE)

    def advance(self, at):
        while self.next_revision and self.next_revision['changed_at'] <= at:
            revision = self.next_revision
            key = revision['customer'], revision['id']
            previous = self.active.pop(key, None)
            if previous:
                del self.bands[self.band(previous['latitude'])][key]
            if revision['active']:
                self.active[key] = revision
                self.bands[self.band(revision['latitude'])][key] = revision
            self.next_revision = next(self.pending, None)

    def nearby(self, point, radius):
        area = (radius + point['accuracy']) / 110_000
        first = self.band(point['latitude'] - area)
        last = self.band(point['latitude'] + area)
        matches = []
        for band in range(first, last + 1):
            for key, site in self.bands.get(band, {}).items():
                meters = distance(point, site)
                if meters - point['accuracy'] <= radius:
                    matches.append((key, meters))
        return matches


class VisitDetection:
    def __init__(self, settings, revisions):
        self.settings = settings
        self.sites = SiteTimeline(revisions)
        self.current = None
        self.visits = []
        self.last_departures = {}
        self.intervals = []
        self.incidents = Counter()
        self.examples = []
        self.previous = None

    def flag(self, point, reason):
        self.incidents[reason] += 1
        if len(self.examples) < MAX_INCIDENT_EXAMPLES:
            self.examples.append({'event': point['id'], 'captured_at': point['captured_at'], 'reason': reason})

    @staticmethod
    def append_interval(target, start, end, state):
        if end <= start:
            return
        if target and target[-1]['end_at'] == start and target[-1]['state'] == state:
            target[-1]['end_at'] = end
        else:
            target.append({'start_at': start, 'end_at': end, 'state': state})

    def close_visit(self, reason, departure=None):
        if self.current is None:
            return
        visit, self.current = self.current, None
        duration = visit['last_at'] - visit['arrival_at']
        if duration < self.settings['stop_seconds'] * 1000:
            self.flag(visit['evidence'], 'short_stop' if reason == 'departed' else 'unconfirmed_stop')
            return

        if reason != 'departed':
            status = 'incomplete'
        elif duration < self.settings['minimum_visit_seconds'] * 1000:
            status = 'unverified'
            self.flag(visit['evidence'], 'short_visit')
        elif duration > self.settings['extended_visit_seconds'] * 1000:
            status = 'pending_review'
            self.flag(visit['evidence'], 'extended_visit')
        elif (visit['key'] in self.last_departures
              and visit['arrival_at'] - self.last_departures[visit['key']]
              < self.settings['minimum_visit_seconds'] * 1000):
            status = 'pending_review'
            self.flag(visit['evidence'], 'rapid_repeat_visit')
        else:
            status = 'automatically_verified'
        if departure is not None:
            self.last_departures[visit['key']] = departure
        self.visits.append({
            'customer': visit['key'][0], 'site': visit['key'][1], 'site_version': visit['version'],
            'site_label': visit['label'],
            'arrival_at': visit['arrival_at'], 'departure_at': departure,
            'observed_until_at': visit['last_at'], 'duration_ms': duration, 'status': status,
            'end_reason': reason, 'first_event': visit['evidence']['id'], 'last_event': visit['last_event'],
        })

    def observe(self, point):
        reason = invalid_reason(point, self.settings)
        at = point['captured_at']
        if reason:
            self.flag(point, reason)
            self.close_visit(reason)
            self.previous = None
            return
        if self.previous is not None:
            issue, activity = compare_points(self.previous, point, self.settings)
            if issue:
                self.flag(point, issue)
                self.close_visit(issue)
                if issue != 'tracking_gap':
                    self.previous = None
                    return
            else:
                self.append_interval(self.intervals, self.previous['captured_at'], at, activity)
        self.previous = point
        self.sites.advance(at)
        overlaps = self.sites.nearby(point, self.settings['entry_radius'])

        if len(overlaps) > 1:
            self.flag(point, 'overlapping_sites')
            self.close_visit('overlapping_sites')
            return

        if self.current:
            visit = self.current
            site = self.sites.active.get(visit['key'])
            if site is None or site['version'] != visit['version']:
                self.close_visit('site_revision_changed')
            else:
                meters = distance(point, site)
                if meters - point['accuracy'] > self.settings['exit_radius']:
                    if visit['outside_at'] is None:
                        visit['outside_at'] = at
                    if at - visit['outside_at'] >= self.settings['departure_seconds'] * 1000:
                        self.close_visit('departed', visit['outside_at'])
                    return
                if visit['outside_at'] is not None:
                    # An unconfirmed excursion is a break in evidence for dwell time.
                    self.close_visit('uncertain_excursion')
                elif meters + point['accuracy'] > self.settings['exit_radius']:
                    self.close_visit('uncertain_boundary')
                    return
                elif (visit['last_at'] - visit['arrival_at'] < self.settings['stop_seconds'] * 1000
                      and distance(point, visit['evidence']) - point['accuracy'] - visit['evidence']['accuracy']
                      > self.settings['target_accuracy']):
                    self.close_visit('moving_within_site')
                else:
                    visit['last_at'], visit['last_event'] = at, point['id']
                    return

        if overlaps:
            key, meters = overlaps[0]
            if meters + point['accuracy'] <= self.settings['entry_radius']:
                self.current = {'key': key, 'version': self.sites.active[key]['version'],
                                'label': self.sites.active[key]['label'],
                                'arrival_at': at, 'last_at': at, 'evidence': point,
                                'last_event': point['id'], 'outside_at': None}

    def activity(self, start, end):
        """Replace supported visit time within the timeline, without counting a minute twice."""
        visits = iter(self.visits)
        visit = next(visits, None)
        cursor = start
        result = []
        for interval in self.intervals:
            left, right = interval['start_at'], interval['end_at']
            self.append_interval(result, cursor, left, 'tracking_interrupted')
            while visit and visit['observed_until_at'] <= left:
                visit = next(visits, None)
            while visit and visit['arrival_at'] < right:
                arrival = max(left, visit['arrival_at'])
                observed_end = min(right, visit['observed_until_at'])
                self.append_interval(result, left, arrival, interval['state'])
                self.append_interval(result, arrival, observed_end, 'in_visit')
                left = observed_end
                if visit['observed_until_at'] > right:
                    break
                visit = next(visits, None)
            self.append_interval(result, left, right, interval['state'])
            cursor = right
        self.append_interval(result, cursor, end, 'tracking_interrupted')
        return result


def site_history(db, company, rep, start, end, *, postgres=False):
    # Retain the last as-of-start revision and every version change inside the session.
    return location._rows(db, '''
        SELECT s.customer,s.id,s.version,s.label,s.latitude,s.longitude,s.active,s.changed_at
        FROM customer_tracking_sites s JOIN customers c ON c.company=s.company AND c.id=s.customer
        WHERE s.company=? AND c.rep=? AND s.changed_at<=?
          AND (s.changed_at>? OR NOT EXISTS (
            SELECT 1 FROM customer_tracking_sites newer
            WHERE newer.company=s.company AND newer.customer=s.customer AND newer.id=s.id
              AND newer.version>s.version AND newer.changed_at<=?))
        ORDER BY s.changed_at,s.customer,s.id,s.version LIMIT ?
    ''', company, rep, end, start, start, MAX_SITE_REVISIONS + 1,postgres=postgres)


def readable_session(db, company, user, role, session_id, *, postgres=False):
    core.require_role(role, 'owner', 'rep')
    row = location._one(db, 'SELECT id,rep,policy_version,started_at,expires_at,ended_at FROM tracking_sessions '
                   'WHERE company=? AND id=?', company, session_id,postgres=postgres)
    if row is None or (role == 'rep' and row['rep'] != user['id']):
        raise core.Problem(404, 'tracking_session_not_found')
    return row


def event_window(db, company, session_id, start, end, *, postgres=False):
    points = location._rows(db, 'SELECT id,captured_at,kind,elapsed_ms,latitude,longitude,accuracy,mock '
                       'FROM location_events WHERE company=? AND session=? AND captured_at>=? AND captured_at<? '
                       'ORDER BY captured_at,id LIMIT ?', company, session_id, start, end, MAX_EVENTS + 1,postgres=postgres)
    if len(points) > MAX_EVENTS:
        raise core.Problem(422, 'tracking_analysis_limit')
    return points


def summary(db, company, user, role, session_id, *, postgres=False):
    row = readable_session(db, company, user, role, session_id,postgres=postgres)
    settings = location.session_policy(db, company, row,postgres=postgres)
    now = location.now_ms()
    start = row['started_at']
    cutoff = row['expires_at'] if row['ended_at'] is None else row['ended_at']
    end = max(start, min(cutoff, now))
    revisions = site_history(db, company, row['rep'], start, end,postgres=postgres)
    points = event_window(db, company, session_id, start, end,postgres=postgres)
    if len(revisions) > MAX_SITE_REVISIONS:
        raise core.Problem(422, 'tracking_analysis_limit')
    detection = VisitDetection(settings, revisions)
    for point in points:
        detection.observe(point)
    detection.close_visit('session_closed' if now >= cutoff else 'ongoing')
    activity = detection.activity(start, end)
    totals = Counter()
    for interval in activity:
        totals[interval['state']] += interval['end_at'] - interval['start_at']
    return {
        'session': session_id, 'policy_version': row['policy_version'], 'start_at': start, 'end_at': end,
        'active': now < cutoff, 'late_data_possible': now < cutoff + settings['offline_hours'] * 3_600_000,
        'event_count': len(points), 'visits': detection.visits, 'activity': activity,
        'activity_ms': totals, 'incidents': detection.incidents, 'incident_examples': detection.examples,
    }


def current_customer_evidence(db, company, user, role, customer, *, postgres=False):
    """Minimal own-session evidence; never creates an operational visit or exposes GPS points."""
    core.require_role(role, 'rep')
    core.permitted_customer(db, company, user, role, customer,postgres=postgres)
    now = location.now_ms()
    result = {'state': 'no_session', 'as_of': now, 'observed_duration_ms': None,
              'observed_until_at': None, 'accuracy': None}
    row = location._one(db, 'SELECT id,policy_version,started_at,expires_at,ended_at FROM tracking_sessions '
                   'WHERE company=? AND rep=? AND ended_at IS NULL AND expires_at>? AND started_at<=? '
                   'ORDER BY started_at DESC LIMIT 1', company, user['id'], now, now,postgres=postgres)
    if row is None:
        return result
    settings = location.session_policy(db, company, row,postgres=postgres)
    latest = location._one(db, 'SELECT id,captured_at,kind,accuracy,mock FROM location_events '
                      'WHERE company=? AND session=? AND captured_at>=? AND captured_at<? '
                      'ORDER BY captured_at DESC,id DESC LIMIT 1', company, row['id'], row['started_at'], now,postgres=postgres)
    if latest is None:
        return {**result, 'state': 'waiting'}
    result['observed_until_at'] = latest['captured_at']
    if now - latest['captured_at'] > 3 * settings['moving_seconds'] * 1000:
        return {**result, 'state': 'stale'}
    if invalid_reason(latest, settings):
        return {**result, 'state': 'uncertain'}
    result['accuracy'] = latest['accuracy']
    analysis = summary(db, company, user, role, row['id'],postgres=postgres)
    # If the most recent reading is outside the site, the engine can still have an
    # unresolved departure. Do not claim presence unless that reading supports it.
    visit = next((v for v in reversed(analysis['visits']) if v['customer'] == customer
                  and v['end_reason'] == 'ongoing' and v['last_event'] == latest['id']), None)
    if visit is None or not analysis['active']:
        return {**result, 'state': 'not_confirmed'}
    return {**result, 'state': 'observed', 'observed_duration_ms': visit['duration_ms'],
            'observed_until_at': visit['observed_until_at']}
