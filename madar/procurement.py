from madar import core, reports


def optional_text(data, key, maximum):
    value = data.get(key, '')
    if not isinstance(value, str) or len(value.strip()) > maximum:
        raise core.Problem(400, 'invalid_procurement_fields')
    return value.strip()


def workspace(db, company, role, query):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('page','supplier','state'))
        page = int(fields.get('page', '1'))
        supplier = fields.get('supplier','')
        state = fields.get('state','all')
        if not 1 <= page <= 1_000_000 or state not in ('all','uninvoiced','invoiced','returned'):
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    suppliers = core.rows(db,'SELECT id,name,phone FROM suppliers WHERE company=? ORDER BY name,id',company)
    if supplier and not any(item['id']==supplier for item in suppliers):
        raise core.Problem(404,'supplier_not_found')
    condition = """r.company=? AND (?='' OR r.supplier=?) AND
        (?='all' OR (?='uninvoiced' AND i.receipt IS NULL AND q.invoiceable_qty>0)
         OR (?='invoiced' AND i.receipt IS NOT NULL) OR (?='returned' AND q.returned_qty>0))"""
    params = (company,supplier,supplier,state,state,state,state)
    receipts = core.rows(db, """SELECT r.id,r.qty,r.unit_cost,r.supplier_ref,r.created,
                                      s.name AS supplier,p.name AS product,u.email,i.invoice_ref,i.amount AS invoice_amount,i.receipt AS invoice_id,l.purchase_order,d.document AS purchase_document,
                                      q.returned_qty,q.invoiceable_qty
                                 FROM supplier_receipts r
                                 JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
                                 JOIN suppliers s ON s.company=r.company AND s.id=r.supplier
                                 JOIN products p ON p.company=r.company AND p.id=r.product
                                 JOIN users u ON u.id=r.actor
                                 LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
                                 LEFT JOIN supplier_invoices i ON i.company=b.company AND i.receipt=b.invoice_receipt
                                 LEFT JOIN purchase_order_receipts l ON l.company=r.company AND l.receipt=r.id
                                 LEFT JOIN purchase_document_lines d ON d.company=l.company AND d.order_id=l.purchase_order
                                WHERE """+condition+" ORDER BY r.rowid DESC LIMIT ? OFFSET ?",
                        *params, reports.PAGE_SIZE, (page-1)*reports.PAGE_SIZE)
    for receipt in receipts:
        receipt['total_cost'] = str(receipt['qty']*receipt['unit_cost'])
        receipt['invoiceable_cost'] = str(receipt['invoiceable_qty']*receipt['unit_cost'])
    count = db.execute('''SELECT COUNT(*) FROM supplier_receipts r
        JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
        LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
        LEFT JOIN supplier_invoices i ON i.company=b.company AND i.receipt=b.invoice_receipt
        WHERE '''+condition,params).fetchone()[0]
    return {'suppliers':suppliers,'receipts':receipts,'count':count,'page':page,'page_size':reports.PAGE_SIZE}


def add_supplier(db, company, user, data):
    if set(data) - {'name','phone'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    name = core.field(data,'name')
    phone = optional_text(data,'phone',50)
    if core.one(db,'SELECT id FROM suppliers WHERE company=? AND name=?',company,name):
        raise core.Problem(409, 'supplier_exists')
    supplier = core.identifier()
    db.execute('INSERT INTO suppliers VALUES (?,?,?,?)',(company,supplier,name,phone))
    core.audit(db,company,user['id'],'supplier.created',supplier)
    return {'id':supplier}


def validate_supplier_item(db, company, supplier, product):
    core.sale_product(db,company,product)
    if not core.one(db,'SELECT id FROM suppliers WHERE company=? AND id=?',company,supplier):
        raise core.Problem(404, 'supplier_not_found')


def receive(db, company, user, data):
    if set(data) - {'product','supplier','qty','unit_cost','supplier_ref'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    product = core.field(data,'product')
    supplier = core.field(data,'supplier')
    quantity = core.integer(data,'qty')
    cost = data.get('unit_cost')
    if type(cost) is not int or not 0 <= cost <= 1_000_000_000:
        raise core.Problem(400, 'invalid_inventory_cost')
    reference = optional_text(data,'supplier_ref',120)
    validate_supplier_item(db,company,supplier,product)
    receipt = core.identifier()
    db.execute("""INSERT INTO supplier_receipts (company,id,supplier,product,actor,qty,unit_cost,supplier_ref)
                  VALUES (?,?,?,?,?,?,?,?)""",(company,receipt,supplier,product,user['id'],quantity,cost,reference))
    db.execute('UPDATE products SET stock=stock+? WHERE company=? AND id=?',(quantity,company,product))
    core.audit(db,company,user['id'],'supplier_receipt.posted',receipt,{'product':product,'supplier':supplier})
    return {'id':receipt,'qty':quantity}
