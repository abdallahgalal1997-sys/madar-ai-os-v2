import csv
from datetime import datetime, timezone
from io import StringIO

from madar import core, reports, stock_custody


FIELDS = """
i.id,i.qty,i.reason,i.created,i.status,i.settled_qty,i.review_reason,i.reviewed_at,
reporter.email AS reporter,reviewer.email AS reviewer
"""
PEOPLE = """
JOIN users reporter ON reporter.id=i.reporter
LEFT JOIN users reviewer ON reviewer.id=i.reviewer
"""
ITEMS = 'SELECT ' + FIELDS + ' FROM stock_dispatch_incidents i ' + PEOPLE + ' WHERE i.company=? AND i.transfer=?'
REPORT_FROM = """
 FROM stock_dispatch_incidents i
 JOIN stock_transfers t ON t.company=i.company AND t.id=i.transfer
"""
REPORT_SCOPE = """
 WHERE i.company=:company AND i.created>=:start AND i.created<:end
   AND (:rep IS NULL OR t.rep=:rep)
   AND (:product IS NULL OR t.product=:product)
   AND (:status IS NULL OR i.status=:status)
"""


REPORT_ROWS = (
    'SELECT ' + FIELDS + ', i.transfer,p.name AS product,assignee.email AS rep' + REPORT_FROM + PEOPLE + """
    JOIN products p ON p.company=t.company AND p.id=t.product
    JOIN users assignee ON assignee.id=t.rep
    """ + REPORT_SCOPE + ' ORDER BY i.created DESC,i.rowid DESC'
)
CSV_COLUMNS = ('تاريخ البلاغ بتوقيت القاهرة','المندوب','الصنف','مرجع التحويل','مرجع البلاغ','الكمية المبلّغ عنها',
               'الكمية المسوّاة','الحالة','سبب البلاغ','تاريخ القرار بتوقيت القاهرة','سبب القرار')
STATUS_LABELS = {'pending':'بانتظار المراجعة','approved':'تمت التسوية','dismissed':'أُغلق من غير تسوية'}

def history(db, company, user, role, transfer, query):
    dispatch = stock_custody.permitted_dispatch(db, company, user, role, transfer)
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    items = core.rows(db, ITEMS + " ORDER BY (i.status='pending') DESC,i.rowid DESC LIMIT ? OFFSET ?",
                      company, transfer, reports.PAGE_SIZE, (page-1)*reports.PAGE_SIZE)
    count = core.one(db, 'SELECT COUNT(*) AS count FROM stock_dispatch_incidents WHERE company=? AND transfer=?',
                     company, transfer)['count']
    return {'items': items, 'count': count, 'page': page, 'page_size': reports.PAGE_SIZE, 'remaining': dispatch['remaining']}


def detail(db, company, user, role, transfer, incident):
    dispatch = stock_custody.permitted_dispatch(db, company, user, role, transfer)
    item = core.one(db, ITEMS + ' AND i.id=?', company, transfer, incident)
    if item is None:
        raise core.Problem(404, 'stock_incident_not_found')
    return {'item': dict(item), 'remaining': dispatch['remaining']}


def report_filters(db, company, role, query):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('from','to','rep','product','status','page'))
        first, last, start, end = reports.cairo_period(fields)
        page = int(fields.get('page', '1'))
        status = fields.get('status') or None
        if not 1 <= page <= 1_000_000 or status not in (None, 'pending', 'approved', 'dismissed'):
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    rep = fields.get('rep') or None
    product = fields.get('product') or None
    if rep and not core.one(db, "SELECT 1 FROM members WHERE company=? AND user_id=? AND role='rep'", company, rep):
        raise core.Problem(404, 'stock_location_not_found')
    if product and not core.one(db, 'SELECT 1 FROM products WHERE company=? AND id=?', company, product):
        raise core.Problem(404, 'product_not_found')

    params = dict(company=company,start=start,end=end,rep=rep,product=product,status=status)
    return params, first.isoformat(), last.isoformat(), page


def report(db, company, role, query):
    params, first, last, page = report_filters(db, company, role, query)
    params.update(size=reports.PAGE_SIZE,offset=(page-1)*reports.PAGE_SIZE)
    totals = dict(db.execute("""SELECT COUNT(*) AS cases,
                                COUNT(CASE WHEN i.status='pending' THEN 1 END) AS pending_cases,
                                COUNT(CASE WHEN i.status='approved' THEN 1 END) AS approved_cases,
                                COUNT(CASE WHEN i.status='dismissed' THEN 1 END) AS dismissed_cases,
                                COALESCE(SUM(i.qty),0) AS reported_qty,COALESCE(SUM(i.settled_qty),0) AS settled_qty,
                                COALESCE(SUM(CASE WHEN i.status='pending' THEN i.qty END),0) AS pending_qty"""
                             + REPORT_FROM + REPORT_SCOPE, params).fetchone())
    rows = db.execute(REPORT_ROWS + ' LIMIT :size OFFSET :offset', params)
    return {'items': [dict(row) for row in rows], 'totals': totals, 'count': totals['cases'], 'page': page,
            'page_size': reports.PAGE_SIZE, 'from': first, 'to': last}


