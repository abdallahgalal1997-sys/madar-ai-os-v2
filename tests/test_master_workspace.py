import unittest
from pathlib import Path
from contextlib import closing
from madar import core, master_workspace, storage
import test_workflows

class MasterWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.path='/master'+self.f.approval+'/workspace'
    def req(self,suffix='',data=None,cookie=None,expected=200):
        return self.f.request(self.path+suffix,cookie or self.f.master,data,expected=expected)[0]
    def test_publish_preview_restore_scope(self):
        f=self.f;initial=self.req();config=initial['active']['config'];config['rep']['home']='customers';config['rep']['order'].reverse()
        draft=self.req('/draft',{'expected_version':0,'expected_draft':None,'config':config})['draft']
        self.assertEqual(f.request(f.approval,f.rep)[0]['workspace_config']['home'],'today')
        self.req('/publish',{'draft_id':'old'},expected=409)
        self.req('/publish',{'draft_id':draft['id']})
        self.assertEqual(f.request(f.approval,f.rep)[0]['workspace_config']['home'],'customers')
        self.assertEqual(f.request(f.approval,f.owner_b)[0]['workspace_config']['home'],'today')
        self.assertEqual(f.request(f.direct,f.owner_a)[0]['workspace_config']['version'],0)
        self.req('/draft',{'expected_version':0,'expected_draft':None,'config':config},expected=409)
        restore=self.req('/draft',{'expected_version':1,'expected_draft':None,'from_version':0})['draft']
        self.req('/publish',{'draft_id':restore['id']})
        self.assertEqual(self.req()['active']['config'],master_workspace.defaults());self.assertEqual(len(self.req()['history']),2)
    def test_permissions_and_validation(self):
        f=self.f
        for cookie in (f.rep,f.owner_a,f.owner_b,f.accountant):
            self.req(cookie=cookie,expected=403);self.req('/draft',{},cookie=cookie,expected=403);self.req('/publish',{},cookie=cookie,expected=403)
        config=master_workspace.defaults();config['rep']['order'].append('settings')
        self.req('/draft',{'expected_version':0,'expected_draft':None,'config':config},expected=400)
        config=master_workspace.defaults();config['owner']['order'].remove('finance')
        self.req('/draft',{'expected_version':0,'expected_draft':None,'config':config},expected=400)
        config=master_workspace.defaults();config['owner']['home']='unknown'
        self.req('/draft',{'expected_version':0,'expected_draft':None,'config':config},expected=400)
        self.req('/draft',{'expected_version':0,'expected_draft':None,'from_version':1},expected=404)
    def test_overview_only_master(self):
        f=self.f;path='/master'+f.approval+'/overview';info=f.request(path,f.master)[0]
        self.assertEqual(info['roles'],{'owner':1,'accountant':1,'rep':1});self.assertNotIn('customers',info)
        f.request(path,f.owner_b,expected=403)
    def test_upgrade(self):
        p=Path(self.f.temp.name)/'old52.sqlite3';storage.migrate(p,tuple(Path(core.__file__).with_name(n) for n in core.MIGRATIONS[:52]))
        with closing(core.connect(p)) as db,core.write(db):db.execute("INSERT INTO companies VALUES ('old','old')")
        core.initialize(p)
        with closing(core.connect(p)) as db:
            self.assertEqual(storage.schema_version(db),len(core.MIGRATIONS));self.assertEqual(master_workspace.active(db,'old')['version'],0);storage.verify_integrity(db)
