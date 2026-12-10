"""C28: real HTTP writes with nested visit operations and simulated browser GPS."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests'),str(ROOT/'tools')]
from luxe_demo import FlowTests
from luxe_product_demo import seed
from uuid import uuid4
from madar import fieldwork
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate28'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
 c,o,cid=seed(f)
 other=next(x['id'] for x in f.request(c,o)[0]['customers'] if x['name']=='صيدلية الأمل')
 f.request('/master'+c+'/visit-location',f.master,{'required':True})
 # Existing registered anchor; location mock only at browser sensor boundary.
 import time
 f.request(c+'/visits',f.rep,{'customer':cid,'notes':'initial anchor','location':{'latitude':30.5,'longitude':31.5,'accuracy':10,'captured_at':time.time()*1000}},uuid4())
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
  for role,cookie,w,motion in [('rep',f.rep,1440,'no-preference'),('rep',f.rep,390,'reduce')]:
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
   page.evaluate("""()=>{window.testGeo={latitude:30.5,longitude:31.5,accuracy:12};Object.defineProperty(navigator,'geolocation',{value:{getCurrentPosition(ok,fail){if(window.testGeo.denied)fail({code:1});else ok({coords:window.testGeo,timestamp:Date.now()});}}});}""")
   visit=page.locator('.luxe-visit-dialog[open]');popup=page.locator('.luxe-operation-popup[open]');review=page.locator('.sale-review[open]')
   def search(text):
    page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(text);page.locator('.luxe-command-results button').filter(has_text=text).first.click()
   def action(key):visit.locator('.luxe-visit-actions [data-action="'+key+'"]').click();popup.wait_for()
   def check():assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
   def open_customer(name):
    search('العملاء');page.wait_for_timeout(250);page.locator('.crm-customer-row').filter(has=page.locator('.crm-name',has_text=name)).locator('.crm-name').first.click();profile=page.locator('.crm-dialog[open]');profile.locator('.luxe-customer-context').wait_for();profile.locator('[data-action="customer.visit"]').click();visit.wait_for()
   # Make a different-customer sale draft, then ensure the visit won't reuse it.
   page.get_by_role('button',name='مركز الإجراءات',exact=True).click();page.locator('.luxe-action-results [data-action="customer.order"]').click();popup.wait_for();popup.locator('select[name=customer]').select_option(other);popup.locator('.sale-product button:not([disabled])').first.click();popup.get_by_role('button',name='إغلاق العملية').click()
   open_customer('عميل');visit.locator('.luxe-visit-location').click();assert '12' in visit.locator('.luxe-visit-fix').inner_text();visit.locator('select[name=visit_result]').select_option('تم الاتفاق');
   action('customer.order');assert popup.locator('.luxe-popup-body').evaluate('e=>e.inert');assert popup.get_by_role('button',name='استكمال المسودة السابقة').count()==0;popup.get_by_role('button',name='إغلاق العملية').click();assert visit.is_visible();check();print('PASS conflicting draft blocked within visit',w,flush=True)
   # A receipt causes a real page re-render and restores this same draft.
   action('customer.collection');assert popup.locator('select[name=customer]').input_value()==cid;assert popup.locator('select[name=customer]').evaluate('e=>!!e.closest("[inert]")');popup.locator('input[name=amount]').fill('2.81');page.screenshot(path=str(OUT/f'collection-{w}.png'));popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.wait_for(state='hidden');visit.wait_for();assert 'تحصيل محفوظ' in visit.locator('.luxe-visit-operations').inner_text();assert visit.locator('select[name=visit_result]').input_value()=='تم الاتفاق';assert any(e['credit']==281 for e in f.request(c+'/customers/'+cid+'/profile',o)[0]['account']['entries']);check();print('PASS receipt with locked customer and resume',w,flush=True)
   action('customer.order');assert popup.locator('select[name=customer]').input_value()==cid;assert popup.locator('input[name=customer_search]').evaluate('e=>!!e.closest("[inert]")');popup.locator('.sale-product button:not([disabled])').first.click();popup.get_by_role('button',name='مراجعة وحفظ').click();review.wait_for();review.get_by_role('button',name='تأكيد الحفظ').click();popup.wait_for(state='hidden');visit.wait_for();assert 'طلب بيع محفوظ' in visit.locator('.luxe-visit-operations').inner_text();assert visit.locator('select[name=visit_result]').input_value()=='تم الاتفاق';print('PASS sale and same visit restored',w,flush=True)
   action('customer.followups');popup.locator('input[name=note]').fill('متابعة من الزيارة '+str(w));popup.get_by_role('button',name='إضافة متابعة',exact=True).click();popup.wait_for(state='hidden');visit.wait_for();assert 'متابعة جديدة محفوظة' in visit.locator('.luxe-visit-operations').inner_text();assert any(x['note']=='متابعة من الزيارة '+str(w) for x in f.request(c+'/followups?status=open',o)[0]['items']);check();print('PASS followup write and visit restored',w,flush=True)
   # Prevent accidental switch to a second customer, then resume.
   visit.locator('.luxe-visit-back').click();open_customer('صيدلية الأمل');assert 'عميل آخر' in visit.locator('.luxe-visit-message').inner_text();assert visit.locator('select[name=visit_result]').input_value()=='تم الاتفاق';
   before=f.request(c+'/today',f.rep)[0]['visits'];page.evaluate('window.testGeo.latitude=30.6');visit.locator('.luxe-visit-finish').click();page.wait_for_timeout(350);assert '١٠٠ متر' in visit.locator('.luxe-visit-message').inner_text();assert f.request(c+'/today',f.rep)[0]['visits']==before
   page.evaluate('window.testGeo.denied=true');visit.locator('.luxe-visit-finish').click();page.wait_for_timeout(350);assert 'اسمح' in visit.locator('.luxe-visit-message').inner_text();assert f.request(c+'/today',f.rep)[0]['visits']==before
   page.evaluate('window.testGeo={latitude:30.5,longitude:31.5,accuracy:12}');visit.locator('.luxe-visit-location').click();page.screenshot(path=str(OUT/f'visit-{w}.png'));visit.locator('.luxe-visit-finish').click();visit.wait_for(state='hidden',timeout=15000);assert f.request(c+'/today',f.rep)[0]['visits']==before+1;check();print('PASS wrong customer guard, outside radius, denied permission, valid GPS completion',w,flush=True)
   ctx.close()
  b.close()
finally:f.doCleanups()
