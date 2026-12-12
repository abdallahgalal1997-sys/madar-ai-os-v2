from datetime import datetime

from madar import core, reports


SCHEDULE_STATES = ('late', 'today', 'upcoming', 'unscheduled')
TRANSFER_STATES = ('pending', 'in_transit', 'partial', 'posted', 'closed', 'rejected')


def validate_location(db, company, location, own_rep=None):
    if location == 'main':
        if own_rep is not None:
            raise core.Problem(404, 'stock_location_not_found')
        return None
    if (not isinstance(location, str) or (own_rep is not None and location != own_rep)
            or core.one(db, "SELECT 1 FROM members WHERE company=? AND user_id=? AND role='rep'",
                        company, location) is None):
        raise core.Problem(404, 'stock_location_not_found')
    return location


def position(db, company, product, rep=None):
    if rep is None:
        row = core.one(db, 'SELECT stock,reserved FROM main_stock WHERE company=? AND product=?', company, product)
    else:
        row = core.one(db, 'SELECT stock,reserved FROM stock_custody WHERE company=? AND product=? AND rep=?',
                       company, product, rep)
    return dict(row) if row else {'stock': 0, 'reserved': 0}


def require_available(db, company, product, qty, rep=None, *, reserved=False):
    current = position(db, company, product, rep)
    require_quantity(current, qty, reserved=reserved)


def require_quantity(current, qty, *, reserved=False):
    available = current['reserved'] if reserved else current['stock'] - current['reserved']
    if available < qty:
        raise core.Problem(409, 'stock_short')


def receive(db, company, product, rep, qty):
    if rep is not None and qty:
        db.execute("""INSERT INTO stock_custody(company,product,rep,stock) VALUES(?,?,?,?)
                      ON CONFLICT(company,product,rep) DO UPDATE SET stock=stock+excluded.stock""",
                   (company, product, rep, qty))


def change(db, company, product, rep, *, stock=0, reserved=0):
    if rep is not None:
        db.execute('UPDATE stock_custody SET stock=stock+?,reserved=reserved+? WHERE company=? AND product=? AND rep=?',
                   (stock, reserved, company, product, rep))


def approval_required(db, company, *, postgres=False):
    if postgres:
        row=db.execute('SELECT approval FROM stock_transfer_settings WHERE company=%s',(company,)).fetchone()
    else:
        row = core.one(db, 'SELECT approval FROM stock_transfer_settings WHERE company=?', company)
    return row is None or bool(row['approval'])


def configure(db, company, user, role, data, *, postgres=False):
    core.require_role(role, 'owner')
    if set(data) != {'approval'} or type(data['approval']) is not bool:
        raise core.Problem(400, 'invalid_stock_transfer_settings')
    if approval_required(db,company,postgres=postgres) != data['approval']:
        if postgres:
            from madar import postgres_storage as backend
        else:
            from madar import storage as backend
        statement = """INSERT INTO stock_transfer_settings VALUES(?,?)
                      ON CONFLICT(company) DO UPDATE SET approval=excluded.approval"""
        db.execute(statement.replace('?','%s') if postgres else statement,(company,int(data['approval'])))
        core.audit(db, company, user['id'], 'stock_transfer.settings_changed', company, data,backend=backend)
    return data


def workspace(db, company, user, role):
    own = user['id'] if role == 'rep' else None
    reps = core.rows(db, """SELECT u.id,u.email FROM members m JOIN users u ON u.id=m.user_id
                             WHERE m.company=? AND m.role='rep' AND (? IS NULL OR m.user_id=?)
                             ORDER BY u.email""", company, own, own)
    positions = core.rows(db, """SELECT product,rep,stock,reserved FROM stock_custody
                                  WHERE company=? AND (? IS NULL OR rep=?) AND stock>0
                                  ORDER BY rep,product""", company, own, own)
    if own is None:
        positions += core.rows(db, """SELECT product,'main' AS rep,stock,reserved FROM main_stock
                                       WHERE company=? ORDER BY product""", company)
    transit = core.rows(db, """SELECT rep,product,SUM(remaining) AS qty FROM stock_dispatch_progress
                                WHERE company=? AND remaining>0 AND (? IS NULL OR rep=?)
                                GROUP BY rep,product""", company, own, own)
    return {'reps': reps, 'positions': positions, 'transit': transit, 'approval': approval_required(db, company)}


