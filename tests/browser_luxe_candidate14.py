"""Event Engine browser tests against actual isolated HTTP/SQLite, not mock APIs."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate14')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c=f.approval; access='/master'+c+'/access'; workspace='/master'+c+'/workspace'
    record=f.records(c,f.owner_b,f.rep_id)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        def page_for(cookie,w,preview=True):
            a=f.request('/me',cookie)[0]['appearance'];a.update(mode='dark',dark_theme='graphite');f.request('/me/appearance',cookie,a)
            ctx=browser.new_context(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body').encode() if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})});r=con.getresponse();return {'status':r.status,'body':r.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(content=(root/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true' if preview else 'false',1));return ctx,page,errors
        def check(p,errors):
            assert p.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),p.evaluate('[document.documentElement.scrollWidth,innerWidth]');assert not errors,errors
        def open_company(p):
            p.locator('.master-company-card').first.wait_for();p.locator('input[name=company_search]').fill('approval');p.get_by_role('button',name='إدارة الشركة').click()
        path='/master'+c+'/event-automation'
        for w,event,source in ((1440,'receipt.posted','receipt'),(390,'visit.recorded','visit')):
            ctx,p,err=page_for(f.master,w);open_company(p)
            p.get_by_role('button',name='الأتمتة سياسة المتابعات التلقائية للزيارات الفائتة').click()
            p.get_by_role('button',name='فتح محرك الأحداث').click()
            p.locator('select[name=event]').wait_for();p.locator('select[name=event]').select_option(event)
            p.locator('select[name=condition]').select_option('assigned');p.locator('input[name=note]').fill('مراجعة تجربة العميل')
            p.get_by_role('button',name='تفعيل القاعدة').click();p.get_by_text('أكد تفعيل القاعدة أولًا.',exact=True).wait_for()
            p.locator('input[name=confirm_rule]').check();p.get_by_role('button',name='تفعيل القاعدة').click();p.get_by_text('تم تفعيل القاعدة.',exact=True).wait_for()
            if source=='receipt':f.request(c+'/customers/'+record['customer']+'/receipts',f.rep,{'amount':500},uuid4())
            else:f.request(c+'/visits',f.rep,{'customer':record['customer']},uuid4())
            p.get_by_role('button',name='معالجة الأحداث').click();p.get_by_text('أكد المعالجة أولًا.',exact=True).wait_for();p.locator('input[name=confirm_drain]').check();p.get_by_role('button',name='معالجة الأحداث').click();p.get_by_text('تم إنشاء 1 متابعة وتجاوز 0 حدث.',exact=True).wait_for()
            p.get_by_text('متابعة منشأة',exact=True).first.wait_for();check(p,err);p.evaluate('window.scrollTo(0,0)');p.screenshot(path=str(OUT/f'event-engine-{w}.png'),full_page=True)
            row=p.locator('.workflow-history-row').filter(has_text={'receipt.posted':'تسجيل تحصيل','visit.recorded':'تسجيل زيارة'}[event]);row.locator('input[name=confirm_disable]').check();row.get_by_role('button',name='إيقاف القاعدة').click();p.get_by_text('تم إيقاف القاعدة.',exact=True).wait_for();check(p,err);ctx.close();print('PASS event engine',w,flush=True)
        assert len(f.request(c+'/followups',f.rep)[0]['items'])==2
        browser.close()
finally:f.doCleanups()
