import unittest
from uuid import uuid4
import test_workflows


class CompanyControlTests(unittest.TestCase):
    def setUp(self):
        self.f = test_workflows.FlowTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)

    def test_owner_scope_and_live_settings(self):
        f=self.f; path=f.approval; endpoint=path+'/company-control'
        initial=f.request(endpoint,f.owner_b)[0]
        self.assertEqual(initial['visit_target'],40)
        self.assertEqual(initial['rep_targets'][0]['id'],f.rep_id)
        for cookie,status in [(f.owner_a,404),(f.master,404),(f.rep,403),(f.accountant,403)]:
            f.request(endpoint,cookie,expected=status)
        f.request(path+'/commercial-policy',f.owner_b,{'rep_discount_bps':1200,'rep_bonus_bps':500},uuid4())
        f.request(path+'/stock-transfer-settings',f.owner_b,{'approval':False},uuid4())
        f.request(path+'/field-targets',f.owner_b,{'week':initial['week'],'rep':None,'target':55},uuid4())
        p={'sales':100000,'collections':50000,'customers':4,'commission_bps':300,'bonus':5000}
        f.request(path+'/field-performance-policy',f.owner_b,{'week':initial['week'],'rep':None,'policy':p},uuid4())
        result=f.request(endpoint,f.owner_b)[0]
        self.assertEqual(result['commercial'],{'rep_discount_bps':1200,'rep_bonus_bps':500})
        self.assertFalse(result['stock_approval']);self.assertEqual(result['visit_target'],55);self.assertEqual(result['performance'],p)
        self.assertEqual(result['rep_targets'][0]['target'],55)
        other=f.request(f.direct+'/company-control',f.owner_a)[0];self.assertEqual(other['visit_target'],40);self.assertEqual(other['commercial']['rep_discount_bps'],0)
        f.request('/master'+path+'/visit-location',f.owner_b,{'required':True},expected=403)
        f.request('/master'+path+'/visit-location',f.master,{'required':True})
        self.assertTrue(f.request(endpoint,f.owner_b)[0]['visit_location_required'])
        f.request(path+'/field-targets',f.rep,{'week':initial['week'],'rep':None,'target':12},uuid4(),expected=403)
        f.request(path+'/commercial-policy',f.accountant,{'rep_discount_bps':0,'rep_bonus_bps':0},uuid4(),expected=403)