def history(db, company, user, role, query, transfer=None):
    own = user['id'] if role == 'rep' else None
    today = datetime.now(reports.CAIRO).date().isoformat()
    try:
        fields = reports.query_fields(query, ('page', 'status', 'schedule', 'incident', 'product'))
        page = int(fields.get('page', '1'))
        status = fields.get('status', 'all')
        schedule = fields.get('schedule', 'all')
        incident = fields.get('incident', 'all')
        product = fields.get('product')
        if (not 1 <= page <= 1_000_000 or status not in ('all', *TRANSFER_STATES)
                or schedule not in ('all', 'open', *SCHEDULE_STATES) or incident not in ('all', 'pending')):
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    if product is not None and core.one(db, 'SELECT 1 FROM products WHERE company=? AND id=?', company, product) is None:
        raise core.Problem(404, 'product_not_found')
    scope = """
    WITH transfers AS (
        SELECT t.*, COALESCE(d.received,CASE WHEN t.status='posted' AND t.direction='issue' THEN t.qty ELSE 0 END) AS received,
               COALESCE(d.recovered,0) AS recovered,COALESCE(d.lost,0) AS lost,
               COALESCE(d.remaining,0) AS remaining,t.rowid AS sequence,
               EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id) AS has_incidents,
               EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id
                      AND i.status='pending') AS pending_incident,
               CASE WHEN d.remaining>0 AND d.remaining=d.qty THEN 'in_transit'
                    WHEN d.remaining>0 THEN 'partial'
                    WHEN d.recovered>0 OR d.lost>0 THEN 'closed'
                    ELSE t.status END AS progress,
               CASE WHEN COALESCE(d.remaining,0)<=0 THEN NULL
                    WHEN t.expected_on IS NULL THEN 'unscheduled'
                    WHEN t.expected_on<:today THEN 'late'
                    WHEN t.expected_on=:today THEN 'today'
                    ELSE 'upcoming' END AS schedule
          FROM stock_transfers t
          LEFT JOIN stock_dispatch_progress d ON d.company=t.company AND d.id=t.id
         WHERE t.company=:company AND (:own IS NULL OR t.rep=:own)
           AND (:transfer IS NULL OR t.id=:transfer)
           AND (:product IS NULL OR t.product=:product)
    ),
    status_subset AS (
        SELECT * FROM transfers WHERE (:status='all' OR progress=:status)
           AND (:incident='all' OR pending_incident)
    )
    """
    params = dict(company=company, own=own, transfer=transfer, product=product, today=today, status=status, schedule=schedule, incident=incident,
                  size=reports.PAGE_SIZE, offset=(page-1)*reports.PAGE_SIZE)
    filters = """ WHERE (:schedule='all' OR (:schedule='open' AND t.schedule IS NOT NULL) OR t.schedule=:schedule)"""
    items = db.execute(scope + """SELECT t.id,t.rep,t.direction,t.qty,t.progress AS status,t.created,t.reviewed_at,
                                         t.received,t.recovered,t.lost,t.remaining,t.has_incidents,t.pending_incident,t.expected_on,t.schedule_revision,t.schedule,
                                         p.name AS product,actor.email AS actor,reviewer.email AS reviewer
                                    FROM status_subset t JOIN products p ON p.company=t.company AND p.id=t.product
                                    JOIN users actor ON actor.id=t.actor LEFT JOIN users reviewer ON reviewer.id=t.reviewer"""
                       + filters + """ ORDER BY CASE WHEN t.schedule='late' THEN 0 WHEN t.schedule='today' THEN 1
                                                     WHEN t.remaining>0 OR t.status='pending' THEN 2 ELSE 3 END,
                                                t.sequence DESC LIMIT :size OFFSET :offset""", params)
    items = [dict(item) for item in items]
    if transfer is not None:
        if not items:
            raise core.Problem(404, 'stock_transfer_not_found')
        return items[0]
    count = db.execute(scope + 'SELECT COUNT(*) FROM status_subset t' + filters, params).fetchone()[0]
    buckets = db.execute(scope + """SELECT schedule, COUNT(*) AS shipments, SUM(remaining) AS qty
                                       FROM status_subset WHERE schedule IS NOT NULL GROUP BY schedule""", params)
    summary = {state: {'shipments': 0, 'qty': 0} for state in SCHEDULE_STATES}
    for bucket in buckets:
        summary[bucket['schedule']] = {'shipments': bucket['shipments'], 'qty': bucket['qty']}
    return {'items': items, 'count': count, 'page': page, 'page_size': reports.PAGE_SIZE,
            'summary': summary, 'as_of': today}


def expected_date(value):
    if value is None or value == '':
        return None
    try:
        return reports.date_option(value).isoformat()
    except (ValueError, TypeError):
        raise core.Problem(400, 'invalid_stock_expected_date') from None


def schedule_details(data):
    if set(data) != {'expected_on', 'revision'} or type(data['revision']) is not int or data['revision'] < 0:
        raise core.Problem(400, 'invalid_stock_expected_date')
    return expected_date(data['expected_on'])


