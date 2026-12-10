"""Export an offline read-only replay from an isolated live demo API."""
import sys, json, os
from pathlib import Path
from http.client import HTTPConnection
from urllib.parse import urlsplit, parse_qsl, urlencode
from playwright.sync_api import sync_playwright
from luxe_demo import FlowTests, seed, ROOT
from madar import fieldwork
OUT=Path(sys.argv[1]);snap={}; f=FlowTests();f.setUp()
def key(path):
    u=urlsplit(path);return u.path+('?' + urlencode(sorted(parse_qsl(u.query,keep_blank_values=True))) if u.query else '')
try:
    c,o,cid=seed(f);day=fieldwork.today().isoformat()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for role,cookie,w in [('owner',o,1440),('rep',f.rep,390),('accountant',f.accountant,1440)]:
            a=f.request('/me',cookie)[0]['appearance'];a.update(mode='dark',dark_theme='graphite');f.request('/me/appearance',cookie,a)
            cache=snap[role]={};ctx=browser.new_context(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page=ctx.new_page()
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    method=options.get('method','GET');con.request(method,path,options.get('body').encode('utf-8') if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})});r=con.getresponse();b=r.read().decode();d={'status':r.status,'body':b}
                    if method=='GET':cache[key(path)]=d
                    return d
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            js=(root/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true',1);page.add_script_tag(content=js);page.locator('.v2-page-title').wait_for(timeout=15000)
            def search(text,kind=None):
                page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(text);b=page.locator('.luxe-command-results button').filter(has_text=text)
                if kind:b=b.filter(has=page.locator('small').filter(has_text=__import__('re').compile('^'+__import__('re').escape(kind)+'$')))
                if b.count():b.first.click();page.wait_for_timeout(350);return True
                page.locator('.luxe-command button').filter(has_text='إغلاق').first.click();return False
            if role!='rep' and search('نظرة عامة'):
                page.locator('.luxe-exec-metrics').wait_for();page.locator('.luxe-chart-mode button[data-mode=daily]').click();assert page.locator('.luxe-chart-mode button[data-mode=daily]').get_attribute('aria-pressed')=='true'
                for v in ['7','month','1','30']:
                    page.locator('select[name=luxe_period]').select_option(v);page.locator('.luxe-exec-output:not([aria-busy])').wait_for();page.wait_for_timeout(100)
                page.locator('.luxe-exec-metric').nth(1).click();page.wait_for_timeout(550)
            for name in ['التقارير','العملاء','المبيعات','الزيارات والمتابعات','الحسابات والأواجل','الإشعارات','مركز الموافقات','مركز التنبيهات','المخزون','عهدة الأصناف','الموردون والاستلام','إدارة الشركة','يومي']:
                try:
                    if not search(name):continue
                    active=page.locator('.company-pages > div[id^=workspace-]:not([hidden])')
                    for t in active.locator('.stock-tabs > button:visible').all():
                        t.click();page.wait_for_timeout(180)
                    if active.locator('.stock-tabs > button:visible').count():active.locator('.stock-tabs > button:visible').first.click()
                    print('NAV',role,name,flush=True)
                except Exception as e:print('skip',role,name,str(e)[:150],flush=True)
            for name in ['عميل','صيدلية الأمل','مركز النور الطبي','صيدلية الحياة','مركز الشفاء','صيدلية السلام']:
                if search(name,'عميل'):
                    try:
                        profile=page.locator('.crm-dialog[open]');profile.wait_for(timeout=3000);page.wait_for_timeout(180)
                        for tab in ['statement','sales','tasks','activity']:
                            b=profile.locator(f'.crm-tabs button[data-view={tab}]');
                            if b.count():b.click();page.wait_for_timeout(120)
                        profile.locator('.crm-close').click()
                    except Exception as e:print('profile skip',name,str(e)[:80]);page.keyboard.press('Escape')
            if search('المبيعات'):
                for n in range(min(5,page.locator('.luxe-order-open').count())):
                    try:page.locator('.luxe-order-open').nth(n).click();page.wait_for_timeout(300);page.get_by_role('button',name='رجوع للطلبات').click()
                    except Exception as e:print('order skip',str(e)[:80]);break
            if role=='rep' and search('يومي'):
                b=page.locator('.luxe-day-start');
                if b.count() and 'بدء الزيارة' in b.inner_text():b.click();page.wait_for_timeout(500);page.locator('.luxe-visit-back').click()
            if role!='rep':
                for name,kind in [('صنف','صنف'),('منتج تجريبي','صنف'),('شركة التوريد التجريبية','مورد'),('rep@example.test','مندوب')]:
                    try:
                        if search(name,kind):page.wait_for_timeout(300);page.keyboard.press('Escape');page.wait_for_timeout(100)
                    except Exception as e:print('entity skip',str(e)[:80]);page.keyboard.press('Escape')
            ctx.close();print('CAPTURE',role,len(cache),flush=True)
        browser.close()
    OUT.write_text(json.dumps({'date':day,'roles':snap},ensure_ascii=False))
finally:f.doCleanups()
