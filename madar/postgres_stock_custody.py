"""Direct stock transfers and custody reconciliation for PostgreSQL 015."""
from collections import defaultdict
from contextlib import closing

from madar import core, master_access, postgres_migration, stock_custody


T = postgres_migration.Table
TABLES = (
    T('stock_custody', ('company','product','rep','stock','reserved'), ('company','product','rep'),
      integers=('stock','reserved')),
    T('stock_transfer_settings', ('company','approval'), ('company',), integers=('approval',)),
    T('stock_transfers', ('company','id','product','rep','direction','qty','status','actor','reviewer','created',
                          'reviewed_at','expected_on','schedule_revision','source_sequence'), ('company','id'),
      integers=('qty','schedule_revision','source_sequence'), timestamps=('created','reviewed_at'),
      nullable=('reviewer','reviewed_at','expected_on'), dates=('expected_on',), source_rowid=True),
)


def transfer_documents(db, *, includes_dispatch=False):
    documents = defaultdict(dict)
    if db.execute(f"""
        SELECT 1 FROM audit a JOIN stock_transfers t ON t.company=a.company AND t.id=a.subject
        WHERE (a.action='stock_dispatch.sent' AND NOT {includes_dispatch})
           OR (a.action='stock_transfer.posted' AND t.status<>'posted')
           OR (a.action='stock_transfer.rejected' AND t.status<>'rejected')
        LIMIT 1
    """).fetchone():
        raise ValueError('Stock transfer audit does not match a direct-transfer status.')
    for row in db.execute("""
        SELECT t.company,t.id,t.product,t.rep,t.direction,t.qty,t.status,t.actor,t.reviewer,t.expected_on,
               t.schedule_revision,m.role AS rep_role,a.role AS actor_role,r.role AS reviewer_role,
               t.reviewed_at IS NOT NULL AS reviewed,t.reviewed_at>=t.created AS review_ordered
        FROM stock_transfers t LEFT JOIN members m ON m.company=t.company AND m.user_id=t.rep
        LEFT JOIN members a ON a.company=t.company AND a.user_id=t.actor
        LEFT JOIN members r ON r.company=t.company AND r.user_id=t.reviewer
    """):
        company,identifier = row['company'],row['id']
        document = dict(row)
        allowed_actor = (document.pop('actor_role') in ('owner','accountant')
                         or (row['actor_role']=='rep' and row['actor']==row['rep'] and row['direction']=='return'))
        if not allowed_actor or document.pop('rep_role')!='rep' or not 1 <= row['qty'] <= 1_000_000_000:
            raise ValueError('A stock transfer has an invalid company representative, actor or quantity.')
        reviewed = document.pop('reviewed')
        reviewer_role = document.pop('reviewer_role')
        review_ordered = document.pop('review_ordered')
        if (row['status']=='pending' and (reviewed or row['reviewer'] is not None)
                or row['status']!='pending' and (not reviewed or not review_ordered or reviewer_role not in ('owner','accountant'))):
            raise ValueError('A stock transfer review does not match its status or company reviewer.')
        if row['direction']=='return' and (row['expected_on'] is not None or row['schedule_revision']):
            raise ValueError('A return cannot have a dispatch schedule.')
        if row['expected_on'] is not None:
            document['expected_on'] = str(row['expected_on'])
        document.pop('company')
        document.pop('id')
        documents[company][identifier] = document
    return documents


def metrics(db, company, transfers, *, postgres=False):
    marker = '%s' if postgres else '?'
    main = 'sales_main_stock_check' if postgres else 'main_stock'
    product = 'id' if postgres else 'product'
    custody = 'sales_stock_custody_check' if postgres else 'stock_custody'
    main_positions = {row[product]:{'stock':int(row['stock']),'reserved':int(row['reserved'])}
                      for row in db.execute(f'SELECT {product},stock,reserved FROM {main} WHERE company={marker}',(company,))}
    rep_positions = [dict(row) for row in db.execute(f"""
        SELECT product,rep,stock,reserved FROM {custody} WHERE company={marker} ORDER BY product,rep
    """,(company,))]
    for row in rep_positions:
        row['stock'] = int(row['stock'])
        row['reserved'] = int(row['reserved'])
    approval = db.execute(f'SELECT approval FROM stock_transfer_settings WHERE company={marker}',(company,)).fetchone()
    return {'main_stock':main_positions,'stock_custody':rep_positions,
            'stock_transfer_approval':bool(approval['approval']) if approval else True,
            'stock_transfers':transfers.get(company,{})}


