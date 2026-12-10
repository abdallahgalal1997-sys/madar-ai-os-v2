"""LUXE candidate: real local HTTP API and isolated SQLite fixture; fetch forwarded to real HTTP API."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/madar-unified-preview')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);cid=rec['customer']
    foreign=f.records(f.direct,f.owner_a)['customer']
    f.request(c+'/products/'+rec['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':3000},uuid4())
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
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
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
        for role,cookie in [('owner',o),('accountant',f.accountant),('rep',f.rep)]:
            for w in (390,1440):
                for theme in ('classic','cloud','navy','graphite'):
                    ctx,page,errors=page_for(cookie,w,theme)
                    assert page.locator('html').get_attribute('data-theme')==theme
                    assert page.locator('.luxe-rail-link').count()==(4 if role=='rep' else 5)
                    search(page,'التقارير');bi=page.locator('.bi-workspace');bi.locator('.luxe-chart svg').wait_for(timeout=12000)
                    assert bi.get_by_text('هامش مرجعي (تقديري)',exact=True).count()==(0 if role=='rep' else 1)
                    if role=='owner':page.screenshot(path=str(OUT/f'executive-{w}-{theme}.png'))
                    bi.locator('.luxe-chart-days button').first.click();bi.locator('.bi-details').get_by_text('الحركات الأصلية ·',exact=False).wait_for();check(page,errors)
                    if w>740:
                        page.locator('.luxe-rail-link').filter(has_text='العمليات').click();assert page.locator('.v2-nav-link').filter(has_text='المبيعات').is_visible();page.locator('.luxe-collapse').click();assert page.locator('.luxe-shell').evaluate("e=>e.classList.contains('luxe-collapsed')");page.locator('.luxe-rail-link').filter(has_text='العلاقات').click()
                    else:
                        page.locator('.v2-bottom-link').filter(has_text='المزيد').click();assert page.locator('.v2-nav-link').filter(has_text='المبيعات').is_visible();page.locator('.v2-sidebar .v2-menu').click()
                    search(page,'عميل','عميل');page.locator('.crm-profile-hero').wait_for(timeout=12000)
                    assert page.locator('[data-action="customer.collection"]').count()==1
                    assert page.locator('[data-action="customer.visit"]').count()==(1 if role=='rep' else 0)
                    if role in ('owner','rep') and theme in ('classic','graphite'):page.screenshot(path=str(OUT/f'customer-{role}-{w}-{theme}.png'))
                    page.locator('[data-action="customer.collection"]').click();page.locator('.crm-dialog input[name=amount]').wait_for();check(page,errors)
                    if role=='rep' and theme=='graphite':
                        page.locator('[data-action="customer.visit"]').click();page.locator('.luxe-visit-dialog[open] .luxe-visit-identity').wait_for();assert page.locator('.luxe-visit-dialog[open] .luxe-visit-identity h3').inner_text()=='عميل'
                        page.screenshot(path=str(OUT/f'visit-{w}-{theme}.png'));check(page,errors)
                    ctx.close();print('PASS',role,w,theme,flush=True)
        # real write using UI and verify server statement, not local state
        ctx,page,errors=page_for(f.rep,390,'graphite');search(page,'عميل','عميل');page.locator('[data-action="customer.collection"]').click()
        before=f.request(c+'/customers/'+cid+'/profile',f.rep)[0]['account']['balance']
        page.locator('.crm-dialog input[name=amount]').fill('12.50');page.locator('.crm-dialog').get_by_role('button',name='تسجيل تحصيل',exact=True).click();page.get_by_text('تم تسجيل التحصيل على حساب عميل.',exact=True).first.wait_for(timeout=12000)
        after=f.request(c+'/customers/'+cid+'/profile',f.rep)[0]['account']['balance'];assert after==before-1250,(before,after);check(page,errors);ctx.close();print('PASS LIVE RECEIPT',before,after,flush=True)
        # existing frontend remains accessible by default
        ctx,page,errors=page_for(o,1440,'classic',False);assert page.locator('.luxe-shell').count()==0;check(page,errors);ctx.close();print('PASS LEGACY ROUTE',flush=True)
        # restrictive role: existing write grants authoritative, cross tenant denied by API
        cfg=master_access.defaults();cfg['profiles']={'reader':{'name':'قراءة','base':'rep','write':[]}};cfg['assignments']={f.rep_id:'reader'}
        ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];d=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':d['id']})
        ctx,page,errors=page_for(f.rep,390,'classic');search(page,'عميل','عميل');page.locator('.crm-profile-hero').wait_for();assert page.locator('[data-action="customer.collection"], [data-action="customer.order"], [data-action="customer.visit"]').count()==0;check(page,errors)
        f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':100},uuid4(),expected=403)
        f.request(f.direct+'/customers/'+foreign+'/profile',f.rep,expected=(403,404));ctx.close();print('PASS RESTRICTED WRITE AND TENANT DENIAL',flush=True)
        browser.close()
finally:f.doCleanups()
