from unittest import TestCase
from contextlib import closing
from madar import core
import test_location


class LuxeTrackingEvidenceTests(TestCase):
    def setUp(self):
        self.loc = test_location.LocationTests()
        self.loc.setUp()
        self.addCleanup(self.loc.doCleanups)
        self.fx = self.loc.fx
        self.customer, _, _ = self.loc.tracking_site()
        self.path = self.fx.approval + '/customers/' + self.customer + '/tracking-evidence'

    def read(self):
        return self.fx.request(self.path, self.fx.rep)[0]

    def test_own_session_evidence_and_stale_readings(self):
        self.assertEqual('no_session', self.read()['state'])
        start = self.loc.start()['started_at']
        self.assertEqual('waiting', self.read()['state'])
        self.loc.clock += 155_000
        self.loc.push([self.loc.trace_point(start,s) for s in (15,45,75,105,135)])
        result = self.read()
        self.assertEqual('observed', result['state'])
        self.assertEqual(120_000,result['observed_duration_ms'])
        self.assertEqual(10,result['accuracy'])
        self.assertNotIn('latitude', str(result))
        self.loc.clock += 100_000
        result = self.read()
        self.assertEqual('stale', result['state'])
        self.assertIsNone(result['observed_duration_ms'])
        with closing(core.connect(self.fx.database)) as db:
            self.assertEqual(0,db.execute('SELECT COUNT(*) FROM visits').fetchone()[0])

    def test_no_presence_after_departure_or_mock(self):
        start = self.loc.start()['started_at']
        self.loc.clock += 190_000
        self.loc.push([self.loc.trace_point(start,s) for s in (15,45,75,105,135)])
        self.assertEqual('observed', self.read()['state'])
        self.loc.push([self.loc.trace_point(start,165,30.503)])
        self.assertEqual('not_confirmed', self.read()['state'])
        self.loc.push([self.loc.trace_point(start,180,mock=True)])
        self.assertEqual('uncertain', self.read()['state'])
        self.loc.clock += 10_000
        self.fx.request(self.loc.session+'/stop',self.fx.rep,{'device':self.loc.identity['device']},headers=self.loc.headers)
        self.assertEqual('no_session', self.read()['state'])

    def test_customer_and_role_scope(self):
        self.fx.request(self.path,self.fx.accountant,expected=403)
        self.fx.request(self.path,self.fx.owner_b,expected=403)
        self.fx.request(self.path,self.fx.owner_a,expected=404)
        self.fx.member(self.fx.approval,self.fx.owner_b,'evidence-other','rep')
        self.fx.request(self.path,self.fx.login('evidence-other'),expected=404)
        other=self.fx.records(self.fx.direct,self.fx.owner_a)['customer']
        self.fx.request(self.fx.approval+'/customers/'+other+'/tracking-evidence',self.fx.rep,expected=404)
