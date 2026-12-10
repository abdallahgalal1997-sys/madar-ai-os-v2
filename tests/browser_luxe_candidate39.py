"""Candidate 39: team center API and browser acceptance."""
import os,sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
from datetime import timedelta
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import fieldwork,master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe39'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);cid=rec['customer']
    second=f.member(c,o,'second','rep');second_cookie=f.login('second')
    today=fieldwork.today();week=str(fieldwork.week_start(today))
    f.request(c+'/field-targets',o,{'week':week,'rep':f.rep_id,'target':1},uuid4())
    policy={'sales':9000,'collections':5000,'customers':0,'commission_bps':300,'bonus':1000}
    f.request(c+'/field-performance-policy',o,{'week':week,'rep':f.rep_id,'policy':policy},uuid4())
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':5000},uuid4())
    f.request(c+'/visits',f.rep,{'customer':cid,'notes':'زيارة اختبار'},uuid4())
    f.request(c+'/field-territories',o,{'name':'المحلة','rep':f.rep_id},uuid4())
    email=next(x['email'] for x in f.request(c,o)[0]['members'] if x['id']==f.rep_id)
    for period in ('day','week','month'):
        d=f.request(c+'/field-performance?week='+str(today)+'&period='+period,o)[0];r=next(x for x in d['reps'] if x['id']==f.rep_id)
        assert d['period']==period and r['period_actual']=={'sales':9500,'collections':5000,'visits':1,'customers':0},r
        assert r['commission']==150 and r['bonus']==1000
    d=f.request(c+'/field-performance?week='+str(today-timedelta(days=1))+'&period=day',o)[0];assert all(not any(r['period_actual'].values()) for r in d['reps'])
    f.request(c+'/field-performance?period=bad',o,expected=400)
    f.request(c+'/field-performance?period=day&period=month',o,expected=400)
    assert [r['id'] for r in f.request(c+'/field-performance?period=month',f.rep)[0]['reps']]==[f.rep_id]
    assert [r['id'] for r in f.request(c+'/field-performance?period=month',second_cookie)[0]['reps']]==[second]
    f.request(f.direct+'/field-performance?period=day',f.rep,expected=404)
    print('PASS period totals, weekly incentives, scope and invalid parameters',flush=True)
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
        for cookie,w,role,theme in [(o,1440,'owner','graphite'),(f.accountant,390,'accountant','cloud'),(f.rep,390,'rep','graphite')]:
            ctx,page,errors=page_for(cookie,w,theme);page.set_default_timeout(10000)
            search(page,'مركز إدارة الفريق');center=page.locator('.team39-center');center.locator('.team39-summary').wait_for()
            assert center.locator('.team39-person').count()==(1 if role=='rep' else 2)
            center.locator('select[name=period]').select_option('month');page.wait_for_function("document.querySelector('.team39-center .field-period strong').textContent.startsWith('"+str(today.replace(day=1))+"')")
            check(page,errors);page.screenshot(path=str(OUT/f'team-{role}-{w}.png'))
            center.locator('.team39-person').filter(has_text=email).click();d=page.get_by_role('dialog',name='ملف المندوب الشامل');d.wait_for();d.get_by_text('تحقيق المستهدفات',exact=True).wait_for()
            check(page,errors);page.screenshot(path=str(OUT/f'employee-{role}-{w}.png'))
            d.locator('[data-view=customers]').click();d.get_by_text('العملاء المعينون حالياً · 1',exact=True).wait_for()
            d.locator('[data-view=custody]').click();d.get_by_text('العهد الحالية',exact=True).wait_for();check(page,errors)
            if role=='owner':
                d.locator('[data-view=targets]').click();d.locator('form').filter(has_text='حفظ مستهدف الزيارات').locator('input[name=inherit]').uncheck();d.locator('input[name=target]').fill('45');old=d.element_handle();d.get_by_role('button',name='حفظ مستهدف الزيارات').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('input[name=target]').wait_for();assert next(r for r in f.request(c+'/field-performance',o)[0]['reps'] if r['id']==f.rep_id)['targets']['visits']==45
            else: assert d.locator('[data-view=targets]').count()==0
            check(page,errors);ctx.close();print('PASS center, profile, scope and actions',role,w,flush=True)
        browser.close()
finally:f.doCleanups()
