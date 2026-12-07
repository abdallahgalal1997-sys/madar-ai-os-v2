import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests
from playwright.sync_api import sync_playwright
from uuid import uuid4
from http.client import HTTPConnection
f=FlowTests();f.setUp()
try:
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60); p=rec['product']; cid=rec['customer']
    from madar import fieldwork
    today=fieldwork.today().isoformat()
    item=f.request(c+'/weekly-plan-items',f.rep,{'customer':cid,'date':today},uuid4())[0]
    plan=c+'/weekly-plans/'+item['plan'];f.request(plan+'/submit',f.rep,{},uuid4());f.request(plan+'/approve',o,{},uuid4())
    f.request(c+'/visits',f.rep,{'customer':cid,'notes':'زيارة خارج الخطة'},uuid4())
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
        for w,h,role,cookie in [(1440,1000,'owner',o),(390,844,'owner',o),(390,844,'rep',f.rep),(390,844,'accountant',f.accountant)]:
            page=browser.new_page(viewport={'width':w,'height':h},reduced_motion='reduce'); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            def proxy(source,path,options):
                con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
                try:
                    con.request(options.get('method','GET'),path,options.get('body').encode('utf-8') if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})})
                    response=con.getresponse();return {'status':response.status,'body':response.read().decode()}
                finally:con.close()
            page.expose_binding('testFetch',proxy)
            root=ROOT/'web'
            page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''))
            page.add_style_tag(path=str(root/'style.css'))
            page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
            page.add_script_tag(path=str(root/'app.js'));page.locator('.v2-nav-link').first.wait_for(timeout=10000,state='attached')
            if w<=740:page.locator('.v2-bottom-link').filter(has_text='المزيد').click()
            page.locator('.v2-nav-link').filter(has_text='الزيارات والمتابعات').click()
            field=page.locator('.field-workspace');field.get_by_text('المستهدف الأسبوعي',exact=True).wait_for(timeout=10000)
            assert field.get_by_text('40',exact=True).count()>=1
            page.screenshot(path=f'madar-v2-field-{role}-{w}.png')
            if role=='rep':
                assert field.get_by_role('button',name='جلسات GPS').count()==0
                field.get_by_text('تسجيل الزيارة المخططة',exact=True).click()
                field.locator('.field-plan input[name=notes]').fill('تمت المقابلة')
                field.get_by_role('button',name='تأكيد الزيارة',exact=True).click()
                page.wait_for_timeout(700);print('VISIT',page.locator('#notice').inner_text(),errors,flush=True);assert len(f.request(c+'/fieldwork',f.rep)[0]['visits'])==2
                assert len(f.request(c+'/fieldwork',f.rep)[0]['visits'])==2
            if role=='owner':
                field.get_by_role('button',name='جلسات GPS',exact=True).click()
                field.get_by_text('متابعة الجلسات الميدانية',exact=True).wait_for()
                field.get_by_text('آخر تحديث للقائمة',exact=False).wait_for()
                page.screenshot(path=f'madar-v2-gps-{role}-{w}.png')
            field.get_by_role('button',name='المتابعات',exact=True).click()
            field.get_by_role('heading',name='متابعات العملاء').wait_for()
            page.screenshot(path=f'madar-v2-followups-{role}-{w}.png')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert not errors,errors
            print('PASS',role,w,flush=True);page.close()
        browser.close()
finally:f.doCleanups()
