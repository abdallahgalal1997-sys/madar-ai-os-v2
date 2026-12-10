"""C26: reconcile draft and stored invoice summaries to the actual SQLite API."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests'),str(ROOT/'tools')]
from luxe_demo import FlowTests
from uuid import uuid4
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate26'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
 c,o=f.direct,f.owner_a
 rec=f.records(c,o,stock=500);cid=rec['customer'];pid=rec['product']
 f.request(c+'/products/'+pid+'/commercial',o,{'pack_size':6,'wholesale_price':4500,'retail_price':4750,'revision':0},uuid4())
 pid2=f.request(c+'/products',o,{'name':'صنف ثاني','price':6500,'stock':500})[0]['id']
 f.request(c+'/orders',o,rec,uuid4());f.request(c+'/customers/'+cid+'/receipts',o,{'amount':2000},uuid4())
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
  for role,cookie,w,motion in [('owner',o,1440,'no-preference'),('owner',o,390,'reduce')]:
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
   def field(key,value):
    expected=page.evaluate('(n)=>money.format(Math.abs(n)/100)',value)
    raw=review.locator('[data-invoice-field="'+key+'"] strong').inner_text()
    assert expected.strip() in raw.strip(),(key,expected,raw)
   prior=f.request(c+'/customers/'+cid+'/profile',o)[0]['account'];balance=prior['balance'];receipts=sum(e['credit'] for e in prior['entries'] if e['kind']=='receipt')
   action('customer.order');popup.locator('select[name=customer]').select_option(cid)
   tree=popup.locator('.luxe-product-tree');tree.get_by_role('searchbox').fill('صنف');tree.locator('.sale-product button').first.click();tree.locator('.sale-product button:not([disabled])').first.click()
   row=popup.locator('.sale-cart-row').filter(has_text='صنف').filter(has_not_text='صنف ثاني');row.locator('select[name=unit]').select_option('carton');row.locator('input[name=discount]').fill('2.50');row.locator('input[name=bonus_qty]').fill('1')
   popup.locator('input[name=document_discount]').fill('1.01');popup.locator('input[name=receipt_amount]').fill('10')
   popup.get_by_role('button',name='مراجعة وحفظ').click();review.wait_for();review.get_by_role('button',name='تأكيد الحفظ').wait_for();page.wait_for_function('!document.querySelector(".sale-review[open] button:last-child")?.disabled');
   gross=4750*6+6500;net=gross-250*6-101
   for key,value in [('gross',gross),('discount',1601),('net',net),('previous',balance),('inclusive',balance+net),('collected',receipts),('receipt',1000),('closing',balance+net-1000)]:field(key,value)
   assert review.locator('.luxe-invoice-item').count()==2;assert 'كرتونة' in review.inner_text();check();page.screenshot(path=str(OUT/f'invoice-draft-{w}.png'))
   review.get_by_role('button',name='رجوع').click();assert popup.locator('input[name=document_discount]').input_value()=='1.01';popup.get_by_role('button',name='مراجعة وحفظ').click();review.get_by_role('button',name='تأكيد الحفظ').click();popup.wait_for(state='hidden',timeout=15000)
   after=f.request(c+'/customers/'+cid+'/profile',o)[0]['account'];assert after['balance']==balance+net-1000
   doc=f.request(c,o)[0]['sales_documents'][0];assert doc['total']==net and sum(x['allocated_discount'] for x in doc['lines'])==101 and doc['receipt_amount']==1000
   print('PASS draft amounts, carton, discounts, bonus, real invoice and receipt',w,flush=True)
   page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('المبيعات');page.locator('.luxe-command-results button').filter(has_text='المبيعات').first.click()
   page.locator('.luxe-order-open[data-order-id="'+doc['lines'][0]['id']+'"]').click();page.get_by_role('button',name='ملخص الفاتورة',exact=True).click();review.wait_for();review.locator('[data-invoice-field=previous]').wait_for();
   for key,value in [('gross',gross),('discount',1601),('net',net),('previous',balance),('inclusive',balance+net),('collected',receipts+1000),('closing',after['balance'])]:field(key,value)
   assert review.get_by_role('link',name='طباعة / حفظ PDF').count()==1
   assert f.print_page(c+'/sales-documents/'+doc['id'],o)[0]==200
   page.screenshot(path=str(OUT/f'invoice-saved-{w}.png'));review.get_by_role('button',name='إغلاق',exact=True).click();print('PASS saved historical invoice and print',w,flush=True);ctx.close()
  b.close()
finally:f.doCleanups()
