from datetime import datetime, timedelta

from madar import core, reports, visit_location, growth, procurement_storage as st

WEEKLY_TARGET = growth.DEFAULT_TARGET


def today():
    return datetime.now(reports.CAIRO).date()


def week_start(day):
    return day - timedelta(days=(day.weekday() - 5) % 7)


def workspace(db, company, user, role, query, *, postgres=False):
    try:
        fields = reports.query_fields(query, ('week',))
        chosen = reports.date_option(fields['week']) if 'week' in fields else today()
        week = week_start(chosen)
        end = week + timedelta(days=6)
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_field_date') from None
    rep = user['id'] if role == 'rep' else None
    params = dict(company=company, week=week.isoformat(), end=end.isoformat(), rep=rep)
    def rows(sql):
        if postgres: sql=sql.replace(':rep IS NULL','CAST(:rep AS text) IS NULL')
        return st.rows(db,sql,params,postgres=postgres)
    plans = rows("""
        SELECT p.id,p.rep,p.status,p.review_note,u.email FROM weekly_plans p JOIN users u ON u.id=p.rep
        WHERE p.company=:company AND p.week=:week AND (:rep IS NULL OR p.rep=:rep)
        ORDER BY u.email""")
    items = {plan['id']: [] for plan in plans}
    for row in rows("""
        SELECT i.id,i.plan,i.visit_date,c.name AS customer,v.id AS visit_id
        FROM plan_items i JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
        JOIN customers c ON c.company=i.company AND c.id=i.customer
        LEFT JOIN visits v ON v.company=i.company AND v.plan_item=i.id
        WHERE i.company=:company AND p.week=:week AND (:rep IS NULL OR p.rep=:rep)
        ORDER BY i.visit_date,c.name,i.id"""):
        item = dict(row)
        items[item.pop('plan')].append(item)
    for plan in plans:
        plan['items'] = items[plan['id']]
        plan['completed'] = sum(item['visit_id'] is not None for item in plan['items'])
    visits = rows("""
        SELECT v.id,v.rep,v.visit_date,v.plan_item,v.notes,c.name AS customer,u.email,
               l.distance AS location_distance
        FROM visits v JOIN customers c ON c.company=v.company AND c.id=v.customer
        JOIN users u ON u.id=v.rep
        LEFT JOIN visit_location_checks l ON l.company=v.company AND l.visit=v.id
        WHERE v.company=:company AND v.visit_date BETWEEN :week AND :end
        AND (:rep IS NULL OR (v.rep=:rep AND c.rep=:rep)) ORDER BY v.created DESC,v.rowid DESC""")
    default, targets = growth.targets(db, company, rep, week.isoformat(),postgres=postgres)
    return {'targets':targets,'default_target':default,'week':week.isoformat(), 'end':end.isoformat(), 'today':today().isoformat(),
            'target':targets[0]['target'] if rep and targets else default, 'location_required':visit_location.required(db, company,postgres=postgres),
            'plans':plans, 'visits':visits}


def add_item(db, company, user, data, *, postgres=False, scoped=False):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    if set(data) != {'customer','date'}:
        raise core.Problem(400, 'invalid_plan_fields')
    customer = core.field(data, 'customer')
    core.permitted_customer(db, company, user, 'rep', customer,postgres=postgres)
    try:
        visit_date = reports.date_option(core.field(data, 'date'))
        week = week_start(visit_date).isoformat()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_field_date') from None
    if visit_date < today():
        raise core.Problem(400, 'past_plan_date')
    plan = one( 'SELECT id,status FROM weekly_plans WHERE company=? AND rep=? AND week=?',
                    company, user['id'], week)
    if plan is None:
        plan_id = core.identifier()
        execute("INSERT INTO weekly_plans(company,id,rep,week,status) VALUES (?,?,?,?,'draft')",
                   (company, plan_id, user['id'], week))
    else:
        plan_id = plan['id']
        if plan['status'] != 'draft':
            raise core.Problem(409, 'plan_not_draft')
    if one( 'SELECT id FROM plan_items WHERE company=? AND plan=? AND customer=? AND visit_date=?',
                company, plan_id, customer, visit_date.isoformat()):
        raise core.Problem(409, 'duplicate_planned_visit')
    item = core.identifier()
    execute('INSERT INTO plan_items VALUES (?,?,?,?,?)', (company, item, plan_id, customer, visit_date.isoformat()))
    st.audit(db,company,user,'plan.item_added',item,postgres=postgres)
    return {'id':item, 'plan':plan_id, 'week':week}


