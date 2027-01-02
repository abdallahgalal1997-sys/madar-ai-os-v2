
'use strict'
const $=s=>document.querySelector(s), root=$('#workspace'), modal=$('dialog')
const paths={
 expand:'M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6',shrink:'M10 4v6H4m10-6v6h6m0 4h-6v6m-4 0v-6H4',
 phone:'M5 3h4l2 5-3 2a13 13 0 0 0 6 6l2-3 5 2v4q0 2-2 2A18 18 0 0 1 3 5q0-2 2-2Z',chat:'M4 4h16v13H9l-5 4V4Zm4 5h8m-8 4h5',edit:'M4 16 16 4l4 4L8 20H4v-4Zm9-9 4 4',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v6h16v-6',share:'M10 13l5-5m-5-2h7v7M7 6H4v14h14v-4',
 up:'M5 15l7-7 7 7',more:'M4 12h.25M12 12h.25M20 12h.25',star:'M12 3l3 6 6.5 1-4.75 4.6L18 21l-6-3.2L6 21l1.25-6.4L2.5 10 9 9Z',
 home:'M3 10 12 3l9 7v10h-6v-7H9v7H3Z',users:'M15 20v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M12 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0M16 4a3.5 3.5 0 0 1 0 7m1 3q5 0 5 6',
 doc:'M5 3h14v18l-3.5-2-3.5 2-3.5-2L5 21ZM9 8h6m-6 4h5',coin:'M3 6h18v13H3zM15 12.5a3 3 0 1 1-6 0 3 3 0 1 1 6 0M6 12.5h.1M18 12.5h.1',
 bell:'M5 10a7 7 0 0 1 14 0v4l2 3H3l2-3Zm5 10q2 2 4 0',gear:'M4 7l5-3h6l5 3v10l-5 3H9l-5-3ZM15.2 12a3.2 3.2 0 1 1-6.4 0 3.2 3.2 0 1 1 6.4 0',
 search:'M17 10A7 7 0 1 1 3 10a7 7 0 0 1 14 0Zm-2 5 6 6',plus:'M12 4v16M4 12h16',minus:'M4 12h16',x:'M5 5l14 14M5 19 19 5',next:'M15 5l-7 7 7 7',back:'M9 5l7 7-7 7',
 menu:'M3 6h18M3 12h18M3 18h18',check:'M4 12l5 5L20 6',print:'M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6Zm11-3h1',
 exit:'M10 4H4v16h6m5-13 5 5-5 5m-6-5h11',city:'M4 21V4h10v17M14 9h6v12M2 21h20M8 8h2m-2 4h2m-2 4h2',
 day:'M4 5h16v16H4zM4 10h16M8 3v4m8-4v4',bars:'M4 20v-6m5 6V8m6 12V4m5 16v-9',
 box:'M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5',
 down:'M5 9l7 7 7-7',arrow:'M20 12H4m7-7-7 7 7 7',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
 sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z'
}
const icon=k=>k?`<svg class="i ${k}" aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[k]}"/></svg>`:''
const esc=x=>String(x).replace(/[&<>"']/g,c=>`&#${c.charCodeAt(0)};`)
const btn=(a,label,k='',cls='',attr='')=>`<button type="button" data-a="${a}" class="${cls}" ${attr}>${icon(k)}${label}</button>`
const ib=(a,k,label,cls='')=>btn(a,'',k,'icon '+cls,`title="${label}" aria-label="${label}"`)
const pref=JSON.parse(localStorage.getItem('unity.visual.pref')||'{}')
let en=!!pref.en,org=0,role='',api,page='login',id=0,docId,query='',filter='all',offset=0,period=7,chartMode=0,compact=false,from='',until='',draft,confirmAction,timer,sort=false,auth=0
const t=(ar,english)=>en?english:ar
const rawName=x=>en?x.en:x.ar, name=x=>esc(rawName(x)), area=c=>esc(c.area[+en]||'—'), company=()=>companies[org][+en]
const fmt=(n,full=false)=>Number.isSafeInteger(n)?(n/100).toLocaleString('en-US',{minimumFractionDigits:full||n%100?2:0,maximumFractionDigits:2}):'—'
const cash=(n,full=false)=>`<bdi dir="ltr">${fmt(n,full)}</bdi> <small>${t('ج.م','EGP')}</small>`
const date=(d,long=false)=>new Intl.DateTimeFormat(en?'en-GB':'ar-EG-u-nu-latn',{day:'numeric',month:long?'long':'short',...(long?{year:'numeric',weekday:'long'}:{}),timeZone:'Africa/Cairo'}).format(new Date(d))
const roles=()=>({owner:t('مالك الشركة','Business owner'),rep:t('مندوب المبيعات','Sales rep'),accountant:t('المحاسب','Accountant')})
const dirName=()=>t('العملاء','Customers'),saleName=()=>t('فاتورة جديدة','New invoice'),payName=()=>t('تسجيل تحصيل','Collect payment'),ledgerName=()=>t('كشف الحساب','Statement'),settings=()=>t('الإعدادات','Settings'),alerts=()=>t('الإشعارات','Notifications')
const home=()=>role==='rep'?t('يومي','My day'):role==='accountant'?t('الحسابات','Accounts'):t('نظرة عامة','Overview')
const titles=()=>({home:home(),clients:dirName(),settings:settings(),alerts:alerts(),invoice:t('فاتورة بيع','Sales invoice'),sale:saleName(),pay:payName(),ledger:ledgerName(),profile:t('ملف العميل','Customer profile'),activity:t('سجل الحركات','Transactions'),stock:t('المخزون','Stock')})
const avatar=c=>`<span aria-hidden="true" class="avatar hue${c.id%5}">${esc(rawName(c).split(' ').at(-1).replace(/^ال/,'')[0]||rawName(c)[0])}</span>`
const person=c=>`<span class="person">${avatar(c)}<span><strong>${name(c)}</strong><small>${area(c)} · <bdi>${c.code}</bdi></small></span></span>`
const logo=`<span class="logo" role="img" aria-label="MADAR"></span><b dir="ltr" class="word">MADAR <em>OS</em></b>`
const demo=()=>t('بيانات تجريبية','Sample data')
function theme(){
 const p=unityTokens.palettes.find(x=>x.id===(pref[org]||companies[org][2]))||unityTokens.palettes[0],d=pref.dark
 document.documentElement.lang=en?'en':'ar'
 document.documentElement.dir=en?'ltr':'rtl'
 document.documentElement.classList.toggle('dark',!!d)
 for(const [k,v] of Object.entries({nav:p.nav,raised:p.navRaised,active:p.navActive,accent:d?p.darkAccent:p.accent,bg:d?p.darkCanvas:p.lightCanvas,paper:d?p.darkSurface:'#fff',ink:d?unityTokens.darkInk:unityTokens.lightInk,gold:unityTokens.gold}))document.documentElement.style.setProperty('--'+k,v)
}

// Parametric orbital graticule. Decorative only, no remote artwork.
function orbital(){
 const lines=Array.from({length:19},(_,i)=>{
  const a=(i-9)*Math.PI/20
  return `<ellipse cx="400" cy="245" rx="${Math.abs(Math.sin(a))*164}" ry="164"/><ellipse cx="400" cy="${245+Math.sin(a)*162}" rx="${Math.cos(a)*164}" ry="${Math.cos(a)*22}"/>`
 }).join('')
 return `<svg class="atlas" aria-hidden="true" viewBox="0 0 800 490" fill="none">
 <defs>
 <radialGradient id="ocean" cx="28%" cy="20%" r="80%"><stop stop-color="#39729b"/><stop offset=".55" stop-color="#123c65"/><stop offset="1" stop-color="#071d37"/></radialGradient>
 <radialGradient id="glow"><stop stop-color="#5ea2d9" stop-opacity=".55"/><stop offset="1" stop-color="#2a689f" stop-opacity="0"/></radialGradient>
 <linearGradient id="arc"><stop stop-color="#ba8331"/><stop offset=".45" stop-color="#ffdc8d"/><stop offset=".87" stop-color="#fff5c8"/><stop offset="1" stop-color="#ba8331"/></linearGradient>
 </defs>
 <circle cx="400" cy="245" r="290" fill="url(#glow)"/>
 <g transform="rotate(-18 400 245)" stroke="#a7cff0" stroke-width="1">
 ${[0,1,2,3,4,5].map(i=>`<ellipse cx="400" cy="245" rx="${252+i*44}" ry="${86+i*17}" opacity="${.24-i*.028}"/>`).join('')}
 <ellipse cx="400" cy="245" rx="340" ry="120" stroke="url(#arc)" stroke-width="3"/>
 <circle cx="400" cy="245" r="164" fill="url(#ocean)"/>
 <g opacity=".27" stroke-width=".8" transform="rotate(39 400 245)">${lines}</g>
 <path d="M60 245a340 120 0 0 0 680 0" stroke="url(#arc)" stroke-width="3.5"/>
 <g fill="#ffda83" stroke="#fedc94"><circle cx="99" cy="301" r="6"/><circle cx="400" cy="365" r="6"/><circle cx="400" cy="365" r="14" fill="none"/><circle cx="694" cy="185" r="7"/></g>
 </g></svg>`
}

function welcome(){
 const login=page==='login'
 return `<div class="welcome"><section class="sky"><div class="brand">${logo}</div><h2>${t('كل أعمالك.<br>كل قراراتك.<br><span>في مدار واحد.</span>','Your business.<br>Your decisions.<br><span>One orbit.</span>')}</h2>
${orbital()}</section>
 <section class="entry"><div class="topline"><span class="sample">${demo()}</span>${btn('lang',t('English','العربية'),'','ghost')}</div>
 <div class="entrybody"><div class="brand mobile">${logo}</div>
 ${login?`<h1>${t('مرحبًا بعودتك','Welcome back')}</h1><p>${t('سجّل الدخول بحساب المعاينة الخاص بك.','Sign in with your preview account.')}</p>
 <label>${t('حساب التجربة','Demo account')}<input dir="ltr" readonly value="review@madar.example"></label>
 <label>${t('رمز الدخول التجريبي','Demo passcode')}<span class="field"><input id="pass" inputmode="numeric" dir="ltr" maxlength="6" value="2406" type="password" autocomplete="off">${btn('show',t('إظهار','Show'),'','ghost')}</span></label>
 <div role="alert" id="error"></div>${btn('login',t('تسجيل الدخول','Sign in')+icon('arrow'),'','primary wide')}
 <p class="tip">${t('الرمز التجريبي 2406 مُدخل مسبقًا. التغييرات محلية في هذا التبويب فقط.','Demo code 2406 is prefilled. Changes stay in this tab.')}</p>`:
 `<h1>${t('اختر مساحة العمل','Choose workspace')}</h1><p>${t('حدّد الشركة والدور لبدء يومك.','Choose a company and a role.')}</p>
 <label>${t('الشركة','Company')}<select id="org">${companies.map((x,i)=>`<option value="${i}" ${org===i?'selected':''}>${x[+en]}</option>`).join('')}</select></label>
 <div class="choices">${Object.entries(roles()).map(([key,label],i)=>btn('role:'+key,`<span>${label}<small>${[t('الأداء والمبيعات','Sales & performance'),t('خطة اليوم والبيع والتحصيل','Route, sales & collections'),t('الأرصدة وكشوف الحساب','Balances & statements')][i]}</small></span>${icon('next')}`,['bars','users','coin'][i],'choice')).join('')}</div>${btn('logout',t('رجوع','Back'),'back','ghost')}`}</div></section></div>`
}
function navItems(){
 return [['home',home(),'home'],['clients',dirName(),'users'],['activity',titles().activity,'doc'],...(role==='owner'?[['stock',titles().stock,'box']]:[]),['alerts',alerts(),'bell'],['settings',settings(),'gear']]
}
function nav(drawer=false){
 return navItems().filter(([k])=>drawer||k!=='alerts').map(([a,l,k])=>(a==='home'||a===(drawer?'alerts':'settings')?`<small class="groupName">${a==='home'?t('مساحة العمل','Workspace'):t('الحساب','Account')}</small>`:'')+btn(a,`<span>${l}</span>${a==='alerts'&&unread()?`<i>${unread()}</i>`:''}`,k,'navitem',`aria-label="${l}" title="${l}" ${page===a?'aria-current="page"':''}`)).join('')
}
const actions=()=>`${api.canSell?btn('pick:sale',saleName(),'plus','primary'):''}${btn('pick:pay',payName(),'coin')}`
function shell(content){
 return `<div data-page="${page}" data-role="${role}" class="shell ${compact?'mini':''}"><aside><div class="brand">${logo}</div>
 ${btn('choose',`<span>${company()}<small>${roles()[role]}</small></span>${icon('down')}`,'city','org',`aria-label="${t('تبديل مساحة العمل','Switch workspace')}"`)}
 <nav>${nav()}</nav><div class="foot">${btn('logout',`<span>${t('تسجيل الخروج','Sign out')}</span>`,'exit','navitem',`aria-label="${t('تسجيل الخروج','Sign out')}"`)}</div></aside>
 <div class="body"><header><div class="devicebrand">${logo}</div>${ib('menu','menu',t('القائمة','Menu'),'ghost')}${btn('search',`<span>${t('ابحث عن عميل أو حركة أو أمر','Find a customer, transaction or command')}</span><kbd dir="ltr">Ctrl K</kbd>`,'search','global',`aria-label="${t('بحث عام','Search')}"`)}
 <div class="spacer"></div>${ib('quick','plus',t('إجراءات سريعة','Quick actions'),'desktopQuick')}<span class="sample">${demo()}</span>${btn('alerts',unread()?`<bdi>${unread()}</bdi>`:'','bell','ghost bellCount',`aria-label="${alerts()} ${unread()||''}" title="${alerts()}" ${page==='alerts'?'aria-current="page"':''}`)}
 <span class="user"><span class="avatar">${t('ع','A')}</span><span>${t('عمر عادل','Omar Adel')}</span></span></header>
 <div id="offline" role="status" ${navigator.onLine?'hidden':''}>${t('غير متصل · المحاكاة محلية ولا تتم مزامنتها','Offline · Local simulation, no sync')}</div>
 <article>${content}</article></div>
 <nav class="bottom">${[...navItems().slice(0,2),role==='rep'?['pick:sale',t('بيع','Sell'),'plus']:['quick',t('إجراء','Quick actions'),'plus'],navItems()[2],role==='rep'?['menu',t('المزيد','More'),'menu']:navItems().at(-1)].map(([a,l,k])=>btn(a,a==='activity'?t('الحركات','Activity'):l,k,'ghost',`aria-label="${l}" ${page===a?'aria-current="page"':''}`)).join('')}</nav></div>`
}
function heading(title,sub='',tools=''){
 return `<div class="heading"><div><h1 tabindex="-1">${title}</h1>${sub?`<div class="sub">${sub}</div>`:''}</div><div class="actions">${tools}</div></div>`
}

function showDialog(title,body){
 if(task&&!sub)sub={scroll:modal.scrollTop,key:modal.querySelector(':focus')?.dataset.a}
 modal.className=''
 modal.innerHTML=`<div class="row"><h2 id="dialogTitle">${title}</h2>${ib('close','x',t('إغلاق','Close'),'ghost')}</div>${body}<div class="taskNotice" role="status"></div>`
 if(!modal.open)modal.showModal()
 modal.scrollTop=0
 modal.querySelector('#dialogTitle').tabIndex=-1
 const target=modal.querySelector('input')||modal.querySelector('h2')
 target.focus({preventScroll:true})
}
function toast(msg){
 const box=modal.open?modal.querySelector('.taskNotice'):$('#notice')
 clearTimeout(timer)
 for(const el of document.querySelectorAll('#notice,.taskNotice'))el.textContent=''
 box.textContent=msg;timer=setTimeout(()=>box.textContent='',3200)
}

const due=c=>api.account(c.id).balance
const list=(arr,fn)=>arr.length?arr.map(fn).join(''):`<p class="empty">${t('لا توجد نتائج','No results')}</p>`
const rowClient=(c,a='profile')=>btn(a+':'+c.id,`${person(c)}<b>${cash(due(c))}</b>${icon('next')}`,'','record')
const rowTitle=(label,a='',more=t('عرض الكل','View all'))=>`<div class="row cap"><h2>${label}</h2>${a?btn(a,more+icon('next'),'','ghost text'):''}</div>`
const evName=e=>({invoice:t('فاتورة بيع','Invoice'),receipt:t('تحصيل','Payment'),opening_balance:t('رصيد افتتاحي','Opening')})[e.kind]
const events=()=>api.events().filter(e=>e.kind!=='opening_balance').reverse()
const entryTarget=e=>e.kind==='receipt'?'receipt:'+e.id:e.kind==='invoice'?'invoice:'+e.id:'ledger:'+e.customer
function todayList(kind){
 const receipts=kind==='receipt'
 const rows=events().filter(e=>e.kind===kind&&luxeInvoiceDay(e.posted_at)===api.today)
 const tabs=['invoice','receipt'].map((k,i)=>btn('today:'+k,i?t('التحصيلات','Payments'):t('الفواتير','Invoices'),'','ghost',`aria-pressed="${k===kind}"`)).join('')
 showDialog(receipts?t('تحصيلات اليوم','Payments today'):t('مبيعات اليوم','Sales today'),
  `<div class="row dailySwitch"><div class="pills">${tabs}</div><small>${date(api.today)}</small></div>
  <div class="row dailyTotal"><span>${t('الإجمالي','Total')} · ${rows.length}</span><b>${cash(total(rows,e=>receipts?e.credit:e.debit),true)}</b></div>${recent(rows)}`)
}
function recent(rows,withinAccount=false){
 return list(rows,e=>btn(entryTarget(e),`<span class="badge ${e.credit?'green':''}">${icon(e.credit?'coin':'doc')}</span><span><strong>${withinAccount?evName(e):name(api.find(e.customer))}</strong><small>${withinAccount?date(e.posted_at):evName(e)} · <bdi>#${e.id}</bdi></small></span><span class="when">${date(e.posted_at)}</span><b class="${e.credit?'good':''}">${cash(e.credit||e.debit,true)}</b>${icon('next')}`,'','record transaction'))
}
const nums=(d,rows)=>[total(rows,e=>e.debit),total(rows,e=>e.credit),total(api.customers,c=>balanceOf(api.account(c.id).entries.filter(e=>luxeInvoiceDay(e.posted_at)<=d)))]

function seriesPath(points){
 let path=`M${points[0].join(' ')}`
 for(let i=1;i<points.length;i++){
  const [x,y]=points[i-1],[u,v]=points[i],delta=(u-x)*.4
  path+=` C${x+delta} ${y} ${u-delta} ${v} ${u} ${v}`
 }
 return path
}
function chart(){
 const days=Array.from({length:period},(_,i)=>dateAt(api.today,i-period+1))
 // Group each visible statement once. Opening entries affect the balance only.
 const buckets=new Map(days.map(d=>[d,[0,0,0]]))
 let running=0
 for(const e of api.events()){
  const day=luxeInvoiceDay(e.posted_at)
  if(day<days[0]){running+=e.debit-e.credit;continue}
  const bucket=buckets.get(day)
  if(!bucket)continue
  if(e.kind==='invoice')bucket[0]+=e.debit
  if(e.kind==='receipt')bucket[1]+=e.credit
  bucket[2]+=e.debit-e.credit
 }
 const values=days.map(d=>{
  const v=buckets.get(d);running+=v[2];return [v[0],v[1],running]
 })
 const labels=[t('المبيعات','Sales'),t('التحصيلات','Collections'),t('رصيد العملاء','Receivables')]
 const sums=[total(values,v=>v[0]),total(values,v=>v[1]),values.at(-1)[2]]
 const layers=chartMode===2?[2]:[1-chartMode,chartMode]
 const peak=Math.max(...values.flatMap(v=>layers.map(k=>v[k])),100)
 const scale=10**Math.floor(Math.log10(peak/4))
 const max=Math.ceil(peak/(scale*4))*scale*4
 const y=n=>172-n/max*154,x=i=>540*i/(period-1)
 const paths=layers.map(k=>{
  const path=seriesPath(values.map((v,i)=>[x(i),y(v[k])]))
  return `<g class="series s${k}">${chartMode===k?`<path d="${path} V172 H0 Z" fill="url(#wash)"/>`:''}<path d="${path}" stroke="currentColor" stroke-width="${chartMode===k?2.8:2}" vector-effect="non-scaling-stroke" fill="none"/></g>`
 }).join('')
 
 return `<section class="chart night">
 <div class="row"><h2>${t('الأداء المالي','Financial performance')}</h2><div class="range">${[7,14].map(n=>btn('period:'+n,`${n} ${t(n===7?'أيام':'يومًا','days')}`,'','ghost',`aria-pressed="${n===period}"`)).join('')}</div></div>
 <div class="metrics">${labels.map((l,i)=>btn('chart:'+i,`<span class="key s${i}">${l}</span><strong>${cash(sums[i])}</strong>`,'','ghost',`aria-pressed="${chartMode===i}"`)).join('')}</div>
 <div class="plot" dir="ltr"><div class="axis">${[4,3,2,1,0].map(i=>`<span>${fmt(max*i/4)}</span>`).join('')}</div>
 <div class="graph s${chartMode}"><svg aria-hidden="true" viewBox="0 0 540 190" preserveAspectRatio="none"><defs><linearGradient id="wash" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".29"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs>
 ${[0,1,2,3,4].map(i=>`<path d="M0 ${y(max*i/4)}h540" stroke="#ffffff30" stroke-dasharray="3 4"/>`).join('')}${paths}</svg>
 ${days.map((d,i)=>`<button class="mark ${i===0?'first':i===period-1?'last':''}" data-a="day:${d}" style="left:${100*i/(period-1)}%;width:${100/(period-1)}%" aria-label="${date(d)} ${labels.map((l,k)=>l+' '+fmt(values[i][k])).join(', ')}">
 ${layers.map(k=>`<i class="s${k}" style="top:${y(values[i][k])/1.9}%"></i>`).join('')}
 <span class="tipdata" dir="auto">${date(d)}${layers.map(k=>`<span>${labels[k]} <b>${fmt(values[i][k])}</b></span>`).join('')}</span>
 ${period===7||i%2===0?`<small>${d.slice(8)}</small>`:''}</button>`).join('')}</div></div>
 <div class="row chartnote"><span>${date(days[0])} – ${date(api.today)} · ${t('ج.م','EGP')}</span>${btn('day:'+api.today,t('تفاصيل اليوم','Today')+icon('next'),'','ghost')}</div>
 </section>`
}
function routeDay(){
 const done=api.customers.filter(c=>api.visited(c.id)).length, count=api.customers.length
 const next=api.customers.find(c=>!api.visited(c.id))
 const records=events().filter(e=>luxeInvoiceDay(e.posted_at)===api.today)
 const v=nums(api.today,records)
 return `<div class="fieldday"><section><div class="routeHero night">
 <div class="row"><div><small>${date(api.today,true)}</small><h1 tabindex="-1">${home()}</h1></div>
 <div class="ring" style="--fill:${count?done/count*360:0}deg"><bdi dir="ltr">${done} / ${count}</bdi><small>${t('زيارات','Visits')}</small></div></div>
 <div class="routeTotals"><div>${t('مبيعات اليوم','Sales today')}<b>${cash(v[0])}</b></div><div>${t('تحصيلات اليوم','Collected today')}<b>${cash(v[1])}</b></div></div></div>
 
 ${next?`<div class="upnext panel">${rowTitle(t('الزيارة التالية','Next visit'))}
 ${rowClient(next)}<div class="row">${btn('sale:'+next.id,saleName(),'plus','primary')}${btn('pay:'+next.id,payName(),'coin','',due(next)?'':'disabled')}</div></div>`:`<p class="complete">${icon('check')}${count?t('اكتملت زيارات اليوم','All visits complete'):t('لم يتم تعيين عملاء لك بعد','No customers assigned yet')}</p>`}</section>
 <section class="panel route">${rowTitle(t('خطة الزيارات','Visit plan'),'quick',t('إجراء سريع','Quick actions'))}
 ${api.customers.map((c,i)=>btn('profile:'+c.id,`<span class="stop ${api.visited(c.id)?'done':''}">${api.visited(c.id)?icon('check'):i+1}</span>${person(c)}<b>${cash(due(c))}</b>${icon('next')}`,'','record '+(c===next?'current':''))).join('')}</section></div>
 ${activeFollowups()}${activityPanel()}`
}
let feed='all'
function activityPanel(){
 const subset=events().filter(e=>feed==='all'||feed===e.kind).slice(0,5)
 return `<section class="panel feed"><div class="row activityHead"><h2>${t('آخر الحركات','Recent activity')}</h2><div class="pills">${['all','invoice','receipt'].map((f,i)=>btn('feed:'+f,[t('الكل','All'),t('المبيعات','Sales'),t('التحصيلات','Payments')][i],'','ghost',`aria-pressed="${f===feed}"`)).join('')}</div>
 ${btn('activity',t('عرض الكل','View all')+icon('next'),'','text ghost')}</div>
 <div class="columns">${[t('العميل','Customer'),t('العملية','Type'),t('المرجع','Reference'),t('التاريخ','Date'),t('المبلغ','Amount'),''].map(l=>`<span>${l}</span>`).join('')}</div>
 ${list(subset,e=>btn(entryTarget(e),`${person(api.find(e.customer))}<span class="kind ${e.credit?'good':''}">${icon(e.credit?'coin':'doc')}${evName(e)}</span><bdi>#${e.id}</bdi><span class="when">${date(e.posted_at)}</span><b class="${e.credit?'good':''}">${cash(e.credit||e.debit,true)}</b>${icon('next')}`,'','record columns'))}</section>`
}
function overview(){
 if(role==='rep')return routeDay()
 const ranked=[...api.customers].filter(c=>due(c)>0).sort((a,b)=>due(b)-due(a))
 const today=events().filter(e=>luxeInvoiceDay(e.posted_at)===api.today)
 const v=nums(api.today,today)
 return heading(home(),date(api.today,true),favoritesBar())+
 `<div class="overview">${chart()}<section class="panel priority">${rowTitle(t('أعلى المديونيات','Top receivables'),'debt',t('عرض الكل','View all')+' ('+ranked.length+')')}
 ${list(ranked.slice(0,5),c=>`<div class="rank">${btn('profile:'+c.id,`${person(c)}<b>${cash(due(c))}</b>`,'','record')}
 ${ib('pay:'+c.id,'coin',t('تحصيل من ','Collect from ')+name(c),'collect')}</div>`)}</section></div>
 <div class="todaystrip">${btn('today:invoice',`<span>${t('مبيعات اليوم','Sales today')}</span><b>${cash(v[0])}</b>`,'bars','ghost')}${btn('today:receipt',`<span>${t('تحصيلات اليوم','Payments today')}</span><b class="good">${cash(v[1])}</b>`,'coin','ghost')}</div>
 ${activeFollowups()}${activityPanel()}`
}

const norm=s=>madarArabicAmount(s).toLowerCase().replace(/[أإآ]/g,'ا').replace(/[َ-ْ]/g,'').trim()
const matches=(c,q)=>norm([c.ar,c.en,c.code,c.phone,...c.agent,...c.area,...c.address,...(c.business||[])].join(' ')).includes(norm(q))
const searchField=(placeholder,value='',fieldId='query')=>`<label class="field">${icon('search')}<input type="search" id="${fieldId}" autocomplete="off" aria-label="${placeholder}" placeholder="${placeholder}" value="${esc(value)}"></label>`

// Preferences shape the view only. Available actions are derived from the active role.
const prefKey=()=>`madar.visual.layout.v1.${org}.${role}`
function layout(){
 try{return JSON.parse(localStorage.getItem(prefKey()))||{}}catch{return {}}
}
function saveLayout(patch){
 try{localStorage.setItem(prefKey(),JSON.stringify({...layout(),...patch}));return true}
 catch{toast(t('تعذّر حفظ التفضيلات','Could not save preferences'));return false}
}
function options(){
 return [...(api.canSell?[['pick:sale',saleName(),'plus']]:[]),['pick:pay',payName(),'coin'],['pick:ledger',ledgerName(),'doc'],['clients',dirName(),'users'],['activity',titles().activity,'clock'],['search',t('بحث عام','Search'),'search'],...(role==='owner'?[['stock',titles().stock,'box']]:[])]
}
function favorites(){
 const all=options(),wanted=layout().pins
 const selected=Array.isArray(wanted)?wanted.map(k=>all.find(x=>x[0]===k)).filter(Boolean).slice(0,3):[]
 return selected.length?selected:all.slice(0,2)
}
const favoritesBar=()=>favorites().map(([k,l,i],n)=>btn(k,l,i,n?'':'primary')).join('')
function quickMenu(){
 const pins=favorites()
 const rest=options().filter(x=>!pins.some(y=>y[0]===x[0]))
 showDialog(t('إجراءات سريعة','Quick actions'),`<div class="choices">${favoritesBar()}</div><div class="moretools">${rest.map(([k,l,i])=>btn(k,l,i,'ghost')).join('')}</div>${btn('custom',t('تخصيص الاختصارات','Edit shortcuts'),'gear','ghost text wide')}`)
}
let pins=[]
function customize(focus){
 if(!focus)pins=favorites().map(x=>x[0])
 const all=options()
 const row=(k,n)=>{
  const [,label,i]=all.find(x=>x[0]===k)
  return `<div class="pinrow">${icon(i)}<b>${label}</b>${n>=0?
   `${n?ib('up:'+n,'up',t('تقديم ','Move up ')+label,'ghost'):''}${n<pins.length-1?ib('down:'+n,'down',t('تأخير ','Move down ')+label,'ghost'):''}${pins.length>1?ib('unpin:'+n,'minus',t('إزالة ','Remove ')+label,'ghost'):''}`:
   btn('pin:'+all.findIndex(x=>x[0]===k),'','plus','icon ghost',`aria-label="${t('إضافة ','Add ')+label}" ${pins.length===3?'disabled':''}`)}</div>`
 }
 showDialog(t('اختصاراتي','My shortcuts'),`<p class="sub">${t('اختر من إجراء إلى ثلاثة ورتّبها حسب استخدامك.','Choose and order up to three actions.')}</p>
 <div class="pinned">${pins.map(row).join('')}</div>
 ${all.filter(x=>!pins.includes(x[0])).map(x=>row(x[0],-1)).join('')}
 <div class="row toolfoot">${btn('savepins',t('حفظ الترتيب','Save shortcuts'),'check','primary')}${btn('defaults',t('استعادة الافتراضي','Use defaults'),'','ghost')}</div>`)
 if(focus)modal.querySelector(`[data-a="${focus}"]`)?.focus()
}

let focusCustomer=null,scopeRep='*',scopeArea='',wideTask=false
const useSplit=()=>layout().clientMode==='split'&&matchMedia('(min-width:1080px)').matches
const columnsButton=()=>btn('columns',t('العرض','View'),'gear','ghost')
const fields=()=>[['area',t('المنطقة','District')],['code',t('الكود','Code')],['bill',t('آخر فاتورة','Last invoice')],['last',t('آخر تحصيل','Last payment')],['amount',t('الرصيد','Balance')]]
function fieldOrder(){
 const order=layout().order||[]
 return fields().sort(([a],[b])=>(order.includes(a)?order.indexOf(a):99)-(order.includes(b)?order.indexOf(b):99))
}
const columns=()=>fieldOrder().filter(([key])=>!(layout().hidden||[]).includes(key))
function columnPicker(){
 const prefs=layout()
 const toggle=(k,v,l)=>`<button type="button" data-a="setView:${v}" data-pref="${k}" aria-pressed="${(prefs[k]||({clientMode:'dialog',spacing:'normal'})[k])===v}">${l}</button>`
 const selected=columns().map(x=>x[0])
 showDialog(t('تفضيلات العملاء','Customer preferences'),`<div class="clientPrefs">
 <h3>${t('فتح ملف العميل','Open a customer')}</h3>
 <div class="segments">${toggle('clientMode','dialog',t('نافذة منبثقة','Pop-up'))}${toggle('clientMode','split',t('عرض منقسم','Split view'))}</div>
 <small>${t('على الشاشات الضيقة، يفتح الملف في نافذة.','Small screens always use a pop-up.')}</small>
 <h3>${t('كثافة الجدول','Row density')}</h3><div class="segments">${toggle('spacing','normal',t('مريح','Comfortable'))}${toggle('spacing','dense',t('مكثّف','Compact'))}</div>
 <h3>${t('الأعمدة وترتيبها','Columns and order')}</h3>
 <div class="checklist">${fieldOrder().map(([k,l])=>`<div class="fieldRow"><label><input type="checkbox" value="${k}" ${selected.includes(k)?'checked':''}>${l}</label>
 ${ib('moveUp:'+k,'up',t('رفع ','Move up ')+l,'ghost')}${ib('moveDown:'+k,'down',t('خفض ','Move down ')+l,'ghost')}</div>`).join('')}</div>
 <div class="row toolfoot">${btn('savecols',t('حفظ العرض','Save view'),'check','primary')}${btn('resetcols',t('استعادة الافتراضي','Use defaults'),'','ghost')}</div></div>`)
}
function tablePrefs(reset){
 if(reset)return {hidden:[],order:[],clientMode:'dialog',spacing:'normal',widths:{}}
 const read=k=>modal.querySelector(`[data-pref="${k}"][aria-pressed=true]`).dataset.a.split(':')[1]
 const inputs=[...modal.querySelectorAll('.fieldRow input')]
 return {order:inputs.map(el=>el.value),hidden:inputs.filter(el=>!el.checked).map(el=>el.value),clientMode:read('clientMode'),spacing:read('spacing')}
}
function adjustView(a,b){
 if(a==='setView'){
  for(const x of modal.querySelectorAll('[data-pref="'+b.dataset.pref+'"]'))x.setAttribute('aria-pressed',x===b?'true':'false')
  return
 }
 const row=b.closest('.fieldRow'),up=a==='moveUp',peer=up?row.previousElementSibling:row.nextElementSibling
 if(peer){if(up)peer.before(row);else peer.after(row);b.focus()}
}
function scopeOptions(customers){
 const choices=(key,pairs,label,val)=>`<select id="${key}" aria-label="${label}"><option value="${key==='byRep'?'*':''}">${label}</option>${pairs.map(([v,l])=>`<option value="${esc(v)}" ${val===v?'selected':''}>${esc(l)}</option>`).join('')}</select>`
 const reps=[...new Map(customers.map(c=>[c.rep,assigned(c)]))]
 const areas=[...new Map(customers.filter(c=>c.area[0]).map(c=>[c.area[0],c.area[+en]]))]
 if(!reps.some(([v])=>v===scopeRep))scopeRep='*'
 if(!areas.some(([v])=>v===scopeArea))scopeArea=''
 return (reps.length>1?choices('byRep',reps,t('كل المناديب','All reps'),scopeRep):'')+choices('byArea',areas,t('كل المناطق','All districts'),scopeArea)
}
function sidePreview(c){
 const events=api.account(c.id).entries.filter(x=>x.kind!=='opening_balance').reverse()
 return `<section class="panel peek" aria-label="${t('ملخص العميل','Customer summary')}">
 <div class="peekTop"><div class="row">${avatar(c)}${btn('profile:'+c.id,t('ملف العميل','Full profile'),'expand','ghost')}</div><h2>${name(c)}</h2>
 <p>${area(c)} · ${assigned(c)}</p><small>${t('الرصيد الحالي','Current balance')}</small><strong>${cash(due(c))}</strong></div>
 <div class="peekBody"><div class="peekActions">${api.canSell?btn('sale:'+c.id,t('فاتورة','Sell'),'plus','primary'):''}${btn('pay:'+c.id,t('تحصيل','Collect'),'coin','',due(c)?'':'disabled')}</div>
 ${btn('ledger:'+c.id,ledgerName()+icon('next'),'doc','record')}
 ${btn('track:'+c.id,t('المتابعات','Follow-ups')+icon('next'),'day','record')}
 <h3>${t('آخر الحركات','Recent activity')}</h3>${recent(events.slice(0,3),true)}</div></section>`
}
function adjustable(key,title,width){
 return `<span class="colTitle">${title}<span class="grip" role="separator" aria-orientation="vertical" aria-label="${title}" tabindex="0" data-col="${key}" aria-valuemin="86" aria-valuemax="280" aria-valuenow="${width}"></span></span>`
}
function resizeField(el,w,end){
 const key=el.dataset.col,width=Math.max(86,Math.min(280,Math.round(w)))
 el.closest('.gridlist').style.setProperty('--size-'+key,width+'px')
 el.setAttribute('aria-valuenow',String(width))
 if(end)saveLayout({widths:{...layout().widths,[key]:width}})
}
root.addEventListener('pointerdown',e=>{
 const el=e.target.closest('.grip')
 if(!el||e.button!==0)return
 e.preventDefault();el.setPointerCapture(e.pointerId)
 const start=e.clientX,width=el.parentElement.offsetWidth
 el.onpointermove=x=>resizeField(el,width+(x.clientX-start)*(en?1:-1),false)
 el.onlostpointercapture=()=>{el.onpointermove=null;el.onlostpointercapture=null;resizeField(el,+el.getAttribute('aria-valuenow'),true)}
})
root.addEventListener('keydown',e=>{
 if(!e.target.matches('.grip')||!['ArrowLeft','ArrowRight'].includes(e.key))return
 e.preventDefault()
 resizeField(e.target,e.target.parentElement.offsetWidth+((e.key==='ArrowRight')===en?10:-10),true)
})
matchMedia('(min-width:1080px)').addEventListener('change',()=>{if(page==='clients'&&!modal.open)render()})


function savedViews(){return layout()[page]||[]}
function filtersBar(){
 const views=savedViews()
 const active=query||filter!=='all'||sort||scopeRep!=='*'||scopeArea
 if(!views.length&&!active)return ''
 return `<div class="viewbar">
${active?btn('bookmark',t('حفظ الفلتر','Save filter'),'star','ghost')+btn('resetfilter',t('مسح','Clear'),'x','ghost'):''}
 ${views.map((x,i)=>`<span class="saved">${btn('apply:'+i,esc(x.title),'','ghost',`aria-pressed="${x.filter===filter&&x.query===query&&x.sort===sort&&(x.scopeRep??'*')===scopeRep&&(x.scopeArea||'')===scopeArea}"`)}${ib('forget:'+i,'x',t('حذف الفلتر ','Remove filter ')+esc(x.title),'ghost')}</span>`).join('')}</div>`
}
function filterDialog(){
 const title=[query.trim(),scopeArea,scopeRep!=='*'?$('#byRep')?.selectedOptions[0]?.textContent:'',filter==='all'?'':({today:t('متابعات اليوم','Due today'),debt:t('مديونيات','Outstanding'),clear:t('مسدّد','Settled'),follow:t('متابعات','Follow-ups'),missing:t('بيانات ناقصة','Incomplete'),visit:t('زيارات','Visits'),invoice:t('فواتير','Invoices'),receipt:t('تحصيلات','Payments')})[filter],sort==='asc'?t('الأقل أولًا','Lowest first'):sort?t('الأعلى أولًا','Highest first'):''].filter(Boolean).join(' · ')
 showDialog(t('حفظ الفلتر','Save filter'),`<label>${t('اسم الفلتر','Filter name')}<input id="savedName" value="${esc(title.slice(0,36))}" maxlength="36" autocomplete="off"></label><p role="alert" id="saveError"></p>${btn('savefilter',t('حفظ','Save'),'check','primary wide')}`)
 $('#savedName').select()
}
function adjust(action,n){
 if(action==='custom')return customize()
 if(['up','down','pin','unpin'].includes(action)){
  if(action==='pin'&&pins.length<3)pins.push(options()[n][0])
  if(action==='unpin'&&pins.length>1)pins.splice(n,1)
  if(action==='up'||action==='down'){
   const to=n+(action==='up'?-1:1)
   if(to>=0&&to<pins.length)[pins[n],pins[to]]=[pins[to],pins[n]]
  }
  return customize(action+':'+n)
 }
 if(action==='columns')return columnPicker()
 if(action==='bookmark')return filterDialog()
 if(action==='apply'){
  const x=savedViews()[n]
  query=x.query;filter=x.filter;sort=x.sort;scopeRep=x.scopeRep??'*';scopeArea=x.scopeArea||'';offset=0
 }else if(action==='resetfilter'){query='';filter='all';sort=false;scopeRep='*';scopeArea='';offset=0}
 else if(action==='forget'){
  if(!saveLayout({[page]:savedViews().filter((_,i)=>i!==n)}))return
 }else if(action==='savefilter'){
  const title=$('#savedName').value.trim(),saved=savedViews()
  if(!title||saved.some(x=>x.title===title)){
   $('#saveError').textContent=t('اختر اسمًا جديدًا للفلتر.','Enter a unique name.');return
  }
  if(!saveLayout({[page]:[...saved,{title,filter,sort,query,scopeRep,scopeArea}]}))return
 }else if(action==='savecols'||action==='resetcols'){
  if(!saveLayout(tablePrefs(action==='resetcols')))return
 }else if(!saveLayout({pins:action==='defaults'?[]:pins}))return
 const original=opener?.dataset.a
 if(modal.open)closeDialog()
 render()
 const back=action==='forget'||action==='resetfilter'?'':original
 const next=back&&root.querySelector(`[data-a="${back}"]`)
 ;(next?.offsetWidth?next:root.querySelector('#query')||root.querySelector('h1'))?.focus({preventScroll:true})
 if(!['apply','resetfilter','forget'].includes(action))toast(t('تم حفظ التفضيلات','Preferences saved'))
}

const tierNames=()=>({standard:t('السعر الأساسي','Standard price'),wholesale:t('سعر الجملة','Wholesale'),retail:t('سعر التجزئة','Retail price')})
const missingContact=c=>!c.phone||!c.address[0]
const nextOpen=c=>api.tasks(c.id).filter(x=>!x.outcome).sort((a,b)=>a.date.localeCompare(b.date))[0]
const lastTouch=c=>contactDay(c)?date(contactDay(c)):t('لم يحدث بعد','No contact yet')
const newClient=(dest='profile')=>api.canManage?btn('newClient:'+dest,t('إضافة عميل','Add customer'),'users','createCustomer'):''
function customerFields(c){
 const view=k=>c?.[k]?.[+en]||''
 const field=(k,l,v,max=100,attrs='')=>`<label><span>${l}</span><input id="client-${k}" maxlength="${max}" value="${esc(v)}" ${attrs}></label>`
 const select=(k,l,v,pairs)=>`<label><span>${l}</span><select id="client-${k}">${pairs.map(([key,label])=>`<option value="${key}" ${key===v?'selected':''}>${label}</option>`).join('')}</select></label>`
 return `<p class="testHint">${t('محاكاة محلية · استخدم بيانات وهمية فقط.','Local simulation · Use fictional data only.')}</p>
 <div class="clientFields">
 ${field('name',t('اسم العميل *','Customer name *'),c?rawName(c):'',100,'required')}
 <div>${field('phone',t('الهاتف التجريبي','Sample phone'),c?.phone||'',20,'type="tel" dir="ltr" inputmode="tel" placeholder="000 1234 5678" aria-describedby="phoneHint"')}<small id="phoneHint">${t('اختياري · ١١ رقمًا تبدأ بـ 000','Optional · 11 digits starting with 000')}</small></div>
 ${select('rep',t('المندوب المسؤول','Assigned rep'),c?.rep||'',[['',t('بدون تعيين','Unassigned')],...api.agents.map((a,i)=>[String(i),a[+en]])])}
 ${select('price_tier',t('فئة السعر','Price tier'),c?.price_tier||'standard',Object.entries(tierNames()))}
 </div><details class="clientExtras" ${c?'open':''}><summary>${t('النشاط والعنوان والملاحظات','Business, address and notes')}</summary><div class="clientFields">
 ${field('business',t('اسم النشاط','Business name'),view('business'))}
 ${field('area',t('المنطقة','District'),view('area'),80)}
 ${field('address',t('العنوان','Address'),view('address'),250)}
 ${field('source',t('المصدر','Source'),view('source'),80)}
 <label class="spanAll"><span>${t('ملاحظات العميل','Notes')}</span><textarea id="client-notes" maxlength="250" rows="2">${esc(view('notes'))}</textarea></label></div></details>`
}
let clientEditor=null
function openClientEditor(c,dest='profile'){
 if(!api.canManage)return
 const picker=$('#dialogQuery')
 clientEditor={id:c?.id??null,revision:c?.revision,dest,search:picker?.value,mode:$('#results')?.dataset.mode}
 showDialog(c?t('تعديل بيانات العميل','Edit customer')+' · '+c.code:t('إضافة عميل','Add customer'),
  `<form id="clientForm" novalidate autocomplete="off">${customerFields(c)}
  <div id="clientError" role="alert"></div>
  <div class="editFoot">${btn('saveClient',c?t('حفظ التغييرات','Save changes'):dest==='sale'?t('حفظ وبدء البيع','Save & start sale'):t('حفظ وفتح الملف','Save & open'),'check','primary')}${btn('close',t('إلغاء','Cancel'),'','ghost')}</div></form>`)
 modal.className='clientDialog'
 if(picker?.value){
  const text=picker.value.trim()
  const value=madarArabicAmount(text).replace(/[ -]/g,'')
  if(/^000\d{8}$/.test(value))$('#client-phone').value=value
  else if(!/^\d+$/.test(value))$('#client-name').value=text.slice(0,100)
 }
}
function submitClient(){
 if(!clientEditor||!api.canManage)return
 const {id:key,revision,dest}=clientEditor
 const prior=$('#clientForm [aria-invalid]')
 if(prior){
  prior.removeAttribute('aria-invalid')
  if(prior.id==='client-phone')prior.setAttribute('aria-describedby','phoneHint')
  else prior.removeAttribute('aria-describedby')
 }
 const read=k=>$('#client-'+k).value.trim()
 const data=Object.fromEntries(['name','business','phone','area','address','source','notes','rep','price_tier'].map(k=>[k,read(k)]))
 let saved
 try{saved=api.saveCustomer(key,{...data,revision})}
 catch(e){
  const msgs={name:t('اكتب اسم العميل.','Enter a name.'),phone:t('استخدم رقم اختبار من ١١ رقمًا يبدأ بـ 000 أو اتركه فارغًا.','Use a mock number beginning with 000 or leave it blank.'),duplicate:t('الرقم مسجّل لعميل آخر.','Phone already in use.'),revision:t('تغيّرت البيانات. أعد فتح الملف.','Record changed. Reopen the customer.')}
  const box=$('#clientError')
  box.textContent=msgs[e.message]||t('تعذّر الحفظ. أعد المحاولة.','Could not save. Retry.')
  const target=e.message==='name'?$('#client-name'):$('#client-phone')
  target.closest('label').after(box)
  target.setAttribute('aria-invalid','true');target.setAttribute('aria-describedby','clientError')
  if(e.message==='duplicate'){
   const phone=madarArabicAmount(data.phone).replace(/[\s-]/g,'')
   const match=api.customers.find(c=>c.phone===phone)
   if(match&&key===null)box.insertAdjacentHTML('beforeend',btn('existing:'+match.id,t('استخدام العميل الموجود','Use existing')+' · '+name(match),'users','ghost text'))
  }
  target.focus();box.scrollIntoView({block:'nearest'});return
 }
 clientEditor=null
 go(dest,saved.id)
 toast(t('تم الحفظ في المحاكاة','Saved in simulation'))
}

function directoryViews(all){
 const debt=all.filter(c=>due(c)>0)
 const items=[['all',t('كل العملاء','All customers'),all.length],['debt',t('المديونية','Outstanding'),cash(total(debt,due))],
 ['today',t('متابعات اليوم','Due today'),all.filter(todayFollow).length],['follow',t('كل المتابعات','Open follow-ups'),all.filter(nextOpen).length],['missing',t('بيانات ناقصة','Incomplete'),all.filter(missingContact).length],['visit',t('زيارات اليوم','Visited today'),all.filter(c=>api.visited(c.id)).length]]
 return `<div class="metrics14" role="group" aria-label="${t('قوائم العملاء','Customer views')}">${items.map(([k,l,n])=>btn('viewClients:'+k,`<small>${l}</small><b>${n}</b>`,'','ghost',`aria-pressed="${filter===k}"`)).join('')}</div>`
}
const todayFollow=c=>api.tasks(c.id).some(x=>!x.outcome&&x.date===api.today)

function reminders(c){
 const next=nextOpen(c)
 const missing=missingContact(c)
 return `<div class="clientReminders">${missing?`<span>${t('ناقص','Missing')} · ${[!c.phone?t('الهاتف','Phone'):'',!c.address[0]?t('العنوان','Address'):''].filter(Boolean).join(' + ')}</span>${api.canManage?btn('editClient:'+c.id,t('استكمال البيانات','Complete details'),'','ghost text'):''}`:''}
 ${next?btn('track:'+c.id,`${reasons()[next.reason]} · ${date(next.date)}`,'day','ghost text'):''}</div>`
}
function openTracker(customer){
 go('profile',customer)
 section='followup';render(true)
}
function activeFollowups(){
 const scope=api.customers.map(c=>[c,nextOpen(c)]).filter(([,x])=>x).sort((a,b)=>a[1].date.localeCompare(b[1].date))
 if(!scope.length)return ''
 return `<section class="panel followStrip">${rowTitle(t('أقرب المتابعات','Upcoming follow-ups'),'viewClients:follow')}
 ${scope.slice(0,3).map(([c,x])=>btn('track:'+c.id,`<span><strong>${name(c)}</strong><small>${reasons()[x.reason]} · ${esc(x.note)}</small></span><b>${x.date===api.today?t('اليوم','Today'):date(x.date)}</b>${icon('next')}`,'day','record')).join('')}</section>`
}
function intervals(){
 return `<div class="intervals">${[['3',t('٣ أيام','3 days')],['7',t('أسبوع','1 week')],['14',t('أسبوعين','2 weeks')],['21',t('٣ أسابيع','3 weeks')],['month',t('شهر','1 month')]].map(([k,l])=>btn('interval:'+k,l,'','ghost','aria-pressed="false"')).join('')}</div>`
}
function chooseInterval(v){
 let next
 if(v==='month'){
  const d=new Date(api.today+'T12:00Z'),day=d.getUTCDate()
  d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()+2);d.setUTCDate(0)
  d.setUTCDate(Math.min(day,d.getUTCDate()))
  next=d.toISOString().slice(0,10)
 }else next=dateAt(api.today,+v)
 $('#followDate').value=next
 for(const b of modal.querySelectorAll('.intervals button'))b.setAttribute('aria-pressed',String(b.dataset.a==='interval:'+v))
}
function startContact(c){
 if(!api.canManage)return
 showDialog(t('تواصل مع العميل','Contact customer'),`<div class="contactPreview"><strong>${name(c)}</strong><bdi>${c.phone||'—'}</bdi>
 <p class="sub">${t('محاكاة فقط. اختر الوسيلة لتجهيز متابعة، من غير مكالمة أو إرسال رسالة.','Simulation only. Choose a method to prepare a follow-up. No call or message is sent.')}</p>
 ${c.phone?`<div class="choices">${btn('channel:call',t('اتصال','Call'),'phone')}${btn('channel:whatsapp','WhatsApp','chat')}</div>`:btn('editClient:'+c.id,t('أضف رقم اختبار','Add sample number'),'plus','wide')}</div>`)
}
function checkPrices(customer){
 const c=api.find(customer)
 return draft.lines.some(l=>l.expected_unit_price!==api.price(catalog[l.product],c))
}
function priceNotice(c){
 if(!checkPrices(c.id))return ''
 const lines=draft.lines.filter(l=>l.expected_unit_price!==api.price(catalog[l.product],c))
 return `<section class="panel priceNotice"><h2>${t('تغيّرت أسعار المسودة','Draft prices changed')}</h2>
 ${lines.map(l=>`<div class="row"><span>${name(catalog[l.product])}</span><span><del>${fmt(l.expected_unit_price)}</del> · <b>${cash(api.price(catalog[l.product],c))}</b></span></div>`).join('')}
 ${btn('refreshPrices',t('اعتماد الأسعار الحالية','Use current prices'),'check','primary wide')}</section>`
}


function customerGrid(rows,split){
 const prefs=layout(),cols=columns(),sizes=prefs.widths||{}
 const size=k=>Math.max(86,Math.min(280,Number(sizes[k])||(k==='area'?130:k==='amount'?115:90)))
 const quick=c=>`${api.canSell?btn('sale:'+c.id,t('بيع','Sell'),'plus','smallAction',`aria-label="${saleName()} · ${name(c)}"`):''}
 ${btn('pay:'+c.id,t('تحصيل','Collect'),'coin','smallAction',`aria-label="${payName()} · ${name(c)}" ${due(c)?'':'disabled'}`)}
 ${ib('tools:'+c.id,'more',t('خيارات ','Options for ')+name(c),'ghost')}`
 const style=cols.map(([k])=>`var(--size-${k},${size(k)}px)`).join(' ')
 return `<div class="gridlist ${prefs.spacing==='dense'?'dense':''}" style="--parts:${style}" role="region" aria-label="${dirName()}" tabindex="0">
 <div class="lineup colheads"><span>${t('العميل','Customer')}</span>${cols.map(([k,l])=>adjustable(k,l,size(k))).join('')}<span>${t('إجراءات','Actions')}</span></div>
 ${list(rows,c=>{
  const lines=api.account(c.id).entries
  const latest=kind=>{const e=lines.findLast(x=>x.kind===kind);return e?date(e.posted_at):'—'}
  const val={area:area(c)+`<small class="lastInfo">${t("آخر تواصل","Last contact")} · ${lastTouch(c)}</small>`,code:`<bdi>${c.code}</bdi>`,bill:latest('invoice'),last:latest('receipt'),amount:`<b>${cash(due(c))}</b>`}
  const active=c.id===focusCustomer
  return `<div class="lineup accountRow ${active?'highlight':''}">${btn((split?'peek:':'profile:')+c.id,avatar(c)+`<span><strong>${name(c)}</strong><small>${assigned(c)} · <bdi>${c.phone||'—'}</bdi></small></span>`,'','ghost customerName',split?'aria-pressed="'+active+'"':'')}
   ${cols.map(([k,l])=>`<span class="info ${k}"><small>${l}</small>${val[k]}</span>`).join('')}
   <div class="shortrow">${quick(c)}</div>${reminders(c)}</div>`
 })}</div>`
}

function customerTools(c){
 showDialog(name(c),`<p class="sub">${assigned(c)} · ${area(c)} · ${c.code} · <bdi>${c.phone||'—'}</bdi></p>${summaryLine(t('مستحق','Outstanding'),due(c),true)}
 <div class="choices">${btn('profile:'+c.id,t('فتح ملف العميل','Open customer'),'users')}${btn('ledger:'+c.id,ledgerName(),'doc')}
 ${api.canSell?btn('sale:'+c.id,saleName(),'plus','primary'):''}${btn('pay:'+c.id,payName(),'coin','',due(c)?'':'disabled')}
 ${btn('track:'+c.id,t('المتابعات','Follow-ups'),'day')}${api.canManage?btn('contact:'+c.id,t('تواصل','Contact'),'phone')+btn('editClient:'+c.id,t('تعديل البيانات','Edit details'),'edit'):''}</div>`)
}

function directory(){
 const direct=api.canManage?newClient()+btn('pick:sale',t('فاتورة','Invoice'),'plus','primary')+btn('pick:pay',t('تحصيل','Collect'),'coin'):actions()
 const opts=scopeOptions(api.customers)
 const scoped=api.customers.filter(c=>matches(c,query)&&(scopeRep==='*'||scopeRep===c.rep)&&(!scopeArea||scopeArea===c.area[0]))
 const rows=scoped.filter(c=>filter==='all'||(filter==='debt'?due(c)>0:filter==='today'?todayFollow(c):filter==='missing'?missingContact(c):filter==='follow'?nextOpen(c):filter==='visit'?api.visited(c.id):!due(c)))
 if(sort)rows.sort((a,b)=>(due(b)-due(a))*(sort==='asc'?-1:1))
 offset=Math.min(offset,8*Math.floor(Math.max(0,rows.length-1)/8))
 const slice=rows.slice(offset,offset+8),split=useSplit()&&slice.length>0
 if(split&&!slice.some(c=>c.id===focusCustomer))focusCustomer=slice[0].id
 const states=[['all',t('كل العملاء','All customers')],['debt',t('عليهم مستحقات','Outstanding')],['clear',t('مسدّد بالكامل','Settled')],['missing',t('بيانات ناقصة','Incomplete')],['follow',t('متابعات مفتوحة','Open follow-ups')],['visit',t('زيارات اليوم','Visited today')],['today',t('متابعات اليوم','Due today')]]
 return heading(dirName(),`${rows.length} ${t('حساب','accounts')}`,direct)+directoryViews(scoped)+`<div class="directory14 ${split?'paired':''}"><section class="panel"><div class="filters">${searchField(t('الاسم، النشاط، الهاتف أو الكود','Name, business, phone or code'),query)}
 <select id="filter" aria-label="${t('تصفية العملاء','Filter customers')}">${states.map(([v,l])=>`<option value="${v}" ${v===filter?'selected':''}>${l}</option>`).join('')}</select>${opts}
 ${btn('sort',sort==='asc'?t('الأقل أولًا','Lowest due'):sort?t('الأعلى أولًا','Highest due'):t('بالكود','By code'),sort==='asc'?'up':'down')}${columnsButton()}</div>
 ${filtersBar()}${customerGrid(slice,split)}${pager(rows,8)}</section>${split?sidePreview(api.find(focusCustomer)):''}</div>`
}


function pager(rows,n){
 return rows.length<=n?'':`<div class="row cap">${btn('prev:'+n,t('السابق','Previous'),'back','ghost',!offset?'disabled':'')}<bdi>${offset+1}–${Math.min(rows.length,offset+n)} / ${rows.length}</bdi>${btn('next:'+n,t('التالي','Next')+icon('next'),'','ghost',offset+n>=rows.length?'disabled':'')}</div>`
}
function activity(){
 const rows=events().filter(e=>matches(api.find(e.customer),query)||String(e.id).includes(norm(query))).filter(e=>filter==='all'||filter===e.kind)
 return heading(titles().activity,`${rows.length} ${t('حركة','entries')}`,actions())+`<section class="panel"><div class="filters">${searchField(t('العميل أو رقم الحركة','Customer or reference'),query)}${['all','invoice','receipt'].map((x,i)=>btn('type:'+x,[t('الكل','All'),t('الفواتير','Invoices'),t('التحصيلات','Collections')][i],'','ghost',`aria-pressed="${filter===x}"`)).join('')}</div>${filtersBar()}${recent(rows.slice(offset,offset+10))}${pager(rows,10)}</section>`
}
const backClient=c=>originLedger?btn('statementBack',ledgerName(),'back','ghost text crumb')+btn('profile:'+c.id,name(c),'','ghost profileJump'):btn('profile:'+c.id,name(c),'back','ghost text crumb')


let section='overview',group='all',originLedger=false
const assigned=c=>c.agent[+en]
const contactDay=c=>[c.lastContact,...api.tasks(c.id).map(x=>x.completed||''),api.visited(c.id)?api.today:''].sort().at(-1)
const reasons=()=>({general:t('متابعة عامة','General'),collection:t('تحصيل','Payment'),visit:t('زيارة','Visit')})
function sections(action,items,selected,label){
 return `<div class="segments" role="group" aria-label="${label}">${items.map(([k,l])=>btn(action+':'+k,l,'','ghost',`aria-pressed="${selected===k}"`)).join('')}</div>`
}
function facts(c){
 const rows=[[t('اسم النشاط','Business'),esc(c.business?.[+en]||rawName(c))],[t('آخر تواصل','Last contact'),lastTouch(c)],[t('الهاتف التجريبي','Sample phone'),`<bdi>${c.phone||'—'}</bdi>`],[t('المنطقة','District'),area(c)],[t('العنوان','Address'),esc(c.address[+en]||'—')],[t('المصدر','Source'),esc(c.source[+en]||'—')],[t('ملاحظات العميل','Notes'),esc(c.notes[+en]||'—')]]
 return `<section class="panel facts"><div class="row"><h2>${t('بيانات العميل','Customer information')}</h2><small>${tierNames()[c.price_tier]}</small></div><dl>${rows.map(([k,v])=>`<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl></section>`
}
function followups(c){
 const all=api.tasks(id).sort((a,b)=>Number(!!a.outcome)-Number(!!b.outcome)||a.date.localeCompare(b.date))
 return `<section class="panel followup">${rowTitle(t('المتابعات','Follow-ups'),'follow',t('إضافة متابعة','Add follow-up'))}
 ${api.visited(id)?`<p>${icon('check')} ${t('تمت زيارة اليوم','Visited today')}</p>`:''}
 ${all.length?all.map(x=>`<div class="followCard"><div class="row"><b>${reasons()[x.reason]}</b><span>${date(x.date,true)}</span></div>
 <p>${esc(x.note)}</p>${x.outcome?`<b class="good">${t('تمت','Completed')} · ${esc(x.outcome)}</b>`:`<div class="shortrow">${btn('complete:'+x.key,t('إغلاق المتابعة','Complete'),'check')}${btn('later:'+x.key,t('تأجيل','Reschedule'),'day')}</div>`}</div>`).join(''):`<p class="sub">${t('لا توجد متابعات مسجلة','No follow-ups yet')}</p>`}</section>`
}
function schedule(action,key){
 const item=api.tasks(id).find(x=>x.key===key)
 const adding=action==='follow',done=action==='complete'
 showDialog(adding?t('إضافة متابعة','Add follow-up'):done?t('إغلاق المتابعة','Complete follow-up'):t('تأجيل المتابعة','Reschedule'),`<div class="followForm"><b>${name(api.find(id))}</b>
 ${item?`<p>${esc(item.note)}</p>`:''}
 ${done?'':`<label>${t('موعد المتابعة','Due date')}<input id="followDate" type="date" min="${api.today}" value="${item?.date||api.today}"></label>`}
 ${done?'':intervals()}
 ${adding?`<label>${t('السبب','Reason')}<select id="reason">${Object.entries(reasons()).map(([k,l])=>`<option value="${k}">${l}</option>`).join('')}</select></label>`:''}
 ${done||adding?`<label>${done?t('نتيجة المتابعة','Outcome'):t('البيان','Note')}<input id="followNote" maxlength="250" required autocomplete="off"></label>`:''}
 <p id="followError" role="alert"></p>${btn('saveFollow:'+(item?.key||0),t('حفظ','Save'),'check','primary wide',`data-op="${adding?'add':done?'done':'later'}"`)}</div>`)
}
function saveFollow(key,action){
 const note=$('#followNote')?.value||''
 try{
  api.follow(id,action,{key,date:$('#followDate')?.value,reason:$('#reason')?.value,note,outcome:note})
  section='followup';render(true);toast(t('تم حفظ المتابعة في المحاكاة','Follow-up saved in simulation'))
 }catch{$('#followError').textContent=t('راجع البيان وموعد المتابعة. اختر تاريخًا جديدًا عند التأجيل.','Check the note and date. Rescheduling requires a different date.')}
}
function profile(c){
 const account=api.account(id),rows=account.entries.filter(e=>e.kind!=='opening_balance').reverse()
 const day=madarDailyAccount(account,api.today),last=rows.find(e=>e.credit),openDraft=api.canSell&&api.draft(id,'sale').lines.length
 const tools=`${api.canSell?btn('sale:'+id,openDraft?t('استكمال الفاتورة','Resume invoice'):t('بيع مباشر','Direct sale'),openDraft?'clock':'plus','primary'):''}${btn('pay:'+id,t('تحصيل','Collect'),'coin','',due(c)?'':'disabled')}${btn('follow',t('متابعة','Follow up'),'day')}`
 const identity=`<section class="profileHead"><div class="monogram">${avatar(c)}</div><div><h1 tabindex="-1">${name(c)}</h1>
 <span>${assigned(c)} · ${area(c)} · <bdi>${c.code}</bdi></span></div>
 <div class="profileDue"><small>${due(c)?t('مستحق عليه','Amount due'):t('مسدّد','Settled')}</small><strong>${cash(due(c),true)}</strong></div></section>`
 const tabs=sections('section',[['overview',t('نظرة عامة','Overview')],['sales',t('المبيعات','Sales')],['account',t('الحساب','Account')],['followup',t('المتابعات والبيانات','Follow-ups & data')]],section,t('أقسام العميل','Customer sections'))
 const links=`<div class="profileLinks">${tools}${btn('ledger:'+id,ledgerName(),'doc')}${api.canManage?btn('contact:'+id,t('تواصل','Contact'),'phone')+btn('editClient:'+id,t('تعديل','Edit'),'edit'):''}${role==='rep'?btn('visit',api.visited(id)?t('تمت الزيارة','Visited'):t('إنهاء الزيارة','Complete visit'),'check','',api.visited(id)?'disabled':''):''}</div>`
 const sales=rows.filter(e=>e.kind==='invoice')
 const summary=`<section class="panel daySummary"><h2>${t('حساب اليوم','Today’s account')}</h2>${day?summaryLine(t('رصيد أول اليوم','Day opening'),day.opening)+summaryLine(t('مبيعات اليوم','Sales today'),day.invoices)+summaryLine(t('تحصيلات اليوم','Collected today'),day.receipts):''}
 ${last?`<div class="lastPaid">${icon('clock')}<span>${t('آخر تحصيل','Last payment')} · ${date(last.posted_at)}</span><b>${cash(last.credit)}</b></div>`:''}</section>`
 const transactions=(label,list)=>`<section class="panel">${rowTitle(label)}${recent(list,true)}</section>`
 const body=section==='sales'?`<div class="customerSplit"><section class="panel daySummary">${rowTitle(t('ملخص المبيعات','Sales summary'))}${summaryLine(t('إجمالي الفواتير','Invoice total'),total(sales,e=>e.debit),true)}
 <p class="sub">${sales.length} ${t('فاتورة','invoices')} · ${tierNames()[c.price_tier]}</p></section>${transactions(t('الفواتير','Invoices'),sales)}</div>`:
 section==='account'?`<div class="customerSplit">${summary}<section class="panel daySummary">${rowTitle(t('حركة الحساب','Account activity'))}
 ${summaryLine(t('الرصيد الافتتاحي','Opening balance'),total(account.entries.filter(e=>e.kind==='opening_balance'),e=>e.debit-e.credit))}
 ${summaryLine(t('إجمالي المبيعات','Total sales'),total(rows,e=>e.debit))}${summaryLine(t('إجمالي التحصيلات','Total payments'),total(rows,e=>e.credit))}
 ${recent(rows,true)}</section></div>`:
 section==='followup'?`<div class="customerSplit">${followups(c)}${facts(c)}</div>`:
 `<div class="customerSplit"><div>${summary}${facts(c)}</div>${transactions(t('آخر الحركات','Recent activity'),rows.slice(0,8))}</div>`
 return identity+links+tabs+body
}


function quickItems(c,q=''){
 const items=catalog.filter(p=>matchProduct(p,q))
 return list(items,p=>{
  const line=draft.lines.find(l=>l.product===p.id)
  const available=api.available(p)
  const units=line?line.qty*line.expected_pack_size+line.bonus_qty:0
  return btn('add:'+p.id,`<span class="productIcon">${icon('box')}</span><span>${name(p)}<small>${fmt(api.price(p,c))} ${t("ج.م","EGP")} · ${t('متاح','Stock')} ${available}</small></span><span class="add">${icon('plus')}</span>`,'','quickProduct',available<units+(line?.expected_pack_size||1)?'disabled':'')
 })
}
function catalogPane(c){
 return `<section class="panel items"><div class="row cap"><h2>${t('اختر الأصناف','Select items')}</h2>${btn('catalog',t('كل الأصناف','All products')+icon('next'),'','ghost text')}</div>
 <label class="field">${icon('search')}<input id="sku" type="search" placeholder="${t('بحث سريع عن صنف','Find an item')}" autocomplete="off" aria-label="${t('بحث الأصناف','Product search')}"></label>${chooseGroup()}<div id="quickItems">${quickItems(c)}</div></section>`
}
function dock(){
 const q=api.quote(id,page,draft)
 return `<div class="dock"><span>${t('صافي الفاتورة','Net total')}<b>${cash(q.error&&!['amount','method','split'].includes(q.error)?NaN:q.net,true)}</b></span>
 ${btn(q.error?'checkout':'review',(checkPrices(id)?t('راجع الأسعار','Review prices'):t('مراجعة الفاتورة','Review invoice'))+icon('arrow'),'','primary')}</div>`
}

function summaryLine(label,n,strong=false){
 return `<div class="row ${strong?'total':''}"><span>${label}</span><b>${cash(n,true)}</b></div>`
}

const netLine=l=>lineCost(l)-(l.allocated_discount||0)
const detailsFor=e=>e.lines.map(l=>`<div class="partSummary"><span>${name(catalog[l.product])}<small>${l.qty*l.expected_pack_size} × ${fmt(l.expected_unit_price-l.discount_per_unit,true)}${l.bonus_qty?' + '+l.bonus_qty+' '+t('بونص','free'):''}${l.allocated_discount?' · '+t('خصم','Discount')+' '+fmt(l.allocated_discount):''}</small></span><b>${cash(netLine(l),true)}</b></div>`).join('')
function periodData(c){
 const a=api.account(c.id)
 const opening=balanceOf(a.entries.filter(e=>from&&luxeInvoiceDay(e.posted_at)<from))
 const rows=a.entries.filter(e=>(!from||luxeInvoiceDay(e.posted_at)>=from)&&(!until||luxeInvoiceDay(e.posted_at)<=until))
 return {opening,rows,closing:opening+balanceOf(rows),current:a.balance}
}
function documentTools(){
 return btn('print',t('طباعة / PDF','Print / PDF'),'print','primary')+btn('prepare',t('تحميل ومشاركة','Save & share'),'download')
}
function ledger(c){
 const {opening,rows,closing,current}=periodData(c)
 let balance=opening
 const invalid=from&&until&&from>until
 return heading(ledgerName(),`${name(c)} · ${c.code}`,invalid?'':documentTools())+
 `<section class="panel sheet"><div class="stamp row"><b>${company()}</b><small>${demo()}</small></div>
 <div class="filters dateset">${[['from',t('من','From'),from],['until',t('إلى','To'),until]].map(([k,l,v])=>`<label>${l}<input type="date" id="${k}" value="${v}"></label>`).join('')}${btn('clear',t('كل الفترات','All dates'))}</div>
 ${invalid?`<p role="alert">${t('راجع ترتيب التواريخ','Check date order')}</p>`:
 `<div class="row periodLabel"><span>${from||'…'} — ${until||t('اليوم','Today')}</span><span>${rows.length} ${t('حركة','entries')}</span></div>
 ${summaryLine(t('رصيد أول المدة','Opening balance'),opening)}
 <table class="movement"><thead><tr>${[t('الحركة','Entry'),t('مدين','Debit'),t('دائن','Credit'),t('الرصيد','Balance')].map(s=>`<th>${s}</th>`).join('')}</tr></thead><tbody>${rows.map(e=>{
 balance+=e.debit-e.credit
 const title=evName(e)+' #'+e.id
 const line=e.kind==='invoice'?detailsFor(e):paymentText(e.parts)
 const selected=e.kind==='receipt'&&e.id===docId
 return `<tr${selected?` tabindex="-1" aria-current="true" data-receipt="${e.id}"`:''}><td>${e.kind==='invoice'?btn('invoice:'+e.id,title,'','ghost text'):title}<small>${date(e.posted_at)}</small></td><td>${e.debit?fmt(e.debit):'—'}</td><td>${e.credit?fmt(e.credit):'—'}</td><td><b>${fmt(balance)}</b></td></tr>
 ${line?`<tr class="expander"><td colspan="4"><details${selected?' open':''}><summary>${e.kind==='invoice'?t('تفاصيل الأصناف','Items'):t('وسائل التحصيل','Payment methods')}</summary>${line}</details></td></tr>`:''}`}).join('')}</tbody></table>
 ${rows.length?'':list([],()=>{})}${summaryLine(t('رصيد آخر المدة','Closing balance'),closing,true)}${summaryLine(t('الرصيد الحالي','Current balance'),current)}`}</section>`
}
function statementLines(c){
 const lines=[]
 const pair=(label,value)=>lines.push([label,fmt(value,true)])
 function items(e){
  for(const l of e.lines){
   lines.push([name(catalog[l.product])+'   '+l.qty*l.expected_pack_size+' × '+fmt(l.expected_unit_price-l.discount_per_unit,true)+(l.bonus_qty?' + '+l.bonus_qty+' '+t('بونص','free'):'')+(l.allocated_discount?'   '+t('خصم ','Discount ')+fmt(l.allocated_discount):''),fmt(netLine(l),true)])
  }
 }
 function parts(e){
  for(const p of e.parts||[])pair(methods()[p.method]+(p.account?' · '+methodAccount(p.method):'')+(p.reference?' · '+p.reference:''),p.amount)
 }
 if(page==='ledger'){
  const {opening,rows,closing,current}=periodData(c)
  let balance=opening
  lines.push([`${from||'…'} — ${until||api.today}`,String(rows.length)+' '+t('حركة','entries')])
  pair(t('رصيد أول المدة','Opening'),opening)
  for(const e of rows){
   balance+=e.debit-e.credit
   pair(`${luxeInvoiceDay(e.posted_at)}   ${evName(e)} #${e.id} · ${e.credit?t('دائن','Credit'):t('مدين','Debit')}`,e.credit||e.debit)
   items(e);parts(e);pair(t('الرصيد بعد الحركة','Balance after entry'),balance)
  }
  pair(t('رصيد آخر المدة','Closing'),closing);pair(t('الرصيد الحالي','Current balance'),current)
 }else{
  const a=api.account(c.id),e=a.entries.find(x=>x.id===docId),day=luxeInvoiceDay(e.posted_at),d=madarDailyAccount(a,day)
  lines.push([day,`#${e.id}`]);items(e)
  pair(t('قيمة الفاتورة','Invoice total'),e.debit)
  pair(t('رصيد أول اليوم','Opening balance'),d.opening)
  pair(t('فواتير اليوم شاملة هذه الفاتورة','Day sales incl. invoice'),d.invoices)
  pair(t('المحصّل اليوم','Paid today'),d.receipts)
  a.entries.filter(x=>x.credit&&luxeInvoiceDay(x.posted_at)===day).forEach(parts)
  pair(t('المتبقي بنهاية اليوم','Day balance'),d.closing)
  pair(t('الرصيد الحالي','Current balance'),a.balance)
 }
 return lines
}
let images=[]
async function prepareImages(){
 const c=api.find(id),title=titles()[page],lines=statementLines(c),count=Math.ceil(lines.length/18)
 const files=[]
 showDialog(t('تحميل ومشاركة','Save & share'),`<div id="prepared" role="status">${t('جارٍ تجهيز الصور…','Preparing images…')}</div>`)
 const area=$('#prepared')
 try{
  await document.fonts.ready
  for(let i=0;i<count;i++){
   if(!area.isConnected)return
   const rows=lines.slice(i*18,i*18+18)
   const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d')
   canvas.width=1200;canvas.height=358+rows.length*80
   ctx.fillStyle='#fff';ctx.fillRect(0,0,1200,canvas.height)
   ctx.fillStyle='#112b4d';ctx.fillRect(0,0,1200,150)
   function line(label,value,y,color,size,bold=false){
    ctx.fillStyle=color;ctx.font=(bold?'700 ':'')+size+'px Arial,Madar,sans-serif'
    ctx.direction=en?'ltr':'rtl';ctx.textAlign=en?'left':'right'
    ctx.fillText(label,en?56:1144,y,785)
    ctx.textAlign=en?'right':'left';ctx.direction='ltr';ctx.fillText(value,en?1144:56,y,285)
   }
   line(title,'MADAR OS',65,'#ffffff',40,true)
   line(company()+' · '+demo(),`${i+1} / ${count}`,119,'#e9c875',28)
   line(rawName(c)+' · '+c.code,'EGP',220,'#102b4e',36,true)
   rows.forEach(([label,v],j)=>{
    ctx.fillStyle=j%2?'#ffffff':'#f2f5fa';ctx.fillRect(34,256+80*j,1132,80)
    line(label,v,308+j*80,'#132c4a',28)
   })
   line(demo(),api.today,canvas.height-38,'#566980',24)
   const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'))
   if(!blob)throw Error('image')
   files.push(new File([blob],`MADAR-${page}-${c.code}-${docId||api.today}-${i+1}.png`,{type:'image/png'}))
  }
  if(!area.isConnected)return
  images=files
  area.innerHTML=`<p>${name(c)} · ${title} · ${demo()}</p>`+files.map((_,i)=>btn('download:'+i,t('تحميل الصورة ','Download image ')+(i+1)+' / '+count,'download','wide')).join('')+
   (navigator.canShare?.({files})?btn('share',t('مشاركة الصور','Share images'),'share','primary wide'):`<small>${t('للمشاركة على هذا الجهاز، حمّل الصورة أولًا.','Download the image to share from this device.')}</small>`)
 }catch{if(area.isConnected)area.innerHTML=btn('prepare',t('تعذّر التجهيز، أعد المحاولة','Retry image preparation'))}
}
async function sendImage(n){
 if(!images.length)return
 if(n===undefined){
  try{await navigator.share({files:images})}catch(e){if(e.name!=='AbortError')toast(t('تعذرت المشاركة. حمّل الصورة.','Sharing unavailable. Download instead.'))}
  return
 }
 const el=document.createElement('a'),url=URL.createObjectURL(images[n])
 el.href=url;el.download=images[n].name;el.click();setTimeout(()=>URL.revokeObjectURL(url),30000)
}


