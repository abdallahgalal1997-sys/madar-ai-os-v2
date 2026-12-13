"""Read-only operational analytics, using the same journal visibility as reports."""
from datetime import datetime, timedelta, timezone
from madar import core, reports, procurement_storage as st

DIMENSIONS = ('day','actor','team','product','customer','territory')
KINDS = ('invoice','sale_return','receipt','expense')
SQL = reports.ACTIVITY + """
SELECT v.seq,v.ref,v.kind,v.amount,v.posted_at,v.customer,
       COALESCE(o.actor,v.actor) AS actor,u.email,
       o.product,p.name AS product_name,COALESCE(o.customer,rc.customer) AS customer_id,
       t.team,st.name AS team_name,l.document,d.number,
       CASE WHEN v.kind='invoice' THEN o.qty WHEN v.kind='sale_return' THEN -r.qty ELSE 0 END AS qty,
       CASE WHEN v.kind='invoice' THEN o.qty WHEN v.kind='sale_return' THEN -COALESCE(r.sellable_qty,0) ELSE 0 END AS cost_qty,
       c.unit_cost
FROM visible v
LEFT JOIN sales_returns r ON v.kind='sale_return' AND r.company=:company AND r.id=v.ref
LEFT JOIN orders o ON o.company=:company AND o.id=CASE WHEN v.kind='invoice' THEN v.ref WHEN v.kind='sale_return' THEN r.order_id END
LEFT JOIN receipts rc ON v.kind='receipt' AND rc.company=:company AND rc.id=v.ref
LEFT JOIN users u ON u.id=COALESCE(o.actor,v.actor)
LEFT JOIN products p ON p.company=:company AND p.id=o.product
LEFT JOIN order_sales_teams t ON t.company=:company AND t.order_id=o.id
LEFT JOIN sales_teams st ON st.company=:company AND st.id=t.team
LEFT JOIN sales_document_lines l ON l.company=:company AND l.order_id=o.id
LEFT JOIN sales_documents d ON d.company=:company AND d.id=l.document
LEFT JOIN order_reference_costs c ON c.company=:company AND c.order_id=o.id
WHERE v.kind IN ('invoice','sale_return','receipt','expense')
ORDER BY v.posted_at DESC,v.seq DESC
"""


def empty():
    return dict(sales=0,returns=0,net_sales=0,collections=0,expenses=0,qty=0,
                covered_sales=0,reference_cost=0,missing_cost=0,covered_lines=0,invoices=set(),receipts=0)


def accumulate(out,row,admin):
    k=row['kind']; amount=row['amount']
    if k=='receipt':
        out['collections']+=amount;out['receipts']+=1
    elif k=='expense': out['expenses']+=amount
    else:
        sign=1 if k=='invoice' else -1
        out['sales' if sign==1 else 'returns']+=amount
        out['net_sales']+=sign*amount;out['qty']+=row['qty']
        if sign==1: out['invoices'].add(row['document'] or row['ref'])
        if admin:
            if row['unit_cost'] is None: out['missing_cost']+=1
            else:
                out['covered_lines']+=1;out['covered_sales']+=sign*amount
                out['reference_cost']+=row['unit_cost']*row['cost_qty']


def finish(out,admin):
    result={k:v for k,v in out.items() if k not in ('invoices','covered_lines','covered_sales','reference_cost','missing_cost')}
    result['invoices']=len(out['invoices'])
    if admin:
        result.update(missing_cost=out['missing_cost'],covered_sales=out['covered_sales'],
                      reference_cost=out['reference_cost'] if out['covered_lines'] else None,
                      margin=out['covered_sales']-out['reference_cost'] if out['covered_lines'] else None)
    return result


def group(row,dimension,territories=None):
    if dimension=='day':
        day=datetime.fromisoformat(row['posted_at']).replace(tzinfo=timezone.utc).astimezone(reports.CAIRO).date().isoformat()
        return day,day
    if dimension=='actor': return row['actor'],row['email'] or 'غير محدد'
    if dimension in ('team','product') and row['kind'] not in ('invoice','sale_return'): return None
    if dimension=='team': return row['team'] or 'unassigned',row['team_name'] or 'بدون فريق وقت البيع'
    if dimension=='product': return row['product'],row['product_name']
    if dimension=='territory' and row['customer_id']:
        return (territories or {}).get(row['customer_id'], ('unassigned','منطقة غير محددة'))
    if dimension=='customer' and row['customer_id']: return row['customer_id'],row['customer']
    return None


def customer_regions(db,company,rep,*,postgres=False):
    """Use the field center's exact declared region rule; no address inference."""
    args=dict(company=company,rep=rep)
    territories={r['name'].strip().casefold():(r['id'],r['name']) for r in st.rows(db,reports.activity_sql("SELECT id,name FROM field_territories WHERE company=:company AND (:rep IS NULL OR rep=:rep) ORDER BY name,id",postgres),args,postgres=postgres)}
    return {r['id']:territories.get((r['region'] or r['address']).strip().casefold(),('unassigned','منطقة غير محددة')) for r in st.rows(db,reports.activity_sql("""
        SELECT c.id,COALESCE(cc.address,'') AS address,
        (SELECT p.region FROM field_prospects p WHERE p.company=c.company AND p.customer=c.id AND p.status='converted'
         AND (:rep IS NULL OR p.rep=:rep) ORDER BY p.updated DESC,p.id LIMIT 1) AS region
        FROM customers c LEFT JOIN customer_contacts cc ON cc.company=c.company AND cc.customer=c.id
        WHERE c.company=:company AND (:rep IS NULL OR c.rep=:rep)""",postgres),args,postgres=postgres)}


