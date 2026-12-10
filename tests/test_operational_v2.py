import unittest
from uuid import uuid4
from contextlib import closing
from madar import core
import test_workflows

class OperationalTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.c=self.f.approval; self.o=self.f.owner_b; self.rep=self.f.rep_id
        self.data=self.f.records(self.c,self.o,self.rep,stock=30)
        self.p2=self.f.request(self.c+'/products',self.o,{'name':'second','price':100,'stock':10})[0]['id']
    def batch(self,items,user=None,key=None,expected=200,direction='issue',rep=None):
        return self.f.request(self.c+'/stock-transfers/batch',user or self.o,{'rep':rep or self.rep,'direction':direction,'items':items},key or uuid4(),expected=expected)[0]
    def test_batch_replay_and_inventory(self):
        self.f.request(self.c+'/stock-transfer-settings',self.o,{'approval':False},uuid4())
        items=[{'product':self.data['product'],'qty':12},{'product':self.p2,'qty':4}]; key=uuid4()
        a=self.batch(items,key=key); self.assertEqual(a,self.batch(items,key=key)); self.assertEqual(a['count'],2)
        for t, item in zip(a['transfers'],items):
            self.f.request(self.c+'/stock-transfers/'+t['id']+'/receive',self.f.rep,{'qty':item['qty']},uuid4())
        with closing(core.connect(self.f.database)) as db:
            co=self.c.rsplit('/',1)[1]
            from madar import stock_custody
            self.assertEqual(stock_custody.position(db,co,self.p2,self.rep)['stock'],4)
            self.assertEqual(stock_custody.position(db,co,self.data['product'])['stock'],18)
            self.assertEqual(core.one(db,'SELECT COUNT(*) n FROM stock_transfers WHERE company=?',co)['n'],2)
        self.batch(items,user=self.f.rep_cookie if hasattr(self.f,'rep_cookie') else self.f.rep,expected=403)
    def test_batch_validation_rollback(self):
        self.f.request(self.c+'/stock-transfer-settings',self.o,{'approval':False},uuid4())
        a={'product':self.data['product'],'qty':5}; b={'product':self.p2,'qty':11}
        self.batch([a,b],expected=409); self.batch([a,a],expected=400)
        other=self.f.records(self.f.direct,self.f.owner_a)['product']
        self.batch([a,{'product':other,'qty':1}],expected=404)
        with closing(core.connect(self.f.database)) as db:
            co=self.c.rsplit('/',1)[1]
            self.assertEqual(core.one(db,'SELECT COUNT(*) n FROM stock_transfers WHERE company=?',co)['n'],0)
            self.assertEqual(core.one(db,'SELECT stock FROM main_stock WHERE company=? AND product=?',co,a['product'])['stock'],30)
    def test_activity_filters_and_scope(self):
        c=self.data['customer']; fresh=self.f.request(self.c+'/customers',self.o,{'name':'fresh','rep':self.rep})[0]['id']
        other=self.f.request(self.c+'/customers',self.o,{'name':'other'})[0]['id']
        order=self.f.request(self.c+'/orders',self.f.rep,self.data,uuid4())[0]['id']
        url=self.c+'/receivables?status=all'
        ids=lambda a,user=self.f.rep:[x['id'] for x in self.f.request(url+'&activity='+a,user)[0]['items']]
        self.assertEqual(set(ids('never')),{c,fresh})
        self.f.request(self.c+'/orders/'+order+'/approve',self.f.accountant,{},uuid4())
        self.assertEqual(ids('recent'),[c]); self.assertEqual(ids('never'),[fresh]); self.assertNotIn(other,ids('never'))
        with closing(core.connect(self.f.database)) as db:
            db.execute("UPDATE journal SET posted_at=datetime('now','-65 days') WHERE kind='invoice' AND ref=?",(order,));db.commit()
        self.assertEqual(ids('inactive'),[c]);self.assertEqual(ids('recent'),[])
        self.assertEqual(self.f.request(url+'&activity=inactive&days=90',self.f.rep)[0]['count'],0)
        self.f.request(url+'&activity=wrong',self.o,expected=400);self.f.request(url+'&days=0',self.o,expected=400)
    def test_import_atomic_duplicate_replay_and_scope(self):
        url=self.c+'/customers/import'; items=[{'name':'شركة جديدة','phone':'٠١٠١٢٣٤٥٦٧٨','address':'طنطا'},{'name':'عميل مستورد','phone':'','address':''}]; payload={'items':items,'rep':self.rep};key=uuid4()
        self.f.request(url,self.f.rep,payload,uuid4(),expected=403)
        self.f.request(url,self.f.accountant,payload,uuid4(),expected=403)
        result=self.f.request(url,self.o,payload,key)[0];self.assertEqual(result,self.f.request(url,self.o,payload,key)[0]);self.assertEqual(result['count'],2)
        self.f.request(url,self.o,{'rep':None,'items':[{'name':'بلا تكرار','phone':'','address':''},{'name':'مكرر الهاتف','phone':'01012345678','address':''}]},uuid4(),expected=409)
        self.f.request(url,self.o,{'rep':None,'items':[{'name':'بلا تكرار','phone':'','address':''},{'name':'عميل مستورد','phone':'','address':''}]},uuid4(),expected=409)
        rows=self.f.request(self.c+'/receivables?status=all',self.f.rep)[0]['items'];self.assertEqual(len(rows),3);self.assertIn('01012345678',[r['phone'] for r in rows]);self.assertNotIn('بلا تكرار',[r['name'] for r in rows])
        self.assertEqual(self.f.request(self.f.direct+'/receivables?status=all',self.f.owner_a)[0]['count'],0)
