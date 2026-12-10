"""Candidate 08: Employee and Territory 360 against real isolated HTTP/SQLite."""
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
    f.request(c+'/customers/'+cid+'/receipts',f.accountant,{'amount':15000},uuid4())
    supplier=f.request(c+'/suppliers',o,{'name':'شركة التوريد','phone':'01234567890'},uuid4())[0]['id']
    other=f.request(f.direct+'/suppliers',f.owner_a,{'name':'مورد آخر','phone':''},uuid4())[0]['id']
    from madar import fieldwork
    week=str(fieldwork.week_start(fieldwork.today()))
    second=f.member(c,o,'second','rep');second_cookie=f.login('second')
    f.request(c+'/field-targets',o,{'week':week,'rep':f.rep_id,'target':40},uuid4())
    f.request(c+'/field-territories',o,{'name':'المحلة','rep':f.rep_id},uuid4())
    f.request(c+'/field-prospects',f.rep,{'name':'فرصة نمو','region':'المحلة','phone':'','note':''},uuid4())
    f.request(c+'/visits',f.rep,{'customer':cid,'notes':'اختبار زيارة'},uuid4())
    from unittest.mock import patch
    from datetime import datetime, time
    from madar import location
    from uuid import uuid4 as uid
    clock=int(datetime.combine(fieldwork.week_start(fieldwork.today()),time(9),location.CAIRO).timestamp()*1000)
    with patch('madar.location.now_ms',return_value=clock):
        f.request('/master'+c+'/location-policy',f.master,{'enabled':True})
        device=f.request(c+'/location/devices',f.rep,{})[0]
        headers={'X-Madar-Device':device['credential']};session=str(uid());identity={'device':device['id'],'session':session}
        f.request(c+'/location/sessions',f.rep,identity,headers=headers)
    with patch('madar.location.now_ms',return_value=clock+120000):
        points=[{'id':str(uid()),'captured_at':clock+i*1000,'kind':'point','latitude':30.5+i*0.00001,'longitude':31.5,'accuracy':10,'elapsed_ms':i*1000,'mock':False} for i in (15,45,75)]
        f.request(c+'/location/sessions/'+session+'/events',f.rep,{'device':device['id'],'events':points},headers=headers)
    email=next(x['email'] for x in f.request(c,o)[0]['members'] if x['id']==f.rep_id)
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
            ctx,page,errors=page_for(o,w,'graphite');search(page,email,'مندوب');d=page.get_by_role('dialog',name='ملف المندوب الشامل');d.wait_for();d.get_by_text('تحقيق المستهدفات',exact=True).wait_for();check(page,errors)
            page.screenshot(path=str(OUT/f'employee-{w}.png'))
            d.locator('[data-action="employee.visits"]').click();d.get_by_text('اختبار زيارة',exact=True).wait_for();check(page,errors)
            d.locator('[data-action="employee.growth"]').click();d.get_by_text('فرصة نمو',exact=True).wait_for()
            d.locator('[data-action="employee.routes"]').click();d.get_by_text('مسارات GPS المسجلة',exact=True).wait_for();d.get_by_role('button',name='فتح المسار').click();d.get_by_text('عرض جغرافي للمسار المسجل بدون خلفية شوارع.',exact=False).wait_for();check(page,errors);page.screenshot(path=str(OUT/f'employee-route-{w}.png'))
            d.locator('[data-action="employee.targets"]').click();d.locator('form').filter(has_text='حفظ مستهدف الزيارات').locator('input[name=inherit]').uncheck();d.locator('input[name=target]').fill('45');old=d.element_handle();d.get_by_role('button',name='حفظ مستهدف الزيارات').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('input[name=target]').wait_for()
            assert next(x for x in f.request(c+'/field-performance?week='+week,o)[0]['reps'] if x['id']==f.rep_id)['targets']['visits']==45
            d.locator('form').filter(has_text='حفظ سياسة الأداء').locator('input[name=inherit]').uncheck();d.locator('input[name=sales]').fill('1000');d.locator('input[name=collections]').fill('500');old=d.element_handle();d.get_by_role('button',name='حفظ سياسة الأداء').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('input[name=sales]').wait_for()
            assert next(x for x in f.request(c+'/field-performance?week='+week,o)[0]['reps'] if x['id']==f.rep_id)['targets']['sales']==100000
            d.get_by_role('button',name='إغلاق الملف').click();page.locator('.luxe-team-ranking').first.wait_for();page.screenshot(path=str(OUT/f'team-{w}.png'));check(page,errors)
            page.locator('.luxe-team-row').filter(has_text='المحلة').click();t=page.get_by_role('dialog',name='ملف المنطقة الشامل');t.wait_for();page.screenshot(path=str(OUT/f'territory-{w}.png'));t.locator('[data-action="territory.prospects"]').click();t.get_by_text('فرصة نمو',exact=True).wait_for();t.locator('[data-action="territory.assign"]').click();t.locator('select[name=rep]').select_option(second);old=t.element_handle();t.get_by_role('button',name='حفظ مسؤول المنطقة').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);t.locator('select[name=rep]').wait_for();assert f.request(c+'/field-performance',o)[0]['territories'][0]['rep']==second
            t.locator('select[name=rep]').select_option(f.rep_id);old=t.element_handle();t.get_by_role('button',name='حفظ مسؤول المنطقة').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);t.locator('select[name=rep]').wait_for();assert f.request(c+'/field-performance',o)[0]['territories'][0]['rep']==f.rep_id
            check(page,errors);ctx.close();print('PASS employee, targets, policy, scoped visits, growth, route list and territory assignment',w,flush=True)
        ctx,page,errors=page_for(f.rep,390,'classic');page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('الزيارات والمتابعات');page.locator('.luxe-command-results button').first.click();page.get_by_role('button',name='الأداء والمستهدفات',exact=True).click();page.locator('.luxe-team-ranking').first.locator('.luxe-team-row').filter(has_text=email).click();d=page.get_by_role('dialog',name='ملف المندوب الشامل');d.wait_for();assert d.locator('[data-action="employee.targets"],[data-action="employee.routes"]').count()==0;check(page,errors);ctx.close();print('PASS rep scope and hidden owner actions',flush=True)
        ctx,page,errors=page_for(o,1440,'classic',False);assert page.locator('.luxe-shell').count()==0;check(page,errors);ctx.close();print('PASS original UI retained',flush=True)
        browser.close()
finally:f.doCleanups()