# Staff staging writes use the existing custody contracts and sales transaction locks.
def _rep(db, company, actor, role, rep):
    from madar import postgres_storage as pg
    if rep == 'main':
        if role == 'rep':
            raise core.Problem(404,'stock_location_not_found')
        raise core.Problem(400,'invalid_stock_transfer')
    if (not isinstance(rep,str) or (role=='rep' and rep!=actor) or not pg.one(
            db,"SELECT 1 FROM members WHERE company=%s AND user_id=%s AND role='rep'",company,rep)):
        raise core.Problem(404,'stock_location_not_found')
    return rep


def _availability(db,company,product,rep,direction,qty,*,scoped):
    from madar import postgres_storage as pg, postgres_transactions as tx
    if not pg.one(db,'SELECT 1 FROM products WHERE company=%s AND id=%s',company,product):
        raise core.Problem(404,'product_not_found')
    position = tx._sale_location_balance(db,company,{'product':product,
                         'stock_rep':rep if direction=='return' else None},scoped=scoped)
    stock_custody.require_quantity(position,qty)


def _post_transfer(db,company,actor,transfer,*,scoped):
    from madar import postgres_transactions as tx, postgres_storage as pg
    product,rep,qty,direction = (transfer[k] for k in ('product','rep','qty','direction'))
    _availability(db,company,product,rep,direction,qty,scoped=scoped)
    reference=transfer['id']
    db.execute("""UPDATE stock_transfers SET status='posted',reviewer=%s,reviewed_at=date_trunc('second',clock_timestamp())
                  WHERE company=%s AND id=%s""",(actor,company,reference))
    if direction=='issue':
        db.execute('INSERT INTO stock_dispatches(company,transfer) VALUES (%s,%s)',(company,reference))
        status='in_transit'
    else:
        result=db.execute("""UPDATE stock_custody SET stock=stock-%s WHERE company=%s AND product=%s AND rep=%s
                             AND stock-reserved>=%s""",(qty,company,product,rep,qty))
        if result.rowcount!=1:
            raise core.Problem(409,'stock_short')
        status='posted'
    tx._reconciled_position(db,company,product,scoped=scoped)
    core.audit(db,company,actor,'stock_transfer.posted',reference,{'transfer':reference},backend=pg)
    if direction=='issue':
        core.audit(db,company,actor,'stock_dispatch.sent',reference,{'transfer':reference},backend=pg)
    return status


def _create_transfer(db,company,actor,role,rep,data,*,scoped):
    from madar import postgres_storage as pg, postgres_transactions as tx
    direction,product,qty,expected=stock_custody.transfer_details(role,data)
    _availability(db,company,product,rep,direction,qty,scoped=scoped)
    reference=core.identifier()
    db.execute("""INSERT INTO stock_transfers(company,id,product,rep,direction,qty,status,actor,created,
                                               expected_on,schedule_revision,source_sequence)
                  VALUES (%s,%s,%s,%s,%s,%s,'pending',%s,date_trunc('second',clock_timestamp()),%s,0,
                          COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM stock_transfers)))""",
               (company,reference,product,rep,direction,qty,actor,expected,tx._sale_sequence(db,company,'stock_transfers',scoped)))
    core.audit(db,company,actor,'stock_transfer.requested',reference,{'transfer':reference},backend=pg)
    setting=pg.one(db,'SELECT approval FROM stock_transfer_settings WHERE company=%s',company)
    status='pending'
    if role!='rep' and setting and not setting['approval']:
        status=_post_transfer(db,company,actor,dict(id=reference,product=product,rep=rep,direction=direction,qty=qty),scoped=scoped)
    return {'id':reference,'status':status}


