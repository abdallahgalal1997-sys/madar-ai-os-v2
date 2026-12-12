"""Stock incident lifecycle in isolated PostgreSQL staging; no production cutover."""
from madar import core, stock_dispatch_incidents as contract, reports


def permitted(db, company, actor, role, transfer):
    from madar import postgres_storage as pg
    record = pg.one(db, '''SELECT product,rep,remaining::bigint FROM sales_dispatch_progress
                          WHERE company=%s AND id=%s''', company, transfer)
    if record is None or (role == 'rep' and record['rep'] != actor):
        raise core.Problem(404, 'stock_dispatch_not_found')
    return record


def execute(db, company, actor, role, transfer, incident, action, data, *, scoped):
    from madar import postgres_storage as pg, postgres_transactions as tx
    if action:
        core.require_role(role, 'owner')
    dispatch = permitted(db, company, actor, role, transfer)
    if not action:
        qty, reason = contract.report_details(dispatch, data)
        if pg.one(db, "SELECT id FROM stock_dispatch_incidents WHERE company=%s AND transfer=%s AND status='pending'", company, transfer):
            raise core.Problem(409, 'stock_incident_pending')
        incident = core.identifier()
        db.execute('''INSERT INTO stock_dispatch_incidents(company,id,transfer,qty,reason,reporter,created,status,settled_qty,source_sequence)
                      VALUES (%s,%s,%s,%s,%s,%s,date_trunc('second',clock_timestamp()),'pending',0,
                      COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM stock_dispatch_incidents)))''',
                   (company,incident,transfer,qty,reason,actor,tx._sale_sequence(db,company,'stock_dispatch_incidents',scoped)))
        core.audit(db,company,actor,'stock_dispatch.incident_reported',incident,
                   {'incident':incident,'transfer':transfer},backend=pg)
        return {'id':incident,'status':'pending'}
    record = pg.one(db, 'SELECT qty,status FROM stock_dispatch_incidents WHERE company=%s AND transfer=%s AND id=%s',
                    company,transfer,incident)
    status,qty,reason = contract.review_details(dispatch,record,action,data)
    if qty:
        tx._reconciled_position(db,company,dispatch['product'],scoped=scoped)
        if db.execute('UPDATE products SET stock=stock-%s WHERE company=%s AND id=%s AND stock-reserved>=%s',
                      (qty,company,dispatch['product'],qty)).rowcount != 1:
            raise core.Problem(409,'postgres_stock_reconciliation_required')
    if db.execute('''UPDATE stock_dispatch_incidents SET status=%s,settled_qty=%s,review_reason=%s,
                     reviewer=%s,reviewed_at=date_trunc('second',clock_timestamp())
                     WHERE company=%s AND transfer=%s AND id=%s AND status='pending' ''',
                  (status,qty,reason,actor,company,transfer,incident)).rowcount != 1:
        raise core.Problem(409,'stock_incident_reviewed')
    if qty:
        tx._reconciled_position(db,company,dispatch['product'],scoped=scoped)
    core.audit(db,company,actor,'stock_dispatch.incident_'+status,incident,
               {'incident':incident,'transfer':transfer},backend=pg)
    return {'id':incident,'status':status,'settled_qty':qty,'remaining':dispatch['remaining']-qty}


# Match the legacy read contract, including UTC text used by the browser.
FIELDS = '''i.id,i.qty,i.reason,to_char(i.created AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS') AS created,
            i.status,i.settled_qty,i.review_reason,
            to_char(i.reviewed_at AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS') AS reviewed_at,
            reporter.email AS reporter,reviewer.email AS reviewer'''
PEOPLE = ''' JOIN users reporter ON reporter.id=i.reporter LEFT JOIN users reviewer ON reviewer.id=i.reviewer '''
ITEMS = 'SELECT '+FIELDS+' FROM stock_dispatch_incidents i '+PEOPLE+' WHERE i.company=%s AND i.transfer=%s'


