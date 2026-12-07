import sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from uuid import uuid4
from http.client import HTTPConnection
OUT=Path(os.environ.get('MADAR_BROWSER_OUTPUT','/tmp/madar23-browser'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b; rec=f.records(c,o,f.rep_id,stock=60);p=rec['product']
    p2=f.request(c+'/products',o,{'name':'زيت الأرجان','price':5500,'stock':30})[0]['id']
    f.request(c+'/products/'+p+'/commercial',o,{'pack_size':6,'wholesale_price':4000,'retail_price':5000,'revision':0},uuid4())
    f.request(c+'/customers',o,{'name':'عميل جديد','rep':f.rep_id})
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id'];f.request(c+'/orders/'+order+'/approve',o,{},uuid4())
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for w,h in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':w,'height':h});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,(options['body'].encode('utf-8') if isinstance(options.get('body'),str) else options.get('body')),{'Cookie':o,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web'
            page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''))
            page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'));page.locator('.v2-nav-link').first.wait_for(timeout=10000,state='attached')
            nav=page.locator('.v2-nav-link' if w>740 else '.v2-bottom-link')
            nav.filter(has_text='العملاء').click(); crm=page.locator('.crm-directory');crm.locator('.crm-customer-row').first.wait_for();crm.locator('.crm-filter-details summary').click();crm.locator('select[name=activity]').select_option('never');page.wait_for_function("document.querySelector('.crm-count').textContent.startsWith('1 نتيجة')");assert 'عميل جديد' in crm.locator('.crm-results').inner_text();assert 'لا توجد فاتورة' in crm.locator('.crm-results').inner_text();page.screenshot(path=str(OUT/f'madar-v2-activity-{w}.png'))
            nav.filter(has_text='المخزون').click();page.locator('.stock-tabs').get_by_role('button',name='التحويلات',exact=True).click();pane=page.locator('.stock-pane:visible');batch=pane.locator('details.stock-action-box').filter(has_text='تحويل دفعة أصناف');batch.locator('summary').click();batch.locator('select[name=product]').first.select_option(p);batch.locator('select[name=unit]').first.select_option('carton');batch.locator('input[name=qty]').first.fill('2');batch.get_by_role('button',name='إضافة صنف').click();batch.locator('select[name=product]').nth(1).select_option(p2);batch.locator('input[name=qty]').nth(1).fill('3');batch.scroll_into_view_if_needed();page.screenshot(path=str(OUT/f'madar-v2-transfer-batch-{w}.png'));batch.get_by_role('button',name='حفظ دفعة التحويلات').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم تسجيل دفعة التحويلات')");items=f.request(c+'/stock-transfers',o)[0]['items'];assert any(x['qty']==12 for x in items) and any(x['qty']==3 for x in items);assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert not errors,errors
            if w==390:
                nav.filter(has_text='العملاء').click(); crm=page.locator('.crm-directory');crm.locator('.crm-customer-row').first.wait_for();box=crm.locator('details.crm-create').filter(has_text='استيراد عملاء من Excel');box.locator('summary').click();box.locator('textarea').fill('مستورد أ\t01011112222\tطنطا\nمستورد ب\t01033334444\tالمحلة');box.locator('select[name=import_rep]').select_option(f.rep_id);box.get_by_role('button',name='معاينة قبل الحفظ').click();assert 'مستورد أ' in box.inner_text();box.scroll_into_view_if_needed();page.screenshot(path=str(OUT/'madar-v2-import-390.png'));box.get_by_role('button',name='اعتماد الاستيراد').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم استيراد العملاء')");assert any(r['name']=='مستورد أ' for r in f.request(c+'/receivables?status=all',f.rep)[0]['items']);assert not errors,errors
            print('PASS',w,flush=True);page.close()
        browser.close()
finally:f.doCleanups()