function products(q=''){
 const c=api.find(id)
 return list(catalog.filter(p=>matchProduct(p,q)),p=>btn('add:'+p.id,`<span class="badge">${icon('box')}</span><span>${name(p)}<small>${t('المتاح','Available')} ${api.available(p)} · ${t('الكرتونة','Box')} ${fmt(api.price(p,c)*p.pack_size)}</small></span><b>${cash(api.price(p,c))}</b>${icon('plus')}`,'','record',api.available(p)?'':'disabled'))
}

const methods=()=>({cash:t('نقدي','Cash'),instapay:t('إنستاباي','InstaPay'),wallet:t('محفظة','Wallet'),bank:t('تحويل بنكي','Bank transfer')})
const methodAccount=k=>({bank:t('حساب الشركة البنكي','Company bank'),wallet:t('محفظة الشركة','Company wallet'),instapay:t('إنستاباي الشركة','Company InstaPay')})[k]
const paymentText=parts=>(parts||[]).map(p=>`<div class="partSummary"><span>${methods()[p.method]}${p.account?' · '+methodAccount(p.method):''}${p.reference?`<small>${esc(p.reference)}</small>`:''}</span><b>${cash(p.amount,true)}</b></div>`).join('')
function tenderFields(){
 const parts=draft.parts||[]
 const data=parts.length?parts:[{method:'cash',amount:draft.amount}]
 return `<div class="partsHead"><b>${t('وسائل التحصيل','Payment methods')}</b>${btn('addMethod',t('إضافة وسيلة','Split payment'),'plus','ghost text')}</div>`+data.map((p,i)=>`<div class="partEdit">
 <label>${t('الوسيلة','Method')}<select data-method="${i}">${Object.entries(methods()).map(([k,l])=>`<option value="${k}" ${p.method===k?'selected':''}>${l}</option>`).join('')}</select></label>
 ${data.length>1?`<label>${t('المبلغ','Amount')}<input data-part="${i}" inputmode="decimal" maxlength="13" dir="ltr" value="${esc(p.amount)}"></label>${ib('dropMethod:'+i,'x',t('حذف وسيلة','Remove method')+' '+(i+1),'ghost')}`:''}
 ${p.method!=='cash'?`<label class="spanAll">${t('الحساب أو المحفظة','Receiving account')}<select data-account="${i}"><option value="">${t('اختر حسابًا','Choose account')}</option><option value="company-${p.method}" ${p.account?'selected':''}>${methodAccount(p.method)}</option></select></label><label class="spanAll">${t('المرجع (اختياري)','Reference (optional)')}<input data-reference="${i}" maxlength="60" autocomplete="off" value="${esc(p.reference||'')}"></label>`:''}
 </div>`).join('')
}
function setAmount(value){
 draft.amount=value
 if(draft.parts?.length===1)draft.parts[0].amount=value
 if(value)draft.collect=true
 syncDraft()
}
function changeParts(action,n,value){
 if(!draft.parts?.length)draft.parts=[{method:'cash',amount:draft.amount}]
 const parts=draft.parts
 if(action==='addMethod')parts.push({method:'cash',amount:''})
 if(action==='dropMethod')parts.splice(n,1)
 if(action==='method')parts[n]={method:value,amount:parts[n].amount}
 if(action==='account')parts[n].account=value
 if(parts.length===1)parts[0].amount=draft.amount
 if(action!=='account'){
  $('#parts').innerHTML=tenderFields()
  const next=action==='addMethod'?parts.length-1:Math.min(n,parts.length-1)
  modal.querySelector(`[data-method="${next}"]`)?.focus()
 }
 syncDraft()
}
function collectionUI(sale){
 const collect=!sale||draft.collect||draft.amount
 return `<section class="panel summary"><h2>${sale?t('ملخص الفاتورة','Invoice summary'):name(api.find(id))}</h2>
 ${sale&&role==='owner'?`<details class="discountBox" ${draft.document_discount?'open':''}><summary>${t('خصم إضافي على الفاتورة','Additional invoice discount')}</summary>
 <label>${t('قيمة الخصم بالجنيه','Discount in EGP')}<input inputmode="decimal" dir="ltr" id="wholeDiscount" value="${esc(draft.discountText||'')}" maxlength="13" placeholder="0.00"></label></details>`:''}
 ${sale?sections('collect',[['no',t('بدون تحصيل الآن','Pay later')],['yes',payName()]],collect?'yes':'no',t('طريقة السداد','Payment choice')):''}
 <div id="paymentBody" ${collect?'':'hidden'}>
 <label>${sale?t('المدفوع الآن','Paid now'):t('مبلغ التحصيل','Payment amount')}
 <span class="field"><input id="amount" autocomplete="off" inputmode="decimal" maxlength="13" placeholder="0.00" dir="ltr" value="${esc(draft.amount)}"><small>${t('ج.م','EGP')}</small></span></label>
 <div class="row shortcuts">${sale?btn('exact',t('قيمة الفاتورة','Invoice total'),'','ghost text'):''}${btn('full',t('كامل المستحق','Full balance'),'','ghost text')}${btn('zero',t('مسح','Clear'),'','ghost text')}</div>
 <div id="parts">${tenderFields()}</div></div>
 <div id="quote">${quoteView()}</div></section>`
}
function totals(q){
 const sale=page==='sale'
 return (sale?summaryLine(t('الإجمالي قبل الخصم','Gross total'),q.gross)+summaryLine(t('الخصم','Discount'),q.gross-q.subtotal+q.discount)+summaryLine(t('صافي الفاتورة','Invoice net'),q.net):'')+
 summaryLine(t('الحساب السابق','Previous balance'),q.opening)+(sale?summaryLine(t('الإجمالي شامل الحساب السابق','Total including balance'),q.opening+q.net):'')+
 summaryLine(t('السداد','Payment'),q.receipt)+summaryLine(t('المتبقي على العميل','Remaining balance'),q.remaining,true)
}
const categories=()=>[t('العناية بالبشرة','Skin care'),t('العناية بالجسم','Body care'),t('العناية بالشعر','Hair care')]
const matchProduct=(p,q)=>norm([p.ar,p.en,p.sku].join(' ')).includes(norm(q))&&(group==='all'||p.category===+group)
function chooseGroup(){
 return sections('group',[['all',t('الكل','All')],...categories().map((x,i)=>[String(i),x])],group,t('التصنيف','Category'))
}
function showUnits(l){
 const pieces=l.qty*l.expected_pack_size
 return `${t('المباع','Sold')} ${pieces} · ${t('الصرف مع البونص','Issued incl. free')} ${pieces+Math.max(0,l.bonus_qty)} ${t('قطعة','pcs')}`
}


