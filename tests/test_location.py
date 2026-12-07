from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

import test_workflows
from madar import core, location, operations, postgres_migration, storage, tracking_route


def unique():
    return str(uuid4())


class LocationTests(TestCase):
    def setUp(self):
        fixture = test_workflows.FlowTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.fx = fixture
        self.path = fixture.approval + '/location'
        self.company = fixture.approval.rsplit('/', 1)[-1]
        self.policy = '/master/companies/' + self.company + '/location-policy'
        self.clock = int(datetime(2026, 12, 6, 9, tzinfo=location.CAIRO).timestamp() * 1000)
        timer = patch('madar.location.now_ms', side_effect=lambda: self.clock)
        timer.start()
        self.addCleanup(timer.stop)

    def configure(self, data):
        return self.fx.request(self.policy, self.fx.master, data)[0]

    def start(self):
        self.configure({'enabled': True})
        device = self.fx.request(self.path + '/devices', self.fx.rep, {})[0]
        self.headers = {'X-Madar-Device': device['credential']}
        self.session = self.path + '/sessions/' + unique()
        self.identity = {'device': device['id'], 'session': self.session.rsplit('/', 1)[-1]}
        return self.fx.request(self.path + '/sessions', self.fx.rep, self.identity, headers=self.headers)[0]

    def push(self, entries, expected=200, *, endpoint=None, user=None, headers=None):
        return self.fx.request((endpoint or self.session) + '/events', user or self.fx.rep,
                               {'device': self.identity['device'], 'events': entries},
                               expected=expected, headers=self.headers if headers is None else headers)[0]

    def point(self, time):
        return {'id': unique(), 'captured_at': time, 'kind': 'point', 'latitude': 30.5,
                'longitude': 31.5, 'accuracy': 20.5, 'elapsed_ms': 400, 'mock': False}

    def test_work_hours_and_policy_versions(self):
        self.fx.request(self.policy, self.fx.owner_b, expected=403)
        self.fx.request(self.path + '/devices', self.fx.rep, {}, expected=403)
        row = self.start()
        self.assertEqual(1, row['policy_version'])
        self.assertEqual(9 * 3600_000, row['expires_at'] - row['started_at'])
        next_policy = self.configure({'entry_radius': 110, 'version': 1})
        self.assertEqual(2, next_policy['version'])
        self.fx.request(self.policy, self.fx.master, {'version': 1, 'entry_radius': 115}, expected=409)
        replay = self.fx.request(self.path + '/sessions', self.fx.rep, self.identity, headers=self.headers)[0]
        self.assertEqual(100, replay['policy']['entry_radius'])
        self.clock += 60_000
        self.configure({'enabled': False})
        replay = self.fx.request(self.path + '/sessions', self.fx.rep, self.identity, headers=self.headers)[0]
        self.assertFalse(replay['active'])
        self.assertEqual(self.clock, replay['ended_at'])
        self.configure({'enabled': True, 'work_start_minute': 600})
        self.fx.request(self.path + '/sessions', self.fx.rep, {**self.identity, 'session': unique()},
                        expected=403, headers=self.headers)

    def test_historical_sync_at_stop_with_concurrent_idempotency(self):
        row = self.start()
        self.clock += 120_000
        event = self.point(row['started_at'] + 1)
        with ThreadPoolExecutor(max_workers=2) as executor:
            result = list(executor.map(lambda _: self.push([event]), range(2)))
        self.assertEqual({'accepted', 'duplicate'}, {reply['events'][0]['status'] for reply in result})
        cutoff = self.clock
        self.fx.request(self.session + '/stop', self.fx.rep, {'device': self.identity['device'], 'stopped_at': cutoff},
                        headers=self.headers)
        self.clock += 6 * 3600_000
        historical = self.point(cutoff - 1)
        self.assertEqual('accepted', self.push([historical])['events'][0]['status'])
        self.push([self.point(cutoff)], expected=400)
        self.clock += 8 * 24 * 3600_000
        self.assertEqual('duplicate', self.push([historical])['events'][0]['status'])
        self.push([self.point(cutoff - 2)], expected=409)

    def test_reauthentication_preserves_offline_stop_and_unacknowledged_events(self):
        row = self.start()
        self.clock += 90_000
        cutoff = self.clock
        self.fx.request('/logout', self.fx.rep, {})
        self.clock += 3600_000
        endpoint = self.session + '/stop'
        payload = {'device': self.identity['device'], 'stopped_at': cutoff}
        self.fx.request(endpoint, self.fx.rep, payload, headers=self.headers, expected=401)
        renewed = self.fx.login('rep')
        for _ in range(2):
            result = self.fx.request(endpoint, renewed, payload, headers=self.headers)[0]
            self.assertFalse(result['active'])
            self.assertEqual(cutoff, result['ended_at'])
        event = self.point(row['started_at'] + 10_000)
        self.assertEqual('accepted', self.push([event], user=renewed)['events'][0]['status'])
        self.assertEqual('duplicate', self.push([event], user=renewed)['events'][0]['status'])
        self.push([self.point(cutoff + 1)], user=renewed, expected=400)

    def tracking_site(self, name='عميل تحليل', latitude=30.5):
        customer = self.fx.request(self.fx.approval + '/customers', self.fx.owner_b,
                                   {'name': name, 'rep': self.fx.rep_id})[0]['id']
        url = self.fx.approval + '/customers/' + customer + '/tracking-sites'
        data = {'id': unique(), 'version': 0, 'label': 'موقع الفرع', 'latitude': latitude,
                'longitude': 31.5, 'active': True, 'reason': 'عينة اختبار'}
        self.fx.request(url, self.fx.owner_b, data)
        return customer, url, data

    def trace_point(self, start, second, latitude=30.5, **settings):
        return {**self.point(start + second * 1000), 'latitude': latitude,
                'elapsed_ms': second * 1000 + 500, 'accuracy': 10, **settings}

    def test_analysis_uses_historical_site_and_session_policy_for_offline_arrival_and_departure(self):
        customer, site_url, site = self.tracking_site()
        start = self.start()['started_at']
        self.clock += 600_000
        self.fx.request(site_url, self.fx.owner_b,
                        {**site, 'version': 1, 'latitude': 31, 'reason': 'تغيير الموقع'})
        self.configure({'minimum_visit_seconds': 360})
        points = [self.trace_point(start, second) for second in range(15, 316, 30)]
        points.extend(self.trace_point(start, second, 30.503) for second in (345, 375, 405))
        self.push(list(reversed(points)))
        cutoff = start + 500_000
        self.fx.request(self.session + '/stop', self.fx.rep,
                        {'device': self.identity['device'], 'stopped_at': cutoff}, headers=self.headers)
        endpoint = self.session + '/analysis'
        result = self.fx.request(endpoint, self.fx.rep)[0]
        self.assertEqual(result, self.fx.request(endpoint, self.fx.owner_b)[0])
        self.assertFalse(result['active'])
        self.assertTrue(result['late_data_possible'])
        self.assertEqual(len(points), result['event_count'])
        visit, = result['visits']
        self.assertEqual(customer, visit['customer'])
        self.assertEqual(1, visit['site_version'])
        self.assertEqual('موقع الفرع', visit['site_label'])
        self.assertEqual('automatically_verified', visit['status'])
        self.assertEqual(start + 15_000, visit['arrival_at'])
        self.assertEqual(start + 345_000, visit['departure_at'])
        self.assertEqual(start + 315_000, visit['observed_until_at'])
        self.assertEqual(300_000, visit['duration_ms'])
        self.assertEqual(300_000, result['activity_ms']['in_visit'])
        self.assertEqual(cutoff - start, sum(result['activity_ms'].values()))
        self.assertNotIn('latitude', str(result))
        with closing(core.connect(self.fx.database)) as db:
            self.assertEqual(0, db.execute('SELECT COUNT(*) FROM visits').fetchone()[0])
        self.fx.request(endpoint, self.fx.accountant, expected=403)
        self.fx.request(endpoint, self.fx.owner_a, expected=404)
        self.fx.member(self.fx.approval, self.fx.owner_b, 'analysis-other', 'rep')
        self.fx.request(endpoint, self.fx.login('analysis-other'), expected=404)

    def test_analysis_ignores_overlap_and_breaks_on_mock_observations_and_gaps(self):
        self.tracking_site()
        _, overlapping_url, overlap = self.tracking_site('عميل متداخل', 30.50008)
        start = self.start()['started_at']
        self.clock += 45_000
        self.fx.request(overlapping_url, self.fx.owner_b,
                        {**overlap, 'active': False, 'version': 1, 'reason': 'تعطيل الموقع'})
        self.clock = start + 800_000
        points = [self.trace_point(start, second) for second in (5, 35, 60, 90, 120, 150, 180)]
        points.append(self.trace_point(start, 210, mock=True))
        points.extend(self.trace_point(start, second) for second in (240, 270, 300, 330, 360, 490, 520))
        points.append(self.trace_point(start, 550, elapsed_ms=1))
        self.push(points)
        result = self.fx.request(self.session + '/analysis', self.fx.rep)[0]
        self.assertEqual(2, result['incidents']['overlapping_sites'])
        self.assertEqual(1, result['incidents']['mock_location'])
        self.assertEqual(1, result['incidents']['tracking_gap'])
        self.assertEqual(1, result['incidents']['clock_discontinuity'])
        self.assertEqual(['mock_location', 'tracking_gap'], [visit['end_reason'] for visit in result['visits']])
        for visit in result['visits']:
            self.assertEqual('incomplete', visit['status'])
            self.assertIsNone(visit['departure_at'])
        self.assertEqual(800_000, sum(result['activity_ms'].values()))

    def test_route_is_owner_only_and_preserves_interruption_boundaries_with_offline_ordering(self):
        start = self.start()['started_at']
        self.clock = start + 500_000
        points = [self.trace_point(start, t, latitude=30.5+t*0.00001) for t in (10, 40, 70)]
        points.append(self.trace_point(start, 90, latitude=40, mock=True))
        points.extend(self.trace_point(start, t, latitude=30.503+t*0.00001) for t in (110, 140, 300, 330))
        self.push(list(reversed(points)))
        endpoint = self.session + '/route'
        report = self.fx.request(endpoint, self.fx.owner_b)[0]
        self.assertEqual(7, report['source_points'])
        self.assertEqual(3, report['source_segments'])
        self.assertEqual({'mock_location':1,'tracking_gap':1}, report['incidents'])
        seconds = [[(point['captured_at']-start)//1000 for point in segment] for segment in report['segments']]
        self.assertEqual([[10,40,70],[110,140],[300,330]], seconds)
        self.assertEqual({'latitude','longitude','captured_at'}, set(report['segments'][0][0]))
        for cookie, expected in ((self.fx.rep,403),(self.fx.accountant,403),(self.fx.owner_a,404)):
            self.fx.request(endpoint, cookie, expected=expected)
        other = endpoint.replace(self.fx.approval,self.fx.direct)
        self.fx.request(other,self.fx.owner_a,expected=404)

    def test_route_sampling_keeps_first_and_last_and_does_not_merge_segments(self):
        segments = [list(range(segment*4000, segment*4000+4000)) for segment in range(3)]
        sampled = tracking_route.limits(segments)
        self.assertEqual(tracking_route.POINT_LIMIT, sum(map(len,sampled)))
        self.assertEqual([(segment[0],segment[-1]) for segment in segments],
                         [(segment[0],segment[-1]) for segment in sampled])
        many = [[segment*2,segment*2+1] for segment in range(900)]
        sampled = tracking_route.limits(many)
        self.assertEqual(tracking_route.POINT_LIMIT, sum(map(len,sampled)))
        self.assertEqual(many[0], sampled[0])
        self.assertEqual(many[-1], sampled[-1])
        self.assertTrue(all(segment in many for segment in sampled))

    def test_owner_tracking_report_filters_and_distinguishes_live_from_stale_data(self):
        self.tracking_site()
        start = self.start()['started_at']
        endpoint = self.path + '/sessions'
        empty = self.fx.request(endpoint, self.fx.owner_b)[0]
        self.assertEqual('waiting', empty['items'][0]['fix_state'])
        self.assertIsNone(empty['items'][0]['last_event_at'])
        self.clock += 30_000
        self.push([self.trace_point(start, 15)])
        fresh = self.fx.request(endpoint + '?state=active&rep=' + self.fx.rep_id, self.fx.owner_b)[0]['items'][0]
        self.assertEqual('recent', fresh['fix_state'])
        self.assertEqual(start + 15_000, fresh['last_event_at'])
        self.assertEqual(self.clock, fresh['last_event_received_at'])
        self.assertEqual({'id', 'rep_email', 'started_at', 'ended_at', 'active', 'fix_state', 'last_event_at',
                          'last_event_received_at'}, fresh.keys())
        self.clock += 180_000
        stale = self.fx.request(endpoint, self.fx.owner_b)[0]['items'][0]
        self.assertEqual('stale', stale['fix_state'])
        status = {'id': unique(), 'kind': 'gps_disabled', 'captured_at': self.clock - 1}
        self.push([status])
        self.assertEqual('interrupted', self.fx.request(endpoint, self.fx.owner_b)[0]['items'][0]['fix_state'])
        self.fx.request(self.session + '/stop', self.fx.rep, {'device': self.identity['device']}, headers=self.headers)
        self.assertEqual([], self.fx.request(endpoint + '?state=active', self.fx.owner_b)[0]['items'])
        ended = self.fx.request(endpoint + '?state=closed', self.fx.owner_b)[0]['items'][0]
        self.assertEqual(self.clock, ended['ended_at'])
        self.assertEqual('closed', ended['fix_state'])
        for cookie, expected in ((self.fx.rep, 403), (self.fx.accountant, 403), (self.fx.owner_a, 404)):
            self.fx.request(endpoint, cookie, expected=expected)
        for query in ('?from=2026-12-06&to=2027-01-06', '?state=draft', '?page=0', '?rep=unknown',
                      '?state=active&state=closed'):
            self.fx.request(endpoint + query, self.fx.owner_b, expected=400)
        self.assertEqual([], self.fx.request(endpoint + '?from=2026-12-05', self.fx.owner_b)[0]['items'])

    def test_owner_tracking_report_paginates_and_uses_session_start_date(self):
        start = self.start()['started_at']
        extra = [unique() for _ in range(26)]
        device = self.identity['device']
        with closing(core.connect(self.fx.database)) as db, core.write(db):
            db.executemany('INSERT INTO tracking_sessions VALUES (?,?,?,?,?,?,?,?)', [
                (self.company, session, self.fx.rep_id, device, 1, start-index*1000,
                 start-index*1000+900, start-index*1000+900) for index, session in enumerate(extra, 1)])
        endpoint = self.path + '/sessions'
        first = self.fx.request(endpoint, self.fx.owner_b)[0]
        second = self.fx.request(endpoint + '?page=2', self.fx.owner_b)[0]
        self.assertTrue(first['has_next'])
        self.assertFalse(second['has_next'])
        self.assertEqual([self.identity['session'], *extra], [row['id'] for row in first['items']+second['items']])
        self.assertEqual([], self.fx.request(endpoint.replace(self.fx.approval,self.fx.direct),
                                             self.fx.owner_a)[0]['items'])

    def test_analysis_does_not_verify_an_arrival_without_enough_continuous_dwell(self):
        self.tracking_site()
        start = self.start()['started_at']
        self.clock += 650_000
        inside = (30, 60, 90, 120, 150)
        outside = (180, 210, 240)
        self.push([self.trace_point(start, second) for second in inside]
                  + [self.trace_point(start, second, 30.503) for second in outside])
        result = self.fx.request(self.session + '/analysis', self.fx.rep)[0]
        visit, = result['visits']
        self.assertEqual('unverified', visit['status'])
        self.assertEqual(1, result['incidents']['short_visit'])
        self.assertEqual(120_000, visit['duration_ms'])
        self.assertEqual(start + 180_000, visit['departure_at'])

    def test_batch_rollback_and_invalid_points(self):
        row = self.start()
        self.clock += 500
        event = self.point(row['started_at'])
        malformed = {**self.point(row['started_at']), 'latitude': 'nan'}
        self.push([event, malformed], expected=400)
        self.assertEqual('accepted', self.push([event])['events'][0]['status'])
        self.push([{**event, 'accuracy': 10}], expected=409)
        self.push([{**event, 'id': unique(), 'captured_at': self.clock + 1}], expected=400)
        with closing(core.connect(self.fx.database)) as db:
            self.assertEqual(1, db.execute('SELECT COUNT(*) FROM location_events').fetchone()[0])
            self.assertEqual(0, db.execute("SELECT COUNT(*) FROM outbox WHERE event LIKE 'location.session%'").fetchone()[0])

    def test_membership_identity_and_device_revocation(self):
        row = self.start()
        self.clock += 2000
        event = self.point(row['started_at'])
        other_id = self.fx.member(self.fx.approval, self.fx.owner_b, 'other', 'rep')
        self.assertNotEqual(other_id, self.fx.rep_id)
        other = self.fx.login('other')
        self.push([event], expected=403, user=other)
        self.push([event], expected=403, headers={})
        cross = self.session.replace(self.fx.approval, self.fx.direct)
        self.push([event], expected=404, endpoint=cross)
        self.push([event], expected=403, user=self.fx.accountant)
        device = self.path + '/devices/' + self.identity['device'] + '/revoke'
        self.fx.request(device, other, {}, expected=404)
        self.fx.request(device, self.fx.owner_b, {})
        self.push([event], expected=403)
        with closing(core.connect(self.fx.database)) as db:
            record = db.execute('SELECT credential_hash FROM location_devices').fetchone()
            self.assertEqual(core.digest(self.headers['X-Madar-Device']), record[0])
        old_device, old_headers = self.identity['device'], self.headers
        replacement = self.start()
        self.assertNotEqual(old_device, self.identity['device'])
        new_event = self.point(replacement['started_at'])
        self.clock += 500
        self.push([new_event], expected=403, headers=old_headers)
        self.assertEqual('accepted', self.push([new_event])['events'][0]['status'])

    def test_customer_sites_with_revision_overlap_and_scope(self):
        self.configure({'enabled': True})
        assigned = self.fx.request(self.fx.approval + '/customers', self.fx.owner_b, {'name': 'عميل', 'rep': self.fx.rep_id})[0]['id']
        unassigned = self.fx.request(self.fx.approval + '/customers', self.fx.owner_b, {'name': 'عميل آخر'})[0]['id']
        url = self.fx.approval + '/customers/' + assigned + '/tracking-sites'
        other = self.fx.approval + '/customers/' + unassigned + '/tracking-sites'
        site = {'id': unique(), 'version': 0, 'label': 'فرع ١', 'latitude': 30.5, 'longitude': 31.5,
                'active': True, 'reason': 'إضافة'}
        self.fx.request(url, self.fx.rep, site, expected=403)
        self.fx.request(other, self.fx.rep, expected=404)
        self.fx.request(url, self.fx.accountant, expected=403)
        self.fx.request(url, self.fx.owner_b, site)
        overlap = self.fx.request(other, self.fx.owner_b, site)[0]
        self.assertEqual([{'id': site['id'], 'customer': assigned}], overlap['overlaps'])
        edit = {**site, 'version': 1, 'reason': 'تصحيح', 'latitude': 30.5001}
        for _ in range(2):
            self.assertEqual(2, self.fx.request(url, self.fx.owner_b, edit)[0]['version'])
        self.fx.request(url, self.fx.owner_b, {**edit, 'latitude': 30.7}, expected=409)
        result = self.fx.request(url, self.fx.owner_b)[0]
        self.assertEqual([2, 1], [item['version'] for item in result['history']])
        self.assertEqual([], self.fx.request(url, self.fx.rep)[0]['history'])
        self.assertEqual(30.5, result['history'][1]['latitude'])

    def test_sqlite_upgrade_backup_restore_and_pilot_guard(self):
        legacy = self.fx.database.with_name('legacy.sqlite3')
        storage.migrate(legacy, tuple(Path(core.__file__).with_name(name) for name in core.MIGRATIONS[:47]))
        before = self.fx.database.with_name('before.sqlite3')
        self.assertEqual(47, operations.snapshot(legacy, before))
        self.assertEqual(47, postgres_migration.preflight(before)['source_schema'])
        core.initialize(legacy)
        core.initialize(legacy)
        self.assertEqual(len(core.MIGRATIONS), operations.verify(legacy))
        self.assertEqual(47, operations.verify(before))
        row = self.start()
        self.clock += 500
        point = self.point(row['started_at'])
        self.push([point])
        backup = self.fx.database.with_name('snapshot.sqlite3')
        restored = self.fx.database.with_name('restored.sqlite3')
        self.assertEqual(len(core.MIGRATIONS), operations.snapshot(self.fx.database, backup))
        self.assertEqual(len(core.MIGRATIONS), operations.snapshot(backup, restored, restore=True))
        with closing(core.connect(restored)) as db:
            self.assertEqual(point['id'], db.execute('SELECT id FROM location_events').fetchone()[0])
            self.assertEqual(0, db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0])
        # Current schema is outside the pilot's supported schema 47/48.
        with self.assertRaisesRegex(ValueError, 'requires a SQLite schema 47 or 48 snapshot'):
            postgres_migration.preflight(backup)
