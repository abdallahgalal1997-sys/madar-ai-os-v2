"""Authorized scoped state reconciliation in isolated PostgreSQL HTTP staging."""
import hashlib
import hmac
import json
from datetime import datetime, timezone
from madar import cloud_connectivity, master_access, notifications, postgres_storage as pg, postgres_transactions as tx, postgres_write, procurement_storage as st

def connection():
    return {'status':'ONLINE','server_time':datetime.now(timezone.utc).isoformat(),'api_version':'v1','database_runtime':'postgresql_test'}

def access(db,company,user):
    role=postgres_write._require_member(db,company,user['id'],'owner','accountant','rep')
    return role,tx.effective_access(db,company,user['id'],role)

def mobile_field_access(db,company,user):
    role,config=access(db,company,user)
    return {'account':user['email'],'company':company,'field_allowed':cloud_connectivity.field_allowed(role,config)}

def mobile_status(db,user):
    companies=pg.rows(db,'''SELECT c.id,c.name,m.role FROM companies c JOIN members m ON c.id=m.company WHERE m.user_id=%s ORDER BY c.name,c.id''',user['id'])
    for company in companies:
        config=tx.effective_access(db,company['id'],user['id'],company['role'])
        master_access.mark_native_workspace(company,config)
        company['field_allowed']=cloud_connectivity.field_allowed(company['role'],config)
        company['notifications_unread']=notifications.unread_count(db,company['id'],user,company['role'],postgres=True) if config['read'] is None else None
    return {**connection(),'companies':companies,'account':user['email']}

def token(secret,company,group,value):
    return hmac.new(secret.encode(),json.dumps([company,group,value],sort_keys=True,separators=(',',':'),default=str).encode(),hashlib.sha256).hexdigest()

def digest(db,query,params):
    return pg.one(db,"SELECT md5(COALESCE(string_agg(md5(to_jsonb(t)::text),'' ORDER BY md5(to_jsonb(t)::text)),'')) AS digest FROM ("+query+') t',*params)['digest']

def notification_digest(db,company,user,role):
    sql=notifications.inbox_sql(True)+"""SELECT md5(COALESCE(string_agg(md5(CAST(to_jsonb(v) AS text)),'' ORDER BY id),'')) AS digest FROM (SELECT id,kind,detail,subject,read_at,active FROM visible WHERE active) v"""
    return st.scalar(db,sql,dict(company=company,user=user['id'],role=role),postgres=True)

