import os
import time
import unittest
from contextlib import closing
from uuid import uuid4
from madar import core, master_access
import test_workflows
import test_v102_checkpoint04 as fixture


class LiveStateHTTP(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
    def read(self,path=None,cookie=None):
        f=self.f
        return f.request((path or f.direct)+'/live-state',f.owner_a if cookie is None else cookie)[0]
    def test_recovery_and_scope(self):
        f=self.f
        initial=self.read(); snapshot=f.request(f.direct,f.owner_a)[0]
        self.assertEqual(initial['revisions'],snapshot['live_revisions'])
        other=self.read(f.approval,f.owner_b)
        data=f.records(f.direct,f.owner_a); key=uuid4()
        f.request(f.direct+'/orders',f.owner_a,data,key)
        resumed=self.read(); self.assertNotEqual(resumed['revisions']['all'],initial['revisions']['all'])
        self.assertEqual(resumed['counts'],{'customers':1,'order_lines':1,'products':1})
        self.assertEqual(other,self.read(f.approval,f.owner_b))
        f.request(f.direct+'/orders',f.owner_a,data,key);self.assertEqual(resumed,self.read())
        for cookie,status in (('',401),(f.owner_b,404),(f.rep,404)):
            f.request(f.direct+'/live-state',cookie,expected=status)
        for cookie in (f.rep,f.accountant):
            limited=self.read(f.approval,cookie);self.assertEqual(limited['scope'],'access_only');self.assertNotIn('counts',limited);self.assertNotIn('revisions',limited)
    def test_policy_and_non_outbox_event(self):
        f=self.f; before=self.read(); restricted=self.read(f.approval,f.rep)
        cfg=master_access.defaults();cfg['modules']['procurement']=False
        path='/master'+f.approval+'/access'
        draft=f.request(path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':cfg})[0]['draft']
        f.request(path+'/publish',f.master,{'draft_id':draft['id']})
        owner=self.read(f.approval,f.owner_b);self.assertEqual(owner['scope'],'access_only');self.assertNotIn('revisions',owner)
        self.assertNotEqual(restricted['access'],self.read(f.approval,f.rep)['access'])
        self.assertEqual(before,self.read())
        with closing(core.connect(f.database)) as db,core.write(db):
            actor=core.identity(db,f.owner_a.split('=',1)[1]); core.audit(db,f.direct.rsplit('/',1)[1],actor['id'],'configuration.updated','test')
        self.assertNotEqual(before['revisions']['configuration'],self.read()['revisions']['configuration'])
    def test_rollback_and_session_revocation(self):
        f=self.f; before=self.read()
        with closing(core.connect(f.database)) as db:
            with self.assertRaises(RuntimeError),core.write(db):
                actor=core.identity(db,f.owner_a.split('=',1)[1]);core.audit(db,f.direct.rsplit('/',1)[1],actor['id'],'order.created','test',{'test':True});raise RuntimeError('rollback')
        self.assertEqual(before,self.read())
        f.request('/logout',f.owner_a,{})
        f.request(f.direct+'/live-state',f.owner_a,expected=401)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL test DSN and MADAR_ENV=test required')
class LiveStatePostgres(unittest.TestCase):
    schema_prefix='madar_pilot_c07_';schema_initializer='initialize_affiliate'
    def setUp(self):
        fixture.Checkpoint04Postgres.setUp(self)
        from madar import postgres_live_state
        self.service=postgres_live_state
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            for actor in ('owner','rep'):
                self.pg.create_session(db,core.digest(actor),actor,int(time.time()),int(time.time())+3600)
    def read(self,company='a',token='owner'):
        return self.service.live_state(self.dsn,self.schema,company,token)
    def test_late_commit_lower_sequence(self):
        # One writer allocates a lower audit identity but commits after the higher one.
        with closing(self.pg.connect(self.dsn,self.schema)) as slow:
            with self.pg.write(slow):
                core.audit(slow,'a','owner','order.created','slow',{},backend=self.pg)
                with closing(self.pg.connect(self.dsn,self.schema)) as fast,self.pg.write(fast):
                    core.audit(fast,'a','owner','order.created','fast',{},backend=self.pg)
                before=self.read()
            after=self.read()
        self.assertNotEqual(before['revisions']['orders'],after['revisions']['orders'])
    def test_permission_and_tenant(self):
        self.assertEqual(self.read()['counts']['customers'],2)
        for company,token in (('b','owner'),('a','rep'),('a','invalid')):
            with self.assertRaises(core.Problem):self.read(company,token)
