"""Candidate 43 company control browser acceptance, real HTTP bridge."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe43'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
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
            page.add_script_tag(content=js);page.locator('.master-company-card' if cookie==f.master else '.v2-page-title').first.wait_for(timeout=15000);return ctx,page,errors
        def search(page,text,kind=None):
            page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(text)
            b=page.locator('.luxe-command-results button').filter(has_text=text)
            if kind:b=b.filter(has_text=kind)
            b.first.click()
        def check(page,errors):
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),page.evaluate('[document.documentElement.scrollWidth,innerWidth]')
            assert not errors,errors
        for w,theme in [(1440,'graphite'),(390,'cloud')]:
            ctx,page,errors=page_for(o,w,theme);page.set_default_timeout(12000)
            search(page,'مركز إدارة الشركة');center=page.locator('.company43-center');center.locator('.company43-metrics').wait_for()
            center.get_by_role('button',name='سياسات التشغيل',exact=True).click()
            check(page,errors);page.screenshot(path=str(OUT/f'company-owner-{w}.png'))
            center.locator('input[name=rep_discount]').fill('12');center.locator('input[name=rep_bonus]').fill('5')
            center.get_by_role('button',name='حفظ سياسة الخصم والبونص',exact=True).click()
            center.locator('.company43-metrics').wait_for();assert f.request(c+'/company-control',o)[0]['commercial']['rep_discount_bps']==1200
            center.get_by_role('button',name='المستهدفات والحوافز',exact=True).click()
            center.locator('input[name=target]').fill('56');center.get_by_role('button',name='حفظ مستهدف الشركة',exact=True).click()
            center.locator('.company43-metrics').wait_for();assert f.request(c+'/company-control',o)[0]['visit_target']==56
            center.get_by_role('button',name='المستهدفات والحوافز',exact=True).click();check(page,errors)
            page.screenshot(path=str(OUT/f'targets-owner-{w}.png'))
            center.get_by_role('button',name='التكوين المركزي',exact=True).click();assert not center.locator('.company43-body > div:not([hidden]) form').count();check(page,errors)
            page.screenshot(path=str(OUT/f'central-owner-{w}.png'))
            center.get_by_role('button',name='المستخدمون والفرق',exact=True).click();center.get_by_text('إضافة مستخدم',exact=True).wait_for();check(page,errors)
            ctx.close();print('PASS owner',w,flush=True)
        ctx,page,errors=page_for(f.accountant,390,'cloud');search(page,'مركز إدارة الشركة');center=page.locator('.company43-center');center.wait_for();assert center.locator('form').count()==0;check(page,errors);page.screenshot(path=str(OUT/'company-accountant-390.png'));ctx.close();print('PASS accountant',flush=True)
        ctx,page,errors=page_for(f.rep,390,'graphite');assert page.locator('.company43-center').count()==0;check(page,errors);ctx.close();print('PASS rep',flush=True)
        ctx,page,errors=page_for(f.master,1440,'graphite');page.locator('input[name=company_search]').fill('approval');page.get_by_role('button',name='إدارة الشركة',exact=True).click();page.locator('.company43-master-body').wait_for();check(page,errors);page.screenshot(path=str(OUT/'company-master-1440.png'))
        page.get_by_role('button',name='الميدان والمتابعات',exact=True).click();page.get_by_role('button',name='حفظ سياسة الزيارة',exact=True).wait_for();check(page,errors)
        page.get_by_role('button',name='الإصدارات وسجل التغييرات',exact=True).click();page.get_by_text('حالة التكوين',exact=True).wait_for();check(page,errors);ctx.close();print('PASS master',flush=True)
        browser.close()
finally:f.doCleanups()
