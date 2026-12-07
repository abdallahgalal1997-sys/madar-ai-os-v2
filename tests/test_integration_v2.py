"""Cross-module acceptance: restrictive roles and atomic commercial transactions."""
import unittest
from uuid import uuid4
from madar import master_access
import test_workflows

class IntegrationV2Tests(unittest.TestCase):
    def setUp(self):
        self.f = test_workflows.FlowTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.c, self.o = self.f.approval, self.f.owner_b
        self.r = self.f.records(self.c,self.o,self.f.rep_id,stock=20)
        self.p = self.f.request(self.c+'/products',self.o,{'name':'Other','stock':10,'price':1000})[0]['id']
        self.body = {'customer':self.r['customer'],'lines':[{'product':self.r['product'],'qty':2,'expected_unit_price':4750},{'product':self.p,'qty':3,'expected_unit_price':1000}]}
    def access(self,groups):
        f=self.f; path='/master'+self.c+'/access'; current=f.request(path,f.master)[0]
        cfg=master_access.defaults(); cfg['profiles']={'sales_only':{'name':'Sales','base':'rep','write':groups}}; cfg['assignments']={f.rep_id:'sales_only'}
        d=f.request(path+'/draft',f.master,{'expected_version':current['active']['version'],'expected_draft':None,'config':cfg})[0]['draft'];f.request(path+'/publish',f.master,{'draft_id':d['id']})
    def flow(self,approval,fulfillment):
        f=self.f; path='/master'+self.c+'/workflow';d=f.request(path+'/draft',f.master,{'expected_version':1,'approval':approval,'fulfillment':fulfillment})[0]['draft'];f.request(path+'/publish',f.master,{'draft_id':d['id']})
    def balance(self): return self.f.request(self.c+'/customers/'+self.r['customer']+'/statement',self.o)[0]['balance']
    def state(self): return self.f.request(self.c,self.o)[0]
    def test_direct_sale_collection_permission_and_atomicity(self):
        f=self.f; self.flow(False,False);self.access(['sales']);path=self.c+'/sales-documents/orders'
        key=uuid4();body={**self.body,'receipt_amount':2500}
        f.request(path,f.rep,body,key,expected=403)
        self.assertEqual(0,self.balance());self.assertEqual([],self.state()['orders']);self.assertEqual([],self.state()['sales_documents']);self.assertEqual(20,next(p['stock'] for p in self.state()['products'] if p['id']==self.r['product']))
        self.access(['sales','collections']); doc=f.request(path,f.rep,body,key)[0];self.assertEqual(12500,doc['total']);self.assertEqual(10000,self.balance())
        self.assertEqual(doc,f.request(path,f.rep,body,key)[0]);self.assertEqual(10000,self.balance());self.assertEqual(18,next(p['stock'] for p in self.state()['products'] if p['id']==self.r['product']))
        self.access(['sales']);f.request(path,f.rep,body,key,expected=403);self.assertEqual(10000,self.balance())
    def test_delivery_denial_then_success_for_legacy_and_unified(self):
        f=self.f;self.flow(True,True);self.access(['sales'])
        legacy=f.request(self.c+'/orders',f.rep,self.r,uuid4())[0]['id']
        doc=f.request(self.c+'/sales-documents/orders',f.rep,self.body,uuid4())[0]; unified=doc['lines'][0]['id']
        for oid in (legacy,unified):
            path=self.c+'/orders/'+oid
            for action,actor in [('approve',f.accountant),('ready',self.o),('ship',self.o)]: f.request(path+'/'+action,actor,{},uuid4())
            f.request(path+'/deliver',f.rep,{'receipt_amount':1000},uuid4(),expected=403)
            self.assertEqual('shipped',next(o['stage'] for o in self.state()['orders'] if o['id']==oid));self.assertEqual(0,self.balance())
        f.request(self.c+'/orders/'+legacy+'/deliver',f.rep,{},uuid4());self.assertEqual(9500,self.balance())
        self.access(['sales','collections']);key=uuid4();path=self.c+'/orders/'+unified+'/deliver'
        f.request(path,f.rep,{'receipt_amount':1000},key);f.request(path,f.rep,{'receipt_amount':1000},key);self.assertEqual(21000,self.balance())
        self.assertEqual(1,len(self.state()['sales_documents']))
