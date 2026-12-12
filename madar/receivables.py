import unicodedata
from datetime import datetime, timedelta, timezone

from madar import core, reports, procurement_storage as st

PAGE_SIZE = 30

BALANCES = """
WITH scoped AS (
    SELECT c.id,c.name,c.rep,COALESCE(d.phone,'') AS phone,COALESCE(d.address,'') AS address FROM customers c
    LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id
    WHERE c.company=:company
      AND (:rep IS NULL OR c.rep=:rep)
      AND (:address='' OR instr(lower(COALESCE(d.address,'')),lower(:address))>0)
      AND (:search='' OR instr(lower(c.name),lower(:search))>0 OR instr(lower(c.id),lower(:search))>0
        OR (:phone_search<>'' AND instr(COALESCE(d.phone,''),:phone_search)>0) OR instr(lower(COALESCE(d.address,'')),lower(:search))>0)
      AND (:contact='all' OR (:contact='missing' AND (COALESCE(d.phone,'')='' OR COALESCE(d.address,'')=''))
        OR (:contact='complete' AND COALESCE(d.phone,'')<>'' AND COALESCE(d.address,'')<>''))
), purchase_activity AS (
    SELECT s.*, (SELECT MAX(j.posted_at) FROM orders o JOIN journal j
      ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
      WHERE o.company=:company AND o.customer=s.id) AS last_purchase
    FROM scoped s
), with_followup AS (
    SELECT s.*, (SELECT MIN(f.due_date) FROM customer_followups f WHERE f.company=:company AND f.customer=s.id
       AND f.reason='collection' AND f.completed_at IS NULL) AS followup_day FROM purchase_activity s
     WHERE :activity='all' OR (:activity='never' AND s.last_purchase IS NULL)
       OR (:activity='inactive' AND s.last_purchase IS NOT NULL AND s.last_purchase<:cutoff)
       OR (:activity='recent' AND s.last_purchase>=:cutoff)
), operation_scope AS (
    SELECT s.*, (SELECT f.id FROM customer_followups f WHERE f.company=:company AND f.customer=s.id
      AND f.completed_at IS NULL ORDER BY f.due_date,f.id LIMIT 1) AS task_id,
      (SELECT o.id FROM orders o WHERE o.company=:company AND o.customer=s.id
      AND (o.status='waiting' OR o.stage IN ('preparing','ready','shipped')) ORDER BY o.id LIMIT 1) AS open_order_id,
      EXISTS(SELECT 1 FROM customer_followups f WHERE f.company=:company AND f.customer=s.id
        AND f.completed_at IS NULL AND f.reason='visit' AND f.due_date<=:today) AS visit_due
    FROM with_followup s
), balances AS (
    SELECT s.id,s.name,s.rep,s.phone,s.address,s.last_purchase,s.task_id,s.open_order_id,s.visit_due,COALESCE(SUM(a.debit-a.credit),0) AS balance
      FROM operation_scope s LEFT JOIN account_entries a ON a.company=:company AND a.customer=s.id
     WHERE (:followup='all' OR (:followup='unscheduled' AND s.followup_day IS NULL)
        OR (:followup='overdue' AND s.followup_day<:today) OR (:followup='today' AND s.followup_day=:today)
        OR (:followup='future' AND s.followup_day>:today))
        AND (:focus='all' OR (:focus='visit' AND s.visit_due=1) OR (:focus='order' AND s.open_order_id IS NOT NULL))
     GROUP BY s.id,s.name,s.rep,s.phone,s.address,s.last_purchase,s.task_id,s.open_order_id,s.visit_due
)
"""


