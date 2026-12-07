import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from uuid import uuid4
from http.client import HTTPConnection
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60); p=rec['product']; cid=rec['customer']
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id'];f.request(c+'/orders/'+order+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':1000},uuid4())
    f.request(c+'/handovers',f.rep,{'amount':300},uuid4())
    cat=f.request(c+'/expense-categories',o,{'name':'تنقلات'},uuid4())[0]['id']
    f.request(c+'/expenses',f.rep,{'category':cat,'amount':200,'note':'زيارة'},uuid4())
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for w,h,role,cookie in [(1440,1000,'owner',o),(390,844,'owner',o),(390,844,'rep',f.rep),(390,844,'accountant',f.accountant)]:
            page=browser.new_page(viewport={'width':w,'height':h}); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body'),{'Cookie':cookie,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web'
            page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''))
            page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'));page.locator('.v2-nav-link').first.wait_for(timeout=10000,state='attached')
            if w<=740:page.locator('.v2-bottom-link').filter(has_text='المزيد').click()
            page.locator('.v2-nav-link').filter(has_text='الحسابات والأواجل').click()
            tabs=page.locator('.finance-tabs');tabs.wait_for();tabs.get_by_role('button',name='الملخص',exact=True).click()
            pane=page.locator('.finance-pane:visible');pane.get_by_text('صافي المبيعات',exact=True).wait_for();page.screenshot(path=f'madar-v2-finance-{role}-{w}.png')
            tabs.get_by_role('button',name='الأواجل',exact=True).click();pane=page.locator('.finance-pane:visible');pane.get_by_text('إجمالي الأواجل',exact=True).wait_for();pane.locator('.stock-responsive').last.wait_for();pane.locator('select[name=finance_followup]').select_option('unscheduled');pane.locator('.stock-responsive').last.wait_for();assert 'تقديري' in pane.inner_text();page.screenshot(path=f'madar-v2-debts-{role}-{w}.png')
            if role=='owner' and w==1440:
                pane.get_by_role('button',name='تحصيل',exact=True).first.click();dialog=page.locator('.crm-dialog[open]');dialog.get_by_role('button',name='تسجيل تحصيل',exact=True).wait_for();dialog.locator('input[name=amount]').fill('5');dialog.get_by_role('button',name='تسجيل تحصيل',exact=True).click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم')");assert f.request(c+'/customers/'+cid+'/statement',o)[0]['balance']==8000
                if page.locator('.crm-dialog[open]').count():page.locator('.crm-close').click()
                page.locator('.v2-nav-link').filter(has_text='الحسابات والأواجل').click()
            tabs.get_by_role('button',name='التحصيلات',exact=True).click();pane=page.locator('.finance-pane:visible');pane.locator('.stock-responsive').wait_for();assert 'تحصيل مستقل' in pane.inner_text();page.screenshot(path=f'madar-v2-receipts-{role}-{w}.png')
            tabs.get_by_role('button',name='الخزينة والعهد',exact=True).click();pane=page.locator('.finance-body>section:visible');pane.get_by_text('طلبات تسليم العهدة',exact=True).wait_for();page.screenshot(path=f'madar-v2-cash-{role}-{w}.png')
            if role=='accountant':
                pane.get_by_role('button',name='اعتماد الاستلام').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم استلام المبلغ')");assert f.request(c,o)[0]['treasury']['handovers'][0]['status']=='approved';assert tabs.get_by_role('button',name='الخزينة والعهد').get_attribute('aria-pressed')=='true'
                tabs.get_by_role('button',name='المصروفات',exact=True).click();pane=page.locator('.finance-body>section:visible');pane.get_by_role('button',name='اعتماد',exact=True).click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم اعتماد المصروف')");assert f.request(c,o)[0]['expenses']['items'][0]['status']=='approved'
            if role=='rep':assert tabs.get_by_role('button',name='جرد الخزينة').count()==0
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert not errors,errors
            print('PASS',role,w,flush=True);page.close()
        browser.close()
finally:f.doCleanups()