def read(db,company,actor,role,transfer,incident,query):
    from madar import postgres_storage as pg
    dispatch=permitted(db,company,actor,role,transfer)
    if incident:
        if query:
            raise core.Problem(400,'unexpected_query')
        item=pg.one(db,ITEMS+' AND i.id=%s',company,transfer,incident)
        if item is None:
            raise core.Problem(404,'stock_incident_not_found')
        return {'item':item,'remaining':dispatch['remaining']}
    try:
        page=int(reports.query_fields(query,('page',)).get('page','1'))
        if not 1<=page<=1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400,'invalid_report_filter') from None
    items=pg.rows(db,ITEMS+" ORDER BY (i.status='pending') DESC,i.source_sequence DESC LIMIT %s OFFSET %s",
                  company,transfer,reports.PAGE_SIZE,(page-1)*reports.PAGE_SIZE)
    count=pg.one(db,'SELECT COUNT(*) AS count FROM stock_dispatch_incidents WHERE company=%s AND transfer=%s',company,transfer)['count']
    return {'items':items,'count':count,'page':page,'page_size':reports.PAGE_SIZE,'remaining':dispatch['remaining']}


def report_scope(db,company,role,query):
    from madar import postgres_storage as pg
    core.require_role(role,'owner','accountant')
    try:
        fields=reports.query_fields(query,('from','to','rep','product','status','page'))
        first,last,start,end=reports.cairo_period(fields)
        page=int(fields.get('page','1'))
        status=fields.get('status') or None
        if not 1<=page<=1_000_000 or status not in (None,'pending','approved','dismissed'):
            raise ValueError()
    except (ValueError,OverflowError):
        raise core.Problem(400,'invalid_report_filter') from None
    rep,product=fields.get('rep') or None,fields.get('product') or None
    if rep and not pg.one(db,"SELECT 1 FROM members WHERE company=%s AND user_id=%s AND role='rep'",company,rep):
        raise core.Problem(404,'stock_location_not_found')
    if product and not pg.one(db,'SELECT 1 FROM products WHERE company=%s AND id=%s',company,product):
        raise core.Problem(404,'product_not_found')
    source=''' FROM stock_dispatch_incidents i JOIN stock_transfers t ON t.company=i.company AND t.id=i.transfer '''
    where=''' WHERE i.company=%s AND i.created>=%s::timestamptz AND i.created<%s::timestamptz
             AND (%s::text IS NULL OR t.rep=%s) AND (%s::text IS NULL OR t.product=%s)
             AND (%s::text IS NULL OR i.status=%s)'''
    params=(company,start+'+00',end+'+00',rep,rep,product,product,status,status)
    return first,last,page,source,where,params


def report_rows(source,where):
    return 'SELECT '+FIELDS+',i.transfer,p.name AS product,assignee.email AS rep'+source+PEOPLE+'''
                JOIN products p ON p.company=t.company AND p.id=t.product JOIN users assignee ON assignee.id=t.rep'''+where+ ' ORDER BY i.created DESC,i.source_sequence DESC'


def csv_report(db,company,role,query):
    first,last,_,source,where,params=report_scope(db,company,role,query)
    rows=db.execute(report_rows(source,where),params)
    return f'stock-dispatch-incidents-{first.isoformat()}-to-{last.isoformat()}.csv', contract.csv_chunks(rows)


def report(db,company,role,query):
    from madar import postgres_storage as pg
    first,last,page,source,where,params=report_scope(db,company,role,query)
    totals=pg.one(db,'''SELECT COUNT(*) AS cases, COUNT(*) FILTER (WHERE i.status='pending') AS pending_cases,
                COUNT(*) FILTER (WHERE i.status='approved') AS approved_cases,
                COUNT(*) FILTER (WHERE i.status='dismissed') AS dismissed_cases,
                COALESCE(SUM(i.qty),0)::bigint AS reported_qty,COALESCE(SUM(i.settled_qty),0)::bigint AS settled_qty,
                COALESCE(SUM(i.qty) FILTER (WHERE i.status='pending'),0)::bigint AS pending_qty'''+source+where,*params)
    rows=pg.rows(db,report_rows(source,where)+' LIMIT %s OFFSET %s',*params,reports.PAGE_SIZE,(page-1)*reports.PAGE_SIZE)
    return {'items':rows,'totals':totals,'count':totals['cases'],'page':page,'page_size':reports.PAGE_SIZE,
            'from':first.isoformat(),'to':last.isoformat()}