def _transfer_record(db,company,reference,actor,role):
    from madar import postgres_storage as pg
    record=pg.one(db,"""SELECT id,product,rep,direction,qty,status,expected_on,schedule_revision
                        FROM stock_transfers WHERE company=%s AND id=%s""",company,reference)
    if record is None or (role=='rep' and record['rep']!=actor):
        raise core.Problem(404,'stock_transfer_not_found')
    return record


def _dispatch_progress(db,company,reference):
    from madar import postgres_storage as pg
    record=pg.one(db,"""SELECT product,rep,received::bigint,recovered::bigint,lost::bigint,remaining::bigint
                        FROM sales_dispatch_progress WHERE company=%s AND id=%s""",company,reference)
    if record is None:
        raise core.Problem(404,'stock_dispatch_not_found')
    return record


def _move_dispatch(db,company,actor,record,action,data,*,scoped):
    from madar import postgres_transactions as tx, postgres_storage as pg
    reference=record['id']
    dispatch=_dispatch_progress(db,company,reference)
    qty,note=stock_custody.movement_details(dispatch,action,data)
    tx._reconciled_position(db,company,record['product'],scoped=scoped)
    movement=core.identifier()
    db.execute("""INSERT INTO stock_dispatch_movements(company,id,transfer,kind,qty,actor,note,created,source_sequence)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,date_trunc('second',clock_timestamp()),
                          COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM stock_dispatch_movements)))""",
               (company,movement,reference,action,qty,actor,note,tx._sale_sequence(db,company,'stock_dispatch_movements',scoped)))
    if action=='receive':
        db.execute("""INSERT INTO stock_custody(company,product,rep,stock,reserved) VALUES (%s,%s,%s,%s,0)
                      ON CONFLICT (company,product,rep) DO UPDATE SET stock=stock_custody.stock+EXCLUDED.stock""",
                   (company,record['product'],record['rep'],qty))
    tx._reconciled_position(db,company,record['product'],scoped=scoped)
    core.audit(db,company,actor,'stock_dispatch.'+action,movement,
               {'transfer':reference,'movement':movement},backend=pg)
    return stock_custody.movement_result(reference,dispatch,action,qty)


def _reschedule(db,company,actor,record,data,*,scoped):
    from madar import postgres_storage as pg
    stock_custody.schedule_details(data)
    reference=record['id']
    if record['direction']!='issue':
        raise core.Problem(404,'stock_dispatch_not_found')
    progress=pg.one(db,'SELECT remaining FROM sales_dispatch_progress WHERE company=%s AND id=%s',company,reference)
    previous,expected,revision=stock_custody.schedule_change(
        {**record,'remaining':progress['remaining'] if progress else 0},data)
    if previous!=expected:
        if scoped:
            changed=pg.one(db,'SELECT staff_reschedule_dispatch(%s,%s,%s,%s::bigint,%s::date) AS changed',
                           company,actor,reference,data['revision'],expected)['changed']
        else:
            changed=db.execute("""UPDATE stock_transfers SET expected_on=%s,schedule_revision=%s
                                  WHERE company=%s AND id=%s AND schedule_revision=%s""",
                               (expected,revision,company,reference,data['revision'])).rowcount==1
        if not changed:
            raise core.Problem(409,'stock_schedule_changed')
        if not scoped:  # Scoped SQL function writes the audit/outbox atomically.
            core.audit(db,company,actor,'stock_dispatch.rescheduled',reference,
                       {'transfer':reference,'previous_expected_on':previous,'expected_on':expected},backend=pg)
    return {'id':reference,'expected_on':expected,'revision':revision}