def csv_text(value):
    if not value:
        return ''
    # Preserve user-entered strings as text when opened in a spreadsheet.
    if value.startswith(('\t','\r','\n')) or value.lstrip().startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def cairo_time(value):
    if value is None:
        return ''
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc).astimezone(reports.CAIRO).strftime('%Y-%m-%d %H:%M:%S')


def csv_report(db, company, role, query):
    params, first, last, _ = report_filters(db, company, role, query)
    rows = db.execute(REPORT_ROWS, params)
    return f'stock-dispatch-incidents-{first}-to-{last}.csv', csv_chunks(rows)


def csv_chunks(rows):
    buffer = StringIO(newline='')
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    yield buffer.getvalue().encode('utf-8-sig')
    while batch := rows.fetchmany(256):
        buffer.seek(0)
        buffer.truncate()
        for row in batch:
            writer.writerow((
                cairo_time(row['created']),csv_text(row['rep']),csv_text(row['product']),row['transfer'],row['id'],
                row['qty'],row['settled_qty'],STATUS_LABELS[row['status']],csv_text(row['reason']),
                cairo_time(row['reviewed_at']),csv_text(row['review_reason'])
            ))
        yield buffer.getvalue().encode('utf-8')


def report_details(dispatch, data):
    if not isinstance(data, dict) or set(data) != {'qty', 'reason'}:
        raise core.Problem(400, 'invalid_stock_incident')
    qty = core.integer(data, 'qty')
    reason = core.field(data, 'reason', 250)
    if qty > dispatch['remaining']:
        raise core.Problem(409, 'stock_dispatch_quantity_exceeded')
    return qty, reason


def review_details(dispatch, record, action, data):
    if action not in ('approve', 'dismiss') or not isinstance(data, dict):
        raise core.Problem(400, 'invalid_stock_incident')
    approved = action == 'approve'
    if set(data) != ({'qty', 'reason'} if approved else {'reason'}):
        raise core.Problem(400, 'invalid_stock_incident')
    reason = core.field(data, 'reason', 250)
    if record is None:
        raise core.Problem(404, 'stock_incident_not_found')
    if record['status'] != 'pending':
        raise core.Problem(409, 'stock_incident_reviewed')
    qty = core.integer(data, 'qty') if approved else 0
    if qty > min(record['qty'], dispatch['remaining']):
        raise core.Problem(409, 'stock_incident_quantity_exceeded')
    return ('approved' if approved else 'dismissed'), qty, reason


def create(db, company, user, role, transfer, data):
    if set(data) != {'qty', 'reason'}:
        raise core.Problem(400, 'invalid_stock_incident')
    dispatch = stock_custody.permitted_dispatch(db, company, user, role, transfer)
    qty, reason = report_details(dispatch, data)
    if core.one(db, """SELECT 1 FROM stock_dispatch_incidents
                        WHERE company=? AND transfer=? AND status='pending'""", company, transfer):
        raise core.Problem(409, 'stock_incident_pending')
    incident = core.identifier()
    db.execute("""INSERT INTO stock_dispatch_incidents(company,id,transfer,qty,reason,reporter)
                  VALUES(?,?,?,?,?,?)""", (company, incident, transfer, qty, reason, user['id']))
    core.audit(db, company, user['id'], 'stock_dispatch.incident_reported', incident)
    return {'id': incident, 'status': 'pending'}


def review(db, company, user, role, transfer, incident, action, data):
    core.require_role(role, 'owner')
    approved = action == 'approve'
    if set(data) != ({'qty', 'reason'} if approved else {'reason'}):
        raise core.Problem(400, 'invalid_stock_incident')
    reason = core.field(data, 'reason', 250)
    dispatch = stock_custody.permitted_dispatch(db, company, user, role, transfer)
    record = core.one(db, """SELECT qty,status FROM stock_dispatch_incidents
                              WHERE company=? AND transfer=? AND id=?""", company, transfer, incident)
    status, qty, reason = review_details(dispatch, record, action, data)
    if approved:
        db.execute('UPDATE products SET stock=stock-? WHERE company=? AND id=?',
                   (qty, company, dispatch['product']))
    db.execute("""UPDATE stock_dispatch_incidents
                     SET status=?,settled_qty=?,review_reason=?,reviewer=?,reviewed_at=CURRENT_TIMESTAMP
                   WHERE company=? AND id=?""", (status, qty, reason, user['id'], company, incident))
    core.audit(db, company, user['id'], 'stock_dispatch.incident_'+status, incident)
    return {'id': incident, 'status': status, 'settled_qty': qty, 'remaining': dispatch['remaining']-qty}
