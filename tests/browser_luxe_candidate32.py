"""Candidate 32: customer directory live HTTP/SQLite acceptance."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate32')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);cid=rec['customer']
    foreign=f.records(f.direct,f.owner_a)['customer']
    f.request(c+'/products/'+rec['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':3000},uuid4())
    f.request(c+'/customers/'+cid+'/profile',o,{'phone':'01012345678','address':'الغربية / طنطا / وسط البلد','revision':0},uuid4())
    other=f.request(c+'/customers',o,{'name':'صيدلية المحلة','rep':f.rep_id,'phone':'01022223333','address':'الغربية / المحلة الكبرى'},uuid4())[0]['id']
    peer=f.member(c,o,'directory-v32-peer','rep')
    hidden=f.request(c+'/customers',o,{'name':'عميل مندوب آخر','rep':peer,'address':'الدقهلية'},uuid4())[0]['id']
    from madar import fieldwork
    from urllib.parse import urlencode
    day=fieldwork.today().isoformat()
    visit=f.request(c+'/followups',f.rep,{'customer':other,'date':day,'reason':'visit','note':'زيارة مستحقة'},uuid4())[0]['id']
    pending=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id']
    base=f'http://127.0.0.1:{f.server.server_port}'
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
        def get(cookie,**kwargs):
            return f.request(c+'/receivables?'+urlencode({'status':'all','operational':'1',**kwargs}),cookie)[0]
        for cookie,w,role,theme in [(o,1440,'owner','graphite'),(f.accountant,390,'accountant','cloud'),(f.rep,390,'rep','graphite')]:
            data=get(cookie); assert data['summary']['active_count']==1
            assert (hidden in [x['id'] for x in data['items']]) == (role!='rep')
            assert [x['id'] for x in get(cookie,focus='visit')['items']]==[other]
            assert [x['id'] for x in get(cookie,focus='order')['items']]==[cid]
            assert [x['id'] for x in get(cookie,address='طنطا',search='010123')['items']]==[cid]
            ctx,page,errors=page_for(cookie,w,theme);search(page,'العملاء');d=page.locator('.luxe-operational-directory');rows=d.locator('.crm-customer-row');rows.first.wait_for()
            assert rows.count()==len(data['items']);assert d.locator('.crm-metric strong').all_text_contents()==[str(data['summary'][k]) for k in ['all_count','active_count','due_count']]
            page.screenshot(path=str(OUT/f'directory-{role}-{w}.png'));check(page,errors)
            d.locator('[data-directory-filter=visit]').click();page.wait_for_function("document.querySelectorAll('.luxe-operational-directory .crm-customer-row').length===1");assert rows.first.get_attribute('data-customer-id')==other
            if role=='rep':
                rows.first.locator('.luxe-directory-primary').click();page.locator('.luxe-visit-dialog[open]').wait_for();page.locator('.luxe-visit-back').click()
            d.locator('[data-directory-filter=order]').click();page.wait_for_function("document.querySelector('.luxe-operational-directory .crm-customer-row')?.dataset.customerId === '"+cid+"'");assert rows.first.locator('.luxe-directory-primary').get_attribute('data-action')=='customer.open-order'
            d.locator('[data-directory-filter=due]').click();page.wait_for_function("document.querySelector('.luxe-operational-directory [data-directory-filter=due]')?.getAttribute('aria-pressed')==='true'")
            d.locator('input[name=search]').fill('010123');page.wait_for_function("document.querySelector('.luxe-operational-directory .crm-count')?.textContent.includes('1 نتيجة')")
            row=rows.first;assert row.get_attribute('data-customer-id')==cid
            row.locator('.luxe-directory-more summary').click();row.locator('[data-action="customer.collection"]').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();assert popup.locator('select[name=customer]').input_value()==cid
            before=f.request(c+'/customers/'+cid+'/statement',cookie)[0]['balance'];popup.locator('input[name=amount]').fill('1.23');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.wait_for(state='hidden',timeout=15000);assert f.request(c+'/customers/'+cid+'/statement',cookie)[0]['balance']==before-123;row.locator('.crm-name').click();profile=page.locator('.crm-dialog[open]');profile.wait_for();profile.locator('.luxe-customer-context').wait_for();profile.locator('.crm-close').click();check(page,errors);print('PASS directory totals, role scope, filters, direct receipt and profile',role,flush=True);ctx.close()
        browser.close()
finally:f.doCleanups()
