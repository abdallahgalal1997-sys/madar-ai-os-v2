"""V38 Finance center live HTTP/SQLite acceptance."""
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
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe38'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60); cid=rec['customer']
    wallet=f.request(c+'/financial-wallets',o,{'name':'محفظة الاختبار','kind':'wallet'},uuid4())[0]['id']
    foreign=f.request(f.direct+'/financial-wallets',f.owner_a,{'name':'other','kind':'wallet'},uuid4())[0]['id']
    f.request(c+'/financial-wallets/receipts',o,{'customer':cid,'wallet':wallet,'amount':10000},uuid4())
    f.request(c+'/financial-wallets/transfers',o,{'source':wallet,'destination':'main','amount':4000,'reason':'test'},uuid4())
    route=c+'/financial-wallets/'+wallet+'/movements'
    r=f.request(route,o)[0];assert r['count']==2 and r['summary']=={'incoming':10000,'outgoing':4000}
    assert f.request(route+'?direction=out',f.accountant)[0]['count']==1
    assert f.request(route+'?page=2',o)[0]['items']==[]
    f.request(route+'?direction=bad',o,expected=400);f.request(route,f.rep,expected=403);f.request(c+'/financial-wallets/'+foreign+'/movements',o,expected=404)
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':1000},uuid4())
    f.request(c+'/handovers',f.rep,{'amount':300},uuid4())
    cat=f.request(c+'/expense-categories',o,{'name':'تنقلات'},uuid4())[0]['id']
    f.request(c+'/expenses',f.rep,{'category':cat,'amount':200,'note':'زيارة'},uuid4())
    supplier=f.request(c+'/suppliers',o,{'name':'مورد الاختبار'},uuid4())[0]['id']
    receipt=f.request(c+'/supplier-receipts',f.accountant,{'supplier':supplier,'product':rec['product'],'qty':5,'unit_cost':500},uuid4())[0]['id']
    f.request(c+'/supplier-receipts/'+receipt+'/invoice',f.accountant,{'amount':2500,'invoice_ref':'test'},uuid4())
    print('PASS wallet history filter and scope',flush=True)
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
            search(page,'مركز الإدارة المالية');center=page.locator('.financial-center');center.locator('[data-stage=overdue]').wait_for()
            assert center.locator('[data-stage=handovers]').get_attribute('data-count')=='1'
            assert center.locator('[data-stage=expenses]').get_attribute('data-count')=='1'
            if role!='rep':
                assert center.locator('[data-metric=cash]').get_attribute('data-amount')=='10000'
                assert center.locator('[data-metric=main]').get_attribute('data-amount')=='4000'
                assert center.locator('[data-metric=supplier_due]').get_attribute('data-amount')=='2500'
            else: assert center.locator('[data-metric=cash]').count()==0
            check(page,errors);page.screenshot(path=str(OUT/f'finance-{role}-{w}.png'))
            tabs=center.locator('.finance-tabs')
            if role!='rep':
                tabs.get_by_role('button',name='الخزائن والمحافظ',exact=True).click();center.locator('[data-wallet-id="'+wallet+'"]').click();dialog=page.locator('.luxe-entity-dialog[open]');dialog.locator('[data-view=movements]').click();dialog.get_by_text('2 حركة تخصيص',exact=True).wait_for();assert dialog.locator('tbody tr').count()==2
                dialog.locator('select[name=wallet_direction]').select_option('out');dialog.get_by_text('1 حركة تخصيص',exact=True).wait_for();assert dialog.locator('tbody tr').count()==1
                page.screenshot(path=str(OUT/f'wallet-{role}-{w}.png'));dialog.get_by_role('button',name='إغلاق الملف').click()
                tabs.get_by_role('button',name='الموردون',exact=True).click();center.get_by_text('مورد الاختبار',exact=True).wait_for()
            else:
                assert tabs.get_by_role('button',name='الموردون',exact=True).count()==0
                assert tabs.get_by_role('button',name='الخزائن والمحافظ',exact=True).count()==0
                center.get_by_role('button',name='+ مصروف',exact=True).click();popup=page.locator('.luxe-operation-popup[open]');popup.locator('input[name=amount]').fill('1');popup.locator('input[name=note]').fill('مصروف جديد');popup.get_by_role('button',name='إرسال للمراجعة').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم إرسال المصروف')");assert len(f.request(c,f.rep)[0]['expenses']['items'])==2
            check(page,errors);ctx.close();print('PASS finance center',role,w,flush=True)
        cfg=master_access.defaults();aid=next(x['id'] for x in f.request(c,o)[0]['members'] if x['role']=='accountant');cfg['profiles']={'reader':{'name':'قراءة','base':'accountant','write':[]}};cfg['assignments']={aid:'reader'}
        ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];draft=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':draft['id']})
        ctx,page,errors=page_for(f.accountant,390,'cloud');search(page,'مركز الإدارة المالية');center=page.locator('.financial-center');center.locator('[data-stage=handovers]').wait_for();assert center.get_by_role('button',name='+ مصروف',exact=True).count()==0;assert center.get_by_role('button',name='+ تحصيل',exact=True).count()==0;center.locator('[data-stage=handovers]').click();assert center.locator('.finance-body>section:visible form').count()==0;center.locator('.finance-tabs').get_by_role('button',name='المصروفات',exact=True).click();assert center.locator('.finance-body>section:visible form').count()==0;check(page,errors);ctx.close();print('PASS read-only overlay',flush=True)
        browser.close()
finally:f.doCleanups()
