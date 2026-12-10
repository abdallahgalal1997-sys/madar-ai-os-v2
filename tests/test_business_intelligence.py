import unittest
from uuid import uuid4
from madar import fieldwork
import test_workflows

class BusinessIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
    def get(self,c=None,cookie=None,query=''):
        f=self.f;return f.request((c or f.direct)+'/business-intelligence'+('?' + query if query else ''),cookie or f.owner_a)[0]
    def test_unified_document_margin_and_drill(self):
        f=self.f;c,o=f.direct,f.owner_a;r=f.records(c,o,stock=40)
        p=f.request(c+'/products',o,{'name':'Second','price':1000,'stock':10})[0]['id']
        f.request(c+'/products/'+r['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
        doc=f.request(c+'/sales-documents/orders',o,{'customer':r['customer'],'lines':[{'product':r['product'],'qty':2,'expected_unit_price':4750},{'product':p,'qty':3,'expected_unit_price':1000}],'receipt_amount':5000},uuid4())[0]
        a=self.get(query='dimension=product');x=a['current'];self.assertEqual((x['sales'],x['invoices'],x['collections'],x['missing_cost'],x['margin']),(12500,1,5000,1,7500))
        rep=f.request(c+'/reports',o)[0];self.assertEqual(x['net_sales'],rep['net_sales']);self.assertEqual(x['invoices'],rep['totals']['invoice']['count'])
        self.assertEqual(sum(g['net_sales'] for g in a['groups']),x['net_sales']);self.assertEqual(len(a['groups']),2)
        drill=self.get(query='dimension=product&group='+p);self.assertEqual(drill['count'],1);self.assertEqual(drill['items'][0]['document'],doc['id'])
        self.assertEqual(f.print_page(c+'/sales-documents/'+doc['id'],o)[0],200)
        self.assertEqual(self.get(query='kind=receipt')['count'],1)
        self.assertEqual(a['previous']['sales'],0)
        ret=f.request(c+'/orders/'+doc['lines'][0]['id']+'/returns',o,{'qty':1},uuid4())[0]['id']
        for act in ('approve','receive'): f.request(c+'/returns/'+ret+'/'+act,o,{},uuid4())
        x=self.get()['current'];self.assertEqual((x['returns'],x['net_sales'],x['margin']),(4750,7750,3750))
    def test_permissions_and_tenant(self):
        f=self.f;c,o=f.approval,f.owner_b;r=f.records(c,o,f.rep_id,stock=40)
        f.request(c+'/products/'+r['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
        order=f.request(c+'/orders',f.rep,r,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
        rep2=f.member(c,o,'another','rep');other=f.login('another');r2=f.records(c,o,rep2,stock=40)
        order=f.request(c+'/orders',other,r2,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
        a=self.get(c,f.rep,'dimension=customer');self.assertEqual(a['current']['sales'],9500);self.assertNotIn('margin',a['current']);self.assertNotIn('reference_cost',a['groups'][0]);self.assertEqual(len(a['groups']),1)
        self.assertEqual(self.get(c,f.rep,'dimension=customer&group='+r2['customer'])['count'],0)
        self.assertEqual(self.get(c,f.accountant)['current']['sales'],19000);self.assertEqual(self.get()['current']['sales'],0)
        f.request(f.direct+'/business-intelligence',f.rep,expected=404)
    def test_filter_validation(self):
        f=self.f
        for q in ('dimension=oops','kind=visit','page=0','from=2020-01-01&to=2025-01-01','group=','dimension=day&dimension=team'):
            f.request(f.direct+'/business-intelligence?'+q,f.owner_a,expected=400)
    def test_historical_team(self):
        f=self.f;c,o=f.approval,f.owner_b;r=f.records(c,o,f.rep_id,stock=40)
        team=f.request(c+'/sales-teams',o,{'name':'First'},uuid4())[0]['id']
        f.request(c+'/sales-team-members',o,{'rep':f.rep_id,'team':team},uuid4())
        order=f.request(c+'/orders',f.rep,r,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
        team2=f.request(c+'/sales-teams',o,{'name':'Second'},uuid4())[0]['id']
        f.request(c+'/sales-team-members',o,{'rep':f.rep_id,'team':team2},uuid4())
        a=self.get(c,o,'dimension=team');self.assertEqual([(x['id'],x['sales']) for x in a['groups']],[(team,9500)])
    def test_previous_period_and_pagination(self):
        from contextlib import closing
        from datetime import timedelta
        from madar import core
        f=self.f;c,o=f.direct,f.owner_a;r=f.records(c,o,stock=100)
        old=f.request(c+'/orders',o,r,uuid4())[0]
        yesterday=fieldwork.today()-timedelta(days=1)
        with closing(core.connect(f.database)) as db,core.write(db):
            db.execute('UPDATE journal SET posted_at=? WHERE company=? AND ref=?',(str(yesterday)+' 12:00:00',c.rsplit('/',1)[1],old['id']))
        for _ in range(31):
            f.request(c+'/orders',o,r,uuid4())
        a=self.get();self.assertEqual(a['current']['sales'],31*9500);self.assertEqual(a['previous']['sales'],9500)
        self.assertEqual(a['count'],31);self.assertEqual(len(a['items']),30)
        b=self.get(query='page=2');self.assertEqual(len(b['items']),1)
        self.assertNotIn(b['items'][0]['ref'],[x['ref'] for x in a['items']])
