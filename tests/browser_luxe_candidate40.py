"""Candidate 40 field operations API and browser acceptance."""
import os,sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
from datetime import timedelta,datetime
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import fieldwork,location
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe40'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    cid=f.request(c+'/customers',o,{'name':'صيدلية المستقبل','rep':f.rep_id,'address':'المحلة'})[0]['id']
    second=f.member(c,o,'second','rep');second_cookie=f.login('second')
    other=f.request(c+'/customers',o,{'name':'عميل آخر','rep':second,'address':'طنطا'})[0]['id']
    t=f.request(c+'/field-territories',o,{'name':'المحلة','rep':f.rep_id},uuid4())[0]['id']
    f.request(c+'/field-territories',o,{'name':'طنطا','rep':second},uuid4())
    today=fieldwork.today();week=str(fieldwork.week_start(today))
    item=f.request(c+'/weekly-plan-items',f.rep,{'customer':cid,'date':str(today)},uuid4())[0]
    plan=c+'/weekly-plans/'+item['plan'];f.request(plan+'/submit',f.rep,{},uuid4());f.request(plan+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/tracking-sites',o,{'id':str(uuid4()),'version':0,'label':'الفرع','latitude':30.98,'longitude':31.16,'active':True,'reason':'اختبار'})
    d=f.request(c+'/field-center',o)[0];assert len(d['customers'])==2 and len(d['points'])==1 and d['plans'][0]['visit_id'] is None
    assert next(x for x in d['customers'] if x['id']==cid)['territory']==t
    f.request(c+'/visits',f.rep,{'plan_item':item['id']},uuid4())
    d=f.request(c+'/field-center',f.rep)[0];assert [x['id'] for x in d['customers']]==[cid] and len(d['visits'])==1 and d['plans'][0]['visit_id'] and len(d['points'])==1
    d=f.request(c+'/field-center',second_cookie)[0];assert [x['id'] for x in d['customers']]==[other] and not d['visits'] and not d['points']
    d=f.request(c+'/field-center',f.accountant)[0];assert len(d['customers'])==2 and not d['points'] and not d['tracking_visible']
    f.request(f.direct+'/field-center',f.rep,expected=404);f.request(c+'/field-center?week=bad',o,expected=400)
    print('PASS API scope, territory matching, planned visit completion, coordinate access',flush=True)
    # Use real tracking endpoints with a controlled in-work-hours clock.
    clock=int(datetime.combine(today,datetime.strptime('09:00','%H:%M').time(),location.CAIRO).timestamp()*1000)
    with patch('madar.location.now_ms',return_value=clock) as timer:
        f.request('/master'+c+'/location-policy',f.master,{'enabled':True})
        dev=f.request(c+'/location/devices',f.rep,{})[0];session=str(uuid4());headers={'X-Madar-Device':dev['credential']}
        f.request(c+'/location/sessions',f.rep,{'device':dev['id'],'session':session},headers=headers)
        event={'id':str(uuid4()),'captured_at':clock,'kind':'point','latitude':30.99,'longitude':31.17,'accuracy':10,'elapsed_ms':400,'mock':False}
        timer.return_value=clock+1000
        f.request(c+'/location/sessions/'+session+'/events',f.rep,{'device':dev['id'],'events':[event]},headers=headers)
        d=f.request(c+'/field-center',o)[0];assert d['sessions'][0]['fix_state']=='recent' and d['sessions'][0]['latitude']==30.99
        assert not f.request(c+'/field-center',f.rep)[0]['sessions'] and not f.request(c+'/field-center',f.accountant)[0]['sessions']
    with patch('madar.location.now_ms',return_value=clock+600000):
        d=f.request(c+'/field-center',o)[0];assert d['sessions'][0]['fix_state']=='stale' and d['sessions'][0]['latitude'] is None
    print('PASS current GPS quality, stale coordinate suppression and owner-only scope',flush=True)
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
            search(page,'مركز العمل الميداني');center=page.locator('.field40-center');center.locator('.field40-metrics').wait_for()
            assert center.locator('.field40-live').count()==(1 if role=='owner' else 0)
            assert center.locator('canvas.field40-map').count()==(0 if role=='accountant' else 1)
            check(page,errors);page.screenshot(path=str(OUT/f'field-{role}-{w}.png'))
            center.get_by_role('button',name='المناطق',exact=True).click();assert center.locator('.field40-territory').count()==(1 if role=='rep' else 2)
            center.locator('.field40-territory').first.click();d=page.get_by_role('dialog',name='ملف المنطقة الشامل');d.wait_for();check(page,errors);page.screenshot(path=str(OUT/f'territory-{role}-{w}.png'))
            assert d.locator('[data-view=assign]').count()==(1 if role=='owner' else 0)
            d.locator('[data-view=customers]').click();d.get_by_text('صيدلية المستقبل',exact=True).wait_for()
            if role=='owner':
                d.locator('[data-view=assign]').click();d.locator('select[name=rep]').select_option(second);d.get_by_role('button',name='حفظ مسؤول المنطقة').click();page.wait_for_function("!document.querySelector('.field40-center dialog[open]')")
                assert next(x for x in f.request(c+'/field-center',o)[0]['territories'] if x['id']==t)['rep']==second
                # Restore to keep rep territory scenario deterministic.
                f.request(c+'/field-territories',o,{'name':'المحلة','rep':f.rep_id},uuid4())
            check(page,errors);ctx.close();print('PASS center, territory and role checks',role,w,flush=True)
        browser.close()
finally:f.doCleanups()
