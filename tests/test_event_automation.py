import unittest
from uuid import uuid4
from contextlib import closing
from pathlib import Path
from madar import core, storage, master_access
from test_workflows import FlowTests

class EventTests(unittest.TestCase):
    def setUp(self):
        self.f=FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=self.f.approval;self.p='/master'+self.c+'/event-automation'
        self.r=self.f.records(self.c,self.f.owner_b,self.f.rep_id)
    def rule(self,event='receipt.posted',**kw):
        return self.f.request(self.p+'/rules',self.f.master,{'event':event,'assigned_only':True,'due_days':2,'reason':'general','note':'متابعة تلقائية',**kw})[0]['id']
    def receipt(self):
        return self.f.request(self.c+'/customers/'+self.r['customer']+'/receipts',self.f.rep,{'amount':100},uuid4())[0]
    def state(self):return self.f.request(self.p,self.f.master)[0]
    def run_batch(self):return self.f.request(self.p+'/run',self.f.master,{'confirm':True})[0]
    def test_nonretroactive_idempotent_and_tenant(self):
        f=self.f;self.receipt();self.rule();self.assertEqual(self.state()['pending'],0)
        self.receipt(); other=f.records(f.direct,f.owner_a);f.request(f.direct+'/orders',f.owner_a,other,uuid4())
        self.assertEqual(self.state()['pending'],1);self.assertEqual(self.run_batch(),{'created':1,'skipped':0,'processed':1})
        self.assertEqual(self.run_batch()['processed'],0)
        self.assertEqual(len(f.request(self.c+'/followups',f.rep)[0]['items']),1)
        self.assertEqual(len(f.request(f.direct+'/followups',f.owner_a)[0]['items']),0)
        with closing(core.connect(f.database)) as db:storage.verify_integrity(db)
    def test_permissions_and_disable(self):
        f=self.f;rule=self.rule();self.receipt();c=master_access.defaults();c['profiles']={'limited':{'name':'limited','base':'rep','write':['collections']}};c['assignments']={f.rep_id:'limited'}
        p='/master'+self.c+'/access';s=f.request(p,f.master)[0];d=f.request(p+'/draft',f.master,{'expected_version':s['active']['version'],'expected_draft':None,'config':c})[0]['draft'];f.request(p+'/publish',f.master,{'draft_id':d['id']})
        self.assertEqual(self.run_batch()['skipped'],1);self.assertEqual(self.state()['runs'][0]['detail'],'profile_write_denied')
        self.receipt();f.request(self.p+'/rules/'+rule+'/disable',f.master,{'confirm':True});self.assertEqual(self.run_batch()['processed'],0)
        self.rule();self.assertEqual(self.state()['pending'],0)
        f.request(self.p,f.owner_b,expected=403);f.request(self.p+'/run',f.rep,{'confirm':True},expected=403)
        f.request('/master'+f.direct+'/event-automation/rules/'+rule+'/disable',f.master,{'confirm':True},expected=404)
    def test_events_and_validation(self):
        f=self.f;self.rule('invoice.posted');self.rule('visit.recorded');f.request(self.c+'/visits',f.rep,{'customer':self.r['customer']},uuid4());o=f.request(self.c+'/orders',f.rep,self.r,uuid4())[0];f.request(self.c+'/orders/'+o['id']+'/approve',f.owner_b,{},uuid4());self.assertEqual(self.run_batch()['created'],2)
        f.request(self.p+'/rules',f.master,{'event':'evil','assigned_only':True,'due_days':1,'reason':'general','note':'x'},expected=400)
        f.request(self.p+'/rules',f.master,{'event':'visit.recorded','assigned_only':True,'due_days':1,'reason':'general','note':'x'},expected=409)
        f.request(self.p+'/run',f.master,{'confirm':False},expected=400)
    def test_bounded_and_migration(self):
        self.rule();[self.receipt() for _ in range(21)];self.assertEqual(self.run_batch()['processed'],20);self.assertEqual(self.state()['pending'],1);self.assertEqual(self.run_batch()['processed'],1)
        p=Path(self.f.temp.name)/'old.sqlite';storage.migrate(p,tuple(Path(core.__file__).with_name(n) for n in core.MIGRATIONS[:55]));core.initialize(p)
        with closing(core.connect(p)) as db:self.assertEqual(storage.schema_version(db),len(core.MIGRATIONS));storage.verify_integrity(db)
    def test_worker_and_atomic_retry(self):
        from madar import automation_worker, followups
        from unittest.mock import patch
        from concurrent.futures import ThreadPoolExecutor
        self.rule();self.receipt()
        def broken(*args,**kwargs):
            raise RuntimeError('simulated interruption')
        with patch.object(followups,'create',broken):
            with self.assertRaises(RuntimeError):automation_worker.tick(self.f.database,self.c.split('/')[-1],'master@example.test')
        self.assertEqual(self.state()['pending'],1)
        with self.assertRaises(ValueError):automation_worker.tick(self.f.database,self.c.split('/')[-1],'rep@example.test')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: automation_worker.tick(self.f.database,self.c.split('/')[-1],'master@example.test'),range(2)))
        self.assertEqual(sum(r['created'] for r in results),1);self.assertEqual(self.state()['pending'],0)