function quoteView(){
 const q=api.quote(id,page,draft)
 if(q.error){q.remaining=NaN;if(!["amount","method","split"].includes(q.error))q.net=NaN}
 const errors={document:t('راجع خصم الفاتورة. يجب أن يكون أقل من إجمالي الأصناف.','Check invoice discount. It must be below the subtotal.'),method:t('اختر الحساب الخاص بكل وسيلة غير نقدية.','Select an account for each non-cash payment.'),split:t('كل مبلغ يجب أن يكون موجبًا ومجموع الوسائل يساوي السداد.','Use positive amounts that add up to the payment.'),terms:t('الخصم يجب أن يكون أقل من سعر القطعة.','Discount must be below the unit price.'),empty:t('أضف صنفًا للمتابعة','Add an item to continue'),stock:t('راجع الكمية والرصيد المتاح','Check quantities and stock'),amount:t('أدخل مبلغًا موجبًا في حدود المستحق، بمنزلتين عشريتين كحد أقصى.','Enter a positive amount up to the balance with up to two decimals.')}
 return `${totals(q)}<div role="alert" id="error">${checkPrices(id)?t('راجع تغيّر الأسعار أعلى الفاتورة.','Review changed prices above.'):errors[q.error]||''}</div>${btn('review',t('مراجعة وتأكيد','Review & confirm')+icon('arrow'),'','primary wide',q.error?'disabled':'')}`
}
function editor(c){
 const sale=page==='sale'
 return (sale?priceNotice(c):'')+heading(titles()[page],`${name(c)} · ${c.code} · ${t('الرصيد','Balance')} ${cash(due(c))}${sale?' · '+(tierNames()[c.price_tier]):''}`)+`<div class="editor ${sale?'saleEditor':'payment'}">
 ${sale?`<div class="composer ${draft.lines.length?'haslines':''}">${catalogPane(c)}${draft.lines.length?`<section class="panel cart">${rowTitle(t('أصناف الفاتورة','Invoice items'),'catalog',t('إضافة صنف','Add item'))}
 ${draft.lines.map(l=>{
 const p=catalog[l.product],k=p.id
 return `<div class="line"><div class="row"><strong>${name(p)}</strong>${ib('remove:'+k,'x',t('حذف ','Remove ')+name(p),'ghost')}</div>
 <small>${fmt(l.expected_unit_price)} ${t('ج.م','EGP')} / ${t('قطعة','piece')} · ${t('المتاح','Available')} ${api.available(p)} · ${t('الكرتونة','Box')} ${fmt(l.expected_unit_price*p.pack_size)}</small><small class="issued" id="issued${k}">${showUnits(l)}</small>
 <div class="controls"><div class="step">${ib('dec:'+k,'minus',t('تقليل','Decrease'),'ghost')}<input inputmode="numeric" data-qty="${k}" value="${l.qty||''}" aria-label="${t('الكمية','Quantity')} ${name(p)}">${ib('inc:'+k,'plus',t('زيادة','Increase'),'ghost')}</div>
 <select data-unit="${k}" aria-label="${t('الوحدة','Unit')} ${name(p)}"><option value="piece">${t('قطعة','Piece')}</option><option value="carton" ${l.allocated_discount?`<small>${t('حصة خصم الفاتورة','Invoice discount share')} ${fmt(l.allocated_discount)}</small>`:''}${l.unit==='carton'?'selected':''}>${t('كرتونة','Box')} (${p.pack_size})</option></select>
 <b id="subtotal${k}">${cash(lineCost(l))}</b></div>
 ${role==='owner'?`<details ${l.bonus_qty||l.discount_per_unit?'open':''}><summary>${t('خصم أو بونص','Discount or free units')}</summary><div class="terms">
 <label>${t('خصم القطعة (ج.م)','Discount / piece (EGP)')}<input inputmode="decimal" data-discount="${k}" value="${l.discount_per_unit>0?l.discount_per_unit/100:''}" placeholder="0.00"></label>
 <label>${t('قطع بونص','Free pieces')}<input inputmode="numeric" data-bonus="${k}" value="${l.bonus_qty>0?l.bonus_qty:''}" placeholder="0"></label></div></details>`:''}</div>`}).join('')}
 </section>`:''}</div>`:''}
 ${collectionUI(sale)}</div>${sale&&draft.lines.length?dock():''}`
}
function invoice(c){
 const a=api.account(c.id),e=a.entries.find(x=>x.id===docId),day=luxeInvoiceDay(e.posted_at),d=madarDailyAccount(a,day)
 return heading(titles().invoice+' <bdi>#'+e.id+'</bdi>',name(c),documentTools()+btn('ledger:'+id,ledgerName(),'doc')+btn('pay:'+id,payName(),'coin','',due(c)?'':'disabled'))+
 `<section class="panel sheet invoice"><div class="row stamp"><div><h2>${company()}</h2><small>${demo()} · ${date(day,true)}</small></div><div class="brand">${logo}</div></div>
 <div class="row billTo"><div><small>${t('فاتورة إلى','Bill to')}</small><b>${name(c)}</b></div><div><small>${t('رقم الفاتورة','Invoice number')}</small><bdi>#${e.id}</bdi></div></div>
 <table><thead><tr>${[t('الصنف','Item'),t('القطع','Pcs'),t('سعر القطعة','Unit price'),t('الإجمالي','Total')].map(x=>`<th>${x}</th>`).join('')}</tr></thead>
 <tbody>${e.lines.map(l=>`<tr><td>${name(catalog[l.product])}${l.discount_per_unit?`<small>${t('خصم القطعة','Discount per piece')} ${fmt(l.discount_per_unit)}</small>`:''}${l.bonus_qty?`<small>${t('بونص','Free')} ${l.bonus_qty}</small>`:''}${l.allocated_discount?`<small>${t('حصة خصم الفاتورة','Invoice discount share')} ${fmt(l.allocated_discount)}</small>`:''}${l.unit==='carton'?`<small>${l.qty} × ${l.expected_pack_size}</small>`:''}</td><td>${l.qty*l.expected_pack_size}</td><td>${fmt(l.expected_unit_price-l.discount_per_unit,true)}</td><td>${fmt(netLine(l),true)}</td></tr>`).join('')}</tbody></table>
 ${e.document_discount?summaryLine(t('خصم الفاتورة','Invoice discount'),e.document_discount):''}
 ${summaryLine(t('قيمة الفاتورة','Invoice total'),e.debit,true)}
 <h2>${t('حساب العميل يوم الفاتورة','Account on invoice day')}</h2>
 ${d?summaryLine(t('رصيد أول اليوم','Opening balance'),d.opening)+summaryLine(t('فواتير اليوم شاملة هذه الفاتورة','Day sales including this invoice'),d.invoices)+summaryLine(t('المحصّل اليوم','Collected that day'),d.receipts)+summaryLine(t('المتبقي بنهاية اليوم','Day balance'),d.closing,true):t('تعذّر مطابقة الرصيد','Balance unavailable')}
 ${summaryLine(t('الرصيد الحالي','Current balance'),a.balance)}
 ${d?.receipts?`<div class="dayPayments"><h2>${t('تحصيلات يوم الفاتورة','Payments on invoice day')}</h2>
 ${a.entries.filter(x=>x.kind==='receipt'&&luxeInvoiceDay(x.posted_at)===day).map(x=>paymentText(x.parts)||`<div class="partSummary">#${x.id}<b>${cash(x.credit)}</b></div>`).join('')}</div>`:''}</section>`
}
const notices=()=>events().slice(0,5),unread=()=>notices().filter(e=>e.id>api.seen()).length
function other(){
 if(page==='stock')return heading(titles().stock,t('المتاح بالقطعة','Available pieces'))+`<section class="panel">${catalog.map(p=>`<div class="record">${icon('box')}<span>${name(p)}</span><b>${api.available(p)}</b></div>`).join('')}</section>`
 if(page==='alerts')return heading(alerts(),'',btn('read',t('تحديد الكل كمقروء','Mark all read'),'check','',unread()?'':'disabled'))+`<section class="panel">${notices().map(e=>`<div class="${e.id>api.seen()?'new':''}">${recent([e])}</div>`).join('')}</section>`
 return heading(settings(),company())+`<section class="panel summary preferences"><h2>${t('المظهر الشخصي','Personal appearance')}</h2>
 <div class="themes">${unityTokens.palettes.map(p=>btn('theme:'+p.id,`<i style="background:${p.brand}"></i>${p.label}${(pref[org]||companies[org][2])===p.id?icon('check'):''}`,'','',`aria-pressed="${(pref[org]||companies[org][2])===p.id}"`)).join('')}</div>
 ${btn('theme:',t('استعادة هوية الشركة','Restore company default'),'','ghost text')}
 <div class="row">${btn('dark',pref.dark?t('الوضع الفاتح','Light mode'):t('الوضع الداكن','Dark mode'),pref.dark?'sun':'moon')}${btn('lang',t('English','العربية'))}</div>
 ${btn('custom',t('تخصيص الاختصارات','Edit shortcuts'),'star','wide')}${btn('columns',t('عرض العملاء','Customer view'),'users','wide')}
 <div class="row mobileAccount">${btn('choose',t('تبديل مساحة العمل','Switch workspace'),'city')}${btn('logout',t('خروج','Sign out'),'exit','ghost')}</div></section>`
}

