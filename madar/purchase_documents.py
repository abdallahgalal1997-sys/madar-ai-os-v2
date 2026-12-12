from datetime import datetime

from madar import core, procurement, purchase_orders, reports, procurement_storage as st

MAX_LINES = 30

HEADERS = f"""
WITH headers AS (
    SELECT company,id,supplier,note,created,expected_on,schedule_revision,1 AS grouped
      FROM purchase_documents WHERE company=:company
    UNION ALL
    SELECT o.company,o.id,o.supplier,o.note,o.created,o.expected_on,o.schedule_revision,0
      FROM purchase_orders o
     WHERE o.company=:company AND NOT EXISTS (
          SELECT 1 FROM purchase_document_lines l WHERE l.company=o.company AND l.order_id=o.id
     )
),
open_documents AS (
    SELECT DISTINCT COALESCE(l.document,o.id) AS id
      FROM purchase_orders o
      LEFT JOIN purchase_document_lines l ON l.company=o.company AND l.order_id=o.id
     WHERE o.company=:company AND o.cancelled_at IS NULL AND o.qty>{purchase_orders.RECEIVED_QTY}
),
scheduled AS (
    SELECT h.*,CASE
             WHEN d.id IS NULL THEN 'closed'
             WHEN h.expected_on IS NULL THEN 'unscheduled'
             WHEN h.expected_on<:today THEN 'late'
             WHEN h.expected_on=:today THEN 'today'
             ELSE 'upcoming'
           END AS schedule
      FROM headers h LEFT JOIN open_documents d ON d.id=h.id
)
"""

FILTER = """
WHERE (:supplier='' OR h.supplier=:supplier) AND (:filter='all'
       OR (:filter='open' AND h.schedule<>'closed')
       OR h.schedule=:filter)
"""

SCHEDULE_STATES = ('late','today','upcoming','unscheduled')


def cairo_today():
    return datetime.now(reports.CAIRO).date().isoformat()


def expected_date(value):
    if value in (None,''):
        return None
    try:
        return reports.date_option(value).isoformat()
    except (ValueError, TypeError, OverflowError):
        raise core.Problem(400,'invalid_purchase_expected_date') from None


def status(lines):
    if any(line['status'] == 'open' for line in lines):
        return 'open'
    if all(line['status'] == 'complete' for line in lines):
        return 'complete'
    return 'closed_partial' if any(line['received'] for line in lines) else 'cancelled'


