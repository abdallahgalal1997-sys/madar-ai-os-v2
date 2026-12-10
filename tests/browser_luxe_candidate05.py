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
    if os.environ.get('LUXE_RICH_FIXTURE')=='1':
        # Isolated throwaway test DB only. Transactions created through real API;
        # journal dates shifted only in the fixture to populate a historical chart.
        from contextlib import closing
        from datetime import timedelta
        from madar import core,fieldwork
        product=f.request(c+'/products',o,{'name':'منتج تجريبي','price':125000,'stock':5000})[0]['id']
        clients=[cid]+[f.request(c+'/customers',o,{'name':name,'rep':f.rep_id,'address':region,'phone':'01000000000'})[0]['id'] for name,region in [('صيدلية الأمل','المحلة الكبرى'),('مركز النور الطبي','طنطا'),('صيدلية الحياة','المنصورة'),('مركز الشفاء','كفر الشيخ'),('صيدلية السلام','الإسكندرية')]]
        day=fieldwork.today();company=c.rsplit('/',1)[1]
        for i,qty in enumerate([8,11,9,14,12,15,13,17,16,19,18,21,20,24,22,27]):
            client=clients[i%len(clients)];d=day-timedelta(days=29-i*2 if i<15 else 0)
            doc=f.request(c+'/orders',f.rep,{'customer':client,'product':product,'qty':qty},uuid4())[0]
            f.request(c+'/orders/'+doc['id']+'/approve',o,{},uuid4())
            with closing(core.connect(f.database)) as db,core.write(db):
                db.execute('UPDATE journal SET posted_at=? WHERE company=? AND ref=?',(str(d)+' 12:00:00',company,doc['id']))
            f.request(c+'/customers/'+client+'/receipts',f.rep,{'amount':qty*70000},uuid4())
            with closing(core.connect(f.database)) as db,core.write(db):
                db.execute('UPDATE journal SET posted_at=? WHERE rowid=(SELECT MAX(rowid) FROM journal WHERE company=? AND kind=?)',(str(d)+' 12:00:00',company,'receipt'))
        old=f.request(c+'/orders',f.rep,{'customer':cid,'product':product,'qty':200},uuid4())[0]
        f.request(c+'/orders/'+old['id']+'/approve',o,{},uuid4())
        with closing(core.connect(f.database)) as db,core.write(db):
            db.execute('UPDATE journal SET posted_at=? WHERE company=? AND ref=?',(str(day-timedelta(days=35))+' 12:00:00',company,old['id']))
        f.request(c+'/field-performance-policy',o,{'week':str(day),'rep':None,'policy':{'sales':7000000,'collections':5000000,'customers':0,'commission_bps':300,'bonus':0}},uuid4())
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
            chart=page.locator('.luxe-executive .luxe-chart-stage svg');chart.focus();chart.press('ArrowLeft');assert page.locator('.luxe-chart-tooltip').first.is_visible();assert page.locator('.luxe-executive .luxe-chart-tooltip span').count()==2;chart.press('Escape');assert not page.locator('.luxe-executive .luxe-chart-tooltip').is_visible()
            if w==1440:chart.blur();chart.hover(position={'x':int(chart.bounding_box()['width']*.82),'y':70});assert page.locator('.luxe-executive .luxe-chart-tooltip').is_visible()
            page.locator('.luxe-executive').screenshot(path=str(OUT/f'overview-content-{w}.png'))
            page.evaluate('window.scrollTo(0,0)');page.screenshot(path=str(OUT/f'overview-{w}.png'));check(page,errors)
            page.locator('select[name=luxe_period]').select_option('7');page.locator('.luxe-exec-output[aria-busy=false],.luxe-exec-output:not([aria-busy])').wait_for()
            page.locator('.luxe-exec-metric').nth(1).click();page.locator('.bi-details').get_by_text('الحركات الأصلية · كل الحركات · تحصيل',exact=True).wait_for();check(page,errors)
            search(page,'العملاء');page.locator('.crm-customer-row').first.wait_for();
            if w==1440:page.locator('.luxe-peek-button').first.click();assert page.locator('.luxe-customer-peek .luxe-peek-open').is_visible()
            page.screenshot(path=str(OUT/f'directory-{w}.png'));check(page,errors)
            search(page,'عميل','عميل');page.locator('.crm-profile-hero').wait_for();assert page.locator('.luxe-activity-feed').is_visible();assert page.locator('.luxe-feed-row').count()>0;page.screenshot(path=str(OUT/f'profile-{w}.png'));check(page,errors)
            if w==390:
                assert page.locator('.luxe-profile-dock').is_visible();page.locator('.luxe-profile-dock button').filter(has_text='الحساب').click();assert page.locator('.crm-tabs button[data-view=statement]').get_attribute('aria-pressed')=='true'
            page.locator('[data-action="customer.return"]').click();assert page.locator('.luxe-return-view').is_visible();page.locator('.luxe-return-view summary').first.click();assert page.locator('.luxe-return-view input[name=qty]').first.is_visible();page.locator('.crm-close').click()
            search(page,'المبيعات');page.locator('.luxe-order-open').first.wait_for();page.locator('.luxe-order-open').first.click();page.locator('.luxe-order-page .luxe-order-identity').wait_for();page.screenshot(path=str(OUT/f'order-{w}.png'));check(page,errors);page.locator('.luxe-order-page').get_by_role('button',name='رجوع للطلبات',exact=True).click();assert page.locator('.luxe-order-page').count()==0;check(page,errors)
            print('PASS NEW OVERVIEW, DRILL, DIRECTORY, PROFILE, ORDER',w,flush=True);ctx.close()
        ctx,page,errors=page_for(f.rep,390,'graphite');search(page,'يومي');page.locator('.luxe-day-focus').wait_for();page.screenshot(path=str(OUT/'myday-390.png'));check(page,errors);print('PASS NEW MY DAY',flush=True);ctx.close()
        from madar import fieldwork
        plan_item=f.request(c+'/weekly-plan-items',f.rep,{'customer':cid,'date':fieldwork.today().isoformat()},uuid4())[0]
        plan=c+'/weekly-plans/'+plan_item['plan']
        f.request(plan+'/submit',f.rep,{},uuid4());f.request(plan+'/approve',o,{},uuid4())
        ctx,page,errors=page_for(f.rep,390,'graphite');search(page,'يومي')
        page.locator('.luxe-day-start').get_by_text('بدء الزيارة',exact=True).wait_for();page.screenshot(path=str(OUT/'myday-planned-390.png'));page.locator('.luxe-day-start').get_by_text('بدء الزيارة',exact=True).click()
        dialog=page.locator('.luxe-visit-dialog[open]');dialog.wait_for()
        assert dialog.locator('.luxe-visit-gps').inner_text()=='غير متحقق';assert dialog.get_by_role('button',name='تحصيل',exact=True).is_visible();assert f.request(c+'/today',f.rep)[0]['pending_planned'][0]['customer_id']==cid
        start=dialog.locator('.luxe-visit-clock').inner_text();page.wait_for_timeout(1200);assert dialog.locator('.luxe-visit-clock').inner_text()!=start
        dialog.locator('select[name=visit_result]').select_option('تمت الزيارة');page.screenshot(path=str(OUT/'active-visit-planned-390.png'));check(page,errors)
        dialog.locator('.luxe-visit-back').click();page.locator('.luxe-day-start').get_by_text('استئناف الزيارة',exact=True).click();assert dialog.locator('select[name=visit_result]').input_value()=='تمت الزيارة'
        before=f.request(c+'/today',f.rep)[0];dialog.locator('.luxe-visit-finish').click();page.get_by_text('تم تسجيل الزيارة.',exact=True).first.wait_for(timeout=15000)
        after=f.request(c+'/today',f.rep)[0];assert after['visits']==before['visits']+1 and after['completed_planned']==before['completed_planned']+1;check(page,errors)
        print('PASS ACTIVE PLANNED VISIT, TIMER, RESUME, REAL SAVE',flush=True)
        search(page,'عميل','عميل');page.locator('[data-action="customer.visit"]').click();dialog.wait_for()
        dialog.locator('select[name=visit_result]').select_option('تم الاتفاق')
        dialog.get_by_role('button',name='تحصيل',exact=True).click();page.locator('.crm-dialog[open] input[name=amount]').wait_for();page.locator('.crm-dialog[open] .crm-close').click();search(page,'يومي');page.locator('.luxe-day-start').get_by_text('استئناف الزيارة',exact=True).click();assert dialog.locator('select[name=visit_result]').input_value()=='تم الاتفاق'
        page.wait_for_timeout(1100);page.screenshot(path=str(OUT/'active-visit-390.png'));check(page,errors)
        dialog.locator('.luxe-visit-finish').click();page.get_by_text('تم تسجيل الزيارة.',exact=True).first.wait_for(timeout=15000);assert f.request(c+'/today',f.rep)[0]['visits']==after['visits']+1
        check(page,errors);print('PASS CUSTOMER VISIT, DIRECT COLLECTION, RESUME, REAL SAVE',flush=True)
        # Simulated browser location with real backend policy and radius check. No physical GPS claim.
        f.request('/master'+c+'/visit-location',f.master,{'required':True})
        f.request(c+'/visits',f.rep,{'customer':cid,'notes':'anchor fixture','location':{'latitude':30.0,'longitude':31.0,'accuracy':12,'captured_at':__import__('time').time()*1000}},uuid4())
        count=f.request(c+'/today',f.rep)[0]['visits']
        page.evaluate("""()=>{window.testLat=30.01;Object.defineProperty(navigator,'geolocation',{configurable:true,value:{getCurrentPosition:ok=>ok({coords:{latitude:window.testLat,longitude:31,accuracy:12},timestamp:Date.now()})}})}""")
        search(page,'عميل','عميل');page.locator('[data-action="customer.visit"]').click();dialog.wait_for();dialog.get_by_role('button',name='تحديث الموقع',exact=True).click();assert dialog.locator('.luxe-visit-fix').inner_text()=='12 م';assert dialog.locator('.luxe-visit-gps').inner_text()=='قراءة موقع';dialog.locator('select[name=visit_result]').select_option('تمت الزيارة');dialog.locator('.luxe-visit-finish').click();page.wait_for_function("()=>!document.querySelector('.luxe-visit-finish').disabled && document.querySelector('.luxe-visit-message').textContent.length>0");assert dialog.is_visible();assert f.request(c+'/today',f.rep)[0]['visits']==count
        page.evaluate('window.testLat=30.0001');dialog.locator('.luxe-visit-finish').click();page.get_by_text('تم تسجيل الزيارة.',exact=True).first.wait_for(timeout=15000);assert f.request(c+'/today',f.rep)[0]['visits']==count+1;check(page,errors);ctx.close();print('PASS SIMULATED GPS OUTSIDE RADIUS DENIED, NEAR ACCEPTED',flush=True)
        browser.close()
finally:f.doCleanups()
