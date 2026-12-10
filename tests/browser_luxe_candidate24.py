"""C24: native operation popups, draft reuse, real server write and theme/motion checks."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests'),str(ROOT/'tools')]
from luxe_demo import FlowTests,seed
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate24'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
 c,o,cid=seed(f)
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
  for role,cookie,w,motion in [('owner',o,1440,'no-preference'),('rep',f.rep,390,'no-preference'),('accountant',f.accountant,390,'reduce')]:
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
   title=page.locator('.v2-page-title').inner_text(); popup=page.locator('.luxe-operation-popup'); review=page.locator('.sale-review[open]')
   def action(id):
    page.get_by_role('button',name='مركز الإجراءات',exact=True).click();page.locator('.luxe-action-results [data-action="'+id+'"]').click();popup.wait_for();page.wait_for_timeout(320)
   def check():
    assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert popup.evaluate('d=>!d.open||d.scrollWidth<=d.clientWidth+1')
   action('customer.order');assert page.locator('.v2-page-title').inner_text()==title;assert popup.locator('.sales-composer').count()==1
   assert popup.evaluate("e=>getComputedStyle(e).animationName")==('none' if motion=='reduce' else 'luxe-popup-reveal');assert popup.evaluate("e=>getComputedStyle(e,'::backdrop').backdropFilter").startswith('blur(')
   popup.locator('select[name=customer]').select_option(cid);popup.locator('.sale-product button:not([disabled])').first.click();popup.locator('input[name=qty]').fill('2');check();page.screenshot(path=str(OUT/f'composer-{role}-{w}.png'))
   popup.get_by_role('button',name='مراجعة وحفظ').click();review.wait_for();page.wait_for_timeout(320);assert popup.evaluate('e=>e.open');page.screenshot(path=str(OUT/f'review-{role}-{w}.png'));page.keyboard.press('Escape');review.wait_for(state='hidden');assert popup.is_visible();assert popup.locator('input[name=qty]').input_value()=='2'
   popup.get_by_role('button',name='إغلاق العملية').click();popup.wait_for(state='hidden');assert page.locator('.v2-page-title').inner_text()==title;assert page.locator('#workspace-sales .sales-composer').count()==2
   action('customer.order');assert popup.locator('input[name=qty]').input_value()=='2';assert popup.locator('select[name=customer]').input_value()==cid;page.keyboard.press('Escape');popup.wait_for(state='hidden');check();print('PASS order popup, nested review, draft restore, motion',role,w,flush=True)
   action('customer.quote');assert popup.locator('.sales-composer').count()==1;assert not popup.get_by_text('سجل عروض الأسعار',exact=True).count();popup.locator('select[name=customer]').select_option(cid);popup.locator('.sale-product button:not([disabled])').first.click();popup.get_by_role('button',name='مراجعة وحفظ').click();review.wait_for();review.get_by_role('button',name='رجوع').click();popup.get_by_role('button',name='إغلاق العملية').click();popup.wait_for(state='hidden');check();print('PASS quote popup',role,w,flush=True)
   action('customer.collection');popup.locator('select[name=customer]').select_option(cid);popup.locator('input[name=amount]').fill('1.23');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.wait_for(state='hidden',timeout=15000)
   assert any(x['kind']=='receipt' and x['credit']==123 for x in f.request(c+'/customers/'+cid+'/profile',o)[0]['account']['entries']);assert page.locator('.v2-page-title').inner_text()==title;check();print('PASS actual collection write and page context',role,w,flush=True)
   # Confirm a real order (owner/rep) or quote (accountant) from the popup, never a duplicate handler.
   kind='quotations' if role=='accountant' else 'orders'; before=len(f.request(c,o)[0]['sales_documents']);action('customer.quote' if kind=='quotations' else 'customer.order');popup.locator('select[name=customer]').select_option(cid);popup.locator('.sale-product button:not([disabled])').first.click();popup.get_by_role('button',name='مراجعة وحفظ').click();review.wait_for();review.get_by_role('button',name='تأكيد الحفظ').click();popup.wait_for(state='hidden',timeout=15000);assert len(f.request(c,o)[0]['sales_documents'])==before+1;assert page.locator('.v2-page-title').inner_text()==title;check();print('PASS actual document write',kind,role,w,flush=True)
   if role=='owner':
    action('customer.order');popup.locator('select[name=customer]').select_option(cid);popup.locator('.sale-product button:not([disabled])').first.click();popup.get_by_role('button',name='إغلاق العملية').click();popup.wait_for(state='hidden');page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('صيدلية الأمل');page.locator('.luxe-command-results button').filter(has_text='صيدلية الأمل').first.click();profile=page.get_by_role('dialog',name='ملف العميل الشامل');profile.locator('[data-action="customer.order"]').click();popup.wait_for();assert popup.locator('.luxe-popup-body').evaluate('e=>e.inert');assert popup.locator('select[name=customer]').input_value()==cid;popup.get_by_role('button',name='استكمال المسودة السابقة').click();assert not popup.locator('.luxe-popup-body').evaluate('e=>e.inert');popup.get_by_role('button',name='إغلاق العملية').click();popup.wait_for(state='hidden');print('PASS conflicting customer draft guard',flush=True)
   ctx.close()
  b.close()
finally:f.doCleanups()
