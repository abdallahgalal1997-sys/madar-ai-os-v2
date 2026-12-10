from madar import core
import unittest
from uuid import uuid4
from madar import master_workspace
import test_workflows

class UniversalConfigTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.path='/master'+self.f.approval+'/workspace'
    def draft(self,c):
        f=self.f;s=f.request(self.path,f.master)[0]
        return f.request(self.path+'/draft',f.master,{'expected_version':s['active']['version'],'expected_draft':s['draft']['id'] if s['draft'] else None,'config':c})[0]['draft']
    def publish(self,c):
        d=self.draft(c);self.f.request(self.path+'/publish',self.f.master,{'draft_id':d['id']})
    def test_mobile_and_contact_policy_draft_publish_restore(self):
        f=self.f;c=master_workspace.defaults();c['rep']['mobile']=['field','customers'];c['_settings']=master_workspace.settings_defaults();c['_settings']['required_contact']=['phone','address']
        d=self.draft(c)
        old=f.request(f.approval+'/customers',f.owner_b,{'name':'old','rep':f.rep_id})[0]['id']
        self.assertNotIn('mobile',f.request(f.approval,f.rep)[0]['workspace_config'])
        f.request(self.path+'/publish',f.master,{'draft_id':d['id']})
        self.assertEqual(f.request(f.approval,f.rep)[0]['workspace_config']['mobile'],['field','customers'])
        f.request(f.approval+'/customers',f.owner_b,{'name':'bad'},expected=400)
        f.request(f.approval+'/customers',f.owner_b,{'name':'bad','phone':'abc','address':'x'},expected=400)
        customer=f.request(f.approval+'/customers',f.owner_b,{'name':'new','phone':'01012345678','address':'Tanta','rep':f.rep_id})[0]['id']
        p=f.request(f.approval+'/customers/'+customer+'/profile',f.rep)[0];self.assertEqual(p['contact']['address'],'Tanta');self.assertEqual(p['required_contact'],['phone','address'])
        f.request(f.approval+'/customers/'+customer+'/profile',f.owner_b,{'phone':'','address':'Tanta','revision':1},uuid4(),expected=400)
        f.request(f.approval+'/customers/'+old+'/profile',f.rep)
        f.request(f.direct+'/customers',f.owner_a,{'name':'other'})
        self.publish(master_workspace.defaults());f.request(f.approval+'/customers',f.owner_b,{'name':'restored'})
    def test_print_and_status(self):
        f=self.f;r=f.records(f.approval,f.owner_b,f.rep_id);c=master_workspace.defaults();c['_settings']=master_workspace.settings_defaults();c['_settings']['statement_title']='كشف خاص <test>'
        self.publish(c)
        code,html=f.print_page(f.approval+'/customers/'+r['customer'],f.owner_b)
        self.assertEqual(code,200);self.assertIn('كشف خاص &lt;test&gt;',html);self.assertNotIn('<test>',html)
        path='/master'+f.approval+'/configuration-status';s=f.request(path,f.master)[0];self.assertEqual(s['workspace_version'],1);self.assertEqual(s['sqlite_schema'],len(core.MIGRATIONS))
        f.request(path,f.owner_b,expected=403)
    def test_invalid_mobile_and_config(self):
        f=self.f
        for mobile in ([],['settings'],['today','today'],['today','sales','finance','inventory','customers']):
            c=master_workspace.defaults();c['rep']['mobile']=mobile
            f.request(self.path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':c},expected=400)
        c=master_workspace.defaults();c['_settings']=master_workspace.settings_defaults();c['_settings']['required_contact']=['unknown']
        f.request(self.path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':c},expected=400)
