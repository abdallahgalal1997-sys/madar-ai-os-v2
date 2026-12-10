"""Workflow Studio browser tests against actual isolated HTTP/SQLite, not mock APIs."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate13')); OUT.mkdir(parents=True,exist_ok=True)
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
        for w in (1440,390):
            ctx,p,err=page_for(f.master,w);open_company(p)
            p.get_by_role('button',name='دورة البيع مسودة، معاينة، نشر وسجل إصدارات').click()
            p.locator('.workflow-live-preview').wait_for();p.locator('select[name=approval]').select_option('direct');p.locator('select[name=fulfillment]').select_option('ship')
            assert p.locator('.workflow-live-preview').get_by_text('الشحن',exact=True).count()==1
            assert p.locator('.workflow-live-preview').get_by_text('اعتماد الطلب',exact=True).count()==0
            check(p,err);p.screenshot(path=str(OUT/f'workflow-{w}.png'),full_page=True)
            if w==1440:
                p.get_by_role('button',name='حفظ مسودة الدورة').click();p.locator('input[name=confirm_workflow]').wait_for();assert f.request('/master'+c+'/workflow',f.master)[0]['active']['version']==1
            else:
                p.locator('select[name=approval]').select_option('approval');p.locator('input[name=confirm_workflow]').check();p.get_by_role('button',name='نشر دورة البيع').click();p.get_by_text('احفظ التعديلات الحالية وأكد النشر أولًا.',exact=True).wait_for();assert f.request('/master'+c+'/workflow',f.master)[0]['active']['version']==1
                p.locator('select[name=approval]').select_option('direct');p.locator('input[name=confirm_workflow]').check();p.get_by_role('button',name='نشر دورة البيع').click();p.get_by_text('لا توجد مسودة للنشر.',exact=True).wait_for();assert f.request('/master'+c+'/workflow',f.master)[0]['active']['version']==2
                p.get_by_role('button',name='استرجاع كمسودة').click();p.locator('input[name=confirm_workflow]').wait_for();data=f.request('/master'+c+'/workflow',f.master)[0];assert data['active']['version']==2 and data['draft']['approval']==1
            p.get_by_role('button',name='رجوع لإعدادات الشركة').click();p.get_by_role('button',name='الأتمتة سياسة المتابعات التلقائية للزيارات الفائتة').click();p.locator('select[name=automation_enabled]').wait_for();p.locator('select[name=automation_enabled]').select_option('on');check(p,err);p.screenshot(path=str(OUT/f'automation-{w}.png'),full_page=True)
            p.get_by_role('button',name='تطبيق سياسة المتابعة').click();p.get_by_text('أكد تطبيق سياسة المتابعة أولًا.',exact=True).wait_for();assert not f.request(c+'/followups',f.rep)[0]['automatic']
            p.locator('input[name=confirm_automation]').check();p.get_by_role('button',name='تطبيق سياسة المتابعة').click();p.get_by_text('تم تطبيق سياسة المتابعة.',exact=True).wait_for();assert f.request(c+'/followups',f.rep)[0]['automatic']
            p.locator('select[name=automation_enabled]').select_option('off');p.locator('input[name=confirm_automation]').check();p.get_by_role('button',name='تطبيق سياسة المتابعة').click();p.get_by_text('تم تطبيق سياسة المتابعة.',exact=True).wait_for();assert not f.request(c+'/followups',f.rep)[0]['automatic'];check(p,err);ctx.close();print('PASS workflow and automation',w,flush=True)
        f.request('/master'+c+'/workflow',f.owner_b,expected=403);f.request('/master'+c+'/automatic-followups',f.rep,{'enabled':True},expected=403);assert f.request('/master'+f.direct+'/workflow',f.master)[0]['active']['version']==1
        ctx,p,err=page_for(f.master,390,False);open_company(p);p.get_by_role('button',name='دورة البيع مسودة، معاينة، نشر وسجل إصدارات').click();p.get_by_text('تعديل المسودة',exact=True).wait_for();assert p.locator('.workflow-live-preview').count()==0;check(p,err);ctx.close();print('PASS legacy and authorization',flush=True)
        browser.close()
finally:f.doCleanups()
