
// Local-only driver for an isolated, same-origin review export. Never ship the driver.
async function run(){
 const frame=document.querySelector('iframe'), log=document.querySelector('pre')
 const say=s=>log.textContent+=s+'\n'
 const w=frame.contentWindow, d=w.document, $=s=>d.querySelector(s)
 let checks=0,clicks=0
 const ok=(v,l)=>{if(!v)throw Error(l);checks++}
 const click=a=>{
  const b=$(w.document.querySelector('dialog[open]')?`dialog [data-a="${a}"]`:`[data-a="${a}"]`)
  ok(b&&!b.disabled,'cannot click '+a);b.click();clicks++
 }
 const fill=(s,val,type='input')=>{const x=$(s);x.value=val;x.dispatchEvent(new w.Event(type,{bubbles:true}))}
 const fit=()=>{
  ok(d.documentElement.scrollWidth<=frame.width,`overflow ${frame.width} ${d.documentElement.scrollWidth} ${$('h1').innerText}`)
 }
 try{
 await d.fonts.ready
 const url=new URL(location.href), target=url.searchParams.get('view')
 const size=(x,y)=>{frame.width=x;frame.height=y}
 size(+(url.searchParams.get('w')||390),844)
 if(target==='login')return
 if(!target||target==='cart'||target==='invoice'){for(const n of [0,1])w.sessionStorage.removeItem('madar.visual.v6.'+n)}
 fill('#pass','0');click('login');ok($('#error').textContent,'invalid code')
 fill('#pass','٢٤٠٦');click('login')
 if(target==='choose')return
 click('role:'+(target==='rep'?'rep':'owner'))
 if(target==='rep'||target==='owner')return
 ok(d.querySelectorAll('.graph .series').length===2,'sales and collections')
 click('feed:receipt');ok(!$('.feed [data-a^="invoice:"]'),'filtered receipts')
 click('feed:all');ok($('.feed [data-a^="invoice:"]'),'restored invoices')
 click('pay:9');ok($('#amount')&&$('article').innerText.includes('روز'),'direct collection')
 click('home')
 click('menu');click('close')
 w.dispatchEvent(new w.Event('offline'))
 d.dispatchEvent(new w.KeyboardEvent('keydown',{ctrlKey:true,code:'KeyK',bubbles:true}))
 ok($('dialog').open&&d.activeElement.id==='query','Ctrl K focus')
 click('close')
 click('period:14');click('chart:2');click('period:7');click('chart:0')
 click('quick');click('pick:pay');click('close')
 click('search');fill('dialog #query','الياسمين');click('profile:0')
 if(target==='profile')return
 const start=performance.now(),initial=clicks
 click('sale:0');ok($('#quickItems [data-a="add:0"]'),'inline catalog');click('add:0')
 fill('[data-qty]','٢');fill('#amount','١٠٠')
 ok($('.dock [data-a=review]'),'compact invoice review')
 if(target==='cart')return
 const compactReview=$('.dock [data-a=review]')
 ok(compactReview.getBoundingClientRect().height>=40,'visible mobile action')
 compactReview.click();clicks++;click('confirm')
 const invoice=$('h1').innerText.match(/\d+/)[0]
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
 click('profile:0');click('sale:0');click('catalog');click('add:1')
 fill('[data-qty]','99999');ok($('[data-a=review]').disabled,'stock')
 fill('[data-qty]','3');fill('[data-unit]','carton','change')
 fill('#amount','15.75');click('profile:0');click('sale:0')
 ok($('#amount').value==='15.75'&&$('[data-unit]').value==='carton'&&$('[data-qty]').value==='3','draft')
 fill('[data-discount]','٢٥');fill('[data-bonus]','٣')
 ok($('#subtotal1 bdi').innerText==='3,960','discount calculation')
 const realPrint=w.print
 let prints=0
 w.print=()=>prints++
 click('review');click('confirm');click('print')
 ok(prints===1&&lines()[0]===3960,'print dispatch and net')
 w.print=realPrint
 click('alerts');click('read');ok($('[data-a=read]').disabled,'read')
 click('choose');fill('#org','1','change');click('role:rep');click('profile:0');click('sale:0')
 ok(!$('#amount').value&&!$('[data-qty]'),'company draft isolation')
 click('choose');fill('#org','0','change');click('role:accountant')
 ok(!$('[data-a="pick:sale"]'),'accountant')
 click('choose');click('role:rep');ok(!$('[data-a="stock"]')&&!$('[data-a="profile:7"]'),'rep scope')
 click('profile:0');click('visit');ok($('.upnext [data-a="sale:1"]'),'next visit');click('profile:0');ok($('[data-a="visit"]').disabled,'visit')
 click('choose');click('role:owner')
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
   click('clients');fit();click('next:8');fit();fill('#query','zzz');ok($('.empty'),'empty')
   fill('#query','الياسمين');click('profile:0');fit();click('ledger:0');fit();click('invoice:'+invoice);fit()
   click('profile:0');click('sale:0');fit();click('profile:0');click('pay:0');fit();click('activity');fit();click('alerts');fit();click('stock');fit()
  }
  say(x+' × '+y+' pass')
  await new Promise(resolve=>requestAnimationFrame(resolve))
 }
 click('settings');click('dark');click('lang');click('theme:');click('home')
 say('PASS '+checks+' checks')
 }catch(e){say('FAIL '+e.stack)}
}
document.querySelector('iframe').onload=run
