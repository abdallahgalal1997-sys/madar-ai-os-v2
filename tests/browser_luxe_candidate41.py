"""Candidate 41 daily closing browser acceptance, real HTTP bridge."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from test_daily_closing_v41 import seed
from playwright.sync_api import sync_playwright
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe41'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    item,second,other,count,cid,hand=seed(f)
    c,o=f.approval,f.owner_b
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
            search(page,'مركز الإغلاق اليومي');center=page.locator('.close41-center');center.locator('.close41-metrics').first.wait_for()
            check(page,errors);page.screenshot(path=str(OUT/f'closing-{role}-{w}.png'))
            center.get_by_role('button',name='النقدية والمصروفات',exact=True).click()
            if role=='rep':
                center.get_by_role('button',name='طلب تسليم العهدة').click();d=page.get_by_role('dialog',name='طلب تسليم عهدة نقدية');d.locator('[name=amount]').fill('10');d.get_by_role('button',name='إرسال طلب التسليم').click();page.wait_for_function("!document.querySelector('dialog[open]')")
                assert f.request(c+'/daily-closing',f.rep)[0]['balances'][0]['pending']==2000
                center.locator('.close41-tabs').wait_for()
            if role=='accountant':
                center.get_by_role('button',name='مراجعة التسليم').click();d=page.get_by_role('dialog',name='مراجعة تسليم النقدية');d.get_by_role('button',name='تأكيد الاعتماد').click();page.wait_for_function("!document.querySelector('dialog[open]')")
                assert f.request(c+'/daily-closing',f.rep)[0]['balances'][0]['custody']==15000
                center.locator('.close41-tabs').wait_for()
            center.get_by_role('button',name='عهدة البضاعة',exact=True).click();check(page,errors);page.screenshot(path=str(OUT/f'custody-{role}-{w}.png'))
            if role=='owner':
                center.get_by_role('button',name='مراجعة الفرق').click();d=page.get_by_role('dialog',name='مراجعة فرق الجرد');d.locator('input[name=reason]').first.fill('تمت المراجعة');d.get_by_role('button',name='اعتماد تسوية الفرق').click();page.wait_for_function("!document.querySelector('dialog[open]')")
                assert not f.request(c+'/daily-closing',f.rep)[0]['counts']
                center.locator('.close41-tabs').wait_for()
            if role=='rep':
                center.get_by_role('button',name='جرد صنف آخر').click();d=page.get_by_role('dialog',name='اختيار الصنف للجرد');d.get_by_role('button',name='تحميل الرصيد').click();d=page.get_by_role('dialog',name='جرد عهدة الصنف');d.locator('input[name=counted]').fill('9');d.get_by_role('button',name='حفظ العد الفعلي').click();page.wait_for_function("!document.querySelector('dialog[open]')")
                assert not f.request(c+'/daily-closing',f.rep)[0]['counts']
            check(page,errors);ctx.close();print('PASS browser role',role,flush=True)
        browser.close()
finally:f.doCleanups()
