import unittest
from datetime import timedelta
from uuid import uuid4
from contextlib import closing
from madar import core, fieldwork, storage
import test_workflows

class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.c=self.f.approval; self.o=self.f.owner_b; self.rep=self.f.rep; self.r=self.f.rep_id
        self.week=fieldwork.week_start(fieldwork.today()); self.next=self.week+timedelta(days=7)
    def get(self, day=None, cookie=None):
        return self.f.request(self.c+'/fieldwork?week='+str(day or self.week),cookie or self.o)[0]
    def target(self, target, rep=None, day=None, cookie=None, expected=200):
        return self.f.request(self.c+'/field-targets',cookie or self.o,{'week':str(day or self.week),'rep':rep,'target':target},uuid4(),expected)[0]
    def test_targets_inheritance_history_and_zero(self):
        self.assertEqual(self.get()['default_target'],40)
        self.target(55); self.target(72,self.r)
        self.assertEqual(self.get(cookie=self.rep)['target'],72)
        self.assertEqual(self.get()['default_target'],55)
        self.target(0,self.r,self.next)
        self.assertEqual(self.get(self.next,cookie=self.rep)['target'],0)
        self.assertEqual(self.get(cookie=self.rep)['target'],72)
        self.target(None,self.r,self.next+timedelta(days=7))
        self.assertEqual(self.get(self.next+timedelta(days=7),self.rep)['target'],55)
        self.assertEqual(self.get(self.week-timedelta(days=7))['default_target'],40)
        self.target(60,day=self.week-timedelta(days=7),expected=400)
    def test_target_permissions_scope_and_validation(self):
        other=self.f.member(self.f.direct,self.f.owner_a,'other','rep')
        self.target(80,other,expected=400)
        self.target(80,self.r,cookie=self.rep,expected=403)
        self.target(80,self.r,cookie=self.f.accountant,expected=403)
        for invalid in (-1,True,1.5,10001,None): self.target(invalid,expected=400)
        r2=self.f.member(self.c,self.o,'second','rep');self.target(60,r2)
        self.assertEqual(len(self.get()['targets']),2)
        self.assertEqual([r['id'] for r in self.get(cookie=self.rep)['targets']],[self.r])
        self.assertEqual(self.f.request(self.f.direct+'/fieldwork',self.f.owner_a)[0]['default_target'],40)
    def test_prospect_pipeline_and_conversion(self):
        f=self.f; path=self.c+'/field-prospects'; fields={'name':'عميل جديد','region':'المحلة','phone':'010 1234 5678','note':'زيارة'}
        p=f.request(path,self.rep,fields,uuid4())[0]['id'];step=path+'/'+p+'/advance'
        r2=f.member(self.c,self.o,'second','rep'); second=f.login('second')
        self.assertEqual(f.request(path,second)[0]['prospects'],[])
        f.request(step,second,{'status':'contacted'},uuid4(),404)
        f.request(step,self.rep,{'status':'converted'},uuid4(),409)
        f.request(step,self.rep,{'status':'contacted'},uuid4());f.request(step,self.rep,{'status':'qualified'},uuid4())
        f.request(step,self.rep,{'status':'converted'},uuid4(),403)
        key=uuid4();c=f.request(step,self.o,{'status':'converted'},key)[0]['customer'];self.assertEqual(f.request(step,self.o,{'status':'converted'},key)[0]['customer'],c)
        with closing(core.connect(f.database)) as db:
            self.assertEqual(db.execute('SELECT rep FROM customers WHERE id=?',(c,)).fetchone()[0],self.r)
            self.assertEqual(db.execute('SELECT phone FROM customer_contacts WHERE customer=?',(c,)).fetchone()[0],'01012345678')
            storage.verify_integrity(db)
        self.assertEqual(f.request(self.f.direct+'/field-prospects',self.f.owner_a)[0]['prospects'],[])
    def test_prospect_duplicates_and_validation(self):
        f=self.f; path=self.c+'/field-prospects'; fields={'name':'عميل','region':'المحلة','phone':'bad','note':''}
        f.request(path,self.rep,fields,uuid4(),400)
        f.records(self.c,self.o,self.r);fields['phone']='';p=f.request(path,self.rep,fields,uuid4())[0]['id'];step=path+'/'+p+'/advance'
        for stage in ('contacted','qualified'):f.request(step,self.rep,{'status':stage},uuid4())
        f.request(step,self.o,{'status':'converted'},uuid4(),409)
        self.assertEqual(f.request(path,self.o)[0]['prospects'][0]['status'],'qualified')
