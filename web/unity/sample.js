
// Synthetic port. Money in integer piastres, product prices selected by customer tier.
const companies=[['أفق للتوزيع','Horizon Distribution','royal'],['ندى للتجارة','Nada Trading','emerald']]
const catalog=[
 ['غسول الوجه اليومي','Daily face wash',18500,12],['كريم ترطيب ١٠٠ مل','Moisturizer 100 ml',24500,6],
 ['سيروم فيتامين سي','Vitamin C serum',32000,6],['واقي شمس SPF 50','Sunscreen SPF 50',39000,6],
 ['شامبو للعناية بالشعر','Care shampoo',16500,12],['بلسم مغذٍّ','Nourishing conditioner',14500,12],
 ['صابون زيت الزيتون','Olive soap',6500,24],['ماء ميسيلار','Micellar water',21000,6]
].map(([ar,en,price,pack_size],id)=>({id,ar,en,price,pack_size,wholesale_price:price-1000,active:true}))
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
 const customers=names.map((x,id)=>({id,code:`C-${org+1}${String(id+1).padStart(3,'0')}`,ar:x[0],en:x[1],area:x.slice(2),price_tier:id%3===1?'wholesale':'standard'})).filter(c=>role!=='rep'||c.id<6)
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
 function quote(id,mode,d){
  const c=find(id),sale=mode==='sale'
  if(!c||(!sale&&mode!=='pay')||(sale&&role==='accountant'))throw Error('scope')
  const lines=d.lines, opening=account(id).balance
  const receipt=(!d.amount&&sale)?0:moneyValue(d.amount)
  const net=total(lines,lineCost), remaining=opening+net-receipt
  let error=''
  if(sale&&!lines.length)error='empty'
  else if(lines.some(l=>{const p=catalog[l.product];return !p||!Number.isInteger(l.qty)||l.qty<1||l.expected_unit_price!==price(p,c)||l.expected_pack_size!==(l.unit==='carton'?p.pack_size:1)||!Number.isSafeInteger(l.bonus_qty)||l.bonus_qty<0||l.qty*l.expected_pack_size+l.bonus_qty>available(p)}))error='stock'
  else if(lines.some(l=>!Number.isSafeInteger(l.discount_per_unit)||l.discount_per_unit<0||l.discount_per_unit>=l.expected_unit_price||(role!=='owner'&&(l.discount_per_unit||l.bonus_qty))))error='terms'
  else if(!Number.isSafeInteger(receipt)||((!sale||d.amount)&&receipt<=0)||remaining<0)error='amount'
  return {opening,net,receipt,remaining,error,rev:state.seq}
 }
 function post(id,mode,d,rev){
  if(cairoDate.format(new Date())!==today)throw Error("day changed")
  const q=quote(id,mode,d)
  if(q.error||q.rev!==rev||(!q.net&&d.lines.length)||mode==='pay'&&d.lines.length)throw Error('invalid')
  const next=structuredClone(state)
  const push=(kind,debit,credit,lines,invoice)=>next.entries.push({id:++next.seq,customer:id,posted_at:new Date().toISOString(),kind,lines,debit,credit,invoice})
  const invoice=q.net?next.seq+1:null
  if(q.net)push('invoice',q.net,0,d.lines)
  if(q.receipt)push('receipt',0,q.receipt,[],invoice)
  delete next.drafts[draftKey(id,mode)]
  save(next)
  return invoice
 }
 return {today,customers,find,events,price,available,account,draft,quote,post,canSell:role!=='accountant',
  seen:()=>state.read[role]||0,mark:()=>save({...state,read:{...state.read,[role]:state.seq}}),
  visited:id=>state.visits[id]===today,visit:id=>{if(role==='rep'&&find(id))save({...state,visits:{...state.visits,[id]:today}})}}
}
