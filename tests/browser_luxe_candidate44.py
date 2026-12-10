"""Candidate 44 cross-workspace and theme acceptance, real HTTP bridge."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/tmp/luxe44'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    from uuid import uuid4
    record=f.records(c,o,f.rep_id,stock=50)
    f.request(c+'/orders',f.rep,record,uuid4())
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
            page.add_script_tag(content=js);page.locator('.master-company-card' if cookie==f.master else '.v2-page-title').first.wait_for(timeout=15000);return ctx,page,errors
        def search(page,text,kind=None):
            page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(text)
            b=page.locator('.luxe-command-results button').filter(has_text=text)
            if kind:b=b.filter(has_text=kind)
            b.first.click()
        def check(page,errors):
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),page.evaluate('[document.documentElement.scrollWidth,innerWidth]')
            assert not errors,errors
        # All authorized top-level workspace routes, four persisted themes, both widths.
        for role,cookie in [('owner',o),('accountant',f.accountant),('rep',f.rep)]:
            for w in (390,1440):
                for theme in ('classic','cloud','navy','graphite'):
                    ctx,page,errors=page_for(cookie,w,theme);page.set_default_timeout(10000)
                    assert page.locator('html').get_attribute('data-theme')==theme
                    links=page.locator('.luxe-sub-links > button[aria-controls]').evaluate_all(r"nodes=>nodes.map(b=>[b.getAttribute('aria-controls'), b.querySelector('span').textContent.replace(/\s*\(\d+\)$/, '')])")
                    assert links,role
                    for workspace,label in links:
                        # User-facing command search, rather than calling internal navigation functions.
                        page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(label)
                        page.locator('.luxe-command-results button').filter(has=page.get_by_text(label,exact=True)).first.click()
                        target=page.locator('#'+workspace);target.wait_for(state='visible')
                        assert page.locator('.company-pages > div:visible').count()==1,(role,workspace)
                        check(page,errors)
                        print('PASS WORKSPACE',role,w,theme,workspace,flush=True)
                    if role=='owner':
                        search(page,'مركز المبيعات');page.locator('#workspace-sales > .sales-center').wait_for()
                        page.screenshot(path=str(OUT/f'v44-sales-{w}-{theme}.png'))
                    ctx.close();print('PASS MATRIX',role,w,theme,flush=True)
        browser.close()
finally:f.doCleanups()
