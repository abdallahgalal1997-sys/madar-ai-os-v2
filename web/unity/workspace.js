
'use strict'
const $=s=>document.querySelector(s), root=$('#workspace'), modal=$('dialog')
const paths={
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
const name=x=>en?x.en:x.ar, area=c=>c.area[+en], company=()=>companies[org][+en]
const fmt=(n,full=false)=>Number.isSafeInteger(n)?(n/100).toLocaleString('en-US',{minimumFractionDigits:full||n%100?2:0,maximumFractionDigits:2}):'—'
const cash=(n,full=false)=>`<bdi dir="ltr">${fmt(n,full)}</bdi> <small>${t('ج.م','EGP')}</small>`
const date=(d,long=false)=>new Intl.DateTimeFormat(en?'en-GB':'ar-EG-u-nu-latn',{day:'numeric',month:long?'long':'short',...(long?{year:'numeric',weekday:'long'}:{}),timeZone:'Africa/Cairo'}).format(new Date(d))
const roles=()=>({owner:t('مالك الشركة','Business owner'),rep:t('مندوب المبيعات','Sales rep'),accountant:t('المحاسب','Accountant')})
const dirName=()=>t('العملاء','Customers'),saleName=()=>t('فاتورة جديدة','New invoice'),payName=()=>t('تسجيل تحصيل','Collect payment'),ledgerName=()=>t('كشف الحساب','Statement'),settings=()=>t('الإعدادات','Settings'),alerts=()=>t('الإشعارات','Notifications')
const home=()=>role==='rep'?t('يومي','My day'):role==='accountant'?t('الحسابات','Accounts'):t('نظرة عامة','Overview')
const titles=()=>({home:home(),clients:dirName(),settings:settings(),alerts:alerts(),invoice:t('فاتورة بيع','Sales invoice'),sale:saleName(),pay:payName(),ledger:ledgerName(),profile:t('ملف العميل','Customer profile'),activity:t('سجل الحركات','Transactions'),stock:t('المخزون','Stock')})
const avatar=c=>`<span aria-hidden="true" class="avatar hue${c.id%5}">${name(c).split(' ').at(-1)[0]}</span>`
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
function welcome(){
 const login=page==='login'
 const orbits=Array.from({length:12},(_,i)=>`<ellipse cx="400" cy="380" rx="${180+i*39}" ry="${66+i*17}" transform="rotate(-24 400 380)" stroke="${i===4?'#f4c66a':'#a8c8e5'}" stroke-opacity="${i===4?1:.12+i*.012}" stroke-width="${i===4?2:1}"/>`).join('')
 return `<div class="welcome"><section class="sky"><div class="brand">${logo}</div><h2>${t('كل أعمالك.<br>كل قراراتك.<br><span>في مدار واحد.</span>','Your business.<br>Your decisions.<br><span>One orbit.</span>')}</h2>
 <svg aria-hidden="true" viewBox="0 0 800 700" fill="none">${orbits}<g fill="#f8cf80"><circle cx="93" cy="517" r="8"/><circle cx="707" cy="243" r="7"/></g><circle cx="400" cy="380" r="13" fill="#f8cf80"/><circle cx="400" cy="380" r="24" stroke="#f8cf80" opacity=".45"/></svg></section>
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
function nav(){
 return navItems().map(([a,l,k])=>btn(a,`<span>${l}</span>${a==='alerts'&&unread()?`<i>${unread()}</i>`:''}`,k,'navitem',`aria-label="${l}" title="${l}" ${page===a?'aria-current="page"':''}`)).join('')
}
const actions=()=>`${api.canSell?btn('pick:sale',saleName(),'plus','primary'):''}${btn('pick:pay',payName(),'coin')}`
function shell(content){
 return `<div class="shell ${compact?'mini':''}"><aside><div class="brand">${logo}</div>
 ${btn('choose',`<span>${company()}<small>${roles()[role]}</small></span>${icon('down')}`,'city','org',`aria-label="${t('تبديل مساحة العمل','Switch workspace')}"`)}
 <nav>${nav()}</nav><div class="foot">${btn('logout',`<span>${t('تسجيل الخروج','Sign out')}</span>`,'exit','navitem',`aria-label="${t('تسجيل الخروج','Sign out')}"`)}</div></aside>
 <div class="body"><header>${ib('menu','menu',t('القائمة','Menu'),'ghost')}${btn('search',`<span>${t('ابحث عن عميل أو فاتورة أو أمر','Find a customer, invoice or command')}</span><kbd dir="ltr">Ctrl K</kbd>`,'search','global',`aria-label="${t('بحث عام','Search')}"`)}
 <div class="spacer"></div><span class="sample">${demo()}</span>${ib('alerts','bell',alerts(),'ghost '+(unread()?'dot':''))}${btn('choose',`<span class="avatar">${t('ع','A')}</span><span>${t('عمر عادل','Omar Adel')}</span>${icon('down')}`,'','user ghost',`aria-label="${t('مساحة العمل','Workspace')}"`)}</header>
 <div id="offline" role="status" ${navigator.onLine?'hidden':''}>${t('غير متصل · المحاكاة محلية ولا تتم مزامنتها','Offline · Local simulation, no sync')}</div>
 <article>${content}</article></div>
 <nav class="bottom">${[...navItems().slice(0,2),['quick',t('إجراء','Quick actions'),'plus'],navItems()[2],navItems().at(-1)].map(([a,l,k])=>btn(a,a==='activity'?t('الحركات','Activity'):l,k,'ghost',`aria-label="${l}" ${page===a?'aria-current="page"':''}`)).join('')}</nav></div>`
}
function heading(title,sub='',tools=''){
 return `<div class="heading"><div><h1 tabindex="-1">${title}</h1>${sub?`<div class="sub">${sub}</div>`:''}</div><div class="actions">${tools}</div></div>`
}
function showDialog(title,body){
 modal.innerHTML=`<div class="row"><h2 id="dialogTitle">${title}</h2>${ib('close','x',t('إغلاق','Close'),'ghost')}</div>${body}`
 if(!modal.open)modal.showModal()
 modal.querySelector('input')?.focus()
}
function toast(msg){
 clearTimeout(timer);$('#notice').textContent=msg;timer=setTimeout(()=>$('#notice').textContent='',3200)
}

const due=c=>api.account(c.id).balance
const list=(arr,fn)=>arr.length?arr.map(fn).join(''):`<p class="empty">${t('لا توجد نتائج','No results')}</p>`
const rowClient=(c,a='profile')=>btn(a+':'+c.id,`${person(c)}<b>${cash(due(c))}</b>${icon('next')}`,'','record')
const rowTitle=(label,a='',more=t('عرض الكل','View all'))=>`<div class="row cap"><h2>${label}</h2>${a?btn(a,more+icon('next'),'','ghost text'):''}</div>`
const evName=e=>({invoice:t('فاتورة بيع','Invoice'),receipt:t('تحصيل','Payment'),opening_balance:t('رصيد افتتاحي','Opening')})[e.kind]
const events=()=>api.events().filter(e=>e.kind!=='opening_balance').reverse()
function recent(rows){
 return list(rows,e=>btn(e.kind==='invoice'?'invoice:'+e.id:'ledger:'+e.customer,`<span class="badge ${e.credit?'green':''}">${icon(e.credit?'coin':'doc')}</span><span><strong>${name(api.find(e.customer))}</strong><small>${evName(e)} · <bdi>#${e.id}</bdi></small></span><span class="when">${date(e.posted_at)}</span><b class="${e.credit?'good':''}">${cash(e.credit||e.debit,true)}</b>${icon('next')}`,'','record transaction'))
}
const nums=(d,rows)=>[total(rows,e=>e.debit),total(rows,e=>e.credit),total(api.customers,c=>balanceOf(api.account(c.id).entries.filter(e=>luxeInvoiceDay(e.posted_at)<=d)))]
function chart(){
 const rows=events(),days=Array.from({length:period},(_,i)=>dateAt(api.today,i-period+1))
 const values=days.map(d=>nums(d,rows.filter(e=>luxeInvoiceDay(e.posted_at)===d)))
 const labels=[t('المبيعات','Sales'),t('التحصيلات','Collections'),t('رصيد العملاء','Receivables')]
 const sums=[total(values,v=>v[0]),total(values,v=>v[1]),values.at(-1)[2]]
 const max=Math.ceil(Math.max(...values.map(v=>v[chartMode]))/400000)*400000||400000
 const y=n=>176-n/max*154, step=540/(period-1)
 const pts=values.map((v,i)=>[i*step,y(v[chartMode])])
 let path='M'+pts[0].join(' ')
 for(let i=1;i<period;i++){let [x1,y1]=pts[i-1],[x2,y2]=pts[i];path+=` C${x1+step*.4} ${y1} ${x2-step*.4} ${y2} ${x2} ${y2}`}
 return `<section class="panel chart">${rowTitle(t('الأداء المالي','Financial performance'))}<div class="range">${[7,14].map(n=>btn('period:'+n,`${n} ${t(n===7?'أيام':'يومًا','days')}`,'','ghost',`aria-pressed="${n===period}"`)).join('')}</div>
 <div class="metrics">${labels.map((l,i)=>btn('chart:'+i,`<span>${l}</span><strong>${cash(sums[i])}</strong>`,'','ghost',`aria-pressed="${chartMode===i}"`)).join('')}</div>
 <div class="plot" dir="ltr"><div class="axis">${[4,3,2,1,0].map(i=>`<span>${fmt(max*i/4)}</span>`).join('')}</div>
 <div class="graph"><svg aria-hidden="true" viewBox="0 0 540 190" preserveAspectRatio="none"><defs><linearGradient id="tone" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".22"/><stop offset="1" stop-color="currentColor" stop-opacity=".01"/></linearGradient></defs>
 ${[0,1,2,3,4].map(i=>`<path d="M0 ${y(max*i/4)}h540" stroke="var(--line)" stroke-dasharray="4 4"/>`).join('')}
 <path d="${path} V176 H0 Z" fill="url(#tone)"/><path d="${path}" stroke="currentColor" stroke-width="3" vector-effect="non-scaling-stroke" fill="none"/></svg>
 ${days.map((d,i)=>`<button class="point" data-a="day:${d}" style="left:${100*i/(period-1)}%;top:${pts[i][1]/1.9}%" aria-label="${date(d)} ${labels[chartMode]} ${fmt(values[i][chartMode])}"><span dir="auto">${date(d)} · ${fmt(values[i][chartMode])}</span></button>`).join('')}
 <div class="dates">${days.map((d,i)=>period===7||i%2===0||i===13?`<span>${d.slice(8)}</span>`:'').join('')}</div></div></div>
 <small class="caption">${t("ج.م","EGP")} · ${date(days[0])} – ${date(api.today)} · ${t('اختر نقطة لعرض تفاصيل اليوم','Select a point for the daily breakdown')}</small></section>`
}
function overview(){
 const data=events(),ranked=[...api.customers].sort((a,b)=>due(b)-due(a))
 const visited=api.customers.filter(c=>api.visited(c.id)).length
 const title=heading(home(),date(api.today,true),actions())
 if(role==='rep')return title+`<section class="route panel"><div class="row"><h2>${t('خطة الزيارات','Visit plan')}</h2><b dir="ltr">${visited} / ${api.customers.length}</b></div><progress value="${visited}" max="${api.customers.length}"></progress>
 ${api.customers.map((c,i)=>btn('profile:'+c.id,`<span class="stop ${api.visited(c.id)?'done':''}">${api.visited(c.id)?icon('check'):i+1}</span>${person(c)}<b>${cash(due(c))}</b>${icon('next')}`,'','record')).join('')}</section>
 <section class="panel">${rowTitle(t('آخر الحركات','Recent activity'),'activity')}${recent(data.slice(0,4))}</section>`
 return title+`<div class="overview">${chart()}<section class="panel priority">${rowTitle(t('أعلى المديونيات','Top receivables'),'debt')}${ranked.slice(0,5).map(c=>rowClient(c)).join('')}</section></div>
 <section class="panel">${rowTitle(t('آخر الحركات','Recent activity'),'activity')}${recent(data.slice(0,5))}</section>`
}
const norm=s=>madarArabicAmount(s).toLowerCase().replace(/[أإآ]/g,'ا').replace(/[َ-ْ]/g,'').trim()
const matches=(c,q)=>norm([c.ar,c.en,c.code,...c.area].join(' ')).includes(norm(q))
const searchField=(placeholder,value='')=>`<label class="field">${icon('search')}<input type="search" id="query" autocomplete="off" aria-label="${placeholder}" placeholder="${placeholder}" value="${esc(value)}"></label>`
function directory(){
 const rows=api.customers.filter(c=>matches(c,query)&&(filter==='all'||(filter==='debt'?due(c)>0:!due(c))))
 if(sort)rows.sort((a,b)=>due(b)-due(a))
 return heading(dirName(),`${rows.length} ${t('حساب','accounts')}`,actions())+`<section class="panel"><div class="filters">${searchField(t('الاسم أو الكود أو المنطقة','Name, code or district'),query)}
 <select id="filter" aria-label="${t('الرصيد','Balance')}">${[['all',t('كل الأرصدة','All balances')],['debt',t('عليهم مستحقات','Outstanding')],['clear',t('مسدّد بالكامل','Settled')]].map(([v,l])=>`<option value="${v}" ${v===filter?'selected':''}>${l}</option>`).join('')}</select>
 ${btn('sort',sort?t('الأعلى مديونية','Highest due'):t('حسب الكود','By code'),'down')}</div>
 ${list(rows.slice(offset,offset+8),c=>rowClient(c))}${pager(rows,8)}</section>`
}
function pager(rows,n){
 return rows.length<=n?'':`<div class="row cap">${btn('prev:'+n,t('السابق','Previous'),'back','ghost',!offset?'disabled':'')}<bdi>${offset+1}–${Math.min(rows.length,offset+n)} / ${rows.length}</bdi>${btn('next:'+n,t('التالي','Next')+icon('next'),'','ghost',offset+n>=rows.length?'disabled':'')}</div>`
}
function activity(){
 const rows=events().filter(e=>matches(api.find(e.customer),query)||String(e.id).includes(norm(query))).filter(e=>filter==='all'||filter===e.kind)
 return heading(titles().activity,`${rows.length} ${t('حركة','entries')}`,actions())+`<section class="panel"><div class="filters">${searchField(t('العميل أو رقم الحركة','Customer or reference'),query)}${['all','invoice','receipt'].map((x,i)=>btn('type:'+x,[t('الكل','All'),t('الفواتير','Invoices'),t('التحصيلات','Collections')][i],'','ghost',`aria-pressed="${filter===x}"`)).join('')}</div>${recent(rows.slice(offset,offset+10))}${pager(rows,10)}</section>`
}
const backClient=c=>btn('profile:'+c.id,name(c),'back','ghost text crumb')
function profile(c){
 const rows=api.account(id).entries
 return btn('clients',dirName(),'back','ghost text crumb')+heading(name(c),`${area(c)} · ${c.code}`,`${api.canSell?btn('sale:'+id,saleName(),'plus','primary'):''}${btn('pay:'+id,payName(),'coin','',due(c)?'':'disabled')}`)+`<div class="split"><section class="panel summary"><span>${t('الرصيد المستحق','Outstanding')}</span><strong class="big">${cash(due(c),true)}</strong>
 ${btn('ledger:'+id,ledgerName(),'doc','wide')}${role==='rep'?btn('visit',api.visited(id)?t('تمت الزيارة','Visited'):t('إنهاء الزيارة','Complete visit'),'check','wide',api.visited(id)?'disabled':''):''}
 ${api.canSell&&api.draft(id,'sale').lines.length?btn('sale:'+id,t('استكمال المسودة','Resume draft'),'clock','wide'):''}</section>
 <section class="panel">${rowTitle(t('آخر الحركات','Recent activity'))}${recent(rows.filter(e=>e.kind!=='opening_balance').reverse().slice(0,8))}</section></div>`
}
function summaryLine(label,n,strong=false){
 return `<div class="row ${strong?'total':''}"><span>${label}</span><b>${cash(n,true)}</b></div>`
}
function ledger(c){
 const a=api.account(id)
 let balance=balanceOf(a.entries.filter(e=>from&&luxeInvoiceDay(e.posted_at)<from))
 const opening=balance
 const rows=a.entries.filter(e=>(!from||luxeInvoiceDay(e.posted_at)>=from)&&(!until||luxeInvoiceDay(e.posted_at)<=until))
 return backClient(c)+heading(ledgerName(),name(c),btn('print',t('طباعة','Print'),'print','primary'))+
 `<section class="panel sheet"><div class="filters dateset">${[['from',t('من','From'),from],['until',t('إلى','To'),until]].map(([k,l,v])=>`<label>${l}<input type="date" id="${k}" value="${v}"></label>`).join('')}${btn('clear',t('كل الفترات','All dates'))}</div>
 ${from&&until&&from>until?`<p role="alert">${t('راجع ترتيب التواريخ','Check date order')}</p>`:
 `${summaryLine(t('رصيد أول المدة','Opening balance'),opening)}
 <table><thead><tr>${[t('الحركة','Entry'),t('مدين','Debit'),t('دائن','Credit'),t('الرصيد','Balance')].map(s=>`<th>${s}</th>`).join('')}</tr></thead><tbody>${rows.map(e=>{
 balance+=e.debit-e.credit
 return `<tr><td>${e.kind==='invoice'?btn('invoice:'+e.id,evName(e)+' #'+e.id,'','ghost text'):evName(e)+' #'+e.id}<small>${date(e.posted_at)}</small></td><td>${e.debit?fmt(e.debit):'—'}</td><td>${e.credit?fmt(e.credit):'—'}</td><td><b>${fmt(balance)}</b></td></tr>`}).join('')}</tbody></table>
 ${rows.length?'':list([],()=>{})}${summaryLine(t('رصيد آخر المدة','Closing balance'),balance,true)}${summaryLine(t('الرصيد الحالي','Current balance'),a.balance)}`}</section>`
}


function products(q=''){
 const c=api.find(id)
 return list(catalog.filter(p=>norm(p.ar+' '+p.en).includes(norm(q))),p=>btn('add:'+p.id,`<span class="badge">${icon('box')}</span><span>${name(p)}<small>${t('المتاح','Available')} ${api.available(p)}</small></span><b>${cash(api.price(p,c))}</b>${icon('plus')}`,'','record',api.available(p)?'':'disabled'))
}
function totals(q){
 return summaryLine(t('الرصيد السابق','Prior balance'),q.opening)+(q.net?summaryLine(t('صافي الفاتورة','Invoice net'),q.net):'')+summaryLine(t('التحصيل','Payment'),q.receipt)+summaryLine(t('الرصيد بعد العملية','New balance'),q.remaining,true)
}
function quoteView(){
 const q=api.quote(id,page,draft)
 if(q.error){q.remaining=NaN;if(q.error!=="amount")q.net=NaN}
 const errors={terms:t('الخصم يجب أن يكون أقل من سعر القطعة.','Discount must be below the unit price.'),empty:t('أضف صنفًا للمتابعة','Add an item to continue'),stock:t('راجع الكمية والرصيد المتاح','Check quantities and stock'),amount:t('أدخل مبلغًا موجبًا في حدود المستحق، بمنزلتين عشريتين كحد أقصى.','Enter a positive amount up to the balance with up to two decimals.')}
 return `${totals(q)}<div role="alert" id="error">${errors[q.error]||''}</div>${btn('review',t('مراجعة وتأكيد','Review & confirm')+icon('arrow'),'','primary wide',q.error?'disabled':'')}`
}
function editor(c){
 const sale=page==='sale'
 return backClient(c)+heading(titles()[page],`${name(c)} · ${c.code} · ${t('الرصيد','Balance')} ${cash(due(c))}${sale?' · '+(c.price_tier==='wholesale'?t('سعر الجملة','Wholesale'):t('السعر الأساسي','Standard price')):''}`)+`<div class="editor ${sale?'':'payment'}">
 ${sale?`<section class="panel cart">${rowTitle(t('أصناف الفاتورة','Invoice items'),'catalog',t('إضافة صنف','Add item'))}
 ${draft.lines.length?draft.lines.map(l=>{
 const p=catalog[l.product],k=p.id
 return `<div class="line"><div class="row"><strong>${name(p)}</strong>${ib('remove:'+k,'x',t('حذف ','Remove ')+name(p),'ghost')}</div>
 <small>${fmt(l.expected_unit_price)} ${t('ج.م','EGP')} / ${t('قطعة','piece')} · ${t('المتاح','Available')} ${api.available(p)}</small>
 <div class="controls"><div class="step">${ib('dec:'+k,'minus',t('تقليل','Decrease'),'ghost')}<input inputmode="numeric" data-qty="${k}" value="${l.qty||''}" aria-label="${t('الكمية','Quantity')} ${name(p)}">${ib('inc:'+k,'plus',t('زيادة','Increase'),'ghost')}</div>
 <select data-unit="${k}" aria-label="${t('الوحدة','Unit')} ${name(p)}"><option value="piece">${t('قطعة','Piece')}</option><option value="carton" ${l.unit==='carton'?'selected':''}>${t('كرتونة','Box')} (${p.pack_size})</option></select>
 <b id="subtotal${k}">${cash(lineCost(l))}</b></div>
 ${role==='owner'?`<details ${l.bonus_qty||l.discount_per_unit?'open':''}><summary>${t('خصم أو بونص','Discount or free units')}</summary><div class="terms">
 <label>${t('خصم القطعة (ج.م)','Discount / piece (EGP)')}<input inputmode="decimal" data-discount="${k}" value="${l.discount_per_unit>0?l.discount_per_unit/100:''}" placeholder="0.00"></label>
 <label>${t('قطع بونص','Free pieces')}<input inputmode="numeric" data-bonus="${k}" value="${l.bonus_qty>0?l.bonus_qty:''}" placeholder="0"></label></div></details>`:''}</div>`}).join(''):btn('catalog',t('اختيار الأصناف','Select products'),'plus','addline')}
 </section>`:''}
 <section class="panel summary"><h2>${sale?t('ملخص الفاتورة','Summary'):name(c)}</h2>
 <label>${sale?t('تحصيل مع الفاتورة (اختياري)','Payment with invoice (optional)'):t('مبلغ التحصيل','Payment amount')}
 <span class="field"><input id="amount" autocomplete="off" inputmode="decimal" maxlength="13" placeholder="0.00" dir="ltr" value="${esc(draft.amount)}"><small>${t('ج.م','EGP')}</small></span></label>
 <div class="row shortcuts">${sale?btn('exact',t('قيمة الفاتورة','Invoice total'),'','ghost text'):''}${btn('full',t('كامل المستحق','Full balance'),'','ghost text')}${btn('zero',t('مسح','Clear'),'','ghost text')}</div>
 <div id="quote">${quoteView()}</div></section></div>`
}
function invoice(c){
 const a=api.account(c.id),e=a.entries.find(x=>x.id===docId),day=luxeInvoiceDay(e.posted_at),d=madarDailyAccount(a,day)
 return backClient(c)+heading(titles().invoice+' <bdi>#'+e.id+'</bdi>',name(c),btn('print',t('طباعة','Print'),'print','primary')+btn('ledger:'+id,ledgerName(),'doc')+btn('pay:'+id,payName(),'coin','',due(c)?'':'disabled'))+
 `<section class="panel sheet invoice"><div class="row stamp"><div><h2>${company()}</h2><small>${demo()} · ${date(day,true)}</small></div><b dir="ltr">MADAR OS</b></div>
 <table><thead><tr>${[t('الصنف','Item'),t('القطع','Pcs'),t('سعر القطعة','Unit price'),t('الإجمالي','Total')].map(x=>`<th>${x}</th>`).join('')}</tr></thead>
 <tbody>${e.lines.map(l=>`<tr><td>${name(catalog[l.product])}${l.discount_per_unit?`<small>${t('خصم القطعة','Discount per piece')} ${fmt(l.discount_per_unit)}</small>`:''}${l.bonus_qty?`<small>${t('بونص','Free')} ${l.bonus_qty}</small>`:''}${l.unit==='carton'?`<small>${l.qty} × ${l.expected_pack_size}</small>`:''}</td><td>${l.qty*l.expected_pack_size}</td><td>${fmt(l.expected_unit_price-l.discount_per_unit,true)}</td><td>${fmt(lineCost(l),true)}</td></tr>`).join('')}</tbody></table>
 ${summaryLine(t('قيمة الفاتورة','Invoice total'),e.debit,true)}
 <h2>${t('حساب العميل يوم الفاتورة','Account on invoice day')}</h2>
 ${d?summaryLine(t('رصيد أول اليوم','Opening balance'),d.opening)+summaryLine(t('فواتير اليوم شاملة هذه الفاتورة','Day sales including this invoice'),d.invoices)+summaryLine(t('المحصّل اليوم','Collected that day'),d.receipts)+summaryLine(t('المتبقي بنهاية اليوم','Day balance'),d.closing,true):t('تعذّر مطابقة الرصيد','Balance unavailable')}
 ${summaryLine(t('الرصيد الحالي','Current balance'),a.balance)}</section>`
}
const notices=()=>events().slice(0,5),unread=()=>notices().filter(e=>e.id>api.seen()).length
function other(){
 if(page==='stock')return heading(titles().stock,t('المتاح بالقطعة','Available pieces'))+`<section class="panel">${catalog.map(p=>`<div class="record">${icon('box')}<span>${name(p)}</span><b>${api.available(p)}</b></div>`).join('')}</section>`
 if(page==='alerts')return heading(alerts(),'',btn('read',t('تحديد الكل كمقروء','Mark all read'),'check','',unread()?'':'disabled'))+`<section class="panel">${notices().map(e=>`<div class="${e.id>api.seen()?'new':''}">${recent([e])}</div>`).join('')}</section>`
 return heading(settings(),company())+`<section class="panel summary preferences"><h2>${t('المظهر الشخصي','Personal appearance')}</h2>
 <div class="themes">${unityTokens.palettes.map(p=>btn('theme:'+p.id,`<i style="background:${p.brand}"></i>${p.label}${(pref[org]||companies[org][2])===p.id?icon('check'):''}`,'','',`aria-pressed="${(pref[org]||companies[org][2])===p.id}"`)).join('')}</div>
 ${btn('theme:',t('استعادة هوية الشركة','Restore company default'),'','ghost text')}
 <div class="row">${btn('dark',pref.dark?t('الوضع الفاتح','Light mode'):t('الوضع الداكن','Dark mode'),pref.dark?'sun':'moon')}${btn('lang',t('English','العربية'))}</div>
 <div class="row">${btn('choose',t('تبديل مساحة العمل','Switch workspace'),'city')}${btn('logout',t('خروج','Sign out'),'exit','ghost')}</div></section>`
}
function render(focus=false){
 theme()
 const c=api?.find(id)
 root.innerHTML=['login','choose'].includes(page)?welcome():shell(
 page==='home'?overview():page==='clients'?directory():page==='profile'?profile(c):page==='ledger'?ledger(c):page==='invoice'?invoice(c):['sale','pay'].includes(page)?editor(c):page==='activity'?activity():other())
 if(focus){scrollTo(0,0);$('h1')?.focus({preventScroll:true})}
}
function go(dest,customer=0,ref=0,push=true){
 if(modal.open)modal.close()
 modal.replaceChildren()
 if(!api&&!['login','choose'].includes(dest))return
 if(dest==='sale'&&!api.canSell||dest==='stock'&&role!=='owner')return
 if(['profile','ledger','sale','pay','invoice'].includes(dest)&&!api.find(customer))return
 if(dest==='invoice'&&!events().some(e=>e.id===ref&&e.kind==='invoice'&&e.customer===customer))return
 if(dest==='login'||dest==='choose'){auth++;role='';api=null}
 page=dest;id=customer;docId=ref;query='';offset=0;filter='all';sort=false;from=until=''
 if(['sale','pay'].includes(page))draft=api.draft(id,page)
 if(push)history.pushState({page,id,docId,auth},'')
 render(true)
}
window.onpopstate=e=>{
 const s=e.state
 if(s&&s.auth===auth)go(s.page,s.id,s.docId,false)
 else go(api?'choose':'login',0,0,false)
}
function results(q,mode){
 const choices=[...navItems(),...(api.canSell?[['pick:sale',saleName(),'plus']]:[]),['pick:pay',payName(),'coin']]
 const cmds=mode?'':choices.filter(x=>norm(x[1]).includes(norm(q))).map(([a,l,k])=>btn(a,l,k,'record')).join('')
 const clients=api.customers.filter(c=>matches(c,q)&&!(mode==='pay'&&!due(c))).map(c=>rowClient(c,mode||'profile')).join('')
 const docs=!mode&&q?recentOrNone(events().filter(e=>e.kind==='invoice'&&(String(e.id).includes(norm(q).replace('#',''))||matches(api.find(e.customer),q))).slice(0,5)):''
 return (cmds+docs+clients)||list([],()=>{})
}
const recentOrNone=rows=>rows.length?recent(rows):''
function lookup(mode=''){
 showDialog(mode?t('اختر العميل','Choose customer'):t('بحث عام','Search'),searchField(mode?t('اسم العميل أو الكود','Customer or code'):t('عميل، فاتورة، أمر','Customer, invoice, command'))+`<div id="results" data-mode="${mode}">${results('',mode)}</div>`)
}
function syncDraft(){
 try{api.draft(id,page,draft);$('#quote').innerHTML=quoteView()}
 catch{$('#quote').innerHTML=btn('retry',t('تعذّر حفظ المسودة. أعد المحاولة','Draft save failed. Retry'))}
}
function review(){
 const q=api.quote(id,page,draft)
 if(q.error)return
 showDialog(t('مراجعة العملية','Review transaction'),`<p>${name(api.find(id))} · ${demo()}</p>${draft.lines.map(l=>summaryLine(`${name(catalog[l.product])} × ${l.qty*l.expected_pack_size}${l.bonus_qty?" + "+l.bonus_qty+t(" بونص"," free"):""}`,lineCost(l))).join('')}${totals(q)}
 <div id="failure" role="alert"></div>${btn('confirm',t('تأكيد المحاكاة','Confirm simulation'),'check','primary wide')}`)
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
 if(a==='close'){modal.close();modal.replaceChildren();return}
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
  if(matchMedia('(max-width:980px)').matches)showDialog(company(),`<nav class="drawer">${nav()}${btn('choose',t('تبديل الدور','Switch role'),'city','navitem')}${btn('logout',t('خروج','Sign out'),'exit','navitem')}</nav>`)
  else{compact=!compact;render()}
  return
 }
 if(a==='quick')return showDialog(t('إجراءات سريعة','Quick actions'),`<div class="choices">${actions()}${btn('search',t('بحث عام','Search'),'search')}</div>`)
 if(a==='search'||a==='pick')return lookup(v)
 if(a==='invoice'){const e=events().find(x=>x.id===n);return go(a,e.customer,n)}
 if(a==='debt'){go('clients');filter='debt';sort=true;return render()}
 if(Object.hasOwn(titles(),a))return go(a,n||0)
 if(a==='catalog')return showDialog(t('اختيار الأصناف','Select products'),searchField(t('ابحث عن صنف','Find product'))+`<div id="results" data-mode="catalog">${products()}</div>`)
 if(['add','inc','dec','remove'].includes(a)){
  const p=catalog[n],l=draft.lines.find(x=>x.product===n)
  if(a==='remove')draft.lines=draft.lines.filter(x=>x!==l)
  else if(l)l.qty=Math.min(99999,Math.max(1,l.qty+(a==='dec'?-1:1)))
  else draft.lines.push({product:n,qty:1,unit:'piece',expected_unit_price:api.price(p,api.find(id)),expected_pack_size:1,bonus_qty:0,discount_per_unit:0})
  modal.close();render();syncDraft()
  $(`[data-qty="${n}"]`)?.focus();return
 }
 if(['exact','full','zero'].includes(a)){
  const q=api.quote(id,page,draft)
  draft.amount=a==='zero'?'':((q.net+(a==='full'?q.opening:0))/100).toFixed(2)
  $('#amount').value=draft.amount;return syncDraft()
 }
 if(a==='retry')return syncDraft()
 if(a==='review')return review()
 if(a==='confirm'&&modal.open)return confirmAction()
 if(a==='print')return window.print()
 if(a==='day'){
  const values=nums(v,events().filter(e=>luxeInvoiceDay(e.posted_at)===v))
  return showDialog(date(v,true),[t('المبيعات','Sales'),t('التحصيلات','Collections'),t('الرصيد','Balance')].map((l,i)=>summaryLine(l,values[i])).join('')+recent(events().filter(e=>luxeInvoiceDay(e.posted_at)===v)))
 }
 if(a==='clear')from=until=''
 if(a==='read')api.mark()
 if(a==='visit')api.visit(id)
 if(a==='period')period=n
 if(a==='chart')chartMode=n
 if(a==='sort'){sort=!sort;offset=0}
 if(a==='type'){filter=v;offset=0}
 if(a==='prev'||a==='next'){offset+=a==='next'?n:-n;scrollTo(0,0)}
 render();root.querySelector(`[data-a="${key}"]`)?.focus({preventScroll:true})
}
document.addEventListener('click',e=>{const b=e.target.closest('button[data-a]');if(b)handle(b.dataset.a,b)})
document.addEventListener('input',e=>{
 const x=e.target
 if(x.id==='query'){
  if(modal.open){const r=$('#results');r.innerHTML=r.dataset.mode==='catalog'?products(x.value):results(x.value,r.dataset.mode)}
  else{query=x.value;offset=0;const pos=x.selectionStart;render();$('#query').focus();$('#query').setSelectionRange(pos,pos)}
 }
 if(x.id==='amount'){draft.amount=madarArabicAmount(x.value.trim());syncDraft()}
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
 if(x.id==='org'){org=+x.value;theme();return}
 if(x.id==='filter'){filter=x.value;offset=0}
 else if(x.id==='from')from=x.value
 else if(x.id==='until')until=x.value
 else if(x.dataset.unit){
  const l=draft.lines.find(y=>y.product===+x.dataset.unit)
  l.unit=x.value;l.expected_pack_size=l.unit==='piece'?1:catalog[l.product].pack_size
  render();syncDraft();return
 }else return
 render()
})
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&e.target.id==='pass')handle('login')
 if(e.key==='Enter'&&e.target.id==='query')$(modal.open?'#results button':'article .record')?.click()
 if(api&&(e.ctrlKey||e.metaKey)&&e.code==='KeyK'){e.preventDefault();if(!modal.open)lookup()}
 if(modal.open&&['ArrowUp','ArrowDown'].includes(e.key)){
  const pool=[...modal.querySelectorAll('#query,#results button:not(:disabled)')]
  if(pool.length){e.preventDefault();pool[(pool.indexOf(e.target)+(e.key==='ArrowUp'?-1:1)+pool.length)%pool.length].focus()}
 }
})
for(const event of ['offline','online'])window.addEventListener(event,()=>{if($('#offline'))$('#offline').hidden=navigator.onLine})
render()

