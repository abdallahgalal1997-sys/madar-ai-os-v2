"""Candidate 12: Unified Action Engine against real isolated HTTP/SQLite."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate12')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);cid=rec['customer']
    foreign=f.records(f.direct,f.owner_a)['customer']
    f.request(c+'/products/'+rec['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':3000},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.accountant,{'amount':15000},uuid4())
    supplier=f.request(c+'/suppliers',o,{'name':'شركة التوريد','phone':'01234567890'},uuid4())[0]['id']
    other=f.request(f.direct+'/suppliers',f.owner_a,{'name':'مورد آخر','phone':''},uuid4())[0]['id']
    base=f'http://127.0.0.1:{f.server.server_port}'
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        def page_for(cookie,w,theme='classic',preview=True):
            a=f.request('/me',cookie)[0]['appearance'];dark=theme in ('navy','graphite');a.update(mode='dark' if dark else 'light');a['dark_theme' if dark else 'light_theme']=theme
            f.request('/me/appearance',cookie,a)
            ctx=browser.new_context(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce')
            page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body').encode('utf-8') if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});Object.defineProperty(window,'localStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            # Browser direct loopback navigation is blocked in this runner. Only toggle the preview selector; forward all fetches to the real HTTP server.
            js=(root/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true' if preview else 'false',1)
            page.add_script_tag(content=js);page.locator('.v2-page-title').wait_for(timeout=15000);return ctx,page,errors
        def search(page,text,kind=None):
            page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(text)
            b=page.locator('.luxe-command-results button').filter(has_text=text)
            if kind:b=b.filter(has_text=kind)
            b.first.click()
        def check(page,errors):
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),page.evaluate('[document.documentElement.scrollWidth,innerWidth]')
            assert not errors,errors
        for w in (1440,390):
            ctx,page,errors=page_for(o,w,'graphite');page.get_by_role('button',name='مركز الإجراءات',exact=True).click();d=page.get_by_role('dialog',name='مركز الإجراءات');d.wait_for();assert d.locator('.luxe-action-results [data-action="customer.order"]').count()==1;check(page,errors);page.screenshot(path=str(OUT/f'actions-{w}.png'))
            d.get_by_text('تخصيص الترتيب الشخصي',exact=True).click();d.get_by_role('button',name='ترتيب الإجراءات').click();d.get_by_role('button',name='تقديم تسجيل تحصيل').click();assert d.locator('.luxe-action-results button').first.get_attribute('data-action')=='customer.collection'
            d.get_by_role('button',name='إغلاق').click();page.get_by_role('button',name='مركز الإجراءات',exact=True).click();assert d.locator('.luxe-action-results button').first.get_attribute('data-action')=='customer.collection';d.locator('input[name=action_search]').fill('تحصيل');assert d.locator('.luxe-action-results button').count()==1;d.locator('.luxe-action-results [data-action="customer.collection"]').click();assert not d.is_visible();check(page,errors)
            search(page,'عميل','عميل');profile=page.get_by_role('dialog',name='ملف العميل الشامل');profile.locator('[data-action="customer.collection"]').wait_for();profile.get_by_role('button',name='ترتيب الإجراءات').click();profile.get_by_role('button',name='تقديم تحصيل').click();assert profile.locator('.crm-actions [data-action]').first.get_attribute('data-action')=='customer.collection';profile.get_by_role('button',name='ترتيب الإجراءات').click();page.screenshot(path=str(OUT/f'customer-actions-{w}.png'));profile.locator('[data-action="customer.collection"]').click();profile.get_by_role('textbox',name='المبلغ بالجنيه',exact=True).fill('2.00');profile.get_by_role('button',name='تسجيل تحصيل',exact=True).click();profile.locator('[data-action="customer.collection"]').wait_for();assert profile.locator('.crm-actions [data-action]').first.get_attribute('data-action')=='customer.collection';assert any(x['kind']=='receipt' and x['credit']==200 for x in f.request(c+'/customers/'+cid+'/profile',o)[0]['account']['entries']);check(page,errors);ctx.close();print('PASS global search, ordering, contextual receipt, actual write',w,flush=True)
        cfg=master_access.defaults();cfg['profiles']={'collections':{'name':'تحصيل فقط','base':'rep','write':['collections']}};cfg['assignments']={f.rep_id:'collections'};ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];draft=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':draft['id']})
        ctx,page,errors=page_for(f.rep,390,'graphite');page.get_by_role('button',name='مركز الإجراءات',exact=True).click();d=page.get_by_role('dialog',name='مركز الإجراءات');assert d.locator('.luxe-action-results [data-action="customer.order"]').count()==0;assert d.locator('.luxe-action-results [data-action="customer.collection"]').count()==1;assert d.locator('.luxe-action-results [data-action="customer.visit"]').count()==0;page.screenshot(path=str(OUT/'restricted-actions-390.png'));d.get_by_role('button',name='إغلاق').click();search(page,'عميل','عميل');profile=page.get_by_role('dialog',name='ملف العميل الشامل');profile.locator('[data-action="customer.collection"]').wait_for();assert profile.locator('[data-action="customer.order"],[data-action="customer.visit"]').count()==0;f.request(c+'/orders',f.rep,rec,uuid4(),expected=403);check(page,errors);ctx.close();print('PASS restrictive role, server rejection, scoped actions',flush=True)
        ctx,page,errors=page_for(o,1440,'classic',False);assert page.locator('.luxe-global-action').count()==0;check(page,errors);ctx.close();print('PASS legacy UI retained',flush=True);browser.close()
finally:f.doCleanups()