let task=null,sub=false,opener=null
function markOrigin(){
 const source=opener||root.querySelector(':focus')
 const daily=modal.querySelector('.dailySwitch [aria-pressed=true]')?.dataset.a.split(':')[1]
 return {origin:page,daily,dailyScroll:daily?modal.scrollTop:0,dailyKey:daily?modal.querySelector(':focus')?.dataset.a:null,gridScroll:$('.gridlist')?.scrollLeft||0,scroll:scrollY,focus:source?.dataset.a,context:source?.closest('article')?'article':source?.closest('header')?'header':'',index:[...root.querySelectorAll('button')].indexOf(source)}
}
function restoreList(){
 const s=task
 task=null;sub=false;opener=null
 modal.close();modal.replaceChildren()
 page=s.origin;wideTask=false
 render()
 if($('.gridlist'))$('.gridlist').scrollLeft=s.gridScroll
 scrollTo(0,s.scroll)
 const candidate=root.querySelectorAll('button')[s.index]
 const matching=candidate&&candidate.dataset.a===s.focus?candidate:s.focus&&root.querySelector(`${s.context} [data-a="${s.focus}"]`)
 const target=matching?.offsetWidth&&!matching.disabled?matching:root.querySelector('#query,h1')
 target?.focus({preventScroll:true})
 if(s.daily){
  opener=target
  todayList(s.daily)
  modal.scrollTop=s.dailyScroll
  if(s.dailyKey)modal.querySelector(`[data-a="${s.dailyKey}"]`)?.focus({preventScroll:true})
 }
}
function closeDialog(){
 if(clientEditor){
  const {search,mode}=clientEditor
  clientEditor=null
  if(search!==undefined){
   lookup(mode);$('#dialogQuery').value=search
   $('#results').innerHTML=results(search,mode);return
  }
 }
 if(sub){
  const {scroll,key}=sub
  sub=false;render()
  modal.scrollTop=scroll
  const matches=[...modal.querySelectorAll(`[data-a="${key}"]`)]
  matches.findLast(el=>el.offsetWidth)?.focus({preventScroll:true})
 }else if(task)restoreList()
 else{
  modal.close();modal.replaceChildren()
  opener?.focus({preventScroll:true});opener=null
 }
}
modal.addEventListener('cancel',e=>{e.preventDefault();closeDialog()})
function render(focus=false){
 theme()
 if(task){
  const c=api.find(id),scroll=focus?0:sub?sub.scroll:modal.scrollTop
  sub=false
  const body=page==='profile'?profile(c):page==='ledger'?ledger(c):page==='invoice'?invoice(c):editor(c)
  modal.className='work task-'+page+(wideTask&&page==='profile'?' spread':'')
  modal.innerHTML=`<div class="taskbar">${page==='profile'?icon('users'):backClient(c)}
   <span id="dialogTitle">${page==='profile'?titles().profile:titles()[page]}</span>
   <span class="hint">${demo()}</span>${page==='profile'?ib('expand',wideTask?'shrink':'expand',wideTask?t('استعادة الحجم','Restore size'):t('ملء الشاشة','Full screen'),'ghost'):''}${ib('dismiss','x',t('إغلاق والعودة','Close and return'),'ghost')}</div>
   <div class="workBody">${body}</div><div class="taskNotice" role="status"></div>`
  if(!modal.open)modal.showModal()
  modal.scrollTop=scroll
  if(focus)modal.querySelector('h1').focus({preventScroll:true})
  return
 }
 root.innerHTML=['login','choose'].includes(page)?welcome():shell(
 page==='home'?overview():page==='clients'?directory():page==='activity'?activity():other())
 if(focus){scrollTo(0,0);$('h1')?.focus({preventScroll:true})}
}
function go(dest,customer=0,ref=0,push=true){
 clientEditor=null
 if(!api&&!['login','choose'].includes(dest))return
 if(dest==='sale'&&!api.canSell||dest==='stock'&&role!=='owner')return
 if(['profile','ledger','sale','pay','invoice'].includes(dest)){
  if(!api.find(customer))return
  if(dest==='invoice'&&!events().some(e=>e.id===ref&&e.kind==='invoice'&&e.customer===customer))return
  if(!task){if(page==='clients')focusCustomer=customer;task=markOrigin();from=until='';section='overview';originLedger=false}
  originLedger=dest==='invoice'&&page==='ledger'
  if(dest==='sale')group='all'
  page=dest;id=customer;docId=ref
  if(['sale','pay'].includes(page))draft=api.draft(id,page)
  render(true);return
 }
 task=null;sub=false;opener=null
 if(modal.open)modal.close()
 modal.replaceChildren()
 if(dest==='login'||dest==='choose'){auth++;role='';api=null;feed='all';period=7;chartMode=0}
 focusCustomer=null;scopeRep='*';scopeArea='';wideTask=false
 page=dest;id=customer;docId=ref;query='';offset=0;filter='all';sort=false;from=until=''
 if(push)history.pushState({page,id,docId,auth},'')
 render(true)
}
window.onpopstate=e=>{
 if(modal.open){
  history.pushState({page:task?.origin||page,id:0,docId:0,auth},'')
  return closeDialog()
 }
 const s=e.state
 if(s&&s.auth===auth)go(s.page,s.id,s.docId,false)
 else go(api?'choose':'login',0,0,false)
}

