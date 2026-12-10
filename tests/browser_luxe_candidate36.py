"""V36 Procurement center live HTTP/SQLite acceptance."""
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
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe36'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);p=rec['product']
    supplier=f.request(c+'/suppliers',o,{'name':'شركة التوريد','phone':'01234567890'},uuid4())[0]['id']
    second=f.request(c+'/suppliers',o,{'name':'مورد محلي آخر'},uuid4())[0]['id']
    foreign=f.request(f.direct+'/suppliers',f.owner_a,{'name':'مورد خارجي'},uuid4())[0]['id']
    route=c+'/purchase-documents';today=date.fromisoformat(f.request(route,o)[0]['today'])
    doc=f.request(route,o,{'supplier':supplier,'expected_on':(today-timedelta(days=1)).isoformat(),'lines':[{'product':p,'qty':5}]},uuid4())[0]
    f.request(route,o,{'supplier':second,'lines':[{'product':p,'qty':4}]},uuid4())
    doc=next(d for d in f.request(route,o)[0]["items"] if d["id"]==doc["id"])
    receipt=f.request(c+'/purchase-orders/'+doc['lines'][0]['id']+'/receive',f.accountant,{'qty':2,'unit_cost':1000},uuid4())[0]['id']
    billed=f.request(c+'/supplier-receipts',f.accountant,{'supplier':supplier,'product':p,'qty':3,'unit_cost':1000},uuid4())[0]['id']
    f.request(c+'/supplier-receipts/'+billed+'/invoice',f.accountant,{'amount':3000,'invoice_ref':'INV-36'},uuid4())
    f.request(c+'/supplier-receipts/'+billed+'/returns',f.accountant,{'qty':1,'amount':1000,'credit_ref':'CR-36'},uuid4())
    f.request(c+'/supplier-receipts',f.accountant,{'supplier':second,'product':p,'qty':1,'unit_cost':500},uuid4())
    assert f.request(route+'?supplier='+supplier,o)[0]['count']==1
    assert f.request(c+'/procurement?supplier='+supplier+'&state=uninvoiced',o)[0]['count']==1
    assert f.request(c+'/procurement?supplier='+supplier+'&state=returned',o)[0]['receipts'][0]['id']==billed
    for endpoint in [route,c+'/procurement']:
        f.request(endpoint+'?supplier='+foreign,o,expected=404)
        f.request(endpoint+'?supplier='+supplier,f.rep,expected=403)
    print('PASS supplier filters and cross-tenant access',flush=True)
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
        for cookie,w,role,theme in [(o,1440,'owner','graphite'),(f.accountant,390,'accountant','cloud')]:
            ctx,page,errors=page_for(cookie,w,theme);page.set_default_timeout(10000)
            search(page,'مركز المشتريات');center=page.locator('#workspace-procurement .procurement-center');center.wait_for()
            center.locator('[data-metric=due]').wait_for();assert center.locator('[data-metric=due]').get_attribute('data-amount')=='2000'
            assert center.locator('[data-metric=unbilled]').get_attribute('data-amount')=='2500'
            assert center.locator('[data-metric=open]').get_attribute('data-amount')=='2'
            check(page,errors);page.screenshot(path=str(OUT/f'procurement-{role}-{w}.png'))
            center.locator('[data-stage=late]').click();page.locator('[data-purchase-id="'+doc['id']+'"]').wait_for();assert page.locator('[data-purchase-id]').count()==1
            center.locator('[data-stage=returned]').click();page.locator('[aria-label="سجل الاستلام"]').get_by_text('INV-36',exact=False).wait_for();assert page.locator('select[name=procurement_receipt_state]').input_value()=='returned'
            page.locator('[data-supplier-id="'+supplier+'"]').click();dialog=page.locator('.luxe-entity-dialog[open]');dialog.wait_for();dialog.locator('[data-view=orders]').click();dialog.get_by_text(doc['id'][:8],exact=True).wait_for();assert dialog.locator('.procurement-history-result tbody tr').count()==1
            dialog.locator('[data-view=receipts]').click();dialog.locator('.procurement-history-result tbody tr').nth(1).wait_for();assert dialog.locator('.procurement-history-result tbody tr').count()==2
            page.screenshot(path=str(OUT/f'supplier-{role}-{w}.png'));check(page,errors)
            dialog.get_by_role('button',name='إغلاق الملف').click()
            center.get_by_role('button',name='+ أمر شراء',exact=True).click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();assert popup.get_by_role('button',name='إنشاء أمر شراء',exact=True).count()==1
            popup.get_by_role('button',name='إغلاق العملية').click();check(page,errors)
            if role=='accountant':
                center.get_by_role('button',name='استلام بضاعة',exact=True).click();popup=page.locator('.luxe-operation-popup[open]');popup.locator('select[name=supplier]').select_option(second);popup.locator('input[name=qty]').fill('2');popup.locator('input[name=unit_cost]').fill('5');popup.locator('input[name=supplier_ref]').fill('V36');popup.get_by_role('button',name='تأكيد استلام البضاعة',exact=True).click();page.wait_for_function("document.querySelector('#workspace-procurement .procurement-center [data-metric=unbilled]')?.dataset.amount==='3500'");assert any(x['supplier_ref']=='V36' for x in f.request(c+'/procurement?supplier='+second,o)[0]['receipts']);check(page,errors)
            ctx.close();print('PASS procurement center',role,w,flush=True)
        cfg=master_access.defaults();aid=next(x['id'] for x in f.request(c,o)[0]['members'] if x['role']=='accountant');cfg['profiles']={'reader':{'name':'قراءة','base':'accountant','write':[]}};cfg['assignments']={aid:'reader'}
        ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];draft=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':draft['id']})
        ctx,page,errors=page_for(f.accountant,390,'cloud');search(page,'مركز المشتريات');center=page.locator('#workspace-procurement .procurement-center');center.locator('[data-metric=due]').wait_for();assert center.get_by_role('button',name='+ أمر شراء',exact=True).count()==0;assert page.locator('#workspace-procurement button[type=submit]').filter(has_text='تأكيد استلام البضاعة').count()==0;check(page,errors);ctx.close();print('PASS read-only overlay',flush=True)
        browser.close()
finally:f.doCleanups()
