"""Master access history restore using real backend and the existing browser API bridge."""
import os
import sys
from pathlib import Path
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access

f=FlowTests(); f.setUp()
try:
    path='/master'+f.approval+'/access'
    def publish(config):
        state=f.request(path,f.master)[0]
        draft=f.request(path+'/draft',f.master,{'expected_version':state['active']['version'],'expected_draft':None,'config':config})[0]['draft']
        f.request(path+'/publish',f.master,{'draft_id':draft['id']})
    c=master_access.defaults(); c['modules']['analytics']=False
    publish(c); publish(master_access.defaults())
    origin=f.server.origin
    out=Path(os.environ.get('MADAR_BROWSER_EVIDENCE','/tmp/madar-browser-evidence'));out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('MADAR_CHROMIUM','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for w in (1440,390):
            page=browser.new_page(viewport={'width':w,'height':900 if w>740 else 844})
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body').encode('utf-8') if options.get('body') is not None else None,{'Cookie':f.master,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'))
            page.locator('.master-company-card').first.wait_for(timeout=10000)
            page.locator('input[name=company_search]').fill('approval')
            page.get_by_role('button',name='إدارة الشركة').click()
            page.get_by_role('button',name='الوحدات والأدوار تفعيل الوحدات وقوالب تقييد الكتابة').click()
            active=f.request(path,f.master)[0]['active']['version']
            row=page.get_by_role('row').filter(has=page.get_by_role('cell',name='1',exact=True))
            row.get_by_role('button',name='استرجاع كمسودة').click()
            page.get_by_role('button',name='نشر المسودة المحفوظة').wait_for(timeout=10000)
            state=f.request(path,f.master)[0]
            assert state['active']['version']==active and state['draft']['config']==c
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
            page.screenshot(path=str(out/f'access-restore-{w}.png'),full_page=True)
            page.get_by_role('button',name='نشر المسودة المحفوظة').click()
            page.get_by_text('لا توجد مسودة للنشر.',exact=True).wait_for()
            assert f.request(path,f.master)[0]['active']['config']==c
            assert not errors,errors
            page.close();print('PASS API-bridged browser access restore',w,flush=True)
            publish(master_access.defaults())
        browser.close()
finally:f.doCleanups()
