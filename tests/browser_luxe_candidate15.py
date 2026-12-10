"""Candidate 15 browser verification using actual HTTP/SQLite in isolated fixture."""
import os,sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access,fieldwork
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate15'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c=f.approval;record=f.records(c,f.owner_b,f.rep_id,stock=40)
    order=f.request(c+'/orders',f.rep,record,uuid4())[0]['id']
    f.request(c+'/customers/'+record['customer']+'/receipts',f.rep,{'amount':10000},uuid4())
    hand=f.request(c+'/handovers',f.rep,{'amount':3000},uuid4())[0]['id']
    item=f.request(c+'/weekly-plan-items',f.rep,{'customer':record['customer'],'date':fieldwork.today().isoformat()},uuid4())[0]
    f.request(c+'/weekly-plans/'+item['plan']+'/submit',f.rep,{},uuid4())
    notices={n['kind']:n for n in f.request(c+'/notifications',f.owner_b)[0]['items']}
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
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});Object.defineProperty(window,'localStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(content=(root/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true' if preview else 'false',1));page.locator('.v2-page-title').wait_for(timeout=15000);return ctx,page,errors
        def check(p,errors):
            assert p.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),p.evaluate('[document.documentElement.scrollWidth,innerWidth]');assert not errors,errors
        for w in (1440,390):
            ctx,p,errors=page_for(f.owner_b,w)
            p.get_by_role('button',name='فتح الإشعارات',exact=True).click()
            p.locator('.luxe-notice-row').first.wait_for();check(p,errors)
            p.screenshot(path=str(OUT/f'notifications-{w}.png'),full_page=True)
            p.locator('select[name=notice_category]').select_option('sales')
            p.wait_for_function("document.querySelectorAll('.luxe-notice-row').length===1")
            p.locator(f'[data-notice-id="{notices["order.created"]["id"]}"]').get_by_role('button',name='فتح التفاصيل').click()
            dialog=p.get_by_role('dialog',name='ملف الطلب');dialog.wait_for();assert order[:8] in dialog.inner_text();dialog.get_by_role('button',name='إغلاق').click()
            p.get_by_role('button',name='فتح الإشعارات',exact=True).click();p.locator('select[name=notice_category]').select_option('finance')
            p.locator(f'[data-notice-id="{notices["handover.requested"]["id"]}"]').get_by_role('button',name='فتح التفاصيل').click()
            p.locator(f'[data-notice-subject="{hand}"].notice-focused').wait_for();check(p,errors)
            p.get_by_role('button',name='فتح الإشعارات',exact=True).click();p.locator('select[name=notice_category]').select_option('field')
            p.locator(f'[data-notice-id="{notices["plan.submit"]["id"]}"]').get_by_role('button',name='فتح التفاصيل').click()
            p.locator(f'[data-notice-subject="{item["plan"]}"].notice-focused').wait_for();check(p,errors);ctx.close();print('PASS owner inbox filters and exact order, handover, weekly plan',w,flush=True)
        ep='/master'+c+'/event-automation'
        f.request(ep+'/rules',f.master,{'event':'receipt.posted','assigned_only':True,'due_days':2,'reason':'general','note':'مراجعة آلية للعميل'})
        f.request(c+'/customers/'+record['customer']+'/receipts',f.rep,{'amount':500},uuid4());f.request(ep+'/run',f.master,{'confirm':True})
        ctx,p,errors=page_for(f.rep,390);p.get_by_role('button',name='فتح الإشعارات',exact=True).click();p.locator('.luxe-notice-row').filter(has_text='متابعة جديدة من الأتمتة').wait_for();p.screenshot(path=str(OUT/'automation-notice-390.png'),full_page=True)
        p.locator('.luxe-notice-row').filter(has_text='متابعة جديدة من الأتمتة').get_by_role('button',name='فتح التفاصيل').click();d=p.get_by_role('dialog',name='ملف العميل الشامل');d.get_by_text('مراجعة آلية للعميل',exact=False).first.wait_for();check(p,errors);ctx.close();print('PASS automatic followup notice opens customer tasks',flush=True)
        browser.close()
finally:f.doCleanups()
