import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from http.client import HTTPConnection
f=FlowTests();f.setUp()
try:
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        def page_for(cookie,w):
            page=browser.new_page(viewport={'width':w,'height':900 if w>740 else 844}); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body').encode('utf-8') if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'));return page,errors
        for w in (1440,390):
            page,errors=page_for(f.master,w)
            page.locator('.master-company-card').first.wait_for(timeout=10000)
            page.locator('input[name=company_search]').fill('approval')
            page.get_by_role('button',name='إدارة الشركة').click();page.get_by_text('حالة التكوين',exact=True).wait_for()
            page.get_by_role('button',name='مساحة العمل ترتيب الأقسام وصفحة البداية لكل دور').click()
            page.locator('select[name=preview_role]').select_option('rep');page.locator('select[name=mobile_0]').select_option('field')
            page.locator('input[name=phone]').check();page.locator('input[name=invoice_title]').fill('فاتورة الشركة')
            page.locator('.master-mobile-config').scroll_into_view_if_needed();page.screenshot(path=f'/mnt/data/madar-v2-universal-nav-{w}.png')
            page.locator('input[name=phone]').scroll_into_view_if_needed();page.screenshot(path=f'/mnt/data/madar-v2-universal-fields-{w}.png')
            page.get_by_role('button',name='حفظ مسودة جميع الإعدادات').click();page.get_by_text('مسودة محفوظة',exact=True).wait_for()
            page.locator('input[name=confirm]').check();page.get_by_role('button',name='نشر المسودة المحفوظة').click();page.get_by_text('لا توجد مسودة',exact=True).wait_for()
            assert f.request(f.approval,f.rep)[0]['workspace_config']['mobile'][0]=='field'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert not errors,errors
            page.close();print('PASS CONFIG',w,flush=True)
        page,errors=page_for(f.rep,390);page.locator('.v2-page-title').wait_for();assert page.locator('.v2-bottom').get_by_text('الزيارات',exact=True).count()==1;assert not errors,errors;page.screenshot(path='/mnt/data/madar-v2-universal-rep-390.png');page.close();print('PASS REP CUSTOM NAV',flush=True)
        customer=f.request(f.approval+'/customers',f.owner_b,{'name':'اختبار العميل','phone':'01012345678','address':'طنطا','rep':f.rep_id})[0]['id']
        page,errors=page_for(f.owner_b,390);page.locator('.v2-page-title').wait_for();page.locator('.v2-bottom').get_by_text('العملاء',exact=True).click();page.locator('.crm-create summary').click();assert page.locator('.crm-create input[name=phone]').get_attribute('required') is not None;assert not errors,errors;page.close();print('PASS REQUIRED FORM',flush=True)
        from madar import master_access
        config=master_access.defaults();config['profiles']={'reader':{'name':'قراءة','base':'rep','write':[]}};config['assignments']={f.rep_id:'reader'}
        path='/master'+f.approval+'/access';draft=f.request(path+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':config})[0]['draft'];f.request(path+'/publish',f.master,{'draft_id':draft['id']})
        page,errors=page_for(f.rep,390);page.locator('.v2-page-title').wait_for();page.locator('.v2-bottom').get_by_text('العملاء',exact=True).click();page.locator('.crm-customer-row').first.wait_for();assert page.locator('.crm-row-actions').get_by_text('تحصيل',exact=True).count()==0
        page.locator('.crm-name').first.click();page.locator('.crm-profile-hero').wait_for();assert page.locator('.crm-actions').get_by_text('تحصيل',exact=True).count()==0;assert not errors,errors;page.close();print('PASS RESTRICTED CRM',flush=True)
        browser.close()
finally:f.doCleanups()