def staff_revisions(db,company,user,role,config,secret):
    rep=user['id'] if role=='rep' else None
    args=(company,rep,rep)
    visible='c.company=%s AND (%s::text IS NULL OR c.rep=%s)'
    queries={
        'customers':[(f'''SELECT c.id,c.name,c.rep,d.phone,d.address,cc.price_tier FROM customers c
            LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id
            LEFT JOIN commercial_customers cc ON cc.company=c.company AND cc.customer=c.id WHERE {visible}''',args)],
        'orders':[(f'''SELECT o.id,o.customer,o.product,o.qty,o.total,o.status,o.stage FROM orders o JOIN customers c ON c.company=o.company AND c.id=o.customer WHERE {visible}''',args),
            (f'''SELECT r.id,r.order_id,r.qty,r.amount,r.status,r.sellable_qty FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id JOIN customers c ON c.company=o.company AND c.id=o.customer WHERE {visible}''',args),
            (f'''SELECT q.id,q.customer,q.product,q.qty,COALESCE(q.commercial_total,q.qty*q.unit_price) AS total,q.status FROM quotations q JOIN customers c ON c.company=q.company AND c.id=q.customer WHERE {visible}''',args)],
        'finance':[(f'''SELECT a.customer,a.ref,a.kind,a.debit,a.credit FROM sales_account_entries a JOIN customers c ON c.company=a.company AND c.id=a.customer WHERE {visible}''',args),
            ('SELECT id,rep,amount,status FROM cash_handovers WHERE company=%s AND (%s::text IS NULL OR rep=%s)',args),
            ('SELECT id,actor,amount,status FROM expenses WHERE company=%s AND (%s::text IS NULL OR actor=%s)',args)],
        'field':[(f'''SELECT f.id,f.customer,f.due_date,f.completed_at,f.note FROM customer_followups f JOIN customers c ON c.company=f.company AND c.id=f.customer WHERE {visible}''',args),
            ('SELECT id,rep,week,status FROM weekly_plans WHERE company=%s AND (%s::text IS NULL OR rep=%s)',args),
            ('SELECT i.id,i.plan,i.customer,i.visit_date FROM plan_items i JOIN weekly_plans w ON w.company=i.company AND w.id=i.plan WHERE i.company=%s AND (%s::text IS NULL OR w.rep=%s)',args),
            ('SELECT v.id,v.rep,v.customer,v.visit_date FROM visits v JOIN customers c ON c.company=v.company AND c.id=v.customer WHERE v.company=%s AND (%s::text IS NULL OR (v.rep=%s AND c.rep=v.rep))',args)],
    }
    if config['write'] is None or {'sales','inventory','procurement'}.intersection(config['write']):
        queries['inventory']=[('''SELECT p.id,p.name,p.price,p.active,p.category,cp.pack_size,cp.wholesale_price,cp.retail_price FROM sales_product_catalog p LEFT JOIN commercial_products cp ON cp.company=p.company AND cp.product=p.id WHERE p.company=%s AND p.active=1''',(company,)),
            ('SELECT rep,product,stock,reserved FROM stock_custody WHERE company=%s AND (%s::text IS NULL OR rep=%s)',args),
            ('SELECT id,rep,product,qty,direction,status FROM stock_transfers WHERE company=%s AND (%s::text IS NULL OR rep=%s)',args)]
        if rep is None:queries['inventory'].append(('SELECT id,stock,reserved FROM sales_main_stock_check WHERE company=%s',(company,)))
    values={group:[digest(db,q,p) for q,p in items] for group,items in queries.items()}
    values['configuration']=[digest(db,q,(company,)) for q in ('SELECT version,approval,fulfillment FROM flows WHERE company=%s','SELECT version FROM workspace_releases WHERE company=%s','SELECT revision FROM company_branding WHERE company=%s','SELECT required FROM visit_location_policies WHERE company=%s','SELECT enabled FROM followup_policies WHERE company=%s')]
    values['notifications']=notification_digest(db,company,user,role)
    revisions={k:token(secret,company,k,v) for k,v in values.items()}
    revisions['all']=token(secret,company,'all',values)
    return revisions

def live_state(db,company,user,secret):
    role,config=access(db,company,user)
    result={'role':role,'access':config,'account':user['email'],'scope':'access_only','database_runtime':'postgresql_test'}
    if config['read'] is not None:return result
    if role=='owner' and all(config['modules'].values()):
        projection=cloud_connectivity.live_projection(db,company,secret,backend=pg,placeholder='%s')
        revisions=projection['revisions']
        revisions['field']=token(secret,company,'field',[revisions['field'],digest(db,'SELECT id,session,captured_at,received_at FROM location_events WHERE company=%s',(company,))])
        revisions['notifications']=token(secret,company,'notifications',notification_digest(db,company,user,role))
        revisions['all']=token(secret,company,'all',revisions)
        return {**result,'scope':'owner_snapshot',**projection}
    return {**result,'scope':'staff_snapshot','revisions':staff_revisions(db,company,user,role,config,secret)}

def outbox_revisions(db,company,secret):
    groups={k:[] for k in (*cloud_connectivity.GROUPS,'all')}
    for row in pg.rows(db,'SELECT o.event,COUNT(*) AS n,MAX(o.id) AS latest FROM outbox o JOIN audit a ON a.id=o.id WHERE a.company=%s GROUP BY o.event',company):
        value=(row['event'],row['n'],row['latest']);groups['all'].append(value)
        for name,prefix in cloud_connectivity.GROUPS.items():
            if row['event'].startswith(prefix):groups[name].append(value)
    return {'scope':'owner_outbox_only','revisions':{k:token(secret,company,k,sorted(v)) for k,v in groups.items()}}

