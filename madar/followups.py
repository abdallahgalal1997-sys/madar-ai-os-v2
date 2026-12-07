from madar import core, fieldwork, reports

REASONS = ('general', 'collection', 'visit')
MISSED_NOTE = 'زيارة معتمدة فات موعدها'

MISSED_CANDIDATES = """
SELECT i.id,i.customer,c.name AS customer_name,date(i.visit_date,'+1 day') AS due_date
  FROM plan_items i JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
  JOIN customers c ON c.company=i.company AND c.id=i.customer
  LEFT JOIN customer_followups f ON f.company=i.company AND f.plan_item=i.id
 WHERE i.company=:company AND (:customer IS NULL OR i.customer=:customer) AND p.status='approved'
   AND f.id IS NULL AND NOT EXISTS (
       SELECT 1 FROM visits v WHERE v.company=i.company AND v.rep=p.rep
         AND v.customer=i.customer AND v.visit_date=i.visit_date
   )
   AND (:rep IS NULL OR (p.rep=:rep AND c.rep=:rep))
"""
MISSED = MISSED_CANDIDATES + ' AND i.visit_date<:today'


def enabled(db, company):
    row = core.one(db, 'SELECT enabled FROM followup_policies WHERE company=?', company)
    return bool(row and row['enabled'])


def set_policy(db, company, user, data):
    if not core.one(db, 'SELECT id FROM companies WHERE id=?', company):
        raise core.Problem(404, 'company_not_found')
    if set(data) != {'enabled'} or type(data['enabled']) is not bool:
        raise core.Problem(400, 'invalid_followup_fields')
    value = data['enabled']
    if value != enabled(db, company):
        db.execute("""INSERT INTO followup_policies VALUES (?,?)
                      ON CONFLICT(company) DO UPDATE SET enabled=excluded.enabled""", (company, value))
        core.audit(db, company, user['id'], 'followups.policy_changed', company, {'enabled':value})
    return {'enabled':value}


def workspace(db, company, user, role, query, customer=None):
    try:
        fields = reports.query_fields(query, ('status',))
        status = fields.get('status', 'open')
        if status not in ('open', 'completed'):
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_followup_filter') from None
    rep = user['id'] if role == 'rep' else None
    today = fieldwork.today().isoformat()
    params = dict(company=company, customer=customer, rep=rep, today=today, completed=status == 'completed')
    items = [dict(row) for row in db.execute("""
        SELECT f.id,f.customer,c.name AS customer_name,f.due_date,f.reason,f.note,
               f.source,f.outcome,f.completed_at
          FROM customer_followups f JOIN customers c ON c.company=f.company AND c.id=f.customer
         WHERE f.company=:company AND (:customer IS NULL OR f.customer=:customer) AND (:rep IS NULL OR c.rep=:rep)
           AND (f.completed_at IS NOT NULL)=:completed""", params)]
    active = enabled(db, company)
    if status == 'open' and active:
        items.extend({**dict(row),'source':'missed_visit','reason':'visit',
                      'note':MISSED_NOTE,'outcome':None,'completed_at':None}
                     for row in db.execute(MISSED, params))
    items.sort(key=lambda item: (item['due_date'],item['customer_name'],item['id']))
    return {'items':items,'today':today,'status':status,'automatic':active}


def due_date(data):
    try:
        value = reports.date_option(core.field(data, 'date'))
    except ValueError:
        raise core.Problem(400, 'invalid_field_date') from None
    if value < fieldwork.today():
        raise core.Problem(400, 'past_followup_date')
    return value.isoformat()


def create(db, company, user, role, data):
    if set(data) != {'customer','date','reason','note'}:
        raise core.Problem(400, 'invalid_followup_fields')
    customer = core.field(data, 'customer')
    core.permitted_customer(db, company, user, role, customer)
    date = due_date(data)
    reason = core.field(data, 'reason')
    if reason not in REASONS:
        raise core.Problem(400, 'invalid_followup_fields')
    note = core.field(data, 'note', 250)
    followup = core.identifier()
    db.execute("""INSERT INTO customer_followups(company,id,customer,actor,due_date,reason,note,source)
                  VALUES (?,?,?,?,?,?,?,'manual')""", (company, followup, customer, user['id'], date, reason, note))
    core.audit(db, company, user['id'], 'followup.created', followup, {'customer':customer})
    return {'id':followup,'due_date':date}


def update(db, company, user, role, followup, action, data):
    row = core.one(db, """SELECT f.customer,f.completed_at,c.rep FROM customer_followups f
                          JOIN customers c ON c.company=f.company AND c.id=f.customer
                          WHERE f.company=? AND f.id=?""", company, followup)
    if row is None or (role == 'rep' and row['rep'] != user['id']):
        raise core.Problem(404, 'followup_not_found')
    if row['completed_at'] is not None:
        raise core.Problem(409, 'followup_completed')
    if action == 'complete' and set(data) == {'outcome'}:
        outcome = core.field(data, 'outcome', 250)
        db.execute("""UPDATE customer_followups SET completed_at=CURRENT_TIMESTAMP,completed_by=?,outcome=?
                      WHERE company=? AND id=?""", (user['id'], outcome, company, followup))
    elif action == 'reschedule' and set(data) == {'date'}:
        db.execute('UPDATE customer_followups SET due_date=? WHERE company=? AND id=?',
                   (due_date(data), company, followup))
    else:
        raise core.Problem(400, 'invalid_followup_fields')
    core.audit(db, company, user['id'], 'followup.' + action, followup, {'customer':row['customer']})
    return {'id':followup}


def complete_missed(db, company, user, role, item, data):
    if not enabled(db, company):
        raise core.Problem(404, 'followup_not_found')
    if set(data) != {'outcome'}:
        raise core.Problem(400, 'invalid_followup_fields')
    outcome = core.field(data, 'outcome', 250)
    params = dict(company=company, customer=None, today=fieldwork.today().isoformat(),
                  rep=user['id'] if role == 'rep' else None, item=item)
    row = db.execute(MISSED + ' AND i.id=:item', params).fetchone()
    if row is None:
        raise core.Problem(404, 'followup_not_found')
    followup = core.identifier()
    db.execute("""INSERT INTO customer_followups(company,id,customer,actor,due_date,reason,note,source,plan_item,
                                                completed_at,completed_by,outcome)
                  VALUES (?,?,?,?,?,'visit',?,'missed_visit',?,CURRENT_TIMESTAMP,?,?)""",
               (company, followup, row['customer'], user['id'], row['due_date'],
                MISSED_NOTE, item, user['id'], outcome))
    core.audit(db, company, user['id'], 'followup.complete', followup, {'customer':row['customer']})
    return {'id':followup}
