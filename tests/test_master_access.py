import unittest
from uuid import uuid4
from pathlib import Path
from contextlib import closing
from madar import core, storage, master_access
import test_workflows

class AccessTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.path='/master'+self.f.approval+'/access'
    def config(self,c):
        f=self.f; s=f.request(self.path,f.master)[0]
        d=f.request(self.path+'/draft',f.master,{'expected_version':s['active']['version'],'expected_draft':s['draft']['id'] if s['draft'] else None,'config':c})[0]['draft']
        return d
    def publish(self,d): self.f.request(self.path+'/publish',self.f.master,{'draft_id':d['id']})
    def test_modules_and_draft_isolation(self):
        f=self.f;c=master_access.defaults();c['modules']={'procurement':False,'analytics':False};d=self.config(c)
        f.request(f.approval+'/procurement',f.owner_b)
        self.publish(d)
        for route in ('/procurement','/purchase-orders','/supplier-balances','/business-intelligence'):
            f.request(f.approval+route,f.owner_b,expected=403)
        f.request(f.approval+'/suppliers',f.owner_b,{'name':'blocked'},uuid4(),expected=403)
        f.request(f.direct+'/procurement',f.owner_a)
        f.request(f.approval+'/reports',f.owner_b)
        self.assertFalse(f.request(f.approval,f.owner_b)[0]['access_config']['modules']['analytics'])
    def test_custom_role_restriction_no_elevation(self):
        f=self.f;r=f.records(f.approval,f.owner_b,f.rep_id);c=master_access.defaults();c['profiles']={'reader':{'name':'متابعة','base':'rep','write':[]}};c['assignments']={f.rep_id:'reader'};self.publish(self.config(c))
        f.request(f.approval+'/orders',f.rep,r,uuid4(),expected=403)
        f.request(f.approval+'/field-prospects',f.rep,{},uuid4(),expected=403)
        f.request(f.approval,f.rep)
        c['profiles']['reader']['write']=['sales','customers'];self.publish(self.config(c))
        f.request(f.approval+'/orders',f.rep,r,uuid4())
        f.request(f.approval+'/customers',f.rep,{'name':'no'},uuid4(),expected=403)
        f.request(f.approval+'/field-prospects',f.rep,{},uuid4(),expected=403)
    def test_invalid_assignment_and_master_only(self):
        f=self.f
        f.request(self.path,f.owner_b,expected=403)
        f.request(self.path+'/draft',f.rep,{},expected=403)
        c=master_access.defaults();c['profiles']={'bad':{'name':'bad','base':'accountant','write':['sales']}};c['assignments']={f.rep_id:'bad'}
        f.request(self.path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':c},expected=400)
    def test_migration(self):
        p=Path(self.f.temp.name)/'old.sqlite3';storage.migrate(p,tuple(Path(core.__file__).with_name(n) for n in core.MIGRATIONS[:53]));core.initialize(p)
        with closing(core.connect(p)) as db:self.assertEqual(storage.schema_version(db),len(core.MIGRATIONS));storage.verify_integrity(db)

    def test_restore_history_as_draft_and_revalidate_membership(self):
        f=self.f; c=master_access.defaults(); c['modules']['analytics']=False
        self.publish(self.config(c))
        self.publish(self.config(master_access.defaults()))
        state=f.request(self.path,f.master)[0]
        payload={'expected_version':2,'expected_draft':None,'from_version':1}
        f.request(self.path+'/draft',f.owner_b,payload,expected=403)
        f.request(self.path+'/draft',f.master,{**payload,'from_version':999},expected=404)
        f.request(self.path+'/draft',f.master,{**payload,'from_version':True},expected=400)
        f.request(self.path+'/draft',f.master,{**payload,'config':c},expected=400)
        draft=f.request(self.path+'/draft',f.master,payload)[0]['draft']
        self.assertEqual(draft['config'],c)
        self.assertEqual(state['active'],f.request(self.path,f.master)[0]['active'])
        f.request(f.approval+'/business-intelligence',f.owner_b)
        f.request(self.path+'/draft',f.master,payload,expected=409)
        self.publish(draft)
        f.request(f.approval+'/business-intelligence',f.owner_b,expected=403)
        f.request(f.direct+'/business-intelligence',f.owner_a)
        reset=f.request(self.path+'/draft',f.master,{'expected_version':3,'expected_draft':None,'from_version':0})[0]['draft']
        self.publish(reset)
        self.assertEqual(f.request(self.path,f.master)[0]['active'],{'version':4,'config':master_access.defaults()})
        f.request(f.approval+'/business-intelligence',f.owner_b)

    def test_restore_rejects_historical_assignment_no_longer_valid(self):
        f=self.f; c=master_access.defaults(); c['profiles']={'limited':{'name':'Limited','base':'rep','write':[]}};c['assignments']={f.rep_id:'limited'}
        self.publish(self.config(c));self.publish(self.config(master_access.defaults()))
        with closing(core.connect(f.database)) as db, core.write(db):
            db.execute('UPDATE members SET role=? WHERE company=? AND user_id=?',('accountant',f.approval.split('/')[-1],f.rep_id))
        f.request(self.path+'/draft',f.master,{'expected_version':2,'expected_draft':None,'from_version':1},expected=400)
        self.assertIsNone(f.request(self.path,f.master)[0]['draft'])
