"""Candidate 10: Wallet 360 and Purchase 360 against real isolated HTTP/SQLite."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate10')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);cid=rec['customer']
    foreign=f.records(f.direct,f.owner_a)['customer']
    f.request(c+'/products/'+rec['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':3000},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.accountant,{'amount':15000},uuid4())
    supplier=f.request(c+'/suppliers',o,{'name':'شركة التوريد','phone':'01234567890'},uuid4())[0]['id']
    other=f.request(f.direct+'/suppliers',f.owner_a,{'name':'مورد آخر','phone':''},uuid4())[0]['id']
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
        from madar import fieldwork
        category=f.request(c+'/expense-categories',o,{'name':'تنقلات'},uuid4())[0]['id']
        follow=f.request(c+'/followups',f.rep,{'customer':cid,'date':str(fieldwork.today()),'reason':'collection','note':'متابعة اختبار'},uuid4())[0]['id']
        for w in (1440,390):
            pending=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id']
            ret=f.request(c+'/orders/'+order['id']+'/returns',f.rep,{'qty':1},uuid4())[0]['id'] if w==1440 else None
            f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':5000},uuid4())
            hand=f.request(c+'/handovers',f.rep,{'amount':1000},uuid4())[0]['id']
            exp=f.request(c+'/expenses',f.rep,{'category':category,'amount':1000,'note':'تنقلات اختبار'},uuid4())[0]['id']
            ctx,page,errors=page_for(o,w,'graphite');search(page,'مركز الموافقات')
            row=lambda key:page.locator('[data-decision-id="'+key+'"]')
            row(pending).wait_for();check(page,errors);page.screenshot(path=str(OUT/f'approvals-{w}.png'))
            row(pending).get_by_role('button',name='فتح ملف الطلب').click();d=page.get_by_role('dialog',name='ملف الطلب');d.wait_for();d.get_by_role('button',name='إغلاق').click()
            search(page,'مركز الموافقات');row(pending).wait_for()
            for key,button in [(pending,'تأكيد الاعتماد'),(hand,'تأكيد الاستلام'),(exp,'تأكيد الاعتماد')]+([(ret,'تأكيد الاعتماد')] if ret else []):
                row(key).locator('summary').click();row(key).get_by_role('button',name=button).click();row(key).wait_for(state='detached')
            assert next(x for x in f.request(c,o)[0]['orders'] if x['id']==pending)['status']=='invoiced'
            assert next(x for x in f.request(c,o)[0]['treasury']['handovers'] if x['id']==hand)['status']=='approved'
            assert next(x for x in f.request(c,o)[0]['expenses']['items'] if x['id']==exp)['status']=='approved'
            search(page,'مركز التنبيهات');row(follow).wait_for();
            if ret:
                row(ret).locator('summary').click();row(ret).get_by_role('button',name='تأكيد استلام المرتجع').click();row(ret).wait_for(state='detached');assert next(x for x in f.request(c,o)[0]['sales_returns'] if x['id']==ret)['status']=='received'
            page.screenshot(path=str(OUT/f'attention-{w}.png'));row(follow).get_by_role('button',name='فتح متابعة العميل').click();d=page.get_by_role('dialog',name='ملف العميل الشامل');d.wait_for();d.get_by_text('متابعة اختبار',exact=False).first.wait_for();d.get_by_role('button',name='إغلاق ملف العميل').click();check(page,errors)
            search(page,'نظرة عامة');page.locator('.luxe-exec-metrics').wait_for();page.locator('.luxe-exec-metrics button').nth(1).click();page.locator('.bi-details').get_by_text('الحركات الأصلية · كل الحركات · تحصيل',exact=True).wait_for();page.locator('.bi-details').get_by_text('الحركات الأصلية',exact=False).first.wait_for();page.screenshot(path=str(OUT/f'intelligence-{w}.png'));check(page,errors);ctx.close();print('PASS approvals, real writes, exact order, follow-up, BI',w,flush=True)
        pending=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id']
        cfg=master_access.defaults();aid=next(x['id'] for x in f.request(c,o)[0]['members'] if x['role']=='accountant');cfg['profiles']={'reader':{'name':'قراءة','base':'accountant','write':[]}};cfg['assignments']={aid:'reader'}
        ep='/master'+c+'/access';v=f.request(ep,f.master)[0]['active']['version'];draft=f.request(ep+'/draft',f.master,{'expected_version':v,'expected_draft':None,'config':cfg})[0]['draft'];f.request(ep+'/publish',f.master,{'draft_id':draft['id']})
        ctx,page,errors=page_for(f.accountant,390,'classic');search(page,'مركز الموافقات');page.locator('[data-decision-id="'+pending+'"]').wait_for();assert page.locator('.luxe-decision-confirm').count()==0;check(page,errors);ctx.close();print('PASS restricted writes hidden',flush=True)
        ctx,page,errors=page_for(f.rep,390,'graphite');assert page.locator('#workspace-approvals').count()==0;check(page,errors);ctx.close();print('PASS representative has no office queue',flush=True)
        ctx,page,errors=page_for(o,1440,'classic',False);assert page.locator('#workspace-approvals').count()==0;check(page,errors);ctx.close();print('PASS legacy UI retained',flush=True)
        browser.close()
finally:f.doCleanups()
