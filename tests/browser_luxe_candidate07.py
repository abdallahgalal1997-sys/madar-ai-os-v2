"""Candidate 07: Product 360 and Supplier 360 against real isolated HTTP/SQLite."""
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
            ctx,page,errors=page_for(o,w,'graphite');search(page,'صنف','صنف');d=page.locator('.luxe-entity-dialog[open]');d.wait_for()
            assert 'صنف' in d.locator('h2').inner_text()
            page.screenshot(path=str(OUT/f'product-{w}.png'));check(page,errors)
            d.locator('[data-action="product.movement"]').click();d.get_by_text('كشف حركة صنف',exact=True).wait_for();d.get_by_text('أول الفترة',exact=True).wait_for();check(page,errors)
            page.screenshot(path=str(OUT/f'product-ledger-{w}.png'))
            d.locator('[data-action="product.count"]').click();d.get_by_role('button',name='بدء الجرد',exact=True).click();d.locator('input[name=counted]').wait_for();d.locator('input[name=counted]').fill('58');d.get_by_role('button',name='حفظ نتيجة الجرد',exact=True).click();d.get_by_text('تم حفظ نتيجة جرد الصنف.',exact=True).wait_for();assert f.request(c+'/products/'+rec['product']+'/inventory-counts',o)[0]['count']>=1
            d.locator('[data-action="product.settings"]').click();d.locator('input[name=price]').fill('51.25');d.get_by_role('button',name='حفظ',exact=True).click();d.locator('input[name=price]').wait_for();assert f.request(c,o)[0]['products'][0]['price']==5125
            d.get_by_role('button',name='إغلاق الملف').click();search(page,'شركة التوريد','مورد');d.wait_for();d.locator('.luxe-supplier-balance').get_by_text('جارٍ التحميل…').wait_for(state='hidden');page.screenshot(path=str(OUT/f'supplier-{w}.png'));check(page,errors)
            d.locator('[data-action="supplier.receive"]').click();assert d.locator('select[name=product]').input_value()==rec['product'];d.locator('input[name=qty]').fill('5');d.locator('input[name=unit_cost]').fill('10');d.locator('input[name=supplier_ref]').fill('test-'+str(w));d.get_by_role('button',name='تأكيد استلام البضاعة',exact=True).click();d.locator('input[name=qty]').wait_for();assert any(r['supplier_ref']=='test-'+str(w) for r in f.request(c+'/procurement',o)[0]['receipts']);check(page,errors)
            d.locator('[data-action="supplier.invoice"]').click();d.locator('input[type=checkbox]').first.wait_for();d.locator('input[type=checkbox]').first.check();d.locator('input[name=invoice_ref]').fill('INV-'+str(w));d.locator('input[name=amount]').fill('50');d.get_by_role('button',name='إثبات فاتورة مجمّعة',exact=True).click();d.locator('[data-action="supplier.statement"]').wait_for();d.locator('[data-action="supplier.statement"]').click();d.get_by_text('المستحق للمورد',exact=False).first.wait_for();assert int(f.request(c+'/suppliers/'+supplier+'/statement',o)[0]['balance'])>0;check(page,errors)
            assert d.evaluate('(e)=>e.scrollWidth <= e.clientWidth + 1'),d.evaluate('(e)=>[e.scrollWidth,e.clientWidth]')
            page.screenshot(path=str(OUT/f'supplier-statement-{w}.png'))
            before=int(f.request(c+'/suppliers/'+supplier+'/statement',o)[0]['balance']);d.locator('input[name=amount]').fill('10');d.get_by_role('button',name='تسجيل دفعة من الخزينة').click();page.get_by_text('تم تسجيل الدفعة على حساب المورد.',exact=True).first.wait_for();assert int(f.request(c+'/suppliers/'+supplier+'/statement',o)[0]['balance'])==before-1000
            d.locator('[data-action="supplier.purchase"]').click();assert d.locator('select[name=supplier]').input_value()==supplier;d.locator('input[type=number]').fill('3');d.locator('input[name=note]').fill('PO-'+str(w));d.get_by_role('button',name='إنشاء أمر شراء',exact=True).click();page.get_by_text('تم إنشاء أمر الشراء.',exact=True).first.wait_for();assert any(x['note']=='PO-'+str(w) for x in f.request(c+'/purchase-documents',o)[0]['items']);check(page,errors)
            ctx.close();print('PASS product, count, price, supplier, receipt, invoice, payment and purchase',w,flush=True)
        cfg=master_access.defaults();aid=next(x['id'] for x in f.request(c,o)[0]['members'] if x['role']=='accountant');cfg['profiles']={'reader':{'name':'قراءة','base':'accountant','write':[]}};cfg['assignments']={aid:'reader'}
        ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];draft=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':draft['id']})
        ctx,page,errors=page_for(f.accountant,390,'classic');search(page,'صنف','صنف');d=page.locator('.luxe-entity-dialog[open]');assert d.locator('[data-action="product.count"], [data-action="product.settings"]').count()==0;d.get_by_role('button',name='إغلاق الملف').click();search(page,'الموردون والاستلام');page.locator('[data-supplier-id="'+supplier+'"]').click();assert d.locator('[data-action="supplier.receive"], [data-action="supplier.invoice"], [data-action="supplier.purchase"]').count()==0;d.locator('[data-action="supplier.statement"]').click();d.get_by_text('المستحق للمورد',exact=False).first.wait_for();assert d.get_by_role('button',name='تسجيل دفعة من الخزينة').count()==0
        f.request(c+'/supplier-receipts',f.accountant,{'supplier':supplier,'product':rec['product'],'qty':1,'unit_cost':100,'supplier_ref':''},uuid4(),expected=403)
        f.request(c+'/suppliers/'+other+'/statement',o,expected=404);check(page,errors);ctx.close();print('PASS restricted actions and tenant rejection',flush=True)
        ctx,page,errors=page_for(o,1440,'classic',False);assert page.locator('.luxe-shell').count()==0;check(page,errors);ctx.close();print('PASS legacy retained',flush=True)
        browser.close()
finally:f.doCleanups()
