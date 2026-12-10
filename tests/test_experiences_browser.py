"""Opt-in browser smoke tests with disposable SQLite HTTP fixture."""
import os
import unittest
import re
from pathlib import Path
from http.client import HTTPConnection
from uuid import uuid4
from madar import master_access
from test_workflows import FlowTests

@unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in browser fixture')
class ExperiencesBrowser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.f=FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        record=self.f.records(self.f.approval,self.f.owner_b,self.f.rep_id,stock=60)
        order=self.f.request(self.f.approval+'/orders',self.f.rep,record,uuid4())[0]
        self.f.request(self.f.approval+'/orders/'+order['id']+'/approve',self.f.owner_b,{},uuid4())
        self.f.request(self.f.approval+'/customers/'+record['customer']+'/receipts',self.f.rep,{'amount':100},uuid4())
        self.p=sync_playwright().start();self.addCleanup(self.p.stop)
        self.browser=self.p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);self.addCleanup(self.browser.close)
        self.url='http://127.0.0.1:'+str(self.f.server.server_port)
    def page(self,cookie,mode='luxe',width=1440):
        ctx=self.browser.new_context(viewport={'width':width,'height':900});self.addCleanup(ctx.close)
        # Existing Candidate 44 test architecture: offline DOM, real HTTP via a
        # fixture-only bridge. Direct browser navigation may be blocked in CI.
        page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        def bridge(source,path,options):
            con=HTTPConnection('127.0.0.1',self.f.server.server_port,timeout=10)
            try:
                con.request(options.get('method','GET'),path,options.get('body'),{'Cookie':cookie,**options.get('headers',{})})
                res=con.getresponse();return {'status':res.status,'body':res.read().decode()}
            finally:con.close()
        page.expose_binding('testFetch',bridge)
        web=Path(__file__).resolve().parents[1]/'web'
        page.set_content(re.sub(r'<(?:link|script)\b[^>]*?(?:></script>|>)','',(web/'index.html').read_text()))
        for css in ('style.css','experiences.css'):page.add_style_tag(path=str(web/css))
        page.evaluate("""mode=>{for(const key of ['sessionStorage','localStorage']){const store=new Map();if(key==='localStorage')store.set('madar-ui-experience-v102',mode);Object.defineProperty(window,key,{value:{getItem:k=>store.get(k)||null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)}});}if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""",mode)
        page.add_script_tag(content=(web/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true',1))
        page.locator('.v2-shell').wait_for(timeout=20000);return page,errors
    def test_owner_modes_keep_workspace_nodes_and_navigation(self):
        before=self.f.request(self.f.approval+'/outbox-revisions',self.f.owner_b)[0]
        page,errors=self.page(self.f.owner_b)
        page.locator('.luxe-exec-metric').first.wait_for()
        page.evaluate("window.originalWorkspace=document.querySelector('#workspace-today')")
        expected=page.locator('.v2-nav-link[data-section]').count();self.assertGreater(expected,5)
        for mode in ['simple','command','productivity','luxe']:
            page.locator('.experience-picker').select_option(mode)
            self.assertEqual(page.locator('html').get_attribute('data-experience'),mode)
            self.assertTrue(page.evaluate("window.originalWorkspace===document.querySelector('#workspace-today')"))
            self.assertEqual(page.locator('.v2-nav-link[data-section]').count(),expected)
            if mode in ('simple','productivity'):
                self.assertEqual(page.locator('.v2-nav-link[data-section]:visible').count(),expected)
            self.assertEqual(page.locator('.experience-focus').is_visible(),mode in ('command','productivity'))
            if os.environ.get('MADAR_SCREENSHOTS'):page.screenshot(path=str(Path(os.environ['MADAR_SCREENSHOTS'])/(mode+'.png')))
            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'),page.evaluate('[document.documentElement.scrollWidth,innerWidth]'))
        page.locator('.experience-picker').select_option('simple');page.locator('[data-section=sales]').click();self.assertTrue(page.locator('#workspace-sales').is_visible())
        page.locator('.experience-picker').select_option('productivity');self.assertTrue(page.locator('#workspace-sales').is_visible());self.assertFalse(errors,errors)
        self.assertEqual(page.evaluate("localStorage.getItem('madar-ui-experience-v102')"),'productivity')
        self.assertEqual(before,self.f.request(self.f.approval+'/outbox-revisions',self.f.owner_b)[0])
    def test_representative_mobile_drawer_and_scoping(self):
        page,errors=self.page(self.f.rep,'command',390)
        for mode in ['command','simple','productivity','luxe']:
            page.locator('.experience-picker').select_option(mode)
            self.assertEqual(page.locator('[data-section=settings]').count(),0)
            page.locator('.v2-bottom-link').last.click();page.locator('.v2-sidebar.is-open').wait_for(state='visible',timeout=5000)
            self.assertTrue(page.locator('[data-section=sales]').is_visible());page.locator('[data-section=sales]').click();self.assertTrue(page.locator('#workspace-sales').is_visible())
            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2'),page.evaluate('[document.documentElement.scrollWidth,innerWidth]'))
        self.assertFalse(errors,errors)

    def test_read_only_all_modes_and_styles(self):
        f=self.f;cfg=master_access.defaults();cfg['profiles']['reader']={'name':'Read customers','base':'rep','read':['customers'],'write':[]};cfg['assignments'][f.rep_id]='reader'
        path='/master'+f.approval+'/access';draft=f.request(path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':cfg})[0]['draft'];f.request(path+'/publish',f.master,{'draft_id':draft['id']})
        page,errors=self.page(f.rep,'simple')
        for mode in ['simple','command','productivity','luxe']:
            page.locator('.experience-picker').select_option(mode)
            self.assertEqual(page.locator('[data-section=sales]').count(),0)
            self.assertEqual(page.locator('.experience-action').count(),0)
            self.assertEqual(page.locator('.luxe-global-action').count(),0)
        f.request(f.approval+'/orders',f.rep,{},uuid4(),expected=403)
        self.assertFalse(errors,errors)
