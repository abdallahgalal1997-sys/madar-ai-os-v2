import sys,os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from uuid import uuid4
from http.client import HTTPConnection
OUT=Path(os.environ.get('MADAR_BROWSER_OUTPUT','/tmp/madar24-design'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b; rec=f.records(c,o,f.rep_id,stock=60);p=rec['product']
    p2=f.request(c+'/products',o,{'name':'زيت الأرجان','price':5500,'stock':30})[0]['id']
    f.request(c+'/products/'+p+'/commercial',o,{'pack_size':6,'wholesale_price':4000,'retail_price':5000,'revision':0},uuid4())
    f.request(c+'/customers',o,{'name':'عميل جديد','rep':f.rep_id})
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id'];f.request(c+'/orders/'+order+'/approve',o,{},uuid4())
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for w,h,role,cookie in [(1440,1000,'owner',o),(390,844,'owner',o),(320,740,'owner',o),(390,844,'rep',f.rep),(390,844,'accountant',f.accountant)]:
            page=browser.new_page(viewport={'width':w,'height':h},reduced_motion='reduce');errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,(options['body'].encode('utf-8') if isinstance(options.get('body'),str) else options.get('body')),{'Cookie':cookie,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web'
            page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''))
            page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'));page.locator('.v2-nav-link').first.wait_for(timeout=10000,state='attached')
            def go(id):
                link=page.locator(f'.v2-nav-link[aria-controls="workspace-{id}"]')
                if w<=740:page.locator('.v2-bottom-link').filter(has_text='المزيد').click()
                link.click();page.locator('#workspace-'+id).wait_for(state='visible');page.wait_for_timeout(120)
            for theme in ('classic','navy','cloud','graphite') if role=='owner' and w==390 else ('classic','navy'):
                page.evaluate('(theme)=>document.documentElement.dataset.theme=theme',theme)
                for id in ('today','customers','sales','inventory','finance','field','reports'):
                    if page.locator(f'.v2-nav-link[aria-controls="workspace-{id}"]').count()==0:continue
                    go(id)
                    if id=='customers':page.locator('.crm-customer-row').first.wait_for(timeout=10000)
                    if id=='today':page.locator('.v2-metric:visible').first.wait_for(timeout=10000)
                    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),(role,w,id,theme,page.evaluate('document.documentElement.scrollWidth'))
                    assert not errors,errors
                    if (role=='owner' and w in (390,1440) and theme in ('classic','navy') and id in ('today','customers','sales','inventory','finance','reports')) or (role=='rep' and theme=='navy' and id=='today'):
                        page.screenshot(path=str(OUT/f'madar-v2-refined-{role}-{id}-{w}-{theme}.png'))
                print('PASS',role,w,theme,flush=True)
            page.close()
        browser.close()
finally:f.doCleanups()