def schedule_change(record, data):
    expected_on = schedule_details(data)
    if record is None:
        raise core.Problem(404, 'stock_dispatch_not_found')
    if record['status'] != 'pending' and record['remaining'] == 0:
        raise core.Problem(409, 'stock_dispatch_closed')
    revision = record['schedule_revision']
    if revision != data['revision']:
        raise core.Problem(409, 'stock_schedule_changed')
    previous = str(record['expected_on']) if record['expected_on'] is not None else None
    return previous, expected_on, revision + (previous != expected_on)


def reschedule(db, company, user, role, transfer_id, data):
    core.require_role(role, 'owner', 'accountant')
    schedule_details(data)
    record = core.one(db, """SELECT t.expected_on,t.schedule_revision,t.status,COALESCE(d.remaining,0) AS remaining
                               FROM stock_transfers t LEFT JOIN stock_dispatch_progress d ON d.company=t.company AND d.id=t.id
                              WHERE t.company=? AND t.id=? AND t.direction='issue'""", company, transfer_id)
    previous, expected_on, revision = schedule_change(record, data)
    if previous != expected_on:
        db.execute('UPDATE stock_transfers SET expected_on=?,schedule_revision=? WHERE company=? AND id=?',
                   (expected_on, revision, company, transfer_id))
        core.audit(db, company, user['id'], 'stock_dispatch.rescheduled', transfer_id,
                   {'previous_expected_on':previous, 'expected_on':expected_on})
    return {'id':transfer_id, 'expected_on':expected_on, 'revision':revision}


def post(db, company, user, transfer):
    product, qty, rep = (transfer[key] for key in ('product', 'qty', 'rep'))
    if transfer['direction'] == 'issue':
        require_available(db, company, product, qty)
        db.execute('INSERT INTO stock_dispatches VALUES(?,?)', (company, transfer['id']))
        status = 'in_transit'
    else:
        require_available(db, company, product, qty, rep)
        change(db, company, product, rep, stock=-qty)
        status = 'posted'
    db.execute("""UPDATE stock_transfers SET status='posted',reviewer=?,reviewed_at=CURRENT_TIMESTAMP
                   WHERE company=? AND id=?""", (user['id'], company, transfer['id']))
    core.audit(db, company, user['id'], 'stock_transfer.posted', transfer['id'])
    if transfer['direction'] == 'issue':
        core.audit(db, company, user['id'], 'stock_dispatch.sent', transfer['id'])
    return status


def transfer_details(role, data):
    direction = data.get('direction')
    fields = {'product', 'rep', 'direction', 'qty'}
    if not fields.issubset(data) or set(data) - (fields | {'expected_on'}) or direction not in ('issue', 'return'):
        raise core.Problem(400, 'invalid_stock_transfer')
    if direction == 'return' and 'expected_on' in data:
        raise core.Problem(400, 'invalid_stock_transfer')
    if role == 'rep' and direction != 'return':
        raise core.Problem(403, 'forbidden')
    return direction, core.field(data,'product'), core.integer(data,'qty'), expected_date(data.get('expected_on'))


def create(db, company, user, role, data):
    direction, product, qty, expected_on = transfer_details(role,data)
    rep = validate_location(db, company, data['rep'], user['id'] if role == 'rep' else None)
    if rep is None:
        raise core.Problem(400, 'invalid_stock_transfer')
    if core.one(db, 'SELECT 1 FROM products WHERE company=? AND id=?', company, product) is None:
        raise core.Problem(404, 'product_not_found')
    require_available(db, company, product, qty, rep if direction == 'return' else None)
    transfer = dict(id=core.identifier(), product=product, rep=rep, direction=direction, qty=qty)
    db.execute("""INSERT INTO stock_transfers(company,id,product,rep,direction,qty,status,actor,expected_on)
                  VALUES(?,?,?,?,?,?,'pending',?,?)""", (company, transfer['id'], product, rep, direction, qty, user['id'], expected_on))
    core.audit(db, company, user['id'], 'stock_transfer.requested', transfer['id'])
    if role == 'rep' or approval_required(db, company):
        return {'id': transfer['id'], 'status': 'pending'}
    return {'id': transfer['id'], 'status': post(db, company, user, transfer)}


