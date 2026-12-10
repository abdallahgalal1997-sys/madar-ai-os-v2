"""C25: categorized live catalog, native sale/quote/purchase/transfer/count integration."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests'),str(ROOT/'tools')]
from luxe_demo import FlowTests
from luxe_product_demo import seed
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate25'));OUT.mkdir(parents=True,exist_ok=True)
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
   action('customer.quote');popup.locator('select[name=customer]').select_option(cid)
   tree=popup.locator('.luxe-product-tree');tree.get_by_role('button',name='زيوت طبيعية 100 مل',exact=False).click()
   assert tree.locator('.sale-product').count()==2;assert 'كريم' not in tree.locator('.luxe-tree-results').inner_text()
   tree.get_by_role('searchbox').fill('كريم بانثينول ١٠٠');assert tree.locator('.sale-product').count()==1;tree.locator('.sale-product button').click();assert popup.locator('.sale-cart-row').count()==1
   popup.locator('select[name=unit]').select_option('carton');assert '12 قطعة' in popup.locator('.sale-totals').inner_text();assert tree.locator('.sale-product button').is_disabled()
   tree.get_by_role('searchbox').fill('الأرجان');assert tree.locator('.sale-product').count()==1;tree.locator('.sale-product button').click();assert popup.locator('.sale-cart-row').count()==2
   tree.get_by_role('button',name='التصنيفات',exact=True).click();assert tree.locator('.sale-product').count()==6
   tree.get_by_role('button',name='زيوت طبيعية 100 مل',exact=False).click();check();page.screenshot(path=str(OUT/f'tree-{role}-{w}.png'))
   before=len(f.request(c,o)[0]['sales_documents']);popup.get_by_role('button',name='مراجعة وحفظ').click();review.wait_for();review.get_by_role('button',name='تأكيد الحفظ').click();popup.wait_for(state='hidden',timeout=15000);assert len(f.request(c,o)[0]['sales_documents'])==before+1;check();print('PASS categorized search, cart, carton and actual quote',role,w,flush=True)
   if role=='owner':
    def goto(text):
     page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(text);page.locator('.luxe-command-results button').filter(has_text=text).first.click();page.wait_for_timeout(250)
    goto('الموردون والاستلام');purchase=page.locator('#workspace-procurement form').filter(has=page.get_by_role('button',name='إنشاء أمر شراء',exact=True));purchase.wait_for();field=purchase.locator('.luxe-product-field').first;field.locator('summary').click();field.get_by_role('searchbox').fill('زيت الترمس');field.get_by_role('button',name='اختيار',exact=True).click();assert 'زيت الترمس' in field.locator('summary').inner_text();purchase.locator('input[type=number]').fill('3');before=len(f.request(c+'/purchase-documents',o)[0]['items']);purchase.get_by_role('button',name='إنشاء أمر شراء',exact=True).click();page.wait_for_timeout(650);assert len(f.request(c+'/purchase-documents',o)[0]['items'])==before+1;print('PASS real purchase document via shared tree',flush=True)
    goto('المخزون');stock=page.locator('#workspace-inventory');stock.get_by_role('button',name='التحويلات',exact=True).click();transfer=stock.locator('select[name=transfer_unit]').locator('xpath=ancestor::details[1]');transfer.locator(':scope > summary').click();field=transfer.locator('.luxe-product-field');field.locator('summary').click();field.get_by_role('searchbox').fill('زيت الترمس');field.get_by_role('button',name='اختيار',exact=True).click();assert transfer.locator('select[name=transfer_unit] option[value=carton]').is_enabled();transfer.locator('select[name=transfer_unit]').select_option('carton');assert '12' in transfer.locator('.stock-hint').inner_text();print('PASS stock transfer tree and carton conversion',flush=True)
    stock.get_by_role('button',name='الأرصدة',exact=True).click();count=stock.locator('.luxe-count-tree');count.locator('summary').click();count.get_by_role('searchbox').fill('زيت الأرجان');count.get_by_role('button',name='جرد',exact=True).click();stock.get_by_role('button',name='بدء الجرد',exact=True).wait_for();print('PASS count navigation via shared tree',flush=True)
   ctx.close()
  b.close()
finally:f.doCleanups()