def workspace(db, company, user, role, query, *, postgres=False):
    try:
        fields = reports.query_fields(query, ('status','rep','search','page','contact','followup','activity','days','address','focus','operational'))
        status = fields.get('status', 'due')
        page = int(fields.get('page', '1'))
        search = fields.get('search', '').strip()
        address = fields.get('address','').strip()
        focus = fields.get('focus','all')
        operational = fields.get('operational','0')
        if operational not in ('0','1'): raise ValueError()
        if len(address)>120 or focus not in ('all','visit','order'): raise ValueError()
        contact = fields.get('contact','all')
        followup = fields.get('followup','all')
        activity = fields.get('activity','all')
        days = int(fields.get('days','30'))
        if activity not in ('all','never','inactive','recent') or not 1<=days<=365: raise ValueError()
        if followup not in ('all','overdue','today','future','unscheduled') or contact not in ('all','missing','complete'):
            raise ValueError()
        phone_search = ''.join(str(unicodedata.decimal(ch)) if ch.isdecimal() else ch for ch in search)
        phone_search = ''.join(ch for ch in phone_search if ch not in ' ().-')
        if not phone_search.lstrip('+').isdigit():
            phone_search = ''
        if status not in ('due','credit','zero','all') or not 1 <= page <= 1_000_000 or len(search) > 120:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_receivables_filter') from None

    reps = []
    if role == 'rep':
        if 'rep' in fields:
            raise core.Problem(403, 'forbidden')
        selected_rep = user['id']
    else:
        reps = st.rows(db, """SELECT u.id,u.email FROM members m JOIN users u ON u.id=m.user_id
                                WHERE m.company=? AND m.role='rep' ORDER BY u.email""", (company,),postgres=postgres)
        selected_rep = fields.get('rep')
        if selected_rep is not None and not any(rep['id'] == selected_rep for rep in reps):
            raise core.Problem(404, 'rep_not_found')

    params = dict(company=company, rep=selected_rep, search=search, phone_search=phone_search, contact=contact, status=status, address=address, focus=focus,
                  size=PAGE_SIZE, offset=(page-1)*PAGE_SIZE,followup=followup,activity=activity,cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S'),today=datetime.now(reports.CAIRO).date().isoformat())
    sql=BALANCES
    if postgres:
        sql=sql.replace('instr(','strpos(').replace('account_entries a','sales_account_entries a').replace('s.visit_due=1','s.visit_due')
        # Explicit casts for a nullable filter and date/timestamp comparison.
        sql=sql.replace(':rep IS NULL','CAST(:rep AS text) IS NULL').replace(':cutoff','CAST(:cutoff AS timestamptz)')
    summary = st.one(db,sql + """
        SELECT COALESCE(SUM(CASE WHEN balance>0 THEN balance END),0) AS due,
               COALESCE(SUM(CASE WHEN balance<0 THEN -balance END),0) AS credit,
               COUNT(CASE WHEN balance>0 THEN 1 END) AS due_count,
               COUNT(CASE WHEN balance<0 THEN 1 END) AS credit_count,
               COUNT(CASE WHEN balance=0 THEN 1 END) AS zero_count,
               COUNT(CASE WHEN last_purchase>=:cutoff THEN 1 END) AS active_count,
               COUNT(*) AS all_count
          FROM balances""", params,postgres=postgres)
    page_sql = """,
        page_items AS (
          SELECT * FROM balances
           WHERE :status='all' OR (:status='due' AND balance>0)
                 OR (:status='credit' AND balance<0) OR (:status='zero' AND balance=0)
           ORDER BY ABS(balance) DESC,name,id LIMIT :size OFFSET :offset
        )
        SELECT p.id,p.name,p.balance,p.phone,p.address,p.last_purchase,u.email AS rep_email,p.open_order_id,p.visit_due,
               f.id AS task_id,f.due_date AS task_date,f.reason AS task_reason,f.note AS task_note,
               (SELECT MAX(v.visit_date) FROM visits v WHERE v.company=:company AND v.customer=p.id
                 AND (:rep IS NULL OR v.rep=:rep)) AS last_visit,
               r.created AS last_receipt_at,r.amount AS last_receipt_amount,
               (SELECT MIN(f.due_date) FROM customer_followups f
                 WHERE f.company=:company AND f.customer=p.id AND f.reason='collection'
                   AND f.completed_at IS NULL) AS next_followup
          FROM page_items p LEFT JOIN users u ON u.id=p.rep
          LEFT JOIN customer_followups f ON f.company=:company AND f.id=p.task_id
          LEFT JOIN receipts r ON r.rowid=(
              SELECT r1.rowid FROM receipts r1 JOIN journal j
                ON j.company=r1.company AND j.kind='receipt' AND j.ref=r1.id
              WHERE r1.company=:company AND r1.customer=p.id ORDER BY r1.created DESC,r1.rowid DESC LIMIT 1
          )
         ORDER BY ABS(p.balance) DESC,p.name,p.id"""
    if postgres:
        page_sql=page_sql.replace(':rep IS NULL','CAST(:rep AS text) IS NULL')
    rows=st.rows(db,sql+page_sql,params,postgres=postgres)
    if postgres:
        for row in rows:
            row['visit_due']=int(row['visit_due'])
    if operational!='1':
        summary.pop('active_count',None)
        for row in rows:
            for key in ('open_order_id','visit_due','task_id','task_date','task_reason','task_note'): row.pop(key,None)
    return {'summary':summary, 'items':rows, 'reps':reps, 'page':page, 'page_size':PAGE_SIZE,
            'count':summary[status + '_count']}
