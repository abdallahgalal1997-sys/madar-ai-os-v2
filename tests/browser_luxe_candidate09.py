"""Candidate 09: Wallet 360 and Purchase 360 against real isolated HTTP/SQLite."""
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
            wallet=f.request(c+'/financial-wallets',o,{'name':'محفظة '+str(w),'kind':'wallet'},uuid4())[0]['id']
            purchase=f.request(c+'/purchase-documents',o,{'supplier':supplier,'note':'اختبار شراء','lines':[{'product':rec['product'],'qty':5}]},uuid4())[0]['id']
            f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':2000},uuid4())
            hand=f.request(c+'/handovers',f.rep,{'amount':1000},uuid4())[0]['id']
            ctx,page,errors=page_for(o,w,'graphite');search(page,'الحسابات')
            page.get_by_role('button',name='الخزائن والمحافظ',exact=True).click();page.locator('[data-wallet-id="'+wallet+'"]').click();d=page.get_by_role('dialog',name='ملف الحساب المالي الشامل');d.wait_for();page.screenshot(path=str(OUT/f'wallet-{w}.png'));check(page,errors)
            d.locator('[data-action="wallet.receipt"]').click();d.locator('select[name=customer]').select_option(cid);d.locator('input[name=amount]').fill('100');old=d.element_handle();d.get_by_role('button',name='تسجيل التحصيل',exact=True).click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('[data-action="wallet.transfer"]').wait_for()
            assert next(x for x in f.request(c+'/financial-wallets',o)[0]['wallets'] if x['id']==wallet)['balance']==10000
            d.locator('[data-action="wallet.transfer"]').click();d.locator('select[name=destination]').select_option('main');d.locator('input[name=amount]').fill('25');d.locator('input[name=reason]').fill('اختبار تحويل');old=d.element_handle();d.get_by_role('button',name='تأكيد التحويل',exact=True).click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('[data-action="wallet.movements"]').click();d.get_by_text('اختبار تحويل',exact=True).wait_for();assert next(x for x in f.request(c+'/financial-wallets',o)[0]['wallets'] if x['id']==wallet)['balance']==7500;d.locator('[data-action="wallet.handover"]').click();d.locator('select[name=handover]').select_option(hand);old=d.element_handle();d.get_by_role('button',name='اعتماد الاستلام',exact=True).click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('[data-action="wallet.movements"]').click();assert next(x for x in f.request(c+'/financial-wallets',o)[0]['wallets'] if x['id']==wallet)['balance']==8500;check(page,errors);page.screenshot(path=str(OUT/f'wallet-movements-{w}.png'))
            d.get_by_role('button',name='إغلاق الملف').click();search(page,'الموردون والاستلام');page.locator('[data-purchase-id="'+purchase+'"]').click();d=page.get_by_role('dialog',name='ملف أمر الشراء الشامل');d.wait_for();page.screenshot(path=str(OUT/f'purchase-{w}.png'));check(page,errors)
            d.locator('[data-action="purchase.receive"]').click();d.locator('input[name=qty]').fill('2');d.locator('input[name=unit_cost]').fill('10');old=d.element_handle();d.get_by_role('button',name='حفظ الاستلام').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('[data-action="purchase.schedule"]').click();d.locator('input[name=expected_on]').fill('2027-01-01');old=d.element_handle();d.get_by_role('button',name='حفظ الموعد').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.locator('[data-action="purchase.lines"]').click();doc=next(x for x in f.request(c+'/purchase-documents',o)[0]['items'] if x['id']==purchase);assert doc['lines'][0]['received']==2 and doc['expected_on']=='2027-01-01';page.screenshot(path=str(OUT/f'purchase-lines-{w}.png'));check(page,errors)
            d.locator('[data-action="purchase.cancel"]').click();d.locator('input[name=reason]').fill('إلغاء الباقي');old=d.element_handle();d.get_by_role('button',name='تأكيد إلغاء المتبقي').click();page.wait_for_function('(old)=>!old.isConnected',arg=old);d.get_by_text('مغلق بعد استلام جزئي',exact=True).first.wait_for();doc=next(x for x in f.request(c+'/purchase-documents',o)[0]['items'] if x['id']==purchase);assert doc['status']=='closed_partial';assert d.locator('[data-action="purchase.receive"]').count()==0;check(page,errors);page.screenshot(path=str(OUT/f'purchase-closed-{w}.png'));ctx.close();print('PASS wallet receipt/transfer/handover and purchase partial receipt/reschedule/cancel',w,flush=True)
        cfg=master_access.defaults();aid=next(x['id'] for x in f.request(c,o)[0]['members'] if x['role']=='accountant');cfg['profiles']={'reader':{'name':'قراءة','base':'accountant','write':[]}};cfg['assignments']={aid:'reader'}
        ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];draft=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':draft['id']})
        po=f.request(c+'/purchase-documents',o,{'supplier':supplier,'lines':[{'product':rec['product'],'qty':2}]},uuid4())[0]['id']
        ctx,page,errors=page_for(f.accountant,390,'classic');search(page,'الحسابات');page.get_by_role('button',name='الخزائن والمحافظ',exact=True).click();page.locator('[data-wallet-id="'+wallet+'"]').click();d=page.get_by_role('dialog',name='ملف الحساب المالي الشامل');d.wait_for();assert d.locator('[data-action="wallet.receipt"],[data-action="wallet.transfer"],[data-action="wallet.handover"]').count()==0;d.get_by_role('button',name='إغلاق الملف').click();search(page,'الموردون والاستلام');page.locator('[data-purchase-id="'+po+'"]').click();d=page.get_by_role('dialog',name='ملف أمر الشراء الشامل');d.wait_for();assert d.locator('[data-action="purchase.receive"],[data-action="purchase.schedule"],[data-action="purchase.cancel"]').count()==0;check(page,errors);ctx.close();print('PASS restricted accountant read-only 360',flush=True)
        ctx,page,errors=page_for(o,1440,'classic',False);assert page.locator('.luxe-shell').count()==0;check(page,errors);ctx.close();print('PASS legacy UI retained',flush=True)
        browser.close()
finally:f.doCleanups()
