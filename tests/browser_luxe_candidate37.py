"""V37 Inventory center live HTTP/SQLite acceptance."""
import os,sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
from datetime import date,timedelta
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe37'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    p=f.records(c,o,f.rep_id,stock=60)['product']
    p2=f.request(c+'/products',o,{'name':'زيت الأرجان','price':5500,'stock':30})[0]['id']
    foreign=f.records(f.direct,f.owner_a)['product']
    other=f.member(c,o,'other-rep','rep')
    route=c+'/stock-transfers'
    late=(date.today()-timedelta(days=2)).isoformat()
    t=f.request(route,o,{'direction':'issue','rep':f.rep_id,'product':p,'qty':12,'expected_on':late},uuid4())[0]['id']
    f.request(route+'/'+t+'/approve',o,{},uuid4())
    f.request(route+'/'+t+'/receive',f.rep,{'qty':5},uuid4())
    t2=f.request(route,o,{'direction':'issue','rep':other,'product':p2,'qty':4},uuid4())[0]['id']
    f.request(route+'/'+t2+'/approve',o,{},uuid4())
    assert f.request(route+'?product='+p,o)[0]['count']==1
    assert f.request(route+'?product='+p2,f.rep)[0]['count']==0
    f.request(route+'?product='+foreign,o,expected=404)
    print('PASS product filter, tenant and rep scope',flush=True)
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
            search(page,'مركز عهدة الأصناف' if role=='rep' else 'مركز المخزون والعهد');center=page.locator('.inventory-center');center.locator('[data-stage=late]').wait_for()
            assert center.locator('[data-metric=physical]').get_attribute('data-amount')==('5' if role=='rep' else '79')
            assert center.locator('[data-metric=transit]').get_attribute('data-amount')==('7' if role=='rep' else '11')
            assert center.locator('[data-stage=late]').get_attribute('data-count')=='1'
            check(page,errors);page.screenshot(path=str(OUT/f'inventory-{role}-{w}.png'))
            center.locator('[data-stage=late]').click();pane=page.locator('.stock-pane:visible');assert pane.locator('select[name=schedule]').input_value()=='late';pane.locator('.stock-transfer-card').first.wait_for();assert pane.locator('.stock-transfer-card').count()==1
            if role!='rep':
                page.locator('[data-product-id="'+p+'"]').click();dialog=page.locator('.luxe-entity-dialog[open]');dialog.locator('[data-view=locations]').click();assert dialog.locator('tbody tr').count()==3;page.screenshot(path=str(OUT/f'product-{role}-{w}.png'));dialog.locator('[data-view=transfers]').click();dialog.locator('tbody tr').first.wait_for();assert dialog.locator('tbody tr').count()==(1 if role=='owner' else 2);dialog.get_by_role('button',name='إغلاق الملف').click()
            if role=='owner':
                center.get_by_role('button',name='+ تحويل جديد',exact=True).click();popup=page.locator('.luxe-operation-popup[open]');popup.locator('.luxe-product-field summary').first.click();popup.locator('.luxe-tree-choice').filter(has_text='صنف').get_by_role('button').click();assert popup.locator('select[name=product]').input_value()==p;popup.locator('select[name=rep]').select_option(f.rep_id);popup.locator('input[name=qty]').fill('2');popup.get_by_role('button',name='تسجيل تحويل',exact=True).click();page.wait_for_function("document.querySelector('.inventory-center [data-stage=pending]')?.dataset.count==='1'");assert f.request(route+'?status=pending',o)[0]['count']==1
            check(page,errors);ctx.close();print('PASS inventory center',role,w,flush=True)
        cfg=master_access.defaults();aid=next(x['id'] for x in f.request(c,o)[0]['members'] if x['role']=='accountant');cfg['profiles']={'reader':{'name':'قراءة','base':'accountant','write':[]}};cfg['assignments']={aid:'reader'}
        ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];draft=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':draft['id']})
        ctx,page,errors=page_for(f.accountant,390,'cloud');search(page,'مركز المخزون والعهد');center=page.locator('.inventory-center');center.locator('[data-stage=pending]').wait_for();assert center.get_by_role('button',name='+ تحويل جديد',exact=True).count()==0;center.locator('[data-stage=pending]').click();pane=page.locator('.stock-pane:visible');pane.locator('.stock-transfer-card').first.wait_for();assert pane.locator('form').count()==0;check(page,errors);ctx.close();print('PASS read-only overlay',flush=True)
        browser.close()
finally:f.doCleanups()