def write_command(db,company,actor,key,route,data,*,reference=None,action=None,incident=None,incident_route=False,scoped=False):
    from madar import postgres_transactions as tx, postgres_storage as pg, postgres_write
    roles=(('owner',) if action else ('owner','accountant','rep')) if incident_route else ('rep',) if action=='receive' else ('owner','accountant') if action else ('owner','accountant','rep')
    role=postgres_write._require_member(db,company,actor,*roles)
    if not isinstance(data,dict):
        raise core.Problem(400,'invalid_stock_transfer')
    master_access.require_command(tx.effective_access(db,company,actor,role),route,data)
    if incident_route:
        from madar import postgres_dispatch_incidents
        def execute():
            return postgres_dispatch_incidents.execute(db,company,actor,role,reference,incident,action,data,scoped=scoped)
    elif reference is None:
        batch=route.endswith('/batch')
        items=stock_custody.batch_details(role,data) if batch else [data]
        for item in items:
            stock_custody.transfer_details(role,item)
        rep=_rep(db,company,actor,role,data['rep'])

        def execute():
            results=[_create_transfer(db,company,actor,role,rep,item,scoped=scoped) for item in items]
            if not batch:
                return results[0]
            core.audit(db,company,actor,'stock_transfer.batch_requested',results[0]['id'],
                       {'transfer':results[0]['id'],'transfers':[r['id'] for r in results]},backend=pg)
            return {'transfers':results,'count':len(results)}
    else:
        record=_transfer_record(db,company,reference,actor,role)

        def execute():
            if action=='schedule':
                return _reschedule(db,company,actor,record,data,scoped=scoped)
            if action in ('receive','recover'):
                return _move_dispatch(db,company,actor,record,action,data,scoped=scoped)
            if action not in ('approve','reject') or data:
                raise core.Problem(400,'invalid_stock_transfer')
            if record['status']!='pending':
                raise core.Problem(409,'stock_transfer_reviewed')
            if action=='approve':
                status=_post_transfer(db,company,actor,record,scoped=scoped)
            else:
                db.execute("""UPDATE stock_transfers SET status='rejected',reviewer=%s,reviewed_at=date_trunc('second',clock_timestamp())
                              WHERE company=%s AND id=%s""",(actor,company,reference))
                core.audit(db,company,actor,'stock_transfer.rejected',reference,{'transfer':reference},backend=pg)
                status='rejected'
            return {'id':reference,'status':status}
    return core.command(db,company,{'id':actor},key,route,data,execute,backend=pg)


def write_staged(dsn,schema,company,actor,key,route,data,**scope):
    from madar import postgres_transactions as tx, postgres_storage as pg
    tx._test_scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema)
        return write_command(db,company,actor,key,route,data,**scope)


def staff_transfers(db,company,rep):
    from madar import postgres_storage as pg
    return pg.rows(db,"""SELECT t.id,t.rep,t.product,p.name AS product_name,t.direction,t.qty,
               COALESCE(d.received,CASE WHEN t.status='posted' AND t.direction='issue' THEN t.qty ELSE 0 END)::bigint AS received,
               COALESCE(d.recovered,0)::bigint AS recovered,COALESCE(d.lost,0)::bigint AS lost,
               COALESCE(d.remaining,0)::bigint AS remaining,t.expected_on::text,t.schedule_revision,
               EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id) AS has_incidents,
               EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id AND i.status='pending') AS pending_incident,
               CASE WHEN d.remaining>0 AND d.remaining=d.qty THEN 'in_transit'
                    WHEN d.remaining>0 THEN 'partial' WHEN d.recovered>0 OR d.lost>0 THEN 'closed'
                    ELSE t.status END AS status
        FROM stock_transfers t JOIN products p ON p.company=t.company AND p.id=t.product
        LEFT JOIN sales_dispatch_progress d ON d.company=t.company AND d.id=t.id
        WHERE t.company=%s AND (%s::text IS NULL OR t.rep=%s)
        ORDER BY t.source_sequence DESC LIMIT 100""",company,rep,rep)


