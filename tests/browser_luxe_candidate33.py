"""Candidate 33: Customer360 live HTTP/SQLite acceptance."""
import os, sys
from pathlib import Path
from uuid import uuid4
from http.client import HTTPConnection
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from madar import master_access
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate33')); OUT.mkdir(parents=True,exist_ok=True)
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
    doc=f.request(c+'/sales-documents/orders',f.rep,{'customer':cid,'lines':[{'product':rec['product'],'qty':2,'expected_unit_price':4750}]},uuid4())[0]
    f.request(c+'/orders/'+doc['lines'][0]['id']+'/approve',o,{},uuid4())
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
            ctx,page,errors=page_for(cookie,w,theme);page.set_default_timeout(8000);search(page,'العملاء');d=page.locator('.luxe-operational-directory');row=d.locator('.crm-customer-row[data-customer-id="'+cid+'"]');row.locator('.crm-name').click();profile=page.locator('.luxe-customer360[open]');profile.locator('.luxe-customer-context').wait_for()
            account=f.request(c+'/customers/'+cid+'/profile',cookie)[0]['account'];fmt=lambda n:page.evaluate('(v)=>balanceText(v)',n)
            assert profile.locator('[data-profile-field=balance] strong').inner_text()==fmt(account['balance'])
            assert profile.locator('.crm-tabs button').count()==4
            assert profile.locator('[data-profile-field=sale] strong').inner_text()==page.evaluate('(n)=>money.format(n/100)',next(e['debit'] for e in reversed(account['entries']) if e['kind']=='invoice'))
            page.screenshot(path=str(OUT/f'profile-{role}-{w}.png'));check(page,errors)
            profile.locator('[data-view=statement]').click();ledger=profile.locator('.luxe-360-ledger-row');assert ledger.count()==len(account['entries']);assert ledger.first.get_attribute('data-entry-ref')==account['entries'][-1]['ref']
            invoice=ledger.filter(has=page.get_by_role('button',name='ملخص الفاتورة',exact=True)).first;invoice.get_by_role('button',name='ملخص الفاتورة').click();summary=page.locator('.luxe-saved-invoice[open]');summary.locator('[data-invoice-field=net]').wait_for();assert summary.locator('[data-invoice-field=net] strong').inner_text()==page.evaluate('(n)=>money.format(n/100)',doc['total']);page.screenshot(path=str(OUT/f'invoice-{role}-{w}.png'));summary.get_by_role('button',name='إغلاق',exact=True).click();assert profile.is_visible()
            page.screenshot(path=str(OUT/f'account-{role}-{w}.png'));profile.locator('[data-view=sales]').click();assert profile.locator('.luxe-360-documents .luxe-360-event').count()==1;profile.locator('[data-view=tasks]').click();assert profile.get_by_text('أقرب المتابعات المفتوحة',exact=True).count()==1
            profile.locator('.luxe-360-details summary').click();profile.get_by_role('button',name='عرض / تعديل البيانات').click();assert profile.locator('.customer-overview').is_visible();assert profile.locator('summary').filter(has_text='مواقع التتبع وفروع العميل').count()==(1 if role=='owner' else 0)
            profile.locator('[data-action="customer.collection"]').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();assert popup.locator('select[name=customer]').input_value()==cid
            popup.locator('input[name=amount]').fill('1.23');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.wait_for(state='hidden',timeout=15000);assert f.request(c+'/customers/'+cid+'/statement',cookie)[0]['balance']==account['balance']-123
            profile.locator('[data-profile-field=balance]').wait_for(timeout=10000);assert profile.locator('[data-profile-field=balance] strong').inner_text()==fmt(account['balance']-123);check(page,errors);print('PASS profile balance, account, invoice, role data and real receipt',role,flush=True);ctx.close()
        browser.close()
finally:f.doCleanups()
