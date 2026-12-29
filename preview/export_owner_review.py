"""Export a read-only role review from the disposable PostgreSQL fixture.
No test server is exposed; no production config, secrets, sessions or writes are exported.
"""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, threading
from datetime import datetime
from urllib.parse import urlsplit
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import unittest

from playwright.sync_api import sync_playwright, expect
from test_postgres_http_staging import PostgresFinanceTests
from test_workflows import PASSWORD
from madar import reports

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'review-export'
ROLES = [('approval','owner'),('procurement-accountant','accountant'),('rep','rep')]
FILES=('app.js','style.css','experiences.css','connectivity.js','madar-identity.webp')
def scrub(value):
    if isinstance(value, list): return [scrub(v) for v in value]
    if isinstance(value,dict):
        return {k:scrub(v) for k,v in value.items() if k.lower() not in
                {'password','password_hash','token','access_token','refresh_token','secret','session','cookie','api_key','private_key'}}
    return value
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    assert os.environ.get('MADAR_ENV')=='test'
    assert os.environ.get('MADAR_DISPOSABLE_TEST_CLUSTERS')=='yes'
    source=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if OUT.exists():shutil.rmtree(OUT)
    OUT.mkdir()
    (OUT/'review-data').mkdir()
    for name in FILES: shutil.copyfile(ROOT/'web'/name,OUT/name)
    html=(ROOT/'web/index.html').read_text()
    assert '<script src="/connectivity.js" defer></script>' in html
    html=html.replace('<title>مدار</title>','<title>مدار | معاينة خاصة</title>\n<link rel="stylesheet" href="/owner-review.css">\n<script src="/owner-review.js" defer></script>',1)
    html=html.replace('<body>','<body>\n<div id="review-strip" dir="rtl"><strong>معاينة تطوير خاصة</strong><span>بيانات اختبار مسجلة · عرض فقط، بدون حفظ</span><nav aria-label="أدوار المعاينة"><a href="/review.html?ui=operating&role=owner">المالك</a><a href="/review.html?ui=operating&role=accountant">المحاسب</a><a href="/review.html?ui=operating&role=rep">المندوب</a></nav><span id="review-feedback" role="status"></span></div>',1)
    (OUT/'review.html').write_text(html)
    for name in ('owner-review.js','owner-review.css','owner-review-index.html'):
        shutil.copyfile(ROOT/'preview'/name,OUT/('index.html' if name.endswith('index.html') else name))
    fixture=PostgresFinanceTests('test_accounting_reports_ledger_chart_and_receivables')
    try:
        fixture.setUp()
        c=fixture.case
        customer_a=fixture.post('/customers',{'name':'صيدلية الرواد - اختبار','phone':'01000000001','address':'عنوان تجريبي','rep':c.rep_id})['id']
        customer_b=fixture.post('/customers',{'name':'متجر النور - اختبار','phone':'01000000002','address':'عنوان تجريبي','rep':c.rep_id})['id']
        product_a=fixture.post('/products',{'name':'كريم ترطيب 100 مل','price':18500,'stock':120,'category':None})['id']
        product_b=fixture.post('/products',{'name':'سيروم عناية 50 مل','price':9500,'stock':85,'category':None})['id']
        def order(customer,product,price,qty,stage):
            result=fixture.post('/sales-documents/orders',{'customer':customer,'lines':[{'product':product,'qty':qty,'expected_unit_price':price}]})
            assert result['status']=='waiting'
            endpoint='/orders/'+result['lines'][0]['id']
            if stage!='waiting':
                for act in ('approve','ready','ship'):fixture.post(endpoint+'/'+act,{})
            if stage=='delivered':
                fixture.post(endpoint+'/deliver',{'recipient':'مستلم تجريبي','delivery_note':'اختبار تشغيل','receipt_amount':50000})
        order(customer_a,product_a,18500,12,'waiting')
        order(customer_b,product_b,9500,8,'shipped')
        order(customer_a,product_a,18500,10,'delivered')
        fixture.post('/customers/'+customer_a+'/receipts',{'amount':3000})
        fixture.post('/customers/'+c.rep_customer+'/receipts',{'amount':6000},fixture.rep)
        fixture.post('/handovers',{'amount':4000},fixture.rep)
        url=f'http://127.0.0.1:{c.server.server_port}'
        date=datetime.now(reports.CAIRO).date().isoformat()
        meta={'source_sha':source,'date':date,'synthetic':True,'read_only':True,'roles':{},'source_assets':{name:sha(OUT/name) for name in FILES}}
        meta['source_assets']['index.html']=sha(ROOT/'web/index.html')
        with sync_playwright() as p:
            browser=p.chromium.launch(args=['--no-sandbox','--no-proxy-server'])
            for email,role in ROLES:
                entries={}
                page=browser.new_page(viewport={'width':1440,'height':960})
                page.set_default_timeout(15000)
                def capture(req):
                    if req.method!='GET':return
                    parsed=urlsplit(req.url)
                    if not req.url.startswith(url+'/') or not (parsed.path.startswith('/api/v1/') or parsed.path=='/readyz'):return
                    resp=req.response()
                    if resp is None or 'application/json' not in (resp.headers.get('content-type') or ''):return
                    key=parsed.path+('?' + parsed.query if parsed.query else '')
                    try:entries[key]={'status':resp.status,'body':scrub(resp.json())}
                    except Exception: pass
                page.on('requestfinished',capture)
                page.route('**/*',lambda route: route.continue_() if route.request.method=='GET' or route.request.url==url+'/api/v1/login' else route.fulfill(status=403,content_type='application/json',body='{"error":"review_read_only"}'))
                page.goto(url+'/?ui=operating')
                page.locator('input[name=email]').fill(email+'@example.test')
                page.locator('input[name=password]').fill(PASSWORD)
                page.get_by_role('button',name='دخول',exact=True).click()
                expect(page.locator('.operating-shell')).to_have_attribute('data-role',role)
                page.locator('.operating-sidebar [data-section="today"]').click()
                page.get_by_text('آخر قراءة ناجحة:',exact=False).wait_for()
                routes=page.locator('.operating-sidebar [data-section]').evaluate_all('(els)=>els.map(e=>e.dataset.section)')
                for route in routes:
                    page.locator('.operating-sidebar [data-section="'+route+'"]').click()
                    page.wait_for_timeout(350)
                if role=='owner':
                    page.locator('.operating-sidebar [data-section=field]').click()
                    gps=page.locator('.madar-tracking-dashboard')
                    gps_tab=page.locator('.operating-page:not([hidden]) .operating-task-tabs').get_by_role('button',name='مركز التتبع الميداني',exact=True)
                    if gps_tab.count():gps_tab.click()
                    if not gps.evaluate("n=>n.open"):gps.locator('summary').first.click()
                    expect(gps.locator('.madar-tracking-metric')).to_have_count(4)
                    page.wait_for_timeout(200)
                    assert any('/location/sessions?' in k and v['status']==200 for k,v in entries.items())
                else:
                    assert page.locator('.madar-tracking-dashboard').count()==0
                page.wait_for_timeout(1000)
                assert entries['/api/v1/me']['status']==200
                me=entries['/api/v1/me']['body']; assert me['email']==email+'@example.test'
                assert any(k.endswith('/live-state') and v['status']==200 for k,v in entries.items())
                assert any(k.endswith('/live-summary') and v['status']==200 for k,v in entries.items())
                # Capture genuine, bounded reads for the role's existing synthetic
                # customers and journal accounts so the published review can open
                # actual content, not only the navigation shell. No POST permitted.
                company_id=me['companies'][0]['id']
                company_endpoint='/api/v1/companies/'+company_id
                company_data=entries[company_endpoint]['body']
                ids=[customer['id'] for customer in company_data['customers']][:20]
                assert ids
                read_checks=page.evaluate('''async ({endpoint,ids})=>{
                    const statuses=[];
                    for(const id of ids)for(const suffix of ['account','statement']){
                      const r=await fetch(endpoint+'/customers/'+id+'/'+suffix);
                      await r.json();statuses.push([suffix,r.status]);
                    }
                    return statuses;
                }''',{'endpoint':company_endpoint,'ids':ids})
                assert any(kind=='account' and status==200 for kind,status in read_checks)
                assert any(kind=='statement' and status==200 for kind,status in read_checks)
                ledger_checks=[]
                if role!='rep':
                    trial=next(v['body'] for k,v in entries.items() if '/trial-balance?' in k and v['status']==200)
                    ledger_checks=page.evaluate('''async ({endpoint,trial})=>{
                        const statuses=[];
                        for(const row of trial.accounts.slice(0,24)){
                          const q=new URLSearchParams({from:trial.from,to:trial.to,account:row.account,page:'1'});
                          const r=await fetch(endpoint+'/account-ledger?'+q);await r.json();statuses.push(r.status);
                        }
                        return statuses;
                    }''',{'endpoint':company_endpoint,'trial':trial})
                    assert 200 in ledger_checks
                page.wait_for_timeout(300)
                assert any('/customers/' in k and k.endswith('/account') and v['status']==200 for k,v in entries.items())
                assert role=='rep' or any('/account-ledger?' in k and v['status']==200 for k,v in entries.items())
                (OUT/'review-data'/f'{role}.json').write_text(json.dumps({'role':role,'date':date,'responses':entries},ensure_ascii=False))
                meta['roles'][role]={'routes':routes,'responses':len(entries),'customer_detail_reads':sum(status==200 for _,status in read_checks),'ledger_detail_reads':ledger_checks.count(200)}
                page.close()
            browser.close()
        (OUT/'review-data'/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
        # Validate exported frontend with only replay data, not the PG server.
        class Static(SimpleHTTPRequestHandler):
            def __init__(self,*args,**kw):super().__init__(*args,directory=str(OUT),**kw)
            def log_message(self,*args):pass
        static=ThreadingHTTPServer(('127.0.0.1',0),Static)
        thread=threading.Thread(target=static.serve_forever,daemon=True);thread.start()
        try:
            with sync_playwright() as p:
                browser=p.chromium.launch(args=['--no-sandbox','--no-proxy-server'])
                for _,role in ROLES:
                    page=browser.new_page(viewport={'width':390 if role=='rep' else 1440,'height':844 if role=='rep' else 960})
                    page.goto(f'http://127.0.0.1:{static.server_port}/review.html?ui=operating&role={role}')
                    expect(page.locator('.operating-shell')).to_have_attribute('data-role',role,timeout=15000)
                    if role=='owner':
                        page.locator('.operating-account > summary').click()
                        page.locator('.madar-palette-choice[data-palette=emerald]').click()
                        expect(page.locator('html')).to_have_attribute('data-madar-palette','emerald')
                        page.locator('.madar-palette-choice[data-palette=royal]').click()
                        page.locator('.operating-account > summary').click()
                        page.locator('.operating-sidebar [data-section=field]').click()
                        gps=page.locator('.madar-tracking-dashboard')
                        gps_tab=page.locator('.operating-page:not([hidden]) .operating-task-tabs').get_by_role('button',name='مركز التتبع الميداني',exact=True)
                        if gps_tab.count():gps_tab.click()
                        if not gps.evaluate("n=>n.open"):gps.locator('summary').first.click()
                        expect(gps.locator('.madar-tracking-metric')).to_have_count(4)
                    else:
                        expect(page.locator('.madar-tracking-dashboard')).to_have_count(0)
                    if role=='owner':
                        page.locator('.operating-sidebar [data-section=sales]').click()
                        page.locator('.operating-page:not([hidden]) .operating-task-tabs').get_by_role('button',name='أحدث 100 طلب',exact=True).click()
                        page.locator('.operating-page:not([hidden])').get_by_role('button',name='حساب يوم الفاتورة',exact=True).click()
                        invoice=page.locator('dialog.madar-posted-account[open]')
                        expect(invoice.locator('[data-day-field=receipts]')).to_have_attribute('data-amount-minor','53000')
                        invoice.get_by_role('button',name='إغلاق',exact=True).click()
                    if role=='rep':
                        page.locator('.operating-actions [data-action=collect]').click()
                        receipt=page.locator('.madar-receipt-workspace:not([hidden])')
                        expect(receipt).to_be_visible()
                        receipt.locator('select[name=customer]').select_option(index=1)
                        expect(receipt.locator('.madar-receipt-snapshot')).to_have_attribute('data-amount-minor',__import__('re').compile(r'^-?[0-9]+$'))
                        receipt.locator('input[name=amount]').fill('٢٥')
                        expect(receipt.locator('input[name=amount]')).to_have_value('25')
                        expect(receipt.locator('.madar-receipt-projection')).to_have_attribute('data-amount-minor',__import__('re').compile(r'^-?[0-9]+$'))

                    expect(page.locator('#review-strip')).to_be_visible()
                    route='customers'
                    nav=page.locator(('.operating-bottom' if role=='rep' else '.operating-sidebar')+' [data-section='+route+']')
                    nav.click()
                    section=page.locator('.operating-page:not([hidden]) > section').filter(has=page.get_by_role('heading',name='كشف حساب العميل',exact=True))
                    if not section.is_visible():
                        page.locator('.operating-page:not([hidden]) .operating-task-tabs').get_by_role('button',name='كشف حساب العميل',exact=True).click()
                    expect(section).to_be_visible()
                    section.locator('select[name=customer]').first.select_option(index=0)
                    section.get_by_role('button',name='عرض كشف الحساب',exact=True).click()
                    expect(section.locator('.account-balance').first).to_be_visible()
                    if role!='rep':
                        page.locator('.operating-sidebar [data-section=finance]').click()
                        page.locator('.operating-page:not([hidden]) .operating-task-tabs').get_by_role('button',name='ميزان مراجعة القيود التشغيلية',exact=True).click()
                        trial_section=page.locator('.operating-page:not([hidden]) > section').filter(has=page.get_by_role('heading',name='ميزان مراجعة القيود التشغيلية',exact=True))
                        trial_section.locator('.madar-record-table tbody tr button').first.click()
                        expect(trial_section.get_by_role('heading',name='كشف حركة',exact=False)).to_be_visible()
                        expect(trial_section.locator('.report-metrics').first).to_be_visible()
                    assert page.evaluate("""async()=> (await fetch('/api/v1/companies/demo/receipts',{method:'POST',body:'{}'})).status""")==403
                    page.close()
                browser.close()
        finally:
            static.shutdown();static.server_close();thread.join(timeout=5)
        meta['browser_review_verified']=True
        (OUT/'review-data'/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2))
        print(json.dumps(meta,ensure_ascii=False))
    finally:
        fixture.doCleanups()

if __name__=='__main__':main()
