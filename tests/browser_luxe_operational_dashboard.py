"""Screen 01 integration: real HTTP test API, isolated SQLite, Chromium."""
import sys, os, json
from pathlib import Path
from http.client import HTTPConnection
from urllib.parse import urlsplit, parse_qsl, urlencode
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'tests'),str(ROOT)]
from luxe_demo import FlowTests,seed
from madar import fieldwork
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate23'));OUT.mkdir(parents=True,exist_ok=True)
results=[]; f=FlowTests();f.setUp()
try:
    c,o,cid=seed(f);today=fieldwork.today().isoformat(); first=today[:7]+'-01'
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
        for role,cookie,w,theme in [('owner',o,1440,'graphite'),('owner',o,390,'graphite'),('accountant',f.accountant,1440,'classic'),('accountant',f.accountant,390,'navy'),('owner',o,390,'cloud'),('rep',f.rep,390,'graphite')]:
            a=f.request('/me',cookie)[0]['appearance'];dark=theme in ('navy','graphite');a.update(mode='dark' if dark else 'light');a['dark_theme' if dark else 'light_theme']=theme;f.request('/me/appearance',cookie,a)
            ctx=b.new_context(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page=ctx.new_page();page.set_default_timeout(8000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body').encode('utf-8') if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})});res=con.getresponse();return {'status':res.status,'body':res.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(content=(root/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true',1));page.locator('.v2-page-title').wait_for(timeout=15000)
            def check():
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),page.evaluate('[document.documentElement.scrollWidth,innerWidth]');assert not errors,errors
            def home():
                page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('نظرة عامة');page.locator('.luxe-command-results button').filter(has_text='نظرة عامة').first.click();page.locator('.operational-executive .luxe-exec-metrics').wait_for()
            if role=='rep':
                assert page.locator('.operational-executive').count()==0;page.locator('.luxe-day-focus').wait_for();check();results.append({'role':role,'width':w,'theme':theme,'status':'PASS','checks':['rep workspace preserved']});ctx.close();continue
            home();dash=page.locator('.operational-executive');assert page.locator('select[name=luxe_period]').input_value()=='month'
            r=f.request(c+'/business-intelligence?'+urlencode({'from':first,'to':today,'dimension':'day'}),cookie)[0]
            for i,key in enumerate(('net_sales','collections')):
                val=dash.locator('.luxe-exec-metric').nth(i).locator('bdi').inner_text();assert abs(float(val.replace(',',''))-r['current'][key]/100)<.001,(key,val,r['current'][key])
            assert dash.locator('.luxe-profit-metric .luxe-figure').inner_text()=='—';assert page.locator('.operational-daily-details').get_attribute('open') is None
            perf=f.request(c+'/field-performance?week='+today,cookie)[0];target=sum(x['targets']['sales'] for x in perf['reps'] if x['targets']['sales']>0);actual=sum(x['actual']['sales'] for x in perf['reps'] if x['targets']['sales']>0);assert dash.locator('.operational-target-main strong').inner_text()==str(int(actual/target*100+.5))+'%'
            assert dash.locator('.operational-stat').count()==3
            live=f.request(c,cookie)[0];assert int(dash.locator('.operational-stat').nth(2).locator('strong').inner_text())==sum(x['status']=='waiting' for x in live['orders']) # seed has no grouped docs
            check();page.screenshot(path=str(OUT/f'{role}-{theme}-{w}.png'));dash.screenshot(path=str(OUT/f'dashboard-{role}-{theme}-{w}.png'))
            for v in ['7','30','1','month']:
                page.locator('select[name=luxe_period]').select_option(v);dash.locator('.luxe-exec-output:not([aria-busy])').wait_for();assert dash.locator('.luxe-exec-metric').count()==3;check()
            dash.locator('.luxe-chart-mode button[data-mode=daily]').click();assert dash.locator('.luxe-chart-mode button[data-mode=daily]').get_attribute('aria-pressed')=='true';chart=dash.locator('.luxe-chart-stage svg');chart.focus();chart.press('ArrowLeft');assert dash.locator('.luxe-chart-tooltip').is_visible();chart.press('Escape');check()
            dash.locator('.luxe-exec-metric').nth(1).click();page.locator('.bi-details').get_by_text('الحركات الأصلية · كل الحركات · تحصيل',exact=True).wait_for();assert page.locator('.bi-controls input[name=from]').input_value()==first;check();home()
            dash.locator('.operational-stat').nth(0).click();assert page.locator('.field-tabs button[aria-pressed=true]').inner_text()=='الزيارات والخطط';home()
            dash.locator('.operational-stat').nth(1).click();assert page.locator('.field-tabs button[aria-pressed=true]').inner_text()=='اكتساب العملاء';home()
            dash.locator('.operational-stat').nth(2).click();assert page.locator('select[name=order_status]').input_value()=='active';assert page.locator('.luxe-order-open').count()==1;home()
            dash.get_by_role('button',name='عرض المستهدفات').click();assert page.locator('.field-tabs button[aria-pressed=true]').inner_text()=='الأداء والمستهدفات';home()
            dash.get_by_role('button',name='طلبات تنتظر الاعتماد').click();assert page.locator('select[name=decision_kind]:visible').input_value()=='order';home()
            page.locator('.operational-daily-details summary').click();assert page.locator('.operational-daily-details .v2-daily').is_visible();check()
            results.append({'role':role,'width':w,'theme':theme,'status':'PASS','checks':['API totals','profit unavailable','weekly scope','four periods','chart','receipts drill','field/growth/active orders/targets/approvals','daily details','no overflow or JS errors']});print('PASS',role,theme,w,flush=True);ctx.close()
        b.close()
finally:
    (OUT/'tests.json').write_text(json.dumps(results,ensure_ascii=False,indent=2));f.doCleanups()