function results(q,mode){
 const choices=[...navItems(),...(api.canSell?[['pick:sale',saleName(),'plus']]:[]),['pick:pay',payName(),'coin']]
 const cmds=mode?'':choices.filter(x=>norm(x[1]).includes(norm(q))).map(([a,l,k])=>btn(a,l,k,'record')).join('')
 const clients=api.customers.filter(c=>matches(c,q)&&!(mode==='pay'&&!due(c))).map(c=>rowClient(c,mode||'profile')).join('')
 const docs=!mode&&q?recentOrNone(events().filter(e=>['invoice','receipt'].includes(e.kind)&&(String(e.id).includes(norm(q).replace('#',''))||matches(api.find(e.customer),q))).slice(0,5)):''
 return (cmds+docs+clients)||list([],()=>{})
}
const recentOrNone=rows=>rows.length?recent(rows):''
function lookup(mode=''){
 showDialog(mode?t('اختر العميل','Choose customer'):t('بحث عام','Search'),searchField(mode?t('الاسم أو الهاتف أو الكود','Name, phone or code'):t('عميل، فاتورة، أمر','Customer, invoice, command'),'','dialogQuery')+`<div id="results" data-mode="${mode}">${results('',mode)}</div>${mode==='sale'?newClient('sale'):''}`)
}
function syncDraft(){
 try{
  api.draft(id,page,draft)
  for(const l of draft.lines){const el=$('#issued'+l.product);if(el)el.textContent=showUnits(l)}
  $('#quote').innerHTML=quoteView()
  if(page==='sale'&&$('.dock'))$('.dock').outerHTML=dock()
 }
 catch{$('#quote').innerHTML=btn('retry',t('تعذّر حفظ المسودة. أعد المحاولة','Draft save failed. Retry'))}
}
function review(){
 const q=api.quote(id,page,draft)
 if(q.error)return
 showDialog(page==='sale'?t('مراجعة الفاتورة','Review invoice'):t('مراجعة التحصيل','Review payment'),`<p>${name(api.find(id))} · ${demo()}</p>${draft.lines.map(l=>summaryLine(`${name(catalog[l.product])} × ${l.qty*l.expected_pack_size}${l.bonus_qty?" + "+l.bonus_qty+t(" بونص"," free"):""}`,lineCost(l))).join('')}${totals(q)}${paymentText(q.parts)}
 ${btn('close',page==='sale'?t('تعديل الأصناف','Edit items'):t('تعديل التحصيل','Edit payment'),'back','ghost text wide')}
 <div id="failure" role="alert"></div>${btn('confirm',page==='sale'?t('تأكيد البيع والتسليم','Confirm sale and delivery'):t('تأكيد التحصيل','Confirm collection'),'check','primary wide')}`)
 confirmAction=()=>{
  try{
   const ref=api.post(id,page,draft,q.rev)
   go(ref?'invoice':'ledger',id,ref)
   toast(t('تم الحفظ في المحاكاة','Saved in simulation'))
  }catch{$('#failure').textContent=cairoDate.format(new Date())!==api.today?t('بدأ يوم جديد. أعد فتح مساحة العمل لاستكمال المسودة.','New day. Reopen workspace to resume the draft.'):t('لم يتم الحفظ. راجع المبالغ وأعد المحاولة.','Could not save. Review amounts and retry.')}
 }
}
function handle(key,b){
 const [a,v]=key.split(':'),n=Number(v)
 if(a==='close'||a==='dismiss')return closeDialog()


 if(a==='expand'&&page==='profile'){
  wideTask=!wideTask;render();modal.querySelector('[data-a=expand]').focus({preventScroll:true});return
 }
 if(a==='peek'){
  if(!useSplit())return go('profile',n)
  const left=$('.gridlist').scrollLeft
  focusCustomer=n;render();$('.gridlist').scrollLeft=left
  root.querySelector('[data-a="peek:'+n+'"]').focus({preventScroll:true});return
 }
 if(['setView','moveUp','moveDown'].includes(a))return adjustView(a,b)
 if(a==='newClient')return openClientEditor(null,v)
 if(a==='editClient'&&api.canManage){
  if(!task)go('profile',n)
  return openClientEditor(api.find(n))
 }
 if(a==='saveClient')return submitClient()
 if(a==='existing'&&clientEditor){const dest=clientEditor.dest;clientEditor=null;return go(dest,n)}
 if(a==='viewClients'){
  if(page!=='clients')go('clients')
  filter=v;offset=0;render()
  root.querySelector(`[data-a="${key}"]`)?.focus({preventScroll:true});return
 }
 if(a==='track')return openTracker(n)
 if(a==='interval')return chooseInterval(v)
 if(a==='contact'&&api.canManage){
  if(!task)go('profile',n)
  return startContact(api.find(id))
 }
 if(a==='channel'&&api.canManage){
  schedule('follow')
  chooseInterval('3')
  $('#followNote').value=v==='call'?t('محاولة اتصال','Attempted call'):t('محاولة تواصل عبر واتساب','WhatsApp contact attempt')
  $('#followNote').focus();$('#followNote').select();return
 }
 if(a==='refreshPrices'&&page==='sale'){
  for(const line of draft.lines)line.expected_unit_price=api.price(catalog[line.product],api.find(id))
  render(true);syncDraft();return
 }


 if(a==='section'){
  section=v;render(true)
  modal.querySelector(`[data-a="section:${v}"]`).focus({preventScroll:true});return
 }
 if(a==='follow'||a==='complete'||a==='later')return schedule(a,n)
 if(a==='saveFollow')return saveFollow(n,b.dataset.op)
 if(a==='prepare'&&['ledger','invoice'].includes(page))return prepareImages()
 if(a==='download')return sendImage(n)
 if(a==='share')return sendImage()
 if(a==='collect'){
  const on=v==='yes'
  draft.collect=on
  if(!on){draft.amount='';draft.parts=[]}
  render();syncDraft()
  if(on)$('#amount').focus()
  else modal.querySelector('[data-a="collect:no"]').focus({preventScroll:true})
  return
 }
 if(a==='group'){
  group=v
  const search=$('#dialogQuery')||$('#sku')
  const target=$('#dialogQuery')?$('#results'):$('#quickItems')
  target.innerHTML=$('#dialogQuery')?products(search.value):quickItems(api.find(id),search.value)
  for(const el of modal.querySelectorAll('[data-a^="group:"]'))el.setAttribute('aria-pressed',String(el===b))
  return
 }
 if(a==='addMethod'||a==='dropMethod')return changeParts(a,n)
 if(a==='statementBack')return go('ledger',id)

 if(a==='tools')return customerTools(api.find(n))
 if(['custom','up','down','pin','unpin','defaults','savepins','columns','savecols','resetcols','bookmark','savefilter','forget','apply','resetfilter'].includes(a))return adjust(a,n)
 if(a==='lang'||a==='dark'||a==='theme'){
  if(a==='lang')pref.en=en=!en
  else if(a==='dark')pref.dark=!pref.dark
  else pref[org]=v
  localStorage.setItem('unity.visual.pref',JSON.stringify(pref));render();return
 }
 if(a==='show'){
  const el=$('#pass');el.type=el.type==='text'?'password':'text'
  b.textContent=el.type==='text'?t('إخفاء','Hide'):t('إظهار','Show');return
 }
 if(a==='login'){
  if(madarArabicAmount($('#pass').value)!=='2406'){$('#error').textContent=t('استخدم رمز التجربة 2406','Use demo code 2406');return}
  return go('choose')
 }
 if(a==='logout')return go('login')
 if(a==='role'){
  try{api=samplePort(org,v);role=v;auth++;go('home')}
  catch{toast(t('اسمح بالتخزين المحلي ثم أعد المحاولة','Enable local storage and retry'))}
  return
 }
 if(a==='choose')return go('choose')
 if(a==='menu'){
  if(matchMedia('(max-width:980px)').matches)showDialog(company(),`<nav class="drawer">${nav(true)}${btn('choose',t('تبديل الدور','Switch role'),'city','navitem')}${btn('logout',t('خروج','Sign out'),'exit','navitem')}</nav>`)
  else{compact=!compact;render()}
  return
 }
 if(a==='quick')return quickMenu()
 if(a==='search'||a==='pick')return lookup(v)
 if(a==='today'&&['invoice','receipt'].includes(v)){
  const switching=modal.open
  todayList(v)
  if(switching)modal.querySelector('.dailySwitch [aria-pressed=true]').focus({preventScroll:true})
  return
 }
 if(a==='receipt'){
  const receipt=events().find(e=>e.id===n&&e.kind==='receipt')
  if(!receipt||!api.find(receipt.customer))return
  from=until=''
  go('ledger',receipt.customer,receipt.id)
  const line=modal.querySelector('tr[aria-current=true]')
  if(line){
   line.focus({preventScroll:true})
   line.scrollIntoView({block:'center',behavior:'instant'})
  }
  return
 }
 if(a==='invoice'){const e=events().find(x=>x.id===n);return go(a,e.customer,n)}
 if(a==='debt'){go('clients');filter='debt';sort=true;return render()}
 if(Object.hasOwn(titles(),a))return go(a,n||0)
 if(a==='checkout'){
  const bad=api.quote(id,page,draft).error
  const el=checkPrices(id)?$('.priceNotice'):bad?$('#error'):$('#amount')
  el.scrollIntoView({block:'center'})
  if(el.id==='amount')el.focus({preventScroll:true})
  else el.querySelector('[data-a=refreshPrices]')?.focus({preventScroll:true})
  return
 }
 if(a==='catalog'){group='all';return showDialog(t('اختيار الأصناف','Select products'),searchField(t('ابحث عن صنف','Find product'),'','dialogQuery')+chooseGroup()+`<div id="results" data-mode="catalog">${products()}</div>`)}
 if(['add','inc','dec','remove'].includes(a)){
  const p=catalog[n],l=draft.lines.find(x=>x.product===n)
  if(a==='remove')draft.lines=draft.lines.filter(x=>x!==l)
  else if(l)l.qty=Math.min(99999,Math.max(1,l.qty+(a==='dec'?-1:1)))
  else draft.lines.push({product:n,qty:1,unit:'piece',expected_unit_price:api.price(p,api.find(id)),expected_pack_size:1,bonus_qty:0,discount_per_unit:0})
  render();syncDraft()
  const input=$(`[data-qty="${n}"]`)
  if(input&&a==='add'){input.focus({preventScroll:true});input.select();if(input.getBoundingClientRect().bottom>innerHeight-145||input.getBoundingClientRect().top<0)input.scrollIntoView({block:'center'})}
  else $(`[data-a="${key}"]`)?.focus({preventScroll:true})
  return
 }
 if(['exact','full','zero'].includes(a)){
  const q=api.quote(id,page,draft)
  draft.amount=a==='zero'?'':((q.net+(a==='full'?q.opening:0))/100).toFixed(2)
  $('#amount').value=draft.amount;return setAmount(draft.amount)
 }
 if(a==='retry')return syncDraft()
 if(a==='review')return review()
 if(a==='confirm'&&modal.open)return confirmAction()
 if(a==='print')return window.print()
 if(a==='day'){
  const values=nums(v,events().filter(e=>luxeInvoiceDay(e.posted_at)===v))
  return showDialog(date(v,true),[t('المبيعات','Sales'),t('التحصيلات','Collections'),t('الرصيد','Balance')].map((l,i)=>summaryLine(l,values[i])).join('')+recent(events().filter(e=>luxeInvoiceDay(e.posted_at)===v)))
 }
 if(a==='clear'){from=until='';return render(true)}
 if(a==='read')api.mark()
 if(a==='visit'){api.visit(id);closeDialog();toast(t('اكتملت الزيارة','Visit complete'));return}
 if(a==='feed'){
  feed=v
  $('.feed').outerHTML=activityPanel()
  $('.feed [aria-pressed=true]').focus({preventScroll:true})
  return
 }
 if(a==='period')period=n
 if(a==='chart')chartMode=n
 if(a==='sort'){sort=page==='clients'&&sort===true?'asc':!sort;offset=0}
 if(a==='type'){filter=v;offset=0}
 if(a==='prev'||a==='next'){offset+=a==='next'?n:-n;scrollTo(0,0)}
 render();root.querySelector(`[data-a="${key}"]`)?.focus({preventScroll:true})
}
document.addEventListener('click',e=>{const b=e.target.closest('button[data-a]');if(b){if(root.contains(b))opener=b;handle(b.dataset.a,b)}})
document.addEventListener('submit',e=>{
 if(e.target.id==='clientForm'){e.preventDefault();submitClient()}
})
document.addEventListener('input',e=>{
 const x=e.target
 if(x.closest('#clientForm')){
  if(x.hasAttribute('aria-invalid')){
   $('#clientError').replaceChildren()
   x.removeAttribute('aria-invalid')
   if(x.id==='client-phone')x.setAttribute('aria-describedby','phoneHint')
   else x.removeAttribute('aria-describedby')
  }
  return
 }
 if(x.id==='followDate')for(const b of modal.querySelectorAll('.intervals button'))b.setAttribute('aria-pressed','false')
 if(x.id==='wholeDiscount'){
  const raw=madarArabicAmount(x.value.trim())
  draft.discountText=raw
  draft.document_discount=!raw?0:/^\d{1,10}(\.\d{1,2})?$/.test(raw)?Math.round(+raw*100):-1
  syncDraft();return
 }
 if(x.dataset.part!==undefined){draft.parts[+x.dataset.part].amount=madarArabicAmount(x.value.trim());syncDraft();return}
 if(x.dataset.reference!==undefined){draft.parts[+x.dataset.reference].reference=x.value;syncDraft();return}
 if(x.id==='sku')$('#quickItems').innerHTML=quickItems(api.find(id),x.value)
 if(x.id==='query'||x.id==='dialogQuery'){
  if(modal.open){const r=$('#results');r.innerHTML=r.dataset.mode==='catalog'?products(x.value):results(x.value,r.dataset.mode)}
  else{query=x.value;offset=0;const pos=x.selectionStart;render();$('#query').focus();$('#query').setSelectionRange(pos,pos)}
 }
 if(x.id==='amount')setAmount(madarArabicAmount(x.value.trim()))
 if(x.dataset.discount || x.dataset.bonus){
  const l=draft.lines.find(y=>y.product===+(x.dataset.discount||x.dataset.bonus))
  const val=madarArabicAmount(x.value.trim())||'0'
  if(x.dataset.discount)l.discount_per_unit=/^\d{1,7}(\.\d{1,2})?$/.test(val)?Math.round(+val*100):-1
  else l.bonus_qty=/^\d{1,5}$/.test(val)?+val:-1
  $('#subtotal'+l.product).innerHTML=l.discount_per_unit<0?'—':cash(lineCost(l));syncDraft()
 }
 if(x.dataset.qty){
  const l=draft.lines.find(y=>y.product===+x.dataset.qty),s=madarArabicAmount(x.value)
  l.qty=/^\d{1,5}$/.test(s)?+s:0
  $('#subtotal'+l.product).innerHTML=cash(lineCost(l));syncDraft()
 }
})
document.addEventListener('change',e=>{
 const x=e.target
 if(x.dataset.method!==undefined)return changeParts('method',+x.dataset.method,x.value)
 if(x.dataset.account!==undefined)return changeParts('account',+x.dataset.account,x.value)
 if(x.id==='org'){org=+x.value;theme();return}
 if(x.id==='byRep'){scopeRep=x.value;offset=0}
 else if(x.id==='byArea'){scopeArea=x.value;offset=0}
 else if(x.id==='filter'){filter=x.value;offset=0}
 else if(x.id==='from')from=x.value
 else if(x.id==='until')until=x.value
 else if(x.dataset.unit){
  const l=draft.lines.find(y=>y.product===+x.dataset.unit)
  l.unit=x.value;l.expected_pack_size=l.unit==='piece'?1:catalog[l.product].pack_size
  render();syncDraft();return
 }else return
 render()
 if(x.id)document.getElementById(x.id)?.focus({preventScroll:true})
})
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&e.target.closest('#clientForm')&&e.target.tagName==='INPUT'&&!e.isComposing){
  e.preventDefault();submitClient();return
 }
 if(e.key==='Enter'&&e.target.id==='sku')$('#quickItems button:not(:disabled)')?.click()
 if(e.key==='Enter'&&e.target.matches?.('[data-qty]')){
  if($('#paymentBody').hidden)modal.querySelector('[data-a="collect:yes"]').focus()
  else $('#amount').focus()
 }
 if(e.key==='Enter'&&e.target.id==='amount')$('#quote [data-a="review"]')?.click()
 if(e.key==='Enter'&&e.target.id==='pass')handle('login')
 if(e.key==='Enter'&&e.target.id==='savedName')handle('savefilter')
 if(e.key==='Enter'&&['query','dialogQuery'].includes(e.target.id))$(modal.open?'#results button':'article .customerName,article .record')?.click()
 if(api&&(e.ctrlKey||e.metaKey)&&e.code==='KeyK'){e.preventDefault();if(!modal.open){opener=document.activeElement;lookup()}}
 if(modal.open&&['ArrowUp','ArrowDown'].includes(e.key)){
  const pool=[...modal.querySelectorAll('#dialogQuery,#results button:not(:disabled)')]
  if(pool.length){e.preventDefault();pool[(pool.indexOf(e.target)+(e.key==='ArrowUp'?-1:1)+pool.length)%pool.length].focus()}
 }
})
for(const event of ['offline','online'])window.addEventListener(event,()=>{if($('#offline'))$('#offline').hidden=navigator.onLine})
render()