def workspace(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner','accountant')
    try:
        fields = reports.query_fields(query, ('page','schedule','supplier'))
        page = int(fields.get('page','1'))
        schedule = fields.get('schedule','all')
        supplier = fields.get('supplier','')
        if not 1 <= page <= 1_000_000 or schedule not in ('all','open',*SCHEDULE_STATES):
            raise ValueError()
    except ValueError:
        raise core.Problem(400,'invalid_report_filter') from None
    if supplier and not st.one(db,'SELECT id FROM suppliers WHERE company=? AND id=?',(company,supplier),postgres=postgres):
        raise core.Problem(404,'supplier_not_found')
    today = cairo_today()
    params = dict(company=company,today=today,filter=schedule,supplier=supplier,size=reports.PAGE_SIZE,
                  offset=(page-1)*reports.PAGE_SIZE)
    counts = dict.fromkeys(SCHEDULE_STATES,0)
    for row in st.rows(db,HEADERS+"SELECT schedule,COUNT(*) AS count FROM scheduled WHERE schedule<>'closed' AND (:supplier='' OR supplier=:supplier) GROUP BY schedule",params,postgres=postgres):
        counts[row["schedule"]] = row["count"]
    count = st.scalar(db,HEADERS+'SELECT COUNT(*) FROM scheduled h '+FILTER,params,postgres=postgres)
    docs = st.rows(db,HEADERS+"""
        SELECT h.id,h.note,h.created,h.expected_on,h.schedule_revision,h.schedule,s.name AS supplier_name
          FROM scheduled h JOIN suppliers s ON s.company=h.company AND s.id=h.supplier
    """+FILTER+"""
         ORDER BY CASE WHEN :filter<>'all' AND h.expected_on IS NULL THEN 1 ELSE 0 END,
                  CASE WHEN :filter<>'all' THEN h.expected_on END,h.created DESC,h.id
         LIMIT :size OFFSET :offset""",params,postgres=postgres)
    if docs:
        grouped = {doc['id']: [] for doc in docs}
        slots = ','.join('?' for _ in docs)
        rows = st.rows(db,purchase_orders.ORDERS + f"""
          AND COALESCE(l.document,o.id) IN ({slots})
          ORDER BY l.line_no,o.id""",(company,*grouped),postgres=postgres)
        for row in rows:
            line = purchase_orders.state(row)
            grouped[line['document'] or line['id']].append(line)
        for doc in docs:
            lines = grouped[doc['id']]
            doc.update(lines=lines,status=status(lines))
    return {'items':docs,'count':count,'page':page,'page_size':reports.PAGE_SIZE,'today':today,'schedule_counts':counts}


def create(db, company, user, data, *, postgres=False, scoped=False):
    if set(data) - {'supplier','note','lines','expected_on'}:
        raise core.Problem(400,'invalid_procurement_fields')
    supplier = core.field(data,'supplier')
    note = procurement.optional_text(data,'note',250)
    expected_on = expected_date(data.get('expected_on'))
    lines = data.get('lines')
    if not isinstance(lines,list) or not 1 <= len(lines) <= MAX_LINES:
        raise core.Problem(400,'invalid_purchase_document_lines')
    ordered = {}
    for line in lines:
        if not isinstance(line,dict) or set(line) != {'product','qty'}:
            raise core.Problem(400,'invalid_purchase_document_lines')
        product = core.field(line,'product')
        if product in ordered:
            raise core.Problem(400,'duplicate_purchase_product')
        ordered[product] = core.integer(line,'qty')
    if not st.one(db,'SELECT id FROM suppliers WHERE company=? AND id=?',(company,supplier),postgres=postgres):
        raise core.Problem(404,'supplier_not_found')
    document = core.identifier()
    st.insert(db,'purchase_documents',('company','id','supplier','actor','note','expected_on'),
              (company,document,supplier,user['id'],note,expected_on),postgres=postgres,scoped=scoped)
    for line_no,(product,qty) in enumerate(ordered.items(),1):
        line = purchase_orders.create(db,company,user,{'product':product,'supplier':supplier,'qty':qty},postgres=postgres,scoped=scoped)
        st.insert(db,'purchase_document_lines',('company','document','order_id','line_no'),
                  (company,document,line['id'],line_no),postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'purchase_document.created',document,{'line_count':len(ordered)},postgres=postgres)
    return {'id':document,'line_count':len(ordered)}


def reschedule(db, company, user, document, data, *, postgres=False, scoped=False):
    if set(data) != {'expected_on','revision'} or type(data['revision']) is not int or data['revision'] < 0:
        raise core.Problem(400,'invalid_purchase_expected_date')
    when = expected_date(data['expected_on'])
    doc = st.one(db,HEADERS+'SELECT expected_on,schedule_revision,schedule,grouped FROM scheduled WHERE id=:id',
                     dict(company=company,today=cairo_today(),id=document),postgres=postgres)
    if doc is None:
        raise core.Problem(404,'purchase_order_not_found')
    if doc['schedule']=='closed':
        raise core.Problem(409,'purchase_order_closed')
    if doc['schedule_revision'] != data['revision']:
        raise core.Problem(409,'purchase_schedule_changed')
    revision = doc['schedule_revision']
    if when != doc['expected_on']:
        revision += 1
        table = 'purchase_documents' if doc['grouped'] else 'purchase_orders'
        st.execute(db,f'UPDATE {table} SET expected_on=?,schedule_revision=? WHERE company=? AND id=?',
                   (when,revision,company,document),postgres=postgres)
        st.audit(db,company,user,'purchase_order.rescheduled',document,
                   {'previous_expected_on':doc['expected_on'],'expected_on':when},postgres=postgres)
    return {'id':document,'expected_on':when,'revision':revision}
