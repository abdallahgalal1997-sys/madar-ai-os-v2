import unittest
from uuid import uuid4
from madar import master_access
import test_workflows


class MobileStatusTests(unittest.TestCase):
    def setUp(self):
        self.f = test_workflows.FlowTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def test_session_memberships_and_runtime(self):
        f = self.f
        f.request('/mobile/status', expected=401)
        state = f.request('/mobile/status', f.rep)[0]
        self.assertEqual(state['status'], 'ONLINE')
        self.assertEqual(state['api_version'], 'v1')
        self.assertEqual(state['database_runtime'], 'sqlite_development')
        self.assertEqual(state['account'], 'rep@example.test')
        self.assertEqual([c['id'] for c in state['companies']], [f.approval.split('/')[-1]])
        self.assertTrue(state['companies'][0]['field_allowed'])
        path = f.approval + '/mobile/field-access'
        self.assertTrue(f.request(path, f.rep)[0]['field_allowed'])
        f.request(f.direct+'/mobile/field-access', f.rep, expected=404)
        f.request(path, expected=401)
        self.assertFalse(f.request('/mobile/status', f.owner_a)[0]['companies'][0]['field_allowed'])
        f.request('/logout', f.rep, {})
        f.request('/mobile/status', f.rep, expected=401)

    def test_notification_scope_and_permission_changes(self):
        f = self.f
        peer = f.member(f.approval, f.owner_b, 'peer-mobile', 'rep')
        peer_cookie = f.login('peer-mobile')
        order = f.request(f.approval+'/orders', f.rep,
                          f.records(f.approval, f.owner_b, f.rep_id), uuid4())[0]['id']
        f.request(f.approval+'/orders/'+order+'/approve', f.accountant, {}, uuid4())
        def company(cookie):
            return f.request('/mobile/status', cookie)[0]['companies'][0]
        self.assertGreater(company(f.rep)['notifications_unread'], 0)
        self.assertEqual(company(peer_cookie)['notifications_unread'], 0)
        cfg = master_access.defaults()
        cfg['profiles'] = {'read':{'name':'reader','base':'rep','write':[],'read':['customers']}}
        cfg['assignments'] = {f.rep_id:'read'}
        path = '/master'+f.approval+'/access'
        d = f.request(path+'/draft', f.master, {'expected_version':0,'expected_draft':None,'config':cfg})[0]['draft']
        f.request(path+'/publish', f.master, {'draft_id':d['id']})
        self.assertFalse(company(f.rep)['field_allowed'])
        self.assertFalse(f.request(f.approval+'/mobile/field-access', f.rep)[0]['field_allowed'])
        self.assertIsNone(company(f.rep)['notifications_unread'])
        self.assertTrue(company(peer_cookie)['field_allowed'])
