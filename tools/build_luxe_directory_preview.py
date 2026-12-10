"""C32 replay: use complete captured directory fixture from V31, never fabricate writes."""
import sys,json,re,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=Path(sys.argv[1]).read_text();out=Path(sys.argv[2]);out.parent.mkdir(parents=True,exist_ok=True)
snapshot=json.loads(re.search(r'<script id="demo-data" type="application/json">(.*?)</script>',source,re.S)[1])
# Attach directory metadata only when the original capture contains all rows and related scoped data.
for role,cache in snapshot['roles'].items():
    basekey=next(k for k in cache if '/receivables?activity=all&contact=all&days=30&page=1&search=&status=all' in k)
    base=basekey.split('/receivables')[0];d=json.loads(cache[basekey]['body']);assert d['count']==len(d['items'])
    company=json.loads(cache[base]['body']);tasks=json.loads(cache[base+'/followups?status=open']['body'])['items']
    for row in d['items']:
        ts=sorted([f for f in tasks if f['customer']==row['id'] and not f['completed_at']],key=lambda f:(f['due_date'],f['id']));t=ts[0] if ts else {}
        orders=sorted(o['id'] for o in company['orders'] if o['customer_id']==row['id'] and (o['status']=='waiting' or o['stage'] in ('preparing','ready','shipped')))
        row.update(open_order_id=orders[0] if orders else None,visit_due=int(any(t['reason']=='visit' and t['due_date']<=snapshot['date'] for t in ts)),task_id=t.get('id'),task_date=t.get('due_date'),task_reason=t.get('reason'),task_note=t.get('note'))
    cache[base+'/receivables?activity=all&contact=all&days=30&operational=1&page=1&search=&status=all']={'status':200,'body':json.dumps(d,ensure_ascii=False)}
with tempfile.TemporaryDirectory() as tmp:
    snap=Path(tmp)/'snapshot.json';snap.write_text(json.dumps(snapshot,ensure_ascii=False));subprocess.run([sys.executable,str(root/'tools/build_luxe_audit_preview.py'),str(snap),str(out.parent),out.name],check=True)
html=out.read_text()
# Replay filtering on complete, role-scoped captured test rows only. Preserve old endpoints and readonly transport.
shim=r'''function directoryReplay(k){const u=new URL(k,'https://demo.invalid'),q=u.searchParams;if(!u.pathname.endsWith('/receivables')||q.get('operational')!=='1')return null;const src=cache[u.pathname+'?activity=all&contact=all&days=30&operational=1&page=1&search=&status=all'];if(!src||src.status!==200)return null;const d=JSON.parse(src.body);if(d.count!==d.items.length)return null;const term=(q.get('search')||'').trim().toLowerCase(),addr=(q.get('address')||'').trim().toLowerCase(),focus=q.get('focus')||'all',activity=q.get('activity')||'all',contact=q.get('contact')||'all',status=q.get('status')||'all',rep=q.get('rep'),days=Number(q.get('days')||30),page=Number(q.get('page')||1);const cutoff=new Date(demo.date+'T00:00:00Z');cutoff.setUTCDate(cutoff.getUTCDate()-days);const recent=r=>r.last_purchase&&r.last_purchase.slice(0,10)>=cutoff.toISOString().slice(0,10);const norm=v=>String(v||'').toLowerCase();const phone=term.replace(/[٠-٩]/g,c=>'٠١٢٣٤٥٦٧٨٩'.indexOf(c)).replace(/[ ().-]/g,'');const repEmail=d.reps.find(r=>r.id===rep)?.email;let rows=d.items.filter(r=>(!rep||r.rep_email===repEmail)&&(!addr||norm(r.address).includes(addr))&&(!term||[r.name,r.id,r.address].some(v=>norm(v).includes(term))||(/^\+?\d+$/.test(phone)&&norm(r.phone).includes(phone)))&&(contact==='all'||(contact==='missing'?!(r.phone&&r.address):!!(r.phone&&r.address)))&&(activity==='all'||(activity==='recent'?recent(r):activity==='never'?!r.last_purchase:r.last_purchase&&!recent(r)))&&(focus==='all'||(focus==='visit'?r.visit_due:!!r.open_order_id)));let summary={all_count:rows.length,active_count:rows.filter(recent).length,due:0,credit:0,due_count:0,credit_count:0,zero_count:0};for(const r of rows){if(r.balance>0){summary.due+=r.balance;summary.due_count++}else if(r.balance<0){summary.credit-=r.balance;summary.credit_count++}else summary.zero_count++}rows=rows.filter(r=>status==='all'||(status==='due'?r.balance>0:status==='credit'?r.balance<0:r.balance===0));return {status:200,body:JSON.stringify({...d,summary,count:rows.length,page,items:rows.slice((page-1)*d.page_size,page*d.page_size)})}};'''
needle='window.fetch=async(raw,opts={})=>';assert needle in html;html=html.replace(needle,shim+needle,1).replace('let v=cache[k];if(!v){','let v=directoryReplay(k)||cache[k];if(!v){',1);out.write_text(html)
