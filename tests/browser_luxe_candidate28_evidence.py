"""Candidate 06: isolated HTTP/SQLite browser acceptance for own-session GPS evidence."""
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
        from unittest.mock import patch
        from datetime import datetime
        from madar import location
        clock=[int(datetime(2026,12,6,9,tzinfo=location.CAIRO).timestamp()*1000)]
        with patch('madar.location.now_ms',side_effect=lambda:clock[0]):
            f.request('/master'+c+'/location-policy',f.master,{'enabled':True})
            f.request(c+'/customers/'+cid+'/tracking-sites',o,{'id':str(uuid4()),'version':0,'label':'موقع الفرع','latitude':30.5,'longitude':31.5,'active':True,'reason':'اختبار معزول'})
            device=f.request(c+'/location/devices',f.rep,{})[0];sid=str(uuid4());headers={'X-Madar-Device':device['credential']}
            start=f.request(c+'/location/sessions',f.rep,{'device':device['id'],'session':sid},headers=headers)[0]['started_at']
            clock[0]+=155000
            points=[{'id':str(uuid4()),'captured_at':start+s*1000,'kind':'point','latitude':30.5,'longitude':31.5,'accuracy':10,'elapsed_ms':s*1000+500,'mock':False} for s in (15,45,75,105,135)]
            f.request(c+'/location/sessions/'+sid+'/events',f.rep,{'device':device['id'],'events':points},headers=headers)
            ctx,page,errors=page_for(f.rep,390,'graphite')
            search(page,'العملاء');page.locator('.crm-customer-row').filter(has=page.locator('.crm-name',has_text='عميل')).locator('.crm-name').first.click();page.locator('.crm-dialog[open] [data-action="customer.visit"]').click();dialog=page.locator('.luxe-visit-dialog[open]');dialog.wait_for()
            dialog.locator('.luxe-evidence[data-state=observed]').wait_for(timeout=10000)
            assert dialog.locator('.luxe-evidence-duration').inner_text()=='00 : 02 : 00'
            assert 'لم تُعتمد' in dialog.locator('.luxe-evidence-state').inner_text()
            dialog.locator('select[name=visit_result]').select_option('تمت الزيارة')
            page.screenshot(path=str(OUT/'active-visit-observed-390.png'));check(page,errors)
            print('PASS observed duration through real backend and UI',flush=True)
            clock[0]+=100000
            dialog.locator('.luxe-visit-back').click();search(page,'يومي');page.locator('.luxe-day-start').get_by_text('استئناف الزيارة',exact=True).click();dialog.wait_for()
            dialog.locator('.luxe-evidence[data-state=stale]').wait_for(timeout=10000)
            assert dialog.locator('.luxe-evidence-duration').inner_text()=='—'
            assert dialog.locator('select[name=visit_result]').input_value()=='تمت الزيارة'
            page.screenshot(path=str(OUT/'active-visit-stale-390.png'));check(page,errors)
            print('PASS stale evidence clears observed duration on resume',flush=True)
            before=f.request(c+'/today',f.rep)[0]['visits'];dialog.locator('.luxe-visit-finish').click();page.get_by_text('تم تسجيل الزيارة.',exact=True).first.wait_for(timeout=15000)
            assert f.request(c+'/today',f.rep)[0]['visits']==before+1;check(page,errors)
            print('PASS manual completion still creates one operational visit',flush=True);ctx.close()
        browser.close()
finally:f.doCleanups()
