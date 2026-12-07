"""Purchase orders and grouped documents in the isolated PostgreSQL 012 snapshot."""
from collections import defaultdict

from madar import postgres_migration, purchase_documents, purchase_orders


T = postgres_migration.Table
TABLES = (
    T('purchase_orders', ('company','id','supplier','product','actor','qty','note','created','cancelled_at',
                          'cancel_reason','expected_on','schedule_revision','source_sequence'),
      ('company','id'), integers=('qty','schedule_revision','source_sequence'),
      timestamps=('created','cancelled_at'), dates=('expected_on',),
      nullable=('cancelled_at','cancel_reason','expected_on'), source_rowid=True),
    T('purchase_order_receipts', ('company','purchase_order','receipt'), ('company','receipt')),
    T('purchase_documents', ('company','id','supplier','actor','note','created','expected_on','schedule_revision'),
      ('company','id'), integers=('schedule_revision',), timestamps=('created',),
      dates=('expected_on',), nullable=('expected_on',)),
    T('purchase_document_lines', ('company','document','order_id','line_no'), ('company','order_id'),
      integers=('line_no',)),
)


def source_metrics(db):
    receipts = defaultdict(list)
    for company,order,receipt_id,same_item,in_lifetime in db.execute("""
        SELECT l.company,l.purchase_order,l.receipt,o.supplier=r.supplier AND o.product=r.product,
               julianday(r.created)>=julianday(o.created) AND
                  (o.cancelled_at IS NULL OR julianday(r.created)<=julianday(o.cancelled_at))
        FROM purchase_order_receipts l
        JOIN purchase_orders o ON o.company=l.company AND o.id=l.purchase_order
        JOIN supplier_receipts r ON r.company=l.company AND r.id=l.receipt
        ORDER BY l.receipt COLLATE BINARY
    """):
        if not same_item:
            raise ValueError('A purchase receipt does not match the order supplier and product.')
        if not in_lifetime:
            raise ValueError('A purchase receipt falls outside the order lifetime.')
        receipts[company,order].append(receipt_id)

    orders, grouped = defaultdict(dict), defaultdict(list)
    for row in db.execute(f"""
        SELECT o.company,o.id,o.supplier,o.product,o.qty,o.cancelled_at,o.expected_on,
               o.schedule_revision,l.document,l.line_no,{purchase_orders.RECEIVED_QTY} AS received,
               m.role,o.cancelled_at IS NULL OR julianday(o.cancelled_at)>=julianday(o.created) AS valid_time
        FROM purchase_orders o LEFT JOIN purchase_document_lines l ON l.company=o.company AND l.order_id=o.id
        LEFT JOIN members m ON m.company=o.company AND m.user_id=o.actor
        ORDER BY l.line_no
    """):
        company,identifier = row['company'],row['id']
        if row['role'] not in ('owner','accountant') or not row['valid_time']:
            raise ValueError('A purchase order has an invalid company actor or cancellation date.')
        order = purchase_orders.state(row)
        if order['remaining'] < 0 or (row['cancelled_at'] is not None and order['remaining'] == 0):
            raise ValueError('Purchase receipts exceed the order quantity or the order was cancelled after completion.')
        for field in ('company','id','cancelled_at','role','valid_time'):
            order.pop(field)
        order['receipts'] = receipts.get((company,identifier),[])
        orders[company][identifier] = order
        if row['document']:
            grouped[company,row['document']].append(identifier)

    documents = defaultdict(dict)
    for company,identifier,supplier,date,revision,role in db.execute("""
        SELECT d.company,d.id,d.supplier,d.expected_on,d.schedule_revision,m.role
        FROM purchase_documents d LEFT JOIN members m ON m.company=d.company AND m.user_id=d.actor
    """):
        lines = grouped.get((company,identifier),[])
        entries = [orders[company][line] for line in lines]
        if role not in ('owner','accountant') or not 1 <= len(entries) <= purchase_documents.MAX_LINES:
            raise ValueError('A purchase document has an invalid company actor or line count.')
        if ([line['line_no'] for line in entries] != list(range(1,len(entries)+1))
                or {line['supplier'] for line in entries} != {supplier}
                or len({line['product'] for line in entries}) != len(entries)):
            raise ValueError('A purchase document has inconsistent suppliers, products or line numbers.')
        documents[company][identifier] = {
            'supplier':supplier, 'expected_on':date, 'schedule_revision':revision, 'lines':lines,
            'status':purchase_documents.status(entries),
        }
    return orders,documents


def target_metrics(db, company):
    orders = {}
    for row in db.execute("""
        SELECT id,supplier,product,qty,received,remaining,receipts,document,line_no,
               expected_on::text AS expected_on,schedule_revision,status
        FROM sales_purchase_order_check WHERE company=%s
    """, (company,)):
        identifier = row.pop('id')
        for key in ('received','remaining'):
            amount = int(row[key])
            if amount != row[key]:
                raise ValueError('The purchase order projection contains fractional units.')
            row[key] = amount
        orders[identifier] = row
    documents = db.execute("""
        SELECT id,supplier,expected_on::text AS expected_on,schedule_revision,lines,status
        FROM sales_purchase_document_check WHERE company=%s
    """, (company,))
    return {'purchase_orders':orders, 'purchase_documents':{row.pop('id'):row for row in documents}}
