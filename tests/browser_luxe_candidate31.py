"""Candidate 31: task center live HTTP/SQLite acceptance."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate31')); OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);cid=rec['customer']
    foreign=f.records(f.direct,f.owner_a)['customer']
    f.request(c+'/products/'+rec['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':3000},uuid4())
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
        day=fieldwork.today().isoformat()
        category=f.request(c+'/expense-categories',o,{'name':'تنقلات'},uuid4())[0]['id']
        def follow(note,reason='general'):
            return f.request(c+'/followups',f.rep,{'customer':cid,'date':day,'reason':reason,'note':note},uuid4())[0]['id']
        def row(page,id):return page.locator('.luxe-task-center [data-decision-id="'+id+'"]')
        for cookie,w,role,theme in [(o,1440,'owner','graphite'),(f.accountant,390,'accountant','cloud'),(f.rep,390,'rep','graphite')]:
            pending=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id']
            general=follow('نتيجة اختبار '+role); collect=follow('تحصيل اختبار '+role,'collection'); visit=follow('زيارة اختبار '+role,'visit')
            ctx,page,errors=page_for(cookie,w,theme)
            search(page,'مركز المتابعات'); center=page.locator('.luxe-task-center');row(page,general).wait_for();check(page,errors)
            assert page.locator('#workspace-approvals').count()==0
            assert row(page,collect).count()==1
            assert row(page,pending).count()==(0 if role=='rep' else 1)
            page.screenshot(path=str(OUT/f'center-{role}-{w}.png'));
            if role=='rep':
                row(page,visit).get_by_role('button',name='بدء الزيارة').click();dialog=page.locator('.luxe-visit-dialog[open]');dialog.wait_for();dialog.locator('.luxe-visit-back').click();print('PASS visit launched from task center',flush=True)
            print('PASS single center, scoped queues',role,flush=True)
            center.locator('[data-task-filter=collection]').click();assert row(page,general).count()==0 and row(page,collect).count()==1
            center.locator('input[name=task_search]').fill('تحصيل اختبار '+role);assert center.locator('.luxe-task-row').count()==1
            row(page,collect).get_by_role('button',name='تحصيل',exact=True).click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();assert popup.locator('select[name=customer]').input_value()==cid;popup.get_by_role('button',name='إغلاق العملية').click();check(page,errors)
            center.locator('[data-task-filter=all]').click();row(page,general).get_by_role('button',name='تسجيل النتيجة').click();popup.wait_for();popup.locator('input[name=outcome]').fill('تمت المتابعة');page.screenshot(path=str(OUT/f'review-{role}-{w}.png'));popup.get_by_role('button',name='تسجيل النتيجة',exact=True).click();row(page,general).wait_for(state='detached');row(page,collect).wait_for();assert not any(x['id']==general for x in f.request(c+'/followups?status=open',cookie)[0]['items']);print('PASS filter, correct customer, exact completion and refresh',role,flush=True)
            if role!='rep':
                search(page,'مركز الموافقات');row(page,pending).wait_for();assert row(page,collect).count()==0;row(page,pending).get_by_role('button',name='مراجعة طلب بيع').click();popup.wait_for();popup.get_by_role('button',name='تأكيد الاعتماد').click();row(page,pending).wait_for(state='detached');center.locator('[data-task-filter=approvals]').wait_for();assert next(x for x in f.request(c,o)[0]['orders'] if x['id']==pending)['status']=='invoiced';print('PASS legacy approval alias, real decision',role,flush=True)
            check(page,errors);ctx.close()
        # Explicit financial approval and receipt of return from the shared modal.
        f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':5000},uuid4())
        hand=f.request(c+'/handovers',f.rep,{'amount':1000},uuid4())[0]['id']
        exp=f.request(c+'/expenses',f.rep,{'category':category,'amount':1000,'note':'تنقلات اختبار'},uuid4())[0]['id']
        ret=f.request(c+'/orders/'+order['id']+'/returns',f.rep,{'qty':1},uuid4())[0]['id']
        ctx,page,errors=page_for(o,1440,'graphite');search(page,'مركز الموافقات')
        for key,openlabel,decision in [(hand,'مراجعة تسليم عهدة','تأكيد الاستلام'),(exp,'مراجعة مصروف','تأكيد الاعتماد'),(ret,'مراجعة مرتجع بيع','تأكيد الاعتماد')]:
            row(page,key).wait_for();row(page,key).get_by_role('button',name=openlabel).click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();popup.get_by_role('button',name=decision).click();row(page,key).wait_for(state='detached')
        live=f.request(c,o)[0];assert next(x for x in live['treasury']['handovers'] if x['id']==hand)['status']=='approved';assert next(x for x in live['expenses']['items'] if x['id']==exp)['status']=='approved';assert next(x for x in live['sales_returns'] if x['id']==ret)['status']=='approved'
        page.locator('[data-task-filter=operations]').click();row(page,ret).get_by_role('button',name='مراجعة استلام مرتجع').click();popup.wait_for();popup.get_by_role('button',name='تأكيد استلام المرتجع').click();row(page,ret).wait_for(state='detached');assert next(x for x in f.request(c,o)[0]['sales_returns'] if x['id']==ret)['status']=='received';print('PASS handover, expense, return approval and receipt',flush=True);check(page,errors);ctx.close()
        browser.close()
finally:f.doCleanups()
