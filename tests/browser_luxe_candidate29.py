"""C29 integration: global operation tree, scoped customer selection, real return/receipt/handover effects."""
import os,sys
from pathlib import Path
from http.client import HTTPConnection
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests'),str(ROOT/'tools')]
from luxe_demo import FlowTests
from uuid import uuid4
OUT=Path(os.environ.get('LUXE_SCREENSHOTS','/mnt/data/luxe-candidate29'));OUT.mkdir(parents=True,exist_ok=True)
f=FlowTests();f.setUp()
try:
 c,o=f.approval,f.owner_b
 rec=f.records(c,o,f.rep_id,stock=30);cid=rec['customer'];pid=rec['product'];acct=c+'/customers/'+cid
 hidden=f.request(c+'/customers',o,{'name':'عميل غير معيّن'})[0]['id']
 order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',f.accountant,{},uuid4())
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
  for role,cookie,w,motion in [('owner',o,1440,'no-preference'),('rep',f.rep,390,'reduce'),('accountant',f.accountant,390,'reduce')]:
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
   palette=page.locator('.luxe-action-palette[open]');picker=page.locator('.luxe-operation-customer-picker[open]');popup=page.locator('.luxe-operation-popup[open]');profile=page.locator('.crm-dialog:not(.luxe-order-dialog)[open]');title=page.locator('.v2-page-title').inner_text()
   def gate():
    page.get_by_role('button',name='مركز الإجراءات',exact=True).click();palette.wait_for()
   def choose(key):
    gate();palette.locator('.luxe-action-results [data-action="'+key+'"]').click()
   def pick():
    picker.wait_for();picker.locator('input').fill('غير معيّن');assert picker.locator('[data-customer-id="'+hidden+'"]').count()==(0 if role=='rep' else 1);picker.locator('input').fill('عميل');picker.locator('[data-customer-id="'+cid+'"]').click();picker.wait_for(state='hidden')
   gate();assert palette.locator('.luxe-operation-branch[data-branch=sales]').count()==1;branch=palette.locator('.luxe-operation-branch[data-branch=sales]');branch.locator('summary').click();assert not branch.locator('[data-action="customer.order"]').is_visible();palette.locator('input[name=action_search]').fill('بيع');palette.locator('[data-action="customer.order"]').first.wait_for();palette.locator('input[name=action_search]').fill('');
   if not palette.locator('.luxe-operation-branch[data-branch=sales]').evaluate('e=>e.open'):palette.locator('.luxe-operation-branch[data-branch=sales] summary').click()
   page.screenshot(path=str(OUT/f'operations-{role}-{w}.png'));palette.get_by_role('button',name='إغلاق',exact=True).click()
   print('PASS grouped tree collapse and search',role,flush=True)
   if role=='rep':
    page.locator('.v2-primary-nav').click();palette.wait_for();palette.locator('[data-action="customer.order"]').first.wait_for();palette.get_by_role('button',name='إغلاق',exact=True).click();assert page.locator('.v2-page-title').inner_text()==title
    choose('customer.visit-now');pick();visit=page.locator('.luxe-visit-dialog[open]');visit.wait_for();assert 'عميل' in visit.inner_text();visit.locator('.luxe-visit-back').click();print('PASS mobile primary and global visit',flush=True)
   choose('customer.followup-new');pick();popup.wait_for();popup.locator('input[name=note]').fill('متابعة موحدة '+role);popup.get_by_role('button',name='إضافة متابعة',exact=True).click();popup.wait_for(state='hidden',timeout=15000);assert any(x['note']=='متابعة موحدة '+role and x['customer']==cid for x in f.request(c+'/followups?status=open',o)[0]['items']);assert page.locator('.v2-page-title').inner_text()==title
   if profile.count():profile.locator('.crm-close').click()
   print('PASS global followup actual write and original page',role,flush=True)
   if role=='rep':
    choose('customer.collection');popup.wait_for();popup.locator('select[name=customer]').select_option(cid);popup.locator('input[name=amount]').fill('95');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.wait_for(state='hidden',timeout=15000)
    assert f.request(acct+'/statement',f.rep)[0]['balance']==0;assert f.request(c,f.rep)[0]['treasury']['balances'][0]['custody']==9500
    choose('customer.return');picker.wait_for();assert picker.locator('[data-customer-id="'+hidden+'"]').count()==0;picker.locator('[data-customer-id="'+cid+'"]').click();popup.wait_for();item=popup.locator('.crm-task-detail').filter(has_text=order['id'][:8]);item.locator('summary').click();item.locator('input[name=qty]').fill('1');page.screenshot(path=str(OUT/'return-rep-390.png'));item.get_by_role('button',name='طلب مرتجع').click();popup.wait_for(state='hidden',timeout=15000)
    state=f.request(c,o)[0];ret=next(x for x in state['sales_returns'] if x['order_id']==order['id']);assert ret['status']=='pending';assert next(x for x in state['products'] if x['id']==pid)['stock']==28;assert f.request(acct+'/statement',o)[0]['balance']==0
    endpoint=c+'/returns/'+ret['id'];f.request(endpoint+'/approve',f.accountant,{},uuid4());f.request(endpoint+'/receive',f.accountant,{},uuid4());state=f.request(c,o)[0];assert next(x for x in state['products'] if x['id']==pid)['stock']==29;assert f.request(acct+'/statement',o)[0]['balance']==-4750;assert f.request(c,f.rep)[0]['treasury']['balances'][0]['custody']==9500
    hand=f.request(c+'/handovers',f.rep,{'amount':9500},uuid4())[0];f.request(c+'/handovers/'+hand['id']+'/approve',f.accountant,{},uuid4());assert f.request(c,f.rep)[0]['treasury']['balances'][0]['custody']==0;assert f.request(c,o)[0]['treasury']['cash']==9500;assert f.request(acct+'/statement',o)[0]['balance']==-4750
    print('PASS browser receipt/return and API approval/receive/handover financial reconciliation',flush=True)
   assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');ctx.close()
  b.close()
finally:f.doCleanups()
