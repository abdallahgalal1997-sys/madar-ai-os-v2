"""Candidate 30: My Day live HTTP/SQLite acceptance and role-scoped metrics."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate30')); OUT.mkdir(parents=True,exist_ok=True)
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
        from madar import fieldwork
        day=fieldwork.today().isoformat()
        plan_item=f.request(c+'/weekly-plan-items',f.rep,{'customer':cid,'date':day},uuid4())[0]
        plan=c+'/weekly-plans/'+plan_item['plan'];f.request(plan+'/submit',f.rep,{},uuid4());f.request(plan+'/approve',o,{},uuid4())
        for i in range(7):
            f.request(c+'/followups',f.rep,{'customer':cid,'date':day,'reason':'collection' if i<3 else 'general','note':'اختبار مهمة '+str(i)},uuid4())
        flow='/master'+c+'/workflow';draft=f.request(flow+'/draft',f.master,{'expected_version':1,'approval':True,'fulfillment':True})[0];f.request(flow+'/publish',f.master,{'draft_id':draft['draft']['id']})
        delivery=f.request(c+'/orders',o,{**rec,'expected_delivery_on':day},uuid4())[0]['id']
        for step in ('approve','ready','ship'):f.request(c+'/orders/'+delivery+'/'+step,o,{},uuid4())
        for w,theme in [(1440,'graphite'),(390,'graphite'),(390,'cloud')]:
            ctx,page,errors=page_for(f.rep,w,theme)
            dayview=page.locator('.luxe-day-workspace');dayview.locator('[data-day-metric=sales]').wait_for()
            report=f.request(c+'/reports?from='+day+'&to='+day,f.rep)[0];today=f.request(c+'/today',f.rep)[0]
            expected=page.evaluate('(n)=>new Intl.NumberFormat("ar-EG-u-nu-latn",{style:"currency",currency:"EGP"}).format(n/100)',report['net_sales'])
            assert dayview.locator('[data-day-metric=sales] strong').inner_text()==expected
            assert dayview.locator('[data-day-metric=visits] strong').inner_text()==str(today['completed_planned'])+' / '+str(today['planned_count'])
            expected=page.evaluate('(n)=>new Intl.NumberFormat("ar-EG-u-nu-latn",{style:"currency",currency:"EGP"}).format(n/100)',today['collected'])
            assert dayview.locator('[data-day-metric=collection] strong').inner_text()==expected
            page.screenshot(path=str(OUT/f'day-{theme}-{w}.png'));check(page,errors);print('PASS accurate daily KPIs',w,theme,flush=True)
            dayview.locator('[data-day-task=followups] > summary').click();assert dayview.locator('.luxe-day-task-content .luxe-followup-card').count()==7
            dayview.locator('[data-day-filter=collection]').click();assert dayview.locator('.luxe-day-task-content .luxe-followup-card').count()==3
            dayview.locator('input[name=day_task_search]').fill('اختبار مهمة 1');assert dayview.locator('.luxe-day-task-content .luxe-followup-card').count()==1
            page.screenshot(path=str(OUT/f'followups-{theme}-{w}.png'));check(page,errors);print('PASS complete list and filters',w,theme,flush=True)
            dayview.locator('[data-day-task=followups] > summary').click();dayview.locator('.luxe-day-close-review').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();assert 'لا يوجد إقفال يوم مستقل' in popup.inner_text();page.screenshot(path=str(OUT/f'review-{theme}-{w}.png'));popup.get_by_role('button',name='إغلاق العملية').click();assert not popup.count()
            dayview.locator('.luxe-day-custody button').click();popup.wait_for();assert popup.get_by_role('button',name='طلب تسليم',exact=True).is_visible();popup.get_by_role('button',name='إغلاق العملية').click();check(page,errors);print('PASS review and existing handover popup',w,theme,flush=True)
            dayview.locator('.luxe-day-start').click();dialog=page.locator('.luxe-visit-dialog[open]');dialog.wait_for();dialog.locator('.luxe-visit-back').click();dayview.locator('.luxe-day-start').get_by_text('استئناف الزيارة',exact=True).click();dialog.wait_for();dialog.locator('.luxe-visit-back').click();check(page,errors);print('PASS visit launch and resume',w,theme,flush=True)
            if theme=='cloud':
                dayview.locator('[data-day-task=deliveries] > summary').click();dayview.locator('[data-day-task=deliveries]').get_by_role('button',name='تأكيد تسليم طلب '+delivery[:8]+' للعميل عميل').click();popup.wait_for();popup.locator('input[name=recipient]').fill('مستلم اختبار');popup.get_by_role('button',name='تأكيد التسليم',exact=True).click();popup.wait_for(state='hidden');assert any(x['id']==delivery for x in f.request(c+'/today',f.rep)[0]['delivered_today']);print('PASS delivery persisted via My Day popup',flush=True)
                dayview.locator('.luxe-day-custody button').click();popup.wait_for();popup.locator('input[name=amount]').fill('10');popup.get_by_role('button',name='طلب تسليم',exact=True).click();popup.wait_for(state='hidden');assert any(x['amount']==1000 and x['status']=='pending' for x in f.request(c,f.rep)[0]['treasury']['handovers']);print('PASS real handover request from My Day',flush=True)
            ctx.close()
        browser.close()
finally:f.doCleanups()
