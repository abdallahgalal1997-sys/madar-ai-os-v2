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
        for w in (1440,390):
            ctx,page,errors=page_for(o,w,'graphite');search(page,'نظرة عامة');page.locator('.luxe-exec-metrics').wait_for(timeout=15000)
            assert page.locator('.luxe-exec-metric').count()==3
            page.locator('.luxe-executive').screenshot(path=str(OUT/f'overview-content-{w}.png'))
            page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(OUT/f'overview-{w}.png'));check(page,errors)
            page.locator('select[name=luxe_period]').select_option('7');page.locator('.luxe-exec-output[aria-busy=false],.luxe-exec-output:not([aria-busy])').wait_for()
            page.locator('.luxe-exec-metric').nth(1).click();page.locator('.bi-details').get_by_text('الحركات الأصلية · كل الحركات · تحصيل',exact=True).wait_for();check(page,errors)
            search(page,'العملاء');page.locator('.crm-customer-row').first.wait_for();page.screenshot(path=str(OUT/f'directory-{w}.png'));check(page,errors)
            search(page,'عميل','عميل');page.locator('.crm-profile-hero').wait_for();page.screenshot(path=str(OUT/f'profile-{w}.png'));check(page,errors);page.locator('.crm-close').click()
            search(page,'المبيعات');page.locator('.luxe-order-open').first.wait_for();page.locator('.luxe-order-open').first.click();page.locator('.luxe-order-page .luxe-order-identity').wait_for();page.screenshot(path=str(OUT/f'order-{w}.png'));check(page,errors);page.locator('.luxe-order-page').get_by_role('button',name='رجوع للطلبات',exact=True).click();assert page.locator('.luxe-order-page').count()==0;check(page,errors)
            print('PASS NEW OVERVIEW, DRILL, DIRECTORY, PROFILE, ORDER',w,flush=True);ctx.close()
        ctx,page,errors=page_for(f.rep,390,'graphite');search(page,'يومي');page.locator('.luxe-day-focus').wait_for();page.screenshot(path=str(OUT/'myday-390.png'));check(page,errors);print('PASS NEW MY DAY',flush=True);ctx.close()
        browser.close()
finally:f.doCleanups()