def review(db, company, user, role, transfer_id, action, data):
    core.require_role(role, 'owner', 'accountant')
    if data:
        raise core.Problem(400, 'invalid_stock_transfer')
    transfer = core.one(db, 'SELECT * FROM stock_transfers WHERE company=? AND id=?', company, transfer_id)
    if transfer is None:
        raise core.Problem(404, 'stock_transfer_not_found')
    if transfer['status'] != 'pending':
        raise core.Problem(409, 'stock_transfer_reviewed')
    if action == 'approve':
        status = post(db, company, user, transfer)
    else:
        db.execute("""UPDATE stock_transfers SET status='rejected',reviewer=?,reviewed_at=CURRENT_TIMESTAMP
                       WHERE company=? AND id=?""", (user['id'], company, transfer_id))
        core.audit(db, company, user['id'], 'stock_transfer.rejected', transfer_id)
        status = 'rejected'
    return {'id': transfer_id, 'status': status}


def permitted_dispatch(db, company, user, role, transfer_id):
    dispatch = core.one(db, 'SELECT rep,product,remaining,received,recovered,lost FROM stock_dispatch_progress WHERE company=? AND id=?',
                        company, transfer_id)
    if dispatch is None or (role == 'rep' and dispatch['rep'] != user['id']):
        raise core.Problem(404, 'stock_dispatch_not_found')
    return dispatch


def move_dispatch(db, company, user, role, transfer_id, action, data):
    allowed = ('rep',) if action == 'receive' else ('owner', 'accountant')
    core.require_role(role, *allowed)
    dispatch = permitted_dispatch(db, company, user, role, transfer_id)
    qty, note = movement_details(dispatch,action,data)
    movement = core.identifier()
    db.execute("""INSERT INTO stock_dispatch_movements(company,id,transfer,kind,qty,actor,note)
                  VALUES(?,?,?,?,?,?,?)""", (company, movement, transfer_id, action, qty, user['id'], note))
    if action == 'receive':
        receive(db, company, dispatch['product'], dispatch['rep'], qty)
    core.audit(db, company, user['id'], 'stock_dispatch.'+action, movement)
    return movement_result(transfer_id,dispatch,action,qty)


def movement_details(dispatch, action, data):
    if set(data) - {'qty', 'note'}:
        raise core.Problem(400, 'invalid_stock_transfer')
    qty = core.integer(data, 'qty')
    note = data.get('note', '')
    if not isinstance(note, str) or len(note.strip())>250 or (action == 'recover' and not note.strip()):
        raise core.Problem(400, 'invalid_stock_dispatch_note')
    if qty > dispatch['remaining']:
        raise core.Problem(409, 'stock_dispatch_quantity_exceeded')
    return qty, note.strip()


def movement_result(transfer_id, dispatch, action, qty):
    received = dispatch['received']
    recovered = dispatch['recovered']
    if action == 'receive':
        received += qty
    else:
        recovered += qty
    remaining = dispatch['remaining'] - qty
    status = 'partial' if remaining else ('closed' if recovered or dispatch['lost'] else 'posted')
    return {'id': transfer_id, 'status': status, 'received': received, 'recovered': recovered, 'remaining': remaining}


def batch_details(role,data):
    core.require_role(role, 'owner', 'accountant', 'rep')
    if not {'rep','direction','items'} <= set(data) or set(data)-{'rep','direction','items','expected_on'}:
        raise core.Problem(400,'invalid_stock_transfer')
    items=data['items']
    if not isinstance(items,list) or not 1<=len(items)<=30:
        raise core.Problem(400,'invalid_stock_transfer')
    direction=data['direction']
    if direction not in ('issue','return') or ('expected_on' in data and direction!='issue'):
        raise core.Problem(400,'invalid_stock_transfer')
    if role=='rep' and direction!='return': raise core.Problem(403,'forbidden')
    seen=set()
    for item in items:
        if not isinstance(item,dict) or set(item)!={'product','qty'}:
            raise core.Problem(400,'invalid_stock_transfer')
        product=core.field(item,'product')
        if product in seen: raise core.Problem(400,'invalid_stock_transfer')
        seen.add(product)
        core.integer(item,'qty')
    common={k:v for k,v in data.items() if k!='items'}
    return [{**common,**item} for item in items]


def create_batch(db, company, user, role, data):
    """One atomic command, existing independent transfer records per product."""
    records_data = batch_details(role,data)
    rep=validate_location(db,company,data['rep'],user['id'] if role=='rep' else None)
    if rep is None: raise core.Problem(400,'invalid_stock_transfer')
    for item in records_data:
        product,qty = core.field(item,'product'),item['qty']
        if not core.one(db,'SELECT 1 FROM products WHERE company=? AND id=?',company,product):
            raise core.Problem(404,'product_not_found')
        require_available(db,company,product,qty,rep if data['direction']=='return' else None)
    # The HTTP write transaction rolls back the whole command on any failure.
    records=[create(db,company,user,role,item) for item in records_data]
    core.audit(db,company,user['id'],'stock_transfer.batch_requested',records[0]['id'],{'transfers':[r['id'] for r in records]})
    return {'transfers':records,'count':len(records)}
