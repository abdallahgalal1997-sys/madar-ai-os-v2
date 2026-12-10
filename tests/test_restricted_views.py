import unittest
from uuid import uuid4
from http.client import HTTPConnection
from contextlib import closing
from madar import master_access, core
import test_workflows

class RestrictedViewsTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        f=self.f;self.c=f.approval;self.path='/master'+self.c+'/access'
        self.r=f.records(self.c,f.owner_b,f.rep_id)
        self.other=f.records(f.direct,f.owner_a)
        self.unassigned=f.request(self.c+'/customers',f.owner_b,{'name':'Secret unassigned','rep':None})[0]['id']
        self.order=f.request(self.c+'/orders',f.rep,self.r,uuid4())[0]['id']
    def configure(self,read,write=None,publish=True):
        f=self.f;s=f.request(self.path,f.master)[0];c=master_access.defaults()
        c['profiles']['restricted']={'name':'Restricted','base':'rep','write':write or [],'read':read}
        c['assignments'][f.rep_id]='restricted'
        d=f.request(self.path+'/draft',f.master,{'expected_version':s['active']['version'],'expected_draft':s['draft']['id'] if s['draft'] else None,'config':c})[0]['draft']
        if publish:f.request(self.path+'/publish',f.master,{'draft_id':d['id']})
        return d
    def get(self,path,cookie):
        f=self.f;con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
        try:
            con.request('GET',path,headers={'Cookie':cookie});r=con.getresponse();return r.status,r.read()
        finally:con.close()
    def test_draft_not_active_and_projection(self):
        f=self.f;d=self.configure(['customers'],publish=False)
        self.assertIn('orders',f.request(self.c,f.rep)[0]);f.request(self.path+'/publish',f.master,{'draft_id':d['id']})
        state=f.request(self.c,f.rep)[0];self.assertEqual(set(state),{'restricted','role','branding','access_config'});self.assertTrue(state['restricted'])
        rows=f.request(self.c+'/restricted-view/customers',f.rep)[0]['items'];self.assertEqual(rows,[{'name':'عميل','phone':'','address':''}])
        self.assertEqual([],f.request(self.c+'/restricted-view/customers?search=Secret',f.rep)[0]['items'])
        f.request(self.c+'/restricted-view/catalog',f.rep,expected=403)
        f.request(f.direct,f.rep,expected=404);f.request(f.direct+'/restricted-view/customers',f.rep,expected=404)
        self.assertIn('orders',f.request(self.c,f.owner_b)[0]);self.assertIn('orders',f.request(f.direct,f.owner_a)[0])
    def test_all_legacy_paths_denied_and_no_writes(self):
        f=self.f;self.configure(['customers'])
        for route in ('/reports','/business-intelligence','/finance-receivables','/receivables','/notifications','/today','/fieldwork','/procurement','/customers/'+self.r['customer']+'/profile','/customers/'+self.r['customer']+'/statement','/orders/'+self.order+'/history','/push','/stock-transfers'):
            with self.subTest(route=route):f.request(self.c+route,f.rep,expected=403)
        for path in (self.c+'/customers/'+self.r['customer']+'/print',self.c+'/orders/'+self.order+'/print',self.c+'/orders/'+self.order+'/print-with-receipts',self.c+'/sales-documents/'+self.order+'/print','/api/v1'+self.c+'/stock-dispatch-incident-report.csv'):
            self.assertEqual(self.get(path,f.rep)[0],403)
        f.request(self.c+'/orders',f.rep,self.r,uuid4(),expected=403)
        f.request(self.c+'/customers/'+self.r['customer']+'/receipts',f.rep,{'amount':100},uuid4(),expected=403)
        self.assertEqual(1,len(f.request(self.c,f.owner_b)[0]['orders']))
    def test_allowed_views_and_pagination(self):
        f=self.f; self.configure(list(master_access.READ_VIEWS))
        with closing(core.connect(f.database)) as db,core.write(db):
            for i in range(55): db.execute('INSERT INTO customers(company,id,name,rep) VALUES (?,?,?,?)',(self.c.split('/')[-1],str(uuid4()),f'Client {i:02}',f.rep_id))
        r=f.request(self.c+'/restricted-view/customers?page=1&search=Client',f.rep)[0];self.assertEqual(50,len(r['items']));self.assertTrue(r['has_more'])
        r=f.request(self.c+'/restricted-view/customers?page=2&search=Client',f.rep)[0];self.assertEqual(5,len(r['items']));self.assertFalse(r['has_more'])
        for scope,fields in [('catalog',{'name','price','category'}),('orders',{'customer','product','qty','total','status'}),('receivables',{'name','balance'})]:
            r=f.request(self.c+'/restricted-view/'+scope,f.rep)[0];self.assertTrue(r['items']);self.assertEqual(set(r['items'][0]),fields)
        for query in ('?page=0','?page=1&page=2','?bad=1'):
            f.request(self.c+'/restricted-view/customers'+query,f.rep,expected=400)
    def test_empty_scope_and_legacy_restore(self):
        f=self.f;self.configure([]);self.assertEqual(f.request(self.c,f.rep)[0]['access_config']['read'],[])
        f.request(self.c+'/restricted-view/customers',f.rep,expected=403)
        self.configure(None,['sales']);self.assertIn('orders',f.request(self.c,f.rep)[0]);f.request(self.c+'/orders',f.rep,self.r,uuid4())
    def test_invalid_scope_and_write_combination(self):
        f=self.f
        for read,write in [(['customers'],['sales']),(['unknown'],[]),(['catalog','catalog'],[])]:
            c=master_access.defaults();c['profiles']['bad']={'name':'Bad','base':'rep','read':read,'write':write};c['assignments'][f.rep_id]='bad'
            f.request(self.path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':c},expected=400)

    def test_accountant_projection_and_assignment_isolated(self):
        f=self.f
        with closing(core.connect(f.database)) as db:
            accountant=core.one(db,"SELECT user_id FROM members WHERE company=? AND role='accountant'",self.c.split('/')[-1])['user_id']
        c=master_access.defaults();c['profiles']['reader']={'name':'Read accounts','base':'accountant','write':[],'read':['receivables']};c['assignments'][accountant]='reader'
        d=f.request(self.path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':c})[0]['draft'];f.request(self.path+'/publish',f.master,{'draft_id':d['id']})
        rows=f.request(self.c+'/restricted-view/receivables',f.accountant)[0]['items'];self.assertEqual({r['name'] for r in rows},{'عميل','Secret unassigned'})
        f.request(self.c+'/restricted-view/customers',f.accountant,expected=403)
        f.request(self.c+'/chart-of-accounts',f.accountant,expected=403)
        f.request(self.c+'/expenses',f.accountant,{},uuid4(),expected=403)
        self.assertIn('orders',f.request(self.c,f.rep)[0]);f.request(f.direct,f.accountant,expected=404)
