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
        from madar import master_access
        from uuid import uuid4
        r=f.records(f.approval,f.owner_b,f.rep_id,stock=20)
        ep='/master'+f.approval+'/workflow'
        d=f.request(ep+'/draft',f.master,{'expected_version':1,'approval':False,'fulfillment':False})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':d['id']})
        ep='/master'+f.approval+'/access'
        def publish(groups):
            cfg=master_access.defaults();cfg['profiles']={'sales':{'name':'Sales','base':'rep','write':groups}};cfg['assignments']={f.rep_id:'sales'}
            v=f.request(ep,f.master)[0]['active']['version'];d=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':d['id']})
        for groups in (['sales'],['sales','collections']):
            publish(groups)
            for w in (390,1440):
                page,errors=page_for(f.rep,w);page.locator('.v2-page-title').wait_for();page.get_by_role('button',name='طلب جديد',exact=True).first.click()
                composer=page.locator('.sales-composer').filter(has=page.get_by_role('heading',name='طلب جديد',exact=True)).first
                composer.wait_for();assert composer.locator('input[name=receipt_amount]').count()==int('collections' in groups)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert not errors,errors
                if w==390 and groups==['sales']:page.screenshot(path='/mnt/data/madar-v2-audit-sales-restricted-390.png')
                page.close();print('PASS RECEIPT VISIBILITY',groups,w,flush=True)
        browser.close()
finally:f.doCleanups()
