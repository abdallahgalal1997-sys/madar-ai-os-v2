"""Control Studio browser tests against actual isolated HTTP/SQLite, not mock APIs."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate11')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c=f.approval; access='/master'+c+'/access'; workspace='/master'+c+'/workspace'
    record=f.records(c,f.owner_b,f.rep_id)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        def page_for(cookie,w,preview=True):
            a=f.request('/me',cookie)[0]['appearance'];a.update(mode='dark',dark_theme='graphite');f.request('/me/appearance',cookie,a)
            ctx=browser.new_context(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body').encode() if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})});r=con.getresponse();return {'status':r.status,'body':r.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(content=(root/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true' if preview else 'false',1));return ctx,page,errors
        def check(p,errors):
            assert p.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),p.evaluate('[document.documentElement.scrollWidth,innerWidth]');assert not errors,errors
        def open_company(p):
            p.locator('.master-company-card').first.wait_for();p.locator('input[name=company_search]').fill('approval');p.get_by_role('button',name='إدارة الشركة').click()
        for w in (1440,390):
            ctx,p,err=page_for(f.master,w);open_company(p)
            p.get_by_role('button',name='الوحدات والأدوار تفعيل الوحدات وقوالب تقييد الكتابة').click();p.locator('select[name=control_member]').select_option(f.rep_id)
            if w==1440:
                p.get_by_role('button',name='إضافة قالب دور').click();p.locator('input[name=profile_name]').fill('مندوب تحصيل فقط');p.get_by_text('التحصيل والرد النقدي',exact=True).locator('input').check();p.locator('select[name=profile]').last.select_option('role_1')
                p.get_by_role('button',name='حفظ مسودة الصلاحيات').click();p.locator('input[name=confirm_access]').wait_for();assert f.request(c,f.rep)[0]['access_config']['profile'] is None
            p.locator('select[name=control_member]').select_option(f.rep_id);p.locator('.control-action-list').wait_for();assert p.locator('.control-action-row').filter(has_text='بيع / طلب / مرتجع').get_by_text('محجوب',exact=True).count()==1
            assert p.locator('.control-action-row').filter(has_text='تحصيل / رد نقدي').get_by_text('حسب الدور الأساسي',exact=True).count()==1
            check(p,err);p.evaluate('window.scrollTo(0,0)');p.screenshot(path=str(OUT/f'access-{w}.png'),full_page=True)
            if w==390:
                # Unsaved edits cannot accidentally publish an older saved draft.
                p.locator('input[name=profile_name]').fill('اسم غير محفوظ');p.locator('input[name=confirm_access]').check();p.get_by_role('button',name='نشر المسودة المحفوظة').click();p.get_by_text('احفظ التعديلات الحالية وأكد النشر أولًا.',exact=True).wait_for();assert f.request(access,f.master)[0]['active']['version']==0
                p.locator('input[name=profile_name]').fill('مندوب تحصيل فقط');p.get_by_role('button',name='نشر المسودة المحفوظة').click();p.get_by_text('لا توجد مسودة للنشر.',exact=True).wait_for();assert f.request(c,f.rep)[0]['access_config']['write']==['collections'];f.request(c+'/orders',f.rep,record,uuid4(),expected=403);f.request(c+'/customers/'+record['customer']+'/receipts',f.rep,{'amount':100},uuid4())
            p.get_by_role('button',name='رجوع للشركات').click();p.get_by_role('button',name='مساحة العمل ترتيب الأقسام وصفحة البداية لكل دور').click();p.locator('select[name=preview_role]').select_option('rep');p.locator('select[name=home]').select_option('customers');p.locator('.control-preview-canvas').get_by_text('العملاء',exact=True).wait_for();p.locator('select[name=mobile_3]').select_option('field');check(p,err);p.evaluate('window.scrollTo(0,0)');p.screenshot(path=str(OUT/f'workspace-{w}.png'),full_page=True)
            if w==1440:
                p.get_by_role('button',name='حفظ مسودة',exact=True).click();p.get_by_role('button',name='نشر المسودة المحفوظة').wait_for();assert f.request(c,f.rep)[0]['workspace_config']['home']=='today'
            else:
                # After selecting the saved draft values, publish with confirmation.
                p.get_by_text('أؤكد نشر المسودة للشركة',exact=True).locator('input').check();p.get_by_role('button',name='نشر المسودة المحفوظة').click();p.get_by_text('لا توجد مسودة',exact=True).wait_for();assert f.request(c,f.rep)[0]['workspace_config']['home']=='customers';assert 'field' in f.request(c,f.rep)[0]['workspace_config']['mobile']
            ctx.close();print('PASS control editor, preview, isolated draft/publish',w,flush=True)
        assert f.request(f.direct,f.owner_a)[0]['workspace_config']['version']==0
        f.request(access,f.owner_b,expected=403);f.request(workspace,f.rep,expected=403)
        ctx,p,err=page_for(f.rep,390);p.locator('.v2-page-title').wait_for();assert p.locator('.v2-page-title').inner_text()=='العملاء';check(p,err);ctx.close();print('PASS actual home and tenant/role isolation',flush=True)
        ctx,p,err=page_for(f.master,390,False);open_company(p);p.get_by_role('button',name='الوحدات والأدوار تفعيل الوحدات وقوالب تقييد الكتابة').click();p.locator('.master-access-stage').wait_for();assert p.locator('select[name=control_member]').count()==0;check(p,err);ctx.close();print('PASS legacy access UI',flush=True)
        browser.close()
finally:f.doCleanups()
