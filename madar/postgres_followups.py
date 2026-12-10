"""Match follow-up tasks, missed-visit candidates and today's work against SQLite."""

from datetime import date, datetime, timezone
from hashlib import sha256
import json

from madar import followups, postgres_migration, today


TABLES = (
    postgres_migration.Table('weekly_plans', ('company','id','rep','week','status','review_note'),
                             ('company','id'), dates=('week',), nullable=('review_note',)),
    postgres_migration.Table('plan_items', ('company','id','plan','customer','visit_date'),
                             ('company','id'), dates=('visit_date',)),
    postgres_migration.Table('visits', ('company','id','rep','customer','plan_item','notes','visit_date','created','source_sequence'),
                             ('company','id'), dates=('visit_date',), timestamps=('created',),
                             integers=('source_sequence',), nullable=('plan_item',), source_rowid=True),
    postgres_migration.Table('followup_policies', ('company','enabled'), ('company',), integers=('enabled',)),
    postgres_migration.Table('customer_followups',
                             ('company','id','customer','actor','due_date','reason','note','source','plan_item',
                              'created','completed_at','completed_by','outcome'), ('company','id'),
                             dates=('due_date',), timestamps=('created','completed_at'),
                             nullable=('plan_item','completed_at','completed_by','outcome')),
)


def validate_source(db):
    if db.execute("""
        SELECT 1 FROM visits v JOIN plan_items i ON i.company=v.company AND i.id=v.plan_item
        JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
        WHERE v.customer<>i.customer OR v.visit_date<>i.visit_date OR v.rep<>p.rep LIMIT 1
    """).fetchone():
        raise ValueError('A planned visit does not match its customer, representative or planned date.')
    if db.execute("""
        SELECT 1 FROM customer_followups f JOIN plan_items i ON i.company=f.company AND i.id=f.plan_item
        WHERE f.customer<>i.customer LIMIT 1
    """).fetchone():
        raise ValueError('A missed-visit follow-up does not match the customer on its plan item.')


def enabled(db, company):
    row = db.execute('SELECT enabled FROM followup_policies WHERE company=%s',(company,)).fetchone()
    return bool(row and row['enabled'])


def metrics(db, company, *, postgres=False):
    if postgres:
        policy = enabled(db,company)
        candidates = db.execute("""
            SELECT id,customer,due_date FROM sales_missed_followup_candidates WHERE company=%s ORDER BY id COLLATE "C"
        """, (company,))
        marker = '%s'
    else:
        policy = followups.enabled(db,company)
        candidates = db.execute(followups.MISSED_CANDIDATES+' ORDER BY i.id COLLATE BINARY',
                                dict(company=company,customer=None,rep=None))
        marker = '?'
    digest = sha256()
    count = 0
    for row in candidates:
        due = row['due_date']
        due = due.isoformat() if isinstance(due,date) else due
        digest.update(json.dumps([row['id'],row['customer'],due],separators=(',',':')).encode('utf-8'))
        digest.update(b'\n')
        count += 1
    stored = dict(db.execute(f"""
        SELECT COUNT(*) AS total, COUNT(completed_at) AS completed
        FROM customer_followups WHERE company={marker}
    """, (company,)).fetchone())
    return {'followups':{'automatic':policy,'stored':stored,'candidates':count,'sha256':digest.hexdigest()}}


def workspace(db, company, rep, day, status):
    params = dict(company=company,rep=rep,day=day,completed=status=='completed')
    items = list(db.execute("""
        SELECT f.id,f.customer,c.name AS customer_name,f.due_date,f.reason,f.note,f.source,f.outcome,f.completed_at
        FROM customer_followups f JOIN customers c ON c.company=f.company AND c.id=f.customer
        WHERE f.company=%(company)s AND (%(rep)s::text IS NULL OR c.rep=%(rep)s)
          AND (f.completed_at IS NOT NULL)=%(completed)s
    """, params))
    automatic = enabled(db,company)
    if status=='open' and automatic:
        items.extend({**row,'source':'missed_visit','reason':'visit','note':followups.MISSED_NOTE,
                      'outcome':None,'completed_at':None} for row in db.execute("""
            SELECT id,customer,customer_name,due_date FROM sales_missed_followup_candidates
            WHERE company=%(company)s AND visit_date<%(day)s::date
              AND (%(rep)s::text IS NULL OR (plan_rep=%(rep)s AND customer_rep=%(rep)s))
        """, params))
    for row in items:
        row['due_date'] = row['due_date'].isoformat()
    items.sort(key=lambda item:(item['due_date'],item['customer_name'],item['id']))
    return {'items':items,'today':day,'status':status,'automatic':automatic}


def normalize_listing(workspace):
    def instant(raw):
        if raw is None:
            return None
        stamp = datetime.fromisoformat(raw) if isinstance(raw,str) else raw
        return stamp.replace(tzinfo=timezone.utc) if stamp.tzinfo is None else stamp.astimezone(timezone.utc)
    return {**workspace,'items':[{**item,'completed_at':instant(item['completed_at'])}
                                 for item in workspace['items']]}


def today_fields(db, company, rep, day):
    params = dict(company=company,rep=rep,day=day)
    planned = list(db.execute("""
        SELECT i.id,i.customer AS customer_id,c.name AS customer,(v.id IS NOT NULL)::integer AS completed
        FROM plan_items i JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
        JOIN customers c ON c.company=i.company AND c.id=i.customer
        LEFT JOIN visits v ON v.company=i.company AND v.plan_item=i.id
        WHERE i.company=%(company)s AND p.rep=%(rep)s AND c.rep=%(rep)s
          AND p.status='approved' AND i.visit_date=%(day)s::date
        ORDER BY c.name COLLATE "C",i.id COLLATE "C"
    """, params))
    visits = db.execute("""
        SELECT COUNT(*) AS total FROM visits v JOIN customers c ON c.company=v.company AND c.id=v.customer
        WHERE v.company=%(company)s AND v.rep=%(rep)s AND c.rep=%(rep)s AND v.visit_date=%(day)s::date
    """, params).fetchone()['total']
    due = [item for item in workspace(db,company,rep,day,'open')['items'] if item['due_date']<=day]
    return {'planned_count':len(planned),'completed_planned':sum(row['completed'] for row in planned),
            'pending_planned':[row for row in planned if not row['completed']][:today.PREVIEW_SIZE],
            'visits':visits,'followups_due':len(due),'followup_preview':due[:today.PREVIEW_SIZE]}
