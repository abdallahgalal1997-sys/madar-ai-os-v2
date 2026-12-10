"""Candidate 34: Acquisition center live HTTP/SQLite acceptance."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate34')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    f.records(c,o,f.rep_id,stock=40)
    from madar import fieldwork
    for name,stages in [('صيدلية المستقبل',()),('مؤسسة الإيمان',('contacted',)),('مركز الحياة',('contacted','visited','negotiating')),('صيدلية النور',('contacted','visited','negotiating','ready'))]:
        pid=f.request(c+'/field-prospects',f.rep,{'name':name,'region':'طنطا','next_followup':str(fieldwork.today())},uuid4())[0]['id']
        for stage in stages: f.request(c+'/field-prospects/'+pid+'/advance',f.rep,{'status':stage},uuid4())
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
        for cookie,w,role,theme in [(o,1440,'owner','graphite'),(f.rep,390,'rep','graphite')]:
            ctx,page,errors=page_for(cookie,w,theme);page.set_default_timeout(8000)
            search(page,'الزيارات والمتابعات');page.locator('.field-tabs').get_by_role('button',name='اكتساب العملاء',exact=True).click()
            section=page.locator('.acq-center');section.locator('.acq-row').first.wait_for();assert section.locator('.acq-row').count()==4
            check(page,errors);page.screenshot(path=str(OUT/f'acquisition-{role}-{w}.png'),full_page=True)
            if role=='rep':
                section.get_by_role('button',name='+ عميل محتمل',exact=True).click();d=page.locator('.acq-dialog[open]');d.locator('input[name=name]').fill('فرصة من الواجهة');d.locator('input[name=region]').fill('طنطا');d.get_by_role('button',name='حفظ العميل المحتمل').click();d.wait_for(state='hidden');section.get_by_text('فرصة من الواجهة',exact=True).wait_for();row=section.locator('.acq-row').filter(has_text='فرصة من الواجهة');row.get_by_role('button',name='تسجيل التواصل').click();d=page.locator('.acq-dialog[open]');d.get_by_role('button',name='تسجيل التواصل').click();d.wait_for(state='hidden');row.locator('.acq-state .badge').get_by_text('تم التواصل',exact=True).wait_for();check(page,errors)
            ctx.close();print('PASS live acquisition',role,w,flush=True)
        browser.close()
finally:f.doCleanups()
