
// Synthetic port. Money in integer piastres, product prices selected by customer tier.
const companies=[['أفق للتوزيع','Horizon Distribution','royal'],['ندى للتجارة','Nada Trading','emerald']]
const catalog=[
 ['غسول الوجه اليومي','Daily face wash',18500,12],['كريم ترطيب ١٠٠ مل','Moisturizer 100 ml',24500,6],
 ['سيروم فيتامين سي','Vitamin C serum',32000,6],['واقي شمس SPF 50','Sunscreen SPF 50',39000,6],
 ['شامبو للعناية بالشعر','Care shampoo',16500,12],['بلسم مغذٍّ','Nourishing conditioner',14500,12],
 ['صابون زيت الزيتون','Olive soap',6500,24],['ماء ميسيلار','Micellar water',21000,6]
].map(([ar,en,price,pack_size],id)=>({id,ar,en,price,pack_size,category:[0,0,0,1,2,2,1,0][id],sku:'P-'+(101+id),retail_price:price+500,wholesale_price:price-1000,active:true}))
const dateAt=(day,offset=0)=>new Date(Date.parse(day+'T12:00:00Z')+86400000*offset).toISOString().slice(0,10)
const total=(arr,fn)=>arr.reduce((s,x)=>s+fn(x),0)
const lineCost=l=>l.qty*l.expected_pack_size*(l.expected_unit_price-l.discount_per_unit)
const balanceOf=entries=>total(entries,e=>e.debit-e.credit)
function samplePort(org,role){
 if(!companies[org]||!['owner','rep','accountant'].includes(role))throw Error('scope')
 const today=cairoDate.format(new Date())
 const key='madar.visual.v6.'+org
 const names=[
 ['صيدلية الياسمين','Jasmine Pharmacy','سموحة','Smouha'],['مجموعة الشروق','Sunrise Group','سيدي جابر','Sidi Gaber'],
 ['صيدلية الندى','Dew Pharmacy','ميامي','Miami'],['مركز لافندر','Lavender Center','جليم','Gleem'],
 ['صيدليات الصفوة','Elite Pharmacies','لوران','Louran'],['دار العناية','Care House','رشدي','Roushdy'],
 ['صيدلية الكوثر','Spring Pharmacy','العجمي','Agami'],['مخازن النيل','Nile Stores','العصافرة','Asafra'],
 ['صيدلية الريحان','Basil Pharmacy','سان ستيفانو','San Stefano'],['مركز روز','Rose Center','كفر عبده','Kafr Abdo'],
 ['المجموعة المصرية لمستحضرات العناية والتجميل','Egyptian Personal Care & Cosmetics Group','محطة الرمل','Raml Station'],['صيدلية البستان','Garden Pharmacy','الشاطبي','Shatby']]
 const defaults=names.map((x,id)=>({id,code:`C-${org+1}${String(id+1).padStart(3,'0')}`,ar:x[0],en:x[1],area:x.slice(2),phone:'000'+String(org+1)+String(1000100+id),
  rep:id<6?'0':'1',revision:0,agent:id<6?['مروان علي','Marwan Ali']:['ريم أحمد','Reem Ahmed'],
  address:['شارع التوزيع، مبنى '+(id+1),'Distribution St, building '+(id+1)],
  source:id%2?['ترشيح عميل','Referral']:['زيارة ميدانية','Field visit'],
  notes:id%2?['التسليم صباحًا','Morning delivery']:['التواصل قبل التسليم','Call before delivery'],
  lastContact:dateAt(today,-id-1),price_tier:id%3===1?'wholesale':'standard'}))
 const find=id=>customers.find(c=>c.id===id)
 const price=(p,c)=>p[c.price_tier+'_price']||p.price
 const seed=()=>{
  const entries=[]
  let n=2010
  const add=(customer,kind,day,value,lines=[])=>entries.push({customer,kind,lines,id:++n,posted_at:day+'T09:00:00Z',debit:kind==='receipt'?0:value,credit:kind==='receipt'?value:0})
  for(let i=0;i<11;i++)add(i,'opening_balance',dateAt(today,-32),(i+1)*31000+org*25000)
  for(let i=0;i<14;i++){
   const day=dateAt(today,i-13)
   for(let j=0;j<3;j++){
    const c=(i*3+j*5+org)%10, p=catalog[(i+j*3)%8]
    const l={product:p.id,expected_unit_price:c%3===1?p.wholesale_price:p.price,qty:[9,15,8,17,12,18,13,15,19,12,21,16,23,19][i]+org*2+j,unit:'piece',expected_pack_size:1,bonus_qty:0,discount_per_unit:0}
    add(c,'invoice',day,lineCost(l),[l])
    add(c,'receipt',day,Math.floor(lineCost(l)*[.42,.77,.69,.5,.8,.58,.74][(i+j)%7]/100)*100)
   }
  }
  return {entries,seq:n,read:{},visits:{},drafts:{}}
 }
 let state=JSON.parse(sessionStorage.getItem(key)||'null')||seed()
 function save(next){
  sessionStorage.setItem(key,JSON.stringify(next))
  state=next
 }
 save(state)

 const agents=[['مروان علي','Marwan Ali'],['ريم أحمد','Reem Ahmed']]
 const all=[...defaults,...(state.customers||[]).slice(defaults.length)].map((c,i)=>state.customers?.[i]||c)
 const customers=all.filter(c=>role!=='rep'||c.rep==='0')
 const canManage=role==='owner'
 function saveCustomer(id,input){
  if(!canManage)throw Error('scope')
  const existing=id===null?null:find(id)
  if(id!==null&&(!existing||input.revision!==existing.revision))throw Error('revision')
  const clean=(k,max)=>String(input[k]??'').trim().slice(0,max)
  const phone=madarArabicAmount(clean('phone',40)).replace(/[\s-]/g,'')
  if(phone&&!/^000\d{8}$/.test(phone))throw Error('phone')
  if(phone&&all.some(x=>x.phone===phone&&x.id!==id))throw Error('duplicate')
  const label=clean('name',100)
  if(!label)throw Error('name')
  const {rep,price_tier}=input
  if(!['0','1',''].includes(rep)||!['standard','retail','wholesale'].includes(price_tier))throw Error('selection')
  const key=id??all.length
  const pair=(field,max)=>{
   const value=clean(field,max),before=existing?.[field]
   return before?.includes(value)?before:[value,value]
  }
  const record={...existing,id:key,revision:existing?existing.revision+1:0,
   ...(!existing||![existing.ar,existing.en].includes(label)?{ar:label,en:label}:{}),
   code:existing?.code||`C-${org+1}${String(key+1).padStart(3,'0')}`,business:pair('business',100),
   phone,rep,agent:rep===''?['بدون تعيين','Unassigned']:agents[+rep],price_tier,
   area:pair('area',80),source:pair('source',80),address:pair('address',250),notes:pair('notes',250),
   lastContact:existing?.lastContact||'',created:existing?existing.created:today}
  const next=all.slice()
  next[key]=record
  save({...state,customers:next})
  all[key]=record;customers[key]=record
  return record
 }


 const events=()=>state.entries.filter(e=>find(e.customer))
 function account(id){
  if(!find(id))throw Error('scope')
  const entries=events().filter(e=>e.customer===id)
  return {entries,balance:balanceOf(entries)}
 }
 const available=p=>2500-total(state.entries,e=>total(e.lines,l=>l.product===p.id?l.qty*l.expected_pack_size+l.bonus_qty:0))
 const draftKey=(id,mode)=>`${role}/${id}/${mode}`
 function draft(id,mode,value){
  if(!find(id))throw Error('scope')
  const k=draftKey(id,mode)
  if(value!==undefined)save({...state,drafts:{...state.drafts,[k]:value}})
  return structuredClone(state.drafts[k]||{lines:[],amount:''})
 }
 const moneyValue=s=>/^\d{1,10}(\.\d{1,2})?$/.test(s)?Math.round(Number(s)*100):NaN

 // The split is metadata of one simulated receipt. Never post one ledger entry per method.
 function payment(d,receipt){
  if(!receipt)return {parts:[]}
  const parts=(d.parts?.length?d.parts:[{method:'cash',amount:d.amount}]).map(p=>({...p,amount:moneyValue(p.amount)}))
  if(parts.some(p=>!['cash','bank','wallet','instapay'].includes(p.method)||p.method!=='cash'&&p.account!=='company-'+p.method||String(p.reference||'').length>60))return {error:'method'}
  if(parts.some(p=>!Number.isSafeInteger(p.amount)||p.amount<=0)||total(parts,p=>p.amount)!==receipt)return {error:'split'}
  return {parts}
 }
 function allocate(lines,discount,subtotal){
  let running=0,allocated=0
  return lines.map(line=>{
   running+=lineCost(line)
   const next=Number(BigInt(discount)*BigInt(running)/BigInt(subtotal))
   const allocated_discount=next-allocated
   allocated=next
   return {...line,allocated_discount}
  })
 }
 function tasks(id){
  if(!find(id))throw Error('scope')
  return structuredClone((state.followups||[]).filter(x=>x.customer===id))
 }
 function follow(id,action,data){
  if(!find(id))throw Error('scope')
  const items=structuredClone(state.followups||[]),item=items.find(x=>x.customer===id&&x.key===data.key)
  const valid=s=>typeof s==='string'&&s.trim()&&s.length<=250
  if(action!=='done'&&(!/^\d{4}-\d{2}-\d{2}$/.test(data.date)||data.date<today||dateAt(data.date)!==data.date))throw Error('date')
  if(action==='add'&&valid(data.note)&&['general','collection','visit'].includes(data.reason)){
   items.push({key:items.length+1,customer:id,date:data.date,reason:data.reason,note:data.note.trim(),created:today})
  }else if(item&&!item.outcome&&action==='done'&&valid(data.outcome)){
   item.outcome=data.outcome.trim();item.completed=today
  }else if(item&&!item.outcome&&action==='later'&&item.date!==data.date)item.date=data.date
  else throw Error('followup')
  save({...state,followups:items})
 }

 function quote(id,mode,d){
  const c=find(id),sale=mode==='sale'
  if(!c||(!sale&&mode!=='pay')||(sale&&role==='accountant'))throw Error('scope')
  const lines=d.lines, opening=account(id).balance
  const receipt=(!d.amount&&sale)?0:moneyValue(d.amount)
  const gross=total(lines,l=>l.qty*l.expected_pack_size*l.expected_unit_price),subtotal=total(lines,lineCost)
  const discount=d.document_discount??0,net=subtotal-discount,remaining=opening+net-receipt
  const tender=payment(d,receipt)
  let error=''
  if(sale&&!lines.length)error='empty'
  else if(lines.some(l=>{const p=catalog[l.product];return !p||!Number.isInteger(l.qty)||l.qty<1||l.expected_unit_price!==price(p,c)||l.expected_pack_size!==(l.unit==='carton'?p.pack_size:1)||!Number.isSafeInteger(l.bonus_qty)||l.bonus_qty<0||l.qty*l.expected_pack_size+l.bonus_qty>available(p)}))error='stock'
  else if(lines.some(l=>!Number.isSafeInteger(l.discount_per_unit)||l.discount_per_unit<0||l.discount_per_unit>=l.expected_unit_price||(role!=='owner'&&(l.discount_per_unit||l.bonus_qty))))error='terms'
  else if(!Number.isSafeInteger(discount)||discount<0||discount&&(!sale||role!=='owner'||discount>=subtotal))error='document'
  else if(!Number.isSafeInteger(receipt)||((!sale||d.amount||d.collect)&&receipt<=0)||remaining<0)error='amount'
  else if(tender.error)error=tender.error
  return {opening,net,receipt,remaining,error,rev:state.seq,parts:tender.parts,gross,subtotal,discount}
 }
 function post(id,mode,d,rev){
  if(cairoDate.format(new Date())!==today)throw Error("day changed")
  const q=quote(id,mode,d)
  if(q.error||q.rev!==rev||(!q.net&&d.lines.length)||mode==='pay'&&d.lines.length)throw Error('invalid')
  const next=structuredClone(state)
  const push=(kind,debit,credit,lines,invoice)=>next.entries.push({id:++next.seq,customer:id,posted_at:new Date().toISOString(),kind,lines,debit,credit,invoice})
  const invoice=q.net?next.seq+1:null
  if(q.net){
   push('invoice',q.net,0,allocate(d.lines,q.discount,q.subtotal))
   next.entries.at(-1).document_discount=q.discount
  }
  if(q.receipt){
   push('receipt',0,q.receipt,[],invoice)
   next.entries.at(-1).parts=q.parts
  }
  delete next.drafts[draftKey(id,mode)]
  save(next)
  return invoice
 }
 return {agents,canManage,saveCustomer,tasks,follow,today,customers,find,events,price,available,account,draft,quote,post,canSell:role!=='accountant',
  seen:()=>state.read[role]||0,mark:()=>save({...state,read:{...state.read,[role]:state.seq}}),
  visited:id=>state.visits[id]===today,visit:id=>{if(role==='rep'&&find(id))save({...state,visits:{...state.visits,[id]:today}})}}
}
