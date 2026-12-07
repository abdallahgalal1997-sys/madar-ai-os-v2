"""Real Chromium UI with HTTP test backend via existing isolated-environment bridge."""
import sys, os, io
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from uuid import uuid4
from http.client import HTTPConnection
from openpyxl import Workbook
OUT=Path(os.environ.get('MADAR_BROWSER_OUTPUT','/tmp/madar31-browser'))
OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    customer=f.records(c,o,f.rep_id)['customer']
    wallet=f.request(c+'/financial-wallets',o,{'name':'محفظة اختبار','kind':'wallet'},uuid4())[0]['id']
    f.request(c+'/financial-wallets/receipts',o,{'customer':customer,'wallet':wallet,'amount':10000},uuid4())
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for w,h in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport={'width':w,'height':h});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    body=options.get('body');con.request(options.get('method','GET'),path,body.encode('utf-8') if isinstance(body,str) else body,{'Cookie':o,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''))
            page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'));page.locator('.v2-nav-link').first.wait_for(timeout=10000,state='attached')
            nav=page.locator('.v2-nav-link' if w>740 else '.v2-bottom-link');nav.filter(has_text='العملاء').click()
            crm=page.locator('.crm-directory');crm.locator('.crm-customer-row').first.wait_for();box=crm.locator('details.crm-create').filter(has_text='استيراد عملاء من Excel');box.locator('summary').click()
            def upload(name, phone):
                book=Workbook();book.active.append(['المدينة','تليفون','اسم الشركة']);book.active.append(['طنطا',phone,name]);stream=io.BytesIO();book.save(stream)
                box.locator('input[type=file]').set_input_files({'name':'customers.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':stream.getvalue()})
                box.locator('select[name=name_column]').wait_for(state='visible');box.locator('select[name=name_column]').select_option('2');box.locator('select[name=phone_column]').select_option('1');box.locator('select[name=address_column]').select_option('0');box.locator('select[name=import_rep]').select_option(f.rep_id)
                box.get_by_role('button',name='معاينة قبل الحفظ').click()
            upload('عميل Excel '+str(w),1012345678)
            box.get_by_text('صحّح الأخطاء قبل الاعتماد.',exact=False).wait_for();assert box.get_by_role('button',name='اعتماد الاستيراد').is_disabled()
            upload('عميل Excel '+str(w),'0101234'+str(w).zfill(4))
            box.get_by_text('تم التحقق، يمكنك الاعتماد.',exact=False).wait_for();box.scroll_into_view_if_needed();page.screenshot(path=str(OUT/f'dev31-excel-{w}.png'))
            box.get_by_role('button',name='اعتماد الاستيراد').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم استيراد العملاء')")
            assert any(r['name']=='عميل Excel '+str(w) for r in f.request(c+'/receivables?status=all',f.rep)[0]['items'])
            if w<=740:page.locator('.v2-bottom-link').filter(has_text='المزيد').click()
            page.locator('.v2-nav-link').filter(has_text='الحسابات والأواجل').click();page.locator('.finance-tabs').get_by_role('button',name='الخزائن والمحافظ').click()
            pane=page.locator('.finance-pane:visible');refund=pane.locator('section').filter(has=page.get_by_role('heading',name='رد رصيد عميل من حساب محدد',exact=True))
            # The shared panel uses a section with a heading; target the unique form itself.
            refund=pane.locator('form').filter(has=page.get_by_role('button',name='تسجيل رد الرصيد',exact=True));refund.wait_for()
            refund.locator('select[name=customer]').select_option(customer);refund.locator('select[name=wallet]').select_option(wallet);refund.locator('input[name=amount]').fill('5');refund.locator('input[name=reason]').fill('رد فائض اختبار');refund.scroll_into_view_if_needed();page.screenshot(path=str(OUT/f'dev31-refund-{w}.png'))
            refund.get_by_role('button',name='تسجيل رد الرصيد').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم الحفظ')")
            expected=9500 if w==1440 else 9000
            assert f.request(c+'/financial-wallets',o)[0]['total']==expected
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert not errors,errors
            print('PASS',w,flush=True);page.close()
        browser.close()
finally:f.doCleanups()
