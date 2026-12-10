"""V35 live HTTP/SQLite sales center acceptance."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
from datetime import timedelta
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import fieldwork
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe35')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=100)
    peer=f.member(c,o,'peer35','rep'); foreign=f.records(c,o,peer,stock=100)
    p=f.request(c+'/products',o,{'name':'منتج إضافي','price':1200,'stock':100})[0]['id']
    body={'customer':rec['customer'],'lines':[{'product':rec['product'],'qty':2,'expected_unit_price':4750},{'product':p,'qty':2,'expected_unit_price':1200}]}
    doc=f.request(c+'/sales-documents/orders',f.rep,body,uuid4())[0]; first=doc['lines'][0]['id']
    f.request(c+'/orders/'+first+'/approve',o,{},uuid4())
    ret=f.request(c+'/orders/'+first+'/returns',f.rep,{'qty':1},uuid4())[0]
    f.request(c+'/returns/'+ret['id']+'/approve',o,{},uuid4());f.request(c+'/returns/'+ret['id']+'/receive',o,{},uuid4())
    pendingret=f.request(c+'/orders/'+first+'/returns',f.rep,{'qty':1},uuid4())[0]
    quote=f.request(c+'/sales-documents/quotations',o,body,uuid4())[0]
    flow='/master'+c+'/workflow';draft=f.request(flow+'/draft',f.master,{'expected_version':1,'approval':True,'fulfillment':True})[0];f.request(flow+'/publish',f.master,{'draft_id':draft['draft']['id']})
    today=fieldwork.today();late=(today-timedelta(days=1)).isoformat()
    def order(rec,steps=(),due=None):
        oid=f.request(c+'/orders',o,{**rec,**({'expected_delivery_on':due} if due else {})},uuid4())[0]['id']
        for step in steps:f.request(c+'/orders/'+oid+'/'+step,o,{},uuid4())
        return oid
    waiting=order(rec);preparing=order(rec,('approve',));ready=order(rec,('approve','ready'));shipped=order(rec,('approve','ready','ship'),late);hidden=order(foreign)
    data=f.request(c,o)[0];assert next(r for r in data['sales_returns'] if r['id']==ret['id'])['posted_at'];assert next(r for r in data['sales_returns'] if r['id']==pendingret['id'])['posted_at'] is None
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
        for cookie,w,role,theme in [(o,1440,'owner','graphite'),(f.rep,390,'rep','graphite'),(f.accountant,390,'accountant','cloud')]:
            ctx,page,errors=page_for(cookie,w,theme);page.set_default_timeout(8000)
            search(page,'مركز المبيعات');center=page.locator('#workspace-sales > .sales-center');center.wait_for()
            stage=lambda k:center.locator('.sales-center-stage[data-stage="'+k+'"]')
            assert stage('invoiced').locator('strong').inner_text()=='1'
            assert stage('waiting').locator('strong').inner_text()==('1' if role=='rep' else '2')
            assert center.locator('[data-metric=net]').get_attribute('data-amount')=='7150'
            assert center.locator('[data-metric=gross]').get_attribute('data-amount')=='11900'
            check(page,errors);page.screenshot(path=str(OUT/f'sales-{role}-{w}.png'))
            center.locator('select[name=sales_center_due]').select_option('overdue');assert center.locator('.sales-center-row').count()==1;assert center.locator('.sales-center-row').get_attribute('data-record-id')==shipped
            center.locator('select[name=sales_center_due]').select_option('');center.locator('.sales-center-queue').scroll_into_view_if_needed();page.screenshot(path=str(OUT/f'sales-queue-{role}-{w}.png'));stage('quote').click();assert center.locator('.sales-center-row').count()==1
            center.locator('.sales-center-row button').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();assert popup.get_by_role('button',name='تحويل لطلب').count()==1;popup.get_by_role('button',name='إغلاق العملية').click()
            stage('waiting').click();row=center.locator('[data-record-id="'+waiting+'"]');row.locator('button').click();detail=page.locator('.luxe-order-page');detail.wait_for()
            assert detail.get_by_role('button',name='اعتماد',exact=True).count()==(0 if role=='rep' else 1)
            detail.get_by_role('button',name='رجوع للطلبات').click()
            stage('return').click();center.locator('[data-record-id="'+pendingret['id']+'"] button').click();target=page.locator('[data-notice-subject="'+pendingret['id']+'"]').filter(has_text='بانتظار الاعتماد');assert target.count()==1;assert target.get_by_role('button',name='اعتماد',exact=True).count()==(0 if role=='rep' else 1)
            check(page,errors)
            if role=='accountant':
                stage('waiting').click();center.locator('[data-record-id="'+waiting+'"] button').click();detail.get_by_role('button',name='اعتماد',exact=True).click();page.wait_for_function("document.querySelector('.sales-center-stage[data-stage=preparing] strong')?.textContent==='2'");assert next(r for r in f.request(c,o)[0]['orders'] if r['id']==waiting)['stage']=='preparing';detail.get_by_role('button',name='رجوع للطلبات').click()
            if role=='accountant':
                # original return action from the new center: pending return becomes approved, not a financial credit.
                stage('return').click();center.locator('[data-record-id="'+pendingret['id']+'"] button').click();target=page.locator('[data-notice-subject="'+pendingret['id']+'"]');target.get_by_role('button',name='اعتماد',exact=True).click();page.wait_for_function("document.querySelector('.sales-center-metric[data-metric=net]')?.dataset.amount==='7150' && document.querySelector('[data-notice-subject=\""+pendingret['id']+"\"]')?.textContent.includes('بانتظار الاستلام')")
                assert next(r for r in f.request(c,o)[0]['sales_returns'] if r['id']==pendingret['id'])['status']=='approved'
            ctx.close();print('PASS sales center',role,w,flush=True)
        ctx,page,errors=page_for(f.rep,390,'graphite');search(page,'مركز المبيعات');center=page.locator('#workspace-sales > .sales-center');center.locator('[data-stage=shipped].sales-center-stage').click();center.locator('[data-record-id="'+shipped+'"] button').click();detail=page.locator('.luxe-order-page');detail.get_by_role('button',name='تأكيد التسليم').click();page.wait_for_function("document.querySelector('.sales-center-metric[data-metric=net]')?.dataset.amount==='16650'");assert next(r for r in f.request(c,o)[0]['orders'] if r['id']==shipped)['status']=='invoiced';check(page,errors);ctx.close();print('PASS real delivery and updated net sales',flush=True)
        browser.close()
finally:f.doCleanups()
