"""C27: verify contextual priorities, exact follow-up write and receipt draft protection."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests'),str(ROOT/'tools')]
from luxe_product_demo import seed
from luxe_demo import FlowTests
from uuid import uuid4
from madar import fieldwork
from datetime import timedelta
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate27'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
 c,o,cid=seed(f)
 day=fieldwork.today();other=f.request(c,o)[0]['customers'];other=next(x['id'] for x in other if x['name']=='صيدلية الأمل')
 tasks=[]
 for role in range(3):
  a=f.request(c+'/followups',f.rep,{'customer':cid,'date':day.isoformat(),'reason':'collection','note':'متابعة اختبار '+str(role)},uuid4())[0];tasks.append(a['id'])
 f.request(c+'/followups',f.rep,{'customer':cid,'date':(day+timedelta(days=2)).isoformat(),'reason':'general','note':'متابعة مستقبلية'},uuid4())
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
  for n,(role,cookie,w,motion) in enumerate([('owner',o,1440,'no-preference'),('rep',f.rep,390,'no-preference'),('accountant',f.accountant,390,'reduce')]):
   a=f.request('/me',cookie)[0]['appearance'];a.update(mode='dark',dark_theme='graphite');f.request('/me/appearance',cookie,a)
   ctx=b.new_context(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion=motion);page=ctx.new_page();page.set_default_timeout(7000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   def proxy(source,path,options):
    con=HTTPConnection('127.0.0.1',f.server.server_port,timeout=10)
    try:
     con.request(options.get('method','GET'),path,options.get('body').encode('utf-8') if options.get('body') is not None else None,{'Cookie':cookie,**options.get('headers',{})});r=con.getresponse();return {'status':r.status,'body':r.read().decode()}
    finally:con.close()
   page.expose_binding('testFetch',proxy)
   root=ROOT/'web';page.set_content((root/'index.html').read_text().replace('<link rel="stylesheet" href="/style.css">','').replace('<script src="/app.js" defer></script>',''));page.add_style_tag(path=str(root/'style.css'))
   page.evaluate("""()=>{const storage=new Map();Object.defineProperty(window,'sessionStorage',{value:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>(c==='x'?Math.random()*16|0:(Math.random()*4|0)+8).toString(16))});window.fetch=async(path,options={})=>{let r=await window.testFetch(path,options);return new Response(r.body,{status:r.status});};}""")
   page.add_script_tag(content=(root/'app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true',1));page.locator('.v2-page-title').wait_for(timeout=15000)
   popup=page.locator('.luxe-operation-popup');profile=page.locator('.crm-dialog:not(.luxe-order-dialog)[open]')
   def search(text):
    page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(text);page.locator('.luxe-command-results button').filter(has_text=text).first.click()
   def check():
    assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
   # Verify all priority branches and forbidden action fallback from same production function.
   assert page.evaluate("""()=>{const a=['customer.order','customer.collection','customer.followups','customer.open-order','customer.statement','customer.visit'].map(id=>({id,run:()=>{},allowed:true}));const pick=(c,d=a)=>luxeCustomerPriority(c,d,'2026-12-09').id;return pick({balance:100,order:{},followup:{due_date:'2026-12-09'}})==='customer.followups'&&pick({balance:100,order:{}})==='customer.open-order'&&pick({balance:100})==='customer.collection'&&pick({balance:0,followup:{reason:'visit',due_date:'2026-12-10'}})==='customer.visit'&&pick({balance:100},a.filter(x=>x.id==='customer.statement'))==='customer.statement';}""")
   search('العملاء');page.wait_for_timeout(350);page.locator('.crm-customer-row').filter(has_text='صيدلية الأمل').locator('.crm-name').click();page.wait_for_timeout(450);profile.locator('.luxe-customer-context').wait_for();assert 'صيدلية الأمل' in profile.locator('.luxe-customer-context').inner_text();assert profile.locator('[data-action="customer.order"]').is_visible();
   profile.locator('[data-action="customer.order"]').click();popup.wait_for();assert popup.locator('select[name=customer]').input_value()==other;popup.get_by_role('button',name='إغلاق العملية').click();assert profile.is_visible();check();page.screenshot(path=str(OUT/f'profile-{role}-{w}.png'))
   print('PASS context profile and preselected sale',role,flush=True)
   profile.locator('[data-action="customer.collection"]').click();popup.wait_for();assert popup.locator('select[name=customer]').input_value()==other;popup.locator('input[name=amount]').fill('2.34');popup.get_by_role('button',name='إغلاق العملية').click();profile.locator('.crm-close').click();
   page.locator('.crm-customer-row').filter(has=page.locator('.crm-name',has_text='عميل')).locator('.crm-name').first.click();profile.locator('.luxe-customer-context').wait_for();assert profile.locator('.luxe-context-priority [data-action="customer.followups"]').count()==1
   profile.locator('[data-action="customer.collection"]').click();popup.wait_for();assert popup.locator('.luxe-popup-body').evaluate('e=>e.inert');assert popup.locator('select[name=customer]').input_value()==other;popup.get_by_role('button',name='استكمال المسودة السابقة').click();popup.locator('input[name=amount]').fill('3.45');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.wait_for(state='hidden',timeout=15000)
   assert any(x['kind']=='receipt' and x['credit']==345 for x in f.request(c+'/customers/'+other+'/profile',o)[0]['account']['entries']);print('PASS receipt context conflict and real write',role,flush=True)
   if profile.count():profile.locator('.crm-close').click()
   if role=='rep':
    search('يومي');page.locator('.luxe-day-detail').filter(has=page.locator('summary',has_text='مهام ومتابعات')).locator(':scope > summary').click()
   else:
    search('الزيارات والمتابعات');page.locator('.field-tabs button').filter(has_text='المتابعات').click()
   card=page.locator('.luxe-followup-card:visible').filter(has_text='متابعة اختبار '+str(n));card.wait_for();card.get_by_role('button',name='عرض رصيد العميل وآخر تعامل').click();card.get_by_role('button',name='عرض رصيد العميل وآخر تعامل').wait_for(state='detached');assert 'غير متاح' not in card.locator('.luxe-context-facts > div').first.inner_text();page.screenshot(path=str(OUT/f'followup-{role}-{w}.png'));check()
   card.locator('[data-action="customer.followups"]').click();popup.wait_for();assert popup.locator('.crm-task-detail').count()==1;assert popup.locator('.crm-task-detail').get_attribute('data-followup-id')==tasks[n];assert popup.locator('input[name=outcome]').count()==1;page.screenshot(path=str(OUT/f'outcome-{role}-{w}.png'));popup.locator('input[name=outcome]').fill('تم التواصل '+role);popup.get_by_role('button',name='إغلاق المتابعة').click();popup.wait_for(state='hidden',timeout=15000)
   completed=f.request(c+'/followups?status=completed',o)[0]['items'];assert any(x['id']==tasks[n] and x['outcome']=='تم التواصل '+role for x in completed);assert len([x for x in completed if x['id'] in tasks])==n+1;check();print('PASS exact followup card, fresh balance, actual outcome',role,flush=True)
   ctx.close()
  b.close()
finally:f.doCleanups()
