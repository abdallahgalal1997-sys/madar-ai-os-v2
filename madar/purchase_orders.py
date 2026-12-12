from madar import core, procurement, reports, procurement_storage as st

RECEIVED_QTY = """(SELECT COALESCE(SUM(r.qty),0) FROM purchase_order_receipts l
         JOIN supplier_receipts r ON r.company=l.company AND r.id=l.receipt
        WHERE l.company=o.company AND l.purchase_order=o.id)"""

ORDERS = f"""
SELECT o.id,o.supplier,o.product,o.qty,o.note,o.created,o.cancelled_at,o.cancel_reason,
       s.name AS supplier_name,p.name AS product_name,l.document,
       {RECEIVED_QTY} AS received
  FROM purchase_orders o JOIN suppliers s ON s.company=o.company AND s.id=o.supplier
  JOIN products p ON p.company=o.company AND p.id=o.product
  LEFT JOIN purchase_document_lines l ON l.company=o.company AND l.order_id=o.id
 WHERE o.company=?
"""


def state(row):
    remaining = row['qty'] - row['received']
    status = 'cancelled' if row['cancelled_at'] else 'complete' if remaining == 0 else 'open'
    return dict(row) | {'remaining': remaining, 'status': status}


def lookup(db, company, order, *, postgres=False):
    row = st.one(db, ORDERS+' AND o.id=?',(company,order),postgres=postgres)
    if row is None:
        raise core.Problem(404, 'purchase_order_not_found')
    return state(row)


def workspace(db, company, role, query, *, postgres=False):
    core.require_role(role,'owner','accountant')
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page','1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    rows = st.rows(db,ORDERS+' ORDER BY o.rowid DESC LIMIT ? OFFSET ?',
                      (company,reports.PAGE_SIZE,(page-1)*reports.PAGE_SIZE),postgres=postgres)
    count = st.scalar(db,'SELECT COUNT(*) FROM purchase_orders WHERE company=?',(company,),postgres=postgres)
    return {'items':[state(row) for row in rows],'count':count,'page':page,'page_size':reports.PAGE_SIZE}


def create(db, company, user, data, *, postgres=False, scoped=False):
    if set(data) - {'product','supplier','qty','note'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    product = core.field(data,'product')
    supplier = core.field(data,'supplier')
    quantity = core.integer(data,'qty')
    note = procurement.optional_text(data,'note',250)
    procurement.validate_supplier_item(db,company,supplier,product,postgres=postgres)
    order = core.identifier()
    st.insert(db,'purchase_orders',('company','id','supplier','product','actor','qty','note'),
              (company,order,supplier,product,user['id'],quantity,note),postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'purchase_order.created',order,postgres=postgres)
    return {'id':order,'qty':quantity}


def receive(db, company, user, order, data, *, postgres=False, scoped=False):
    if set(data) - {'qty','unit_cost','supplier_ref'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    current = lookup(db,company,order,postgres=postgres)
    if current['status'] != 'open':
        raise core.Problem(409, 'purchase_order_closed')
    quantity = core.integer(data,'qty')
    if quantity > current['remaining']:
        raise core.Problem(409, 'purchase_order_quantity_exceeded')
    receipt = procurement.receive(db,company,user,{**data,'product':current['product'],'supplier':current['supplier']},postgres=postgres,scoped=scoped)
    st.insert(db,'purchase_order_receipts',('company','purchase_order','receipt'),
              (company,order,receipt['id']),postgres=postgres,scoped=scoped)
    return {**receipt,'remaining':current['remaining']-quantity}


def cancel(db, company, user, order, data, *, postgres=False, scoped=False):
    if set(data) != {'reason'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    reason = core.field(data,'reason',250)
    current = lookup(db,company,order,postgres=postgres)
    if current['status'] != 'open':
        raise core.Problem(409, 'purchase_order_closed')
    st.execute(db,'UPDATE purchase_orders SET cancelled_at=CURRENT_TIMESTAMP,cancel_reason=? WHERE company=? AND id=?',
               (reason,company,order),postgres=postgres)
    st.audit(db,company,user,'purchase_order.cancelled',order,{'reason':reason},postgres=postgres)
    return {'id':order,'status':'cancelled'}
