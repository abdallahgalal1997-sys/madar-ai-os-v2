
// Local-only driver for an isolated, same-origin review export. Never ship the driver.
async function run(){
 const frame=document.querySelector('iframe'), log=document.querySelector('pre')
 const say=s=>log.textContent+=s+'\n'
 const w=frame.contentWindow, d=w.document, $=s=>d.querySelector(s)
 let checks=0,clicks=0
 const errors=[]
 w.addEventListener('error',e=>errors.push(e.message))
 w.addEventListener('unhandledrejection',e=>errors.push(String(e.reason)))
 const ok=(v,l)=>{if(!v)throw Error(l);checks++}
 const click=a=>{
  const b=$(w.document.querySelector('dialog[open]')?`dialog [data-a="${a}"]`:`[data-a="${a}"]`)
  ok(b&&!b.disabled,'cannot click '+a);b.click();clicks++;if(errors.length)throw Error(a+" "+errors.join(", "))
 }
 const fill=(s,val,type='input')=>{const x=$(s);x.value=val;x.dispatchEvent(new w.Event(type,{bubbles:true}))}
 const fit=()=>{
  const dialog=$('dialog[open]')
  if(dialog)ok(dialog.scrollWidth<=dialog.clientWidth+1,'dialog overflow '+dialog.className+' '+frame.width+' '+dialog.scrollWidth+' / '+dialog.clientWidth)
  ok(d.documentElement.scrollWidth<=frame.width,`overflow ${frame.width} ${d.documentElement.scrollWidth} ${$('h1').innerText}`)
 }
 try{
 await d.fonts.ready
 const url=new URL(location.href), target=url.searchParams.get('view')
 const size=(x,y)=>{frame.width=x;frame.height=y}
 size(+(url.searchParams.get('w')||390),844)
 if(target==='login')return
 for(const org of [0,1])for(const role of ['rep','owner','accountant'])w.localStorage.removeItem('madar.visual.layout.v1.'+org+'.'+role)
 for(const n of [0,1])w.sessionStorage.removeItem('madar.visual.v6.'+n)
 fill('#pass','0');click('login');ok($('#error').textContent,'invalid code')
 fill('#pass','٢٤٠٦');click('login')
 if(target==='choose')return
 click('role:'+(target==='rep'?'rep':'owner'))
 if(target==='rep'||target==='owner')return
 const extraEntries=key=>[...d.querySelectorAll('button[data-a="'+key+'"]')].filter(b=>b.getClientRects().length&&!b.disabled).length
 for(const kind of ['invoice','receipt']){
  click('today:'+kind)
  ok($('dialog [aria-pressed=true]').dataset.a==='today:'+kind,'daily scope')
  ok([...d.querySelectorAll('dialog .transaction')].every(b=>b.dataset.a.startsWith(kind+':')),'daily category')
  fit()
  if(target==='daily'&&kind==='receipt')return
  const row=$('dialog .transaction')
  if(row){
   const key=row.dataset.a
   row.focus();row.click()
   ok(kind==='receipt'?$('.movement [aria-current=true]'):$('.invoice'),'daily detail')
   click('dismiss')
   ok(d.activeElement.dataset.a===key&&$('.dailySwitch'),'return to original daily record')
  }
  click('close')
 }
 click('clients');click('profile:0')
 const receiptKeys=[...d.querySelectorAll('dialog [data-a^="receipt:"]')].map(b=>b.dataset.a)
 ok(new Set(receiptKeys).size>1,'independent receipt links')
 for(const key of [receiptKeys[0],receiptKeys.at(-1)]){
  click(key)
  const selected=$('.movement [aria-current=true]')
  ok(selected&&selected.dataset.receipt===key.split(':')[1]&&selected===d.activeElement,'specific receipt')
  ok(d.querySelectorAll('.movement [aria-current=true]').length===1,'only one selection')
  fit()
  if(target==='selected')return
  click('profile:0')
 }
 click('ledger:0');ok(!$('.movement [aria-current=true]'),'normal statement retains no selection');click('dismiss');click('home')
 say('daily segmentation and two distinct receipt links pass')
 ok(d.querySelectorAll('.graph .series').length===2,'sales and collections')
 click('feed:receipt');ok(!$('.feed [data-a^="invoice:"]'),'filtered receipts')
 click('feed:all');ok($('.feed [data-a^="invoice:"]'),'restored invoices')
 click('quick');click('custom')
 if(target==='pins')return
 click('pin:2');click('up:2');click('up:1');click('savepins')
 ok($('.heading .actions button').dataset.a==='pick:ledger','pinned order')
 click('clients')
 if(target==='new'){click('newClient:profile');return}
 if(target==='directory')return

 const originalWidth=frame.width
 click('profile:0');click('expand');ok($('.spread'),'maximized');click('expand');ok(!$('.spread'),'restored');click('dismiss')
 fill('#byRep','0','change');fill('#byArea','سموحة','change');ok(d.querySelectorAll('.accountRow').length===1,'scope intersection')
 click('bookmark');fill('#savedName','مندوب ومنطقة');click('savefilter');click('resetfilter');click('apply:0')
 ok($('#byRep').value==='0'&&$('#byArea').value==='سموحة','scoped favorite')
 click('forget:0');click('resetfilter');click('viewClients:debt');ok($('#filter').value==='debt','debt metric')
 click('viewClients:all');click('columns');click('moveUp:amount');click('setView:dense');click('setView:split');click('savecols')
 size(1440,960);await new Promise(resolve=>w.requestAnimationFrame(()=>w.requestAnimationFrame(resolve)))
 click('clients')
 ok($('.paired .peek')&&$('.dense')&&$('.fieldRow')===null,'split and density')
 ok([...d.querySelectorAll('.grip')].map(x=>x.dataset.col).join(',')==='area,code,bill,amount,last','column order')
 const grip=$('.grip');grip.dispatchEvent(new w.KeyboardEvent('keydown',{key:'ArrowLeft',bubbles:true}))
 ok(['alerts','choose','profile:0'].every(k=>extraEntries(k)===1),'desktop single entry points')
 click('peek:1');ok($('.peek').innerText.includes('الشروق')&&!$('dialog[open]'),'inline selection');fit()
 if(target==='splitGrid')return
 click('profile:1');click('dismiss');ok($('.peek').innerText.includes('الشروق'),'selection restored')
 ok(+$('.grip').getAttribute('aria-valuenow')===140,'persist keyboard width')
 size(360,800);await new Promise(resolve=>w.requestAnimationFrame(()=>w.requestAnimationFrame(resolve)))
 click('clients');ok(!$('.paired'),'mobile fallback')
 click('profile:1');click('dismiss')
 click('columns');click('resetcols')
 size(originalWidth,844);await new Promise(resolve=>w.requestAnimationFrame(()=>w.requestAnimationFrame(resolve)))
 click('clients')
 say('C01 pop-up, split, scope, persistence, responsive and reset pass')


 click('columns');$('dialog input[value=area]').click();click('savecols')
 ok(!$('.info.area')&&$('.info.code'),'columns')
 fill('#query','00011000100');ok($('.customerName')&&d.querySelectorAll('.customerName').length===1,'phone search');fill('#query','الياسمين');fill('#filter','debt','change');click('sort')
 click('bookmark');fill('#savedName','حسابات <1>');click('savefilter')
 click('resetfilter');click('apply:0')
 ok($('#query').value==='الياسمين'&&$('#filter').value==='debt'&&$('.accountRow'),'saved filters')
 click('search');fill('dialog #dialogQuery','روز');click('close')
 ok($('#query').value==='الياسمين'&&!$('#dialogQuery'),'separate search')
 click('tools:0');click('ledger:0');click('dismiss')
 ok($('#query').value==='الياسمين'&&$('#filter').value==='debt','context retained')
 const direct=clicks
 click('sale:0');ok($('#sku')&&clicks-direct===1,'direct sale from list')
 click('add:0');click('review');click('close')
 ok($('[data-qty]').value==='1'&&d.querySelectorAll('dialog[open]').length===1,'cancel review')
 click('remove:0');click('dismiss')
 click('pay:0');ok($('#amount'),'direct collection from list');click('dismiss')
 ok($('#query').value==='الياسمين','return to filtered results')
 click('forget:0');click('resetfilter');click('columns');click('resetcols')
 click('next:8')
 const last=$('.customerName').dataset.a
 $('.customerName').focus();click(last)
 $('dialog').dispatchEvent(new w.Event('cancel',{cancelable:true}))
 ok(!$('.work[open]')&&$('.customerName').dataset.a===last&&d.activeElement.dataset.a===last,'return to page 2 and focus')
 click('activity');click('type:receipt');click('bookmark');click('savefilter')
 click('resetfilter');click('apply:0');ok(!$('.transaction[data-a^="invoice:"]')&&$('.transaction'),'transaction type retained')
 click('forget:0');click('home')
 click('pay:9');ok($('#amount')&&$('dialog').innerText.includes('روز'),'direct collection')
 click('dismiss');click('home')
 if(+frame.width<=980){click('menu');click('close')}
 w.dispatchEvent(new w.Event('offline'))
 d.dispatchEvent(new w.KeyboardEvent('keydown',{ctrlKey:true,code:'KeyK',bubbles:true}))
 ok($('dialog').open&&d.activeElement.id==='dialogQuery','Ctrl K focus')
 click('close')
 click('period:14');click('chart:2');click('period:7');click('chart:0')
 click('quick');click('pick:pay');click('close')
 click('search');fill('dialog #dialogQuery','الياسمين');click('profile:0')
 if(target==='profile')return

 click('section:sales');ok($('.task-profile [data-a^="invoice:"]'),'invoice history')
 click('section:account');ok($('.task-profile .daySummary'),'account history')
 click('section:followup');click('follow')
 fill('#followNote','<اتصال>');fill('#reason','collection','change');click('saveFollow:0')
 ok($('.followCard').innerText.includes('<اتصال>'),'follow-up saved')
 click('later:1');fill('#followDate','2099-01-01','change');click('saveFollow:1')
 click('complete:1');fill('#followNote','تم');click('saveFollow:1')
 ok($('.followCard .good'),'follow-up completed')
 click('section:overview')
 const start=performance.now(),initial=clicks
 click('sale:0');ok($('#quickItems [data-a="add:0"]'),'inline catalog');click('add:0')
 fill('[data-qty]','٢');click('collect:yes');fill('#amount','١٠٠')
 ok($('.dock [data-a=review]'),'compact invoice review')
 if(target==='cart')return
 const compactReview=$(+frame.width<=720?'.dock [data-a=review]':'#quote [data-a=review]')
 ok(compactReview.getBoundingClientRect().height>=40,'visible review at '+frame.width)
 compactReview.click();clicks++;click('confirm')
 const invoice=$('dialog h1').innerText.match(/\d+/)[0]
 say('profile → invoice clicks '+(clicks-initial)+' · scripted ms '+Math.round(performance.now()-start))
 if(target==='invoice')return
 const lines=()=>[...d.querySelectorAll('.sheet .row b bdi')].map(x=>Number(x.textContent.replaceAll(',','')))
 const first=lines()
 ok(first[0]===370&&first[4]===first[1]+first[2]-first[3]&&first[4]===first[5],'daily reconciliation '+first)
 click('pay:0');fill('#amount','999999999')
 ok($('[data-a=review]').disabled,'overpayment')
 fill('#amount','12.345');ok($('[data-a=review]').disabled,'decimal')
 fill('#amount','50.25');click('review');click('confirm')
 if(target==='ledger')return
 click('invoice:'+invoice)
 const second=lines()
 ok(second[3]===first[3]+50.25&&second[5]===first[5]-50.25,'same day '+second)
 say('invoice '+first+' after receipt '+second)
 click('profile:0');click('sale:0');click('catalog')
 ok($('#results[data-mode="catalog"]')&&$('#dialogQuery'),'product picker opened')
 fill('#dialogQuery','P-102');ok(!$('#results [data-a="add:0"]')&&$('#results [data-a="add:1"]'),'sku search')
 click('add:1')
 fill('[data-qty]','99999');ok($('[data-a=review]').disabled,'stock')
 fill('[data-qty]','3');fill('[data-unit]','carton','change')
 click('collect:yes');fill('#amount','15.75');click('profile:0');click('sale:0')
 ok($('#amount').value==='15.75'&&$('[data-unit]').value==='carton'&&$('[data-qty]').value==='3','draft')
 fill('[data-discount]','٢٥');fill('[data-bonus]','٣')
 ok($('#subtotal1 bdi').innerText==='3,960','discount calculation')
 const realPrint=w.print
 let prints=0
 w.print=()=>prints++
 click('review');click('confirm');click('print')
 ok(prints===1&&lines()[0]===3960,'print dispatch and net')
 w.print=realPrint
 click('profile:0');click('sale:0');click('group:2');ok(!$('#quickItems [data-a="add:0"]'),'category filter')
 click('group:all');click('add:0')
 $('dialog .discountBox').open=true
 fill('#wholeDiscount','١٢.٥٠')
 click('collect:yes');fill('#amount','١٠٠');click('addMethod')
 fill('[data-part="0"]','25');fill('[data-part="1"]','50')
 ok($('[data-a=review]').disabled,'split mismatch')
 fill('[data-part="1"]','75');fill('[data-method="1"]','bank','change')
 ok($('[data-a=review]').disabled,'missing destination')
 fill('[data-account="1"]','company-bank','change');fill('[data-reference="1"]','TEST-48')
 ok(!$('[data-a=review]').disabled,'split matches')
 if(target==='split'){fit();return}
 click('review');click('close');ok($('[data-reference="1"]').value==='TEST-48','split preserved')
 click('review');click('confirm');ok($('.dayPayments').innerText.includes('TEST-48')&&$('.sheet').innerText.includes('172.50'),'posted once')
 const checkPNG=async()=>{
  click('prepare')
  for(let i=0;i<120&&!$('[data-a="download:0"]');i++)await new Promise(resolve=>setTimeout(resolve,30))
  ok($('[data-a="download:0"]'),'PNG prepared')
  click('close')
 }
 await checkPNG();click('ledger:0');ok($('.movement details'),'statement detail')
 $('.movement details').open=true;fit()
 await checkPNG();click('invoice:'+invoice);click('statementBack')
 ok($('.movement'),'return from document to statement')
 click('dismiss');click('alerts');click('read');ok($('[data-a=read]').disabled,'read')
 click('choose');fill('#org','1','change');click('role:rep');click('profile:0');click('sale:0')
 ok(!w.localStorage.getItem('madar.visual.layout.v1.1.rep'),'company preferences');ok(!$('#amount').value&&!$('[data-qty]'),'company draft isolation')
 click('dismiss');click('choose');fill('#org','0','change');click('role:accountant')
 ok(!$('[data-a="pick:sale"]')&&$('.heading .actions button').dataset.a==='pick:pay','accountant')
 click('choose');click('role:rep');ok(!$('[data-a="stock"]')&&!$('[data-a="profile:7"]'),'rep scope')
 ok(extraEntries('menu')===1&&extraEntries('profile:0')===2,'mobile rep navigation and schedule')
 click('profile:0');click('visit');ok($('.upnext [data-a="sale:1"]'),'next visit');click('profile:0');ok($('[data-a="visit"]').disabled,'visit')
 click('dismiss');click('choose');click('role:owner')
 ok($('.heading .actions button').dataset.a==='pick:ledger','owner preferences retained')
 click('settings');click('custom');click('defaults');click('home')

 click('clients');click('newClient:profile')
 click('saveClient');ok($('#clientError').textContent,'required name')
 const sampleName='متجر تجريبي للمنتجات <العناية>'
 fill('#client-name',sampleName);fill('#client-phone','00011000100');click('saveClient')
 ok($('[data-a="existing:0"]'),'duplicate prompt');fit();click('existing:0')
 ok($('.profileHead').innerText.includes('الياسمين'),'return to existing customer')
 click('dismiss');click('newClient:profile')
 fill('#client-name','شركة تجريبية '+ 'المنتجات'.repeat(10));click('saveClient')
 ok($('.profileHead'),'minimal customer');fit()
 click('dismiss');click('viewClients:missing');ok($('.clientReminders [data-a="editClient:12"]'),'missing customer contact')
 click('editClient:12');fill('#client-address','العنوان');fill('#client-phone','000 2222 3333')
 click('saveClient');click('dismiss');ok(!$('.accountRow'),'completed leaves missing view')
 click('viewClients:all')
 click('pick:sale');fill('#dialogQuery',sampleName);click('newClient:sale')
 ok($('#client-name').value===sampleName,'prefill from picker')
 click('close');ok($('#dialogQuery').value===sampleName,'cancel returns to search')
 click('newClient:sale');fill('#client-rep','0','change');fill('#client-price_tier','wholesale','change')
 fill('#client-phone','٠٠٠١٢٣٤٥٦٧٨');click('saveClient')
 ok($('#sku')&&$('dialog').innerText.includes(sampleName),'start sale with new customer')
 click('add:0');ok($('#subtotal0 bdi').innerText==='175','wholesale')
 click('profile:13');click('editClient:13');fill('#client-price_tier','retail','change');fill('#client-address','عنوان تجريبي');click('saveClient')
 click('sale:13');ok($('.priceNotice')&&$('#quote [data-a="review"]').disabled,'price change blocks review')
 if(target==='changed')return
 click('refreshPrices');ok($('#subtotal0 bdi').innerText==='190','updated retail price')
 click('review');click('confirm');click('profile:13');click('contact:13');click('channel:call');click('interval:7')
 ok($('[data-a="interval:7"]').getAttribute('aria-pressed')==='true','week')
 click('saveFollow:0');ok($('.followCard'),'contact saved')
 click('dismiss');click('viewClients:today');ok(!$('.accountRow [data-a="track:13"]'),'future follow-up excluded today');click('viewClients:follow');ok($('.accountRow [data-a="track:13"]'),'filtered upcoming')
 click('track:13');ok($('.followCard'),'direct follow-up from list')
 click('dismiss');click('home');ok($('.followStrip'),'upcoming on home')
 click('choose');click('role:rep');click('clients');ok(!$('[data-a="newClient:profile"]'),'no create')
 click('profile:13');ok(!$('[data-a="editClient:13"]'),'no edit')
 click('dismiss');click('choose');click('role:owner')
 say('customer intake, repricing, follow-ups and scope pass')

 for(const [x,y] of [[360,800],[390,844],[768,1024],[1280,800],[1440,960]]){
  size(x,y)
  for(const en of [false,true]){
   click('settings')
   if((d.documentElement.lang==='en')!==en)click('lang')
   for(const dark of [false,true]){
    if(d.documentElement.classList.contains('dark')!==dark)click('dark')
    for(const k of ['royal','titanium','emerald','amethyst','burgundy','pearl']){
     click('theme:'+k);fit();click('home');fit()
     ok([...d.querySelectorAll('button')].every(x=>x.textContent.trim()||x.getAttribute('aria-label')),'button name')
     click('settings')
    }
   }
   click('quick');fit();click('custom');fit();click('close');click('clients');fit();click('newClient:profile');fit();$('.clientExtras').open=true;fit();click('close');click('next:8');fit();fill('#query','zzz');ok($('.empty'),'empty')
   fill('#query','الياسمين');click('profile:0');fit();click('section:sales');fit();click('section:account');fit();click('section:followup');fit();click('ledger:0');fit();click('invoice:'+invoice);fit()
   click('profile:0');click('sale:0');fit();click('collect:yes');click('addMethod');fit();click('collect:no');click('profile:0');click('pay:0');fit();click('dismiss');click('activity');fit();click('alerts');fit();click('stock');fit()
  }
  say(x+' × '+y+' pass')
  await new Promise(resolve=>requestAnimationFrame(resolve))
 }
 click('settings');click('dark');click('lang');click('theme:');click('home')
 ok(!errors.length,'browser errors '+errors.join(', '));say('PASS '+checks+' checks')
 }catch(e){say('FAIL '+e.stack)}
}
document.querySelector('iframe').onload=run
