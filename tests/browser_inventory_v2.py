import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
import os
OUT=Path(os.environ.get('MADAR_BROWSER_OUTPUT','/tmp/madar-v2-inventory-check'));OUT.mkdir(parents=True,exist_ok=True)
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from uuid import uuid4
from http.client import HTTPConnection
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60); p=rec['product']
    f.request(c+'/products/'+p+'/commercial',o,{'pack_size':6,'wholesale_price':4000,'retail_price':5000,'revision':0},uuid4())
    f.request(c+'/products',o,{'name':'زيت الأرجان','price':5500,'stock':30})
    f.request(c+'/products',o,{'name':'كريم بانثينول','price':7500,'stock':40})
    t=f.request(c+'/stock-transfers',o,{'direction':'issue','rep':f.rep_id,'product':p,'qty':12},uuid4())[0]
    f.request(c+'/stock-transfers/'+t['id']+'/approve',o,{},uuid4())
    workflow='/master'+c+'/workflow'
    draft=f.request(workflow+'/draft',f.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
    f.request(workflow+'/publish',f.master,{'draft_id':draft['draft']['id']})
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0]['id'];f.request(c+'/orders/'+order+'/approve',o,{},uuid4())
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for w,h,role,cookie in [(1440,1000,'owner',o),(390,844,'owner',o),(390,844,'rep',f.rep),(390,844,'accountant',f.accountant)]:
            page=browser.new_page(viewport={'width':w,'height':h}); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body'),{'Cookie':cookie,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web'
            page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''))
            page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'));page.locator('.v2-nav-link').first.wait_for(timeout=10000,state='attached')
            if w>740:page.locator('.v2-nav-link').filter(has_text='المخزون').click()
            else:page.locator('.v2-bottom-link').filter(has_text='عهدتي' if role=='rep' else 'المخزون').click()
            tabs=page.locator('.stock-tabs');tabs.wait_for()
            pane=page.locator('.stock-pane:visible');assert pane.locator('.stock-metrics').count()==1
            assert 'كرتونة' in pane.inner_text(),pane.inner_text()
            pane.locator('input[name=stock_search]').fill('صنف');assert 'صنف' in pane.locator('.stock-responsive').inner_text()
            if role!='rep':
                loc=pane.locator('select[name=location]');loc.select_option(f.rep_id);assert 'وارد في الطريق' in pane.inner_text();loc.select_option('main')
            else:assert pane.locator('select[name=location]').count()==0
            pane.locator('input[name=stock_search]').fill('');page.screenshot(path=str(OUT/f'madar-v2-stock-{role}-{w}.png'))
            if role=='owner' and w==1440:
                row=pane.locator('.stock-responsive tbody tr').filter(has_text='صنف');row.get_by_role('button',name='جرد المخزن').click();pane.get_by_role('button',name='بدء الجرد').click();pane.locator('input[name=counted]').wait_for();pane.locator('input[name=counted]').fill('48');pane.get_by_role('button',name='حفظ نتيجة الجرد').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم حفظ نتيجة جرد')");assert f.request(c+'/products/'+p+'/inventory-counts',o)[0]['items'][0]['difference']==0
                pane.get_by_role('button',name='إغلاق الجرد').click()
            if role=='owner' and w==390:
                pane.locator('.stock-responsive').scroll_into_view_if_needed();page.screenshot(path=str(OUT/'madar-v2-stock-items-390.png'))
            tabs.get_by_role('button',name='التحويلات',exact=True).click();card=page.locator('.stock-transfer-card').first;card.wait_for();assert 'في الطريق' in card.inner_text()
            card.locator('summary').first.click();page.screenshot(path=str(OUT/f'madar-v2-transfers-{role}-{w}.png'))
            if role=='owner' and w==390:
                pane=page.locator('.stock-pane:visible'); create=pane.locator('details.stock-action-box').filter(has_text='تحويل جديد');create.locator('summary').click();create.locator('select[name=product]').select_option(p);create.locator('select[name=transfer_unit]').select_option('carton');create.locator('input[name=qty]').fill('2');assert '12' in create.inner_text();create.get_by_role('button',name='تسجيل تحويل').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم تسجيل التحويل')");assert any(x['qty']==12 and x['status']=='pending' for x in f.request(c+'/stock-transfers',o)[0]['items'])
            if role=='rep':
                card=page.locator('.stock-transfer-card').filter(has=page.get_by_text('تأكيد الاستلام',exact=True)).first;
                if card.locator('details').first.get_attribute('open') is None: card.locator('summary').first.click()
                details=card.locator('details').filter(has=page.get_by_text('تأكيد الاستلام',exact=True)).last
                details.locator('summary').first.click();details.locator('input[name=qty]').fill('6');details.get_by_role('button',name='تأكيد الاستلام').click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تمت إضافة')")
                state=f.request(c,f.rep)[0];assert state['products'][0]['stock']==6 or any(x['id']==p and x['stock']==6 for x in state['products']);assert page.locator('.stock-tabs button[aria-pressed=true]').inner_text()=='التحويلات'
            if role!='rep':
                page.locator('#workspace-inventory .v2-section-index').get_by_role('button',name='التجهيز والشحن').click()
                prep=page.locator('section').filter(has=page.get_by_role('heading',name='التجهيز والشحن',exact=True)).last
                prep.locator('.stock-transfer-card').first.wait_for();page.screenshot(path=str(OUT/f'madar-v2-prep-{role}-{w}.png'))
                if role=='owner' and w==1440:
                    prep.get_by_role('button',name='تم التجهيز',exact=True).click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تم التجهيز بنجاح')");assert next(x for x in f.request(c,o)[0]['orders'] if x['id']==order)['stage']=='ready'
                    prep.get_by_role('button',name='تسجيل الشحن',exact=True).click();page.wait_for_function("document.querySelector('#notice').textContent.includes('تسجيل الشحن بنجاح')");assert next(x for x in f.request(c,o)[0]['orders'] if x['id']==order)['stage']=='shipped'
                if role=='accountant':assert prep.locator('form').count()==0
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert not errors,errors
            print('PASS',role,w,flush=True);page.close()
        browser.close()
finally:f.doCleanups()