def staff_history(db, company, actor, role, query):
    """Paginated staging projection of the legacy history and schedule buckets."""
    from datetime import datetime
    from madar import postgres_storage as pg, reports
    try:
        fields = reports.query_fields(query, ('page','status','schedule','incident','product'))
        page = int(fields.get('page','1'))
        status = fields.get('status','all')
        schedule = fields.get('schedule','all')
        incident = fields.get('incident','all')
        if (not 1 <= page <= 1_000_000 or status not in ('all',*stock_custody.TRANSFER_STATES)
                or schedule not in ('all','open',*stock_custody.SCHEDULE_STATES)
                or incident not in ('all','pending')):
            raise ValueError()
    except ValueError:
        raise core.Problem(400,'invalid_report_filter') from None
    product = fields.get('product')
    if product is not None and not pg.one(db,'SELECT 1 FROM products WHERE company=%s AND id=%s',company,product):
        raise core.Problem(404,'product_not_found')
    today = datetime.now(reports.CAIRO).date().isoformat()
    params = dict(company=company,own=actor if role=='rep' else None,product=product,today=today,
                  status=status,schedule=schedule,incident=incident,size=reports.PAGE_SIZE,offset=(page-1)*reports.PAGE_SIZE)
    scope = """WITH transfers AS (
      SELECT t.id,t.rep,t.product,p.name AS product_name,t.direction,t.qty,t.source_sequence,
             COALESCE(d.received,CASE WHEN t.status='posted' AND t.direction='issue' THEN t.qty ELSE 0 END)::bigint AS received,
             COALESCE(d.recovered,0)::bigint AS recovered,COALESCE(d.lost,0)::bigint AS lost,
             COALESCE(d.remaining,0)::bigint AS remaining,t.expected_on::text,t.schedule_revision,
             EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id) AS has_incidents,
             EXISTS(SELECT 1 FROM stock_dispatch_incidents i WHERE i.company=t.company AND i.transfer=t.id AND i.status='pending') AS pending_incident,
             CASE WHEN d.remaining>0 AND d.remaining=d.qty THEN 'in_transit' WHEN d.remaining>0 THEN 'partial'
                  WHEN d.recovered>0 OR d.lost>0 THEN 'closed' ELSE t.status END AS status,
             CASE WHEN COALESCE(d.remaining,0)<=0 THEN NULL WHEN t.expected_on IS NULL THEN 'unscheduled'
                  WHEN t.expected_on<%(today)s::date THEN 'late' WHEN t.expected_on=%(today)s::date THEN 'today'
                  ELSE 'upcoming' END AS schedule
        FROM stock_transfers t JOIN products p ON p.company=t.company AND p.id=t.product
        LEFT JOIN sales_dispatch_progress d ON d.company=t.company AND d.id=t.id
        WHERE t.company=%(company)s AND (%(own)s::text IS NULL OR t.rep=%(own)s)
          AND (%(product)s::text IS NULL OR t.product=%(product)s)
    ), subset AS (SELECT * FROM transfers WHERE (%(status)s='all' OR status=%(status)s)
                  AND (%(incident)s='all' OR pending_incident)) """
    filters = " WHERE (%(schedule)s='all' OR (%(schedule)s='open' AND schedule IS NOT NULL) OR schedule=%(schedule)s)"
    items = db.execute(scope+'SELECT * FROM subset'+filters+""" ORDER BY CASE WHEN schedule='late' THEN 0
            WHEN schedule='today' THEN 1 WHEN remaining>0 OR status='pending' THEN 2 ELSE 3 END,
            source_sequence DESC LIMIT %(size)s OFFSET %(offset)s""",params).fetchall()
    count = db.execute(scope+'SELECT COUNT(*) AS count FROM subset'+filters,params).fetchone()['count']
    summary = {state:dict(shipments=0,qty=0) for state in stock_custody.SCHEDULE_STATES}
    for row in db.execute(scope+'SELECT schedule,COUNT(*) AS shipments,SUM(remaining)::bigint AS qty FROM subset WHERE schedule IS NOT NULL GROUP BY schedule',params):
        summary[row['schedule']] = dict(shipments=row['shipments'],qty=row['qty'])
    return dict(items=items,count=count,page=page,page_size=reports.PAGE_SIZE,summary=summary,as_of=today)