def opportunities(db,company,rep,end,last,*,postgres=False):
    """Current customer scope, purchase history through report end; 30 calendar days."""
    params=reports.utc_bounds(dict(company=company,rep=rep,end=end),postgres,'end')
    rows=st.rows(db,reports.activity_sql("""WITH purchases AS (
        SELECT o.customer,MAX(COALESCE(j.posted_at,a.created)) AS last_purchase,
               SUM(j.amount) AS historical_sales
        FROM journal j JOIN orders o ON o.company=j.company AND o.id=j.ref
        LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=j.company AND action='invoice.posted' AND subject=j.ref)
        WHERE j.company=:company AND j.kind='invoice' AND COALESCE(j.posted_at,a.created)<:end
        GROUP BY o.customer)
        SELECT c.id,c.name,p.last_purchase,p.historical_sales FROM customers c
        LEFT JOIN purchases p ON p.customer=c.id
        WHERE c.company=:company AND (:rep IS NULL OR c.rep=:rep)
        ORDER BY p.last_purchase,c.name,c.id""",postgres),params,postgres=postgres)
    dormant=[];never=[];active=0
    for r in rows:
        if not r['last_purchase']:
            never.append(dict(id=r['id'],name=r['name']));continue
        stamp=datetime.fromisoformat(r['last_purchase']);stamp=stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp
        day=stamp.astimezone(reports.CAIRO).date();days=(last-day).days
        if days>=30:
            dormant.append(dict(id=r['id'],name=r['name'],last_purchase=str(day),days=days,historical_sales=r['historical_sales']))
        else: active+=1
    return dict(threshold_days=30,as_of=str(last),active_count=active,dormant_count=len(dormant),never_count=len(never),dormant=dormant[:30],never=never[:30])


def workspace(db,company,user,role,query,*,postgres=False):
    core.require_role(role,'owner','accountant','rep')
    try:
        fields=reports.query_fields(query,('from','to','dimension','group','kind','page'))
        first,last,start,end=reports.cairo_period(fields)
        span=(last-first).days+1
        dimension=fields.get('dimension','day'); selected=fields.get('group'); kind=fields.get('kind'); page=int(fields.get('page','1'))
        if span>366 or dimension not in DIMENSIONS or kind not in (*KINDS,None) or not 1<=page<=1000000 or (selected is not None and (not selected or len(selected)>100)):
            raise ValueError()
        previous_first=first-timedelta(days=span);previous_last=first-timedelta(days=1)
        _,_,prev_start,prev_end=reports.cairo_period({'from':str(previous_first),'to':str(previous_last)})
    except (ValueError,OverflowError):
        raise core.Problem(400,'invalid_report_filter') from None
    admin=role!='rep';rep=None if admin else user['id']
    def rows(a,b): return st.rows(db,reports.activity_sql(SQL,postgres),reports.utc_bounds(dict(company=company,rep=rep,start=a,end=b),postgres,'start','end'),postgres=postgres)
    territories=customer_regions(db,company,rep,postgres=postgres) if dimension=='territory' else None
    current=empty();previous=empty();groups={};previous_groups={};details=[];count=0
    for row in rows(start,end):
        accumulate(current,row,admin)
        g=group(row,dimension,territories)
        if g:
            key,label=g
            if key not in groups: groups[key]=(label,empty())
            accumulate(groups[key][1],row,admin)
        if (selected is not None and (not g or g[0]!=selected)) or (kind and row['kind']!=kind): continue
        if (page-1)*reports.PAGE_SIZE<=count<page*reports.PAGE_SIZE:
            details.append({k:row[k] for k in ('ref','kind','amount','posted_at','customer','customer_id','email','product_name','document','number','qty')})
        count+=1
    for row in rows(prev_start,prev_end):
        accumulate(previous,row,admin)
        if dimension!='day':
            g=group(row,dimension,territories)
            if g:
                key,label=g
                if key not in previous_groups: previous_groups[key]=(label,empty())
                accumulate(previous_groups[key][1],row,admin)
    if dimension!='day':
        for key,(label,values) in previous_groups.items():
            if key not in groups: groups[key]=(label,empty())
    result=[dict(id=k,label=label,**finish(values,admin),**({'previous':finish(previous_groups.get(k,('',empty()))[1],admin)} if dimension!='day' else {})) for k,(label,values) in groups.items()]
    if dimension=='day': result.sort(key=lambda r:r['id'])
    else: result.sort(key=lambda r:(-r['net_sales'],-r['collections'],r['label'],r['id']))
    return dict(from_date=str(first),to_date=str(last),previous_from=str(previous_first),previous_to=str(previous_last),
                dimension=dimension,group=selected,kind=kind,page=page,page_size=reports.PAGE_SIZE,count=count,
                current=finish(current,admin),previous=finish(previous,admin),groups=result[:366],group_count=len(result),items=details,
                opportunities=opportunities(db,company,rep,end,last,postgres=postgres))
