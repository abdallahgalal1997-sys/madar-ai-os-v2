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
        f.records(f.approval,f.owner_b,f.rep_id)
        page,errors=page_for(f.master,1440)
        page.locator('.master-company-card').first.wait_for(timeout=10000)
        page.locator('input[name=company_search]').fill('approval')
        page.get_by_role('button',name='إدارة الشركة').click()
        page.get_by_role('button',name='الوحدات والأدوار تفعيل الوحدات وقوالب تقييد الكتابة').click()
        page.get_by_role('button',name='إضافة قالب دور').click()
        page.locator('input[name=profile_name]').fill('دليل العملاء فقط')
        page.locator('.access-profile input[type=checkbox]').first.check()
        page.locator('.access-profile .access-checks input[type=checkbox]').first.check()
        page.locator('select[name=profile]').last.select_option('role_1')
        page.screenshot(path='/mnt/data/madar-v2-restricted-master-1440.png',full_page=True)
        page.get_by_role('button',name='حفظ مسودة الصلاحيات').click()
        page.get_by_role('button',name='نشر المسودة المحفوظة').wait_for()
        page.get_by_role('button',name='نشر المسودة المحفوظة').click()
        page.get_by_text('لا توجد مسودة للنشر.').wait_for()
        assert f.request(f.approval,f.rep)[0]['access_config']['read']==['customers']
        assert not errors,errors;page.close();print('PASS MASTER PUBLISH',flush=True)
        for w in (1440,390):
            page,errors=page_for(f.rep,w)
            page.get_by_text('وضع القراءة المقيدة',exact=True).wait_for()
            assert not page.locator('.v2-sidebar').get_by_text('المبيعات',exact=True).count()
            assert not page.get_by_role('button',name='فتح الإشعارات').count()
            nav=page.locator('.v2-sidebar' if w==1440 else '.v2-bottom')
            nav.get_by_role('button',name='العملاء' if w==390 else 'دليل العملاء',exact=True).click()
            page.get_by_role('button',name='عرض البيانات').click()
            page.locator('.stock-responsive[aria-label="دليل العملاء"] table').wait_for()
            assert page.locator('.stock-responsive[aria-label="دليل العملاء"] table').get_by_text('عميل',exact=True).count()==1
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
            page.screenshot(path=f'/mnt/data/madar-v2-restricted-rep-{w}.png',full_page=True)
            assert not errors,errors;page.close();print('PASS RESTRICTED',w,flush=True)
        browser.close()
finally:f.doCleanups()