def remove_item(db, company, user, item_id, *, postgres=False, scoped=False):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    item = one( """SELECT p.status FROM plan_items i JOIN weekly_plans p
                           ON p.company=i.company AND p.id=i.plan
                           WHERE i.company=? AND i.id=? AND p.rep=?""", company, item_id, user['id'])
    if item is None:
        raise core.Problem(404, 'plan_item_not_found')
    if item['status'] != 'draft':
        raise core.Problem(409, 'plan_not_draft')
    if postgres and scoped:
        execute('SELECT staff_remove_plan_item(?,?,?)',(company,user['id'],item_id))
    else:
        execute('DELETE FROM plan_items WHERE company=? AND id=?',(company,item_id))
        st.audit(db,company,user,'plan.item_removed',item_id,postgres=postgres)
    return {'id':item_id}


def transition(db, company, user, plan_id, action, data, *, postgres=False, scoped=False):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    if action == 'revise':
        if set(data) != {'note'}:
            raise core.Problem(400, 'invalid_plan_fields')
        note = core.field(data, 'note', 250)
    else:
        if data:
            raise core.Problem(400, 'invalid_plan_fields')
        note = None
    plan = one( 'SELECT rep,status FROM weekly_plans WHERE company=? AND id=?', company, plan_id)
    if plan is None or (action == 'submit' and plan['rep'] != user['id']):
        raise core.Problem(404, 'plan_not_found')
    expected, target = {'submit':('draft','submitted'), 'approve':('submitted','approved'),
                        'revise':('submitted','draft')}[action]
    if plan['status'] != expected:
        raise core.Problem(409, 'invalid_plan_stage')
    if action == 'submit' and not one( 'SELECT id FROM plan_items WHERE company=? AND plan=?',
                                         company, plan_id):
        raise core.Problem(409, 'plan_empty')
    execute('UPDATE weekly_plans SET status=?,review_note=? WHERE company=? AND id=?',
               (target, note, company, plan_id))
    st.audit(db,company,user,'plan.'+action,plan_id,{'plan':plan_id,'note':note},postgres=postgres)
    return {'id':plan_id, 'status':target}


def record_visit(db, company, user, data, *, postgres=False, scoped=False, verified_capture=None):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    if set(data) - {'customer','plan_item','notes','location'}:
        raise core.Problem(400, 'invalid_visit_fields')
    planned = data.get('plan_item')
    raw_notes = data.get('notes', '')
    if not isinstance(raw_notes, str) or len(raw_notes.strip()) > 250:
        raise core.Problem(400, 'invalid_notes')
    # Only an internal, server-validated tracking proof may override the recording day.
    day = today().isoformat() if verified_capture is None else verified_capture["day"]
    if planned is not None:
        if not isinstance(planned, str) or 'customer' in data:
            raise core.Problem(400, 'invalid_visit_fields')
        item = one( """SELECT i.customer,i.visit_date,p.status FROM plan_items i JOIN weekly_plans p
                               ON p.company=i.company AND p.id=i.plan WHERE i.company=? AND i.id=? AND p.rep=?""",
                        company, planned, user['id'])
        if item is None:
            raise core.Problem(404, 'plan_item_not_found')
        if item['status'] != 'approved' or item['visit_date'] != day:
            raise core.Problem(409, 'planned_visit_unavailable')
        if one( 'SELECT id FROM visits WHERE company=? AND plan_item=?', company, planned):
            raise core.Problem(409, 'planned_visit_completed')
        customer = item['customer']
    else:
        customer = core.field(data, 'customer')
    core.permitted_customer(db, company, user, 'rep', customer,postgres=postgres)
    validation = (visit_location.validate(db,company,customer,data.get('location'),postgres=postgres)
                  if verified_capture is None else verified_capture['validation'])
    visit = core.identifier()
    st.insert(db,'visits',('company','id','rep','customer','plan_item','notes','visit_date'),(company,visit,user['id'],customer,planned,raw_notes.strip(),day),postgres=postgres,scoped=scoped)
    visit_location.persist(db,company,customer,visit,validation,postgres=postgres)
    proof = {} if verified_capture is None else {'offline_event':verified_capture['event'],'captured_at':verified_capture['captured_at']}
    st.audit(db,company,user,'visit.recorded',visit,{'customer':customer,'visit':visit,**proof},postgres=postgres)
    return {'id':visit,'visit_date':day}
