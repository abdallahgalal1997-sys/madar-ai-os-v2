from madar import core, reports, procurement_storage as st


def optional_text(data, key, maximum):
    value = data.get(key, '')
    if not isinstance(value, str) or len(value.strip()) > maximum:
        raise core.Problem(400, 'invalid_procurement_fields')
    return value.strip()


def workspace(db, company, role, query, *, postgres=False):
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
    suppliers = st.rows(db,'SELECT id,name,phone FROM suppliers WHERE company=? ORDER BY name,id',(company,),postgres=postgres)
    if supplier and not any(item['id']==supplier for item in suppliers):
        raise core.Problem(404,'supplier_not_found')
    condition = """r.company=? AND (?='' OR r.supplier=?) AND
        (?='all' OR (?='uninvoiced' AND i.receipt IS NULL AND q.invoiceable_qty>0)
         OR (?='invoiced' AND i.receipt IS NOT NULL) OR (?='returned' AND q.returned_qty>0))"""
    params = (company,supplier,supplier,state,state,state,state)
    receipts = st.rows(db, """SELECT r.id,r.qty,r.unit_cost,r.supplier_ref,r.created,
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
                        (*params, reports.PAGE_SIZE, (page-1)*reports.PAGE_SIZE),postgres=postgres)
    for receipt in receipts:
        receipt['total_cost'] = str(receipt['qty']*receipt['unit_cost'])
        receipt['invoiceable_cost'] = str(receipt['invoiceable_qty']*receipt['unit_cost'])
    count = st.scalar(db,'''SELECT COUNT(*) FROM supplier_receipts r
        JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
        LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
        LEFT JOIN supplier_invoices i ON i.company=b.company AND i.receipt=b.invoice_receipt
        WHERE '''+condition,params,postgres=postgres)
    return {'suppliers':suppliers,'receipts':receipts,'count':count,'page':page,'page_size':reports.PAGE_SIZE}


def add_supplier(db, company, user, data, *, postgres=False, scoped=False):
    if set(data) - {'name','phone'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    name = core.field(data,'name')
    phone = optional_text(data,'phone',50)
    # Match the SQLite NOCASE constraint using the existing PG ASCII-folded index.
    predicate = ("""translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz') COLLATE "C"=
                     translate(?,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz') COLLATE "C" """
                 if postgres else 'name=?')
    if st.one(db,'SELECT id FROM suppliers WHERE company=? AND '+predicate,(company,name),postgres=postgres):
        raise core.Problem(409, 'supplier_exists')
    supplier = core.identifier()
    st.insert(db,'suppliers',('company','id','name','phone'),(company,supplier,name,phone),postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'supplier.created',supplier,postgres=postgres)
    return {'id':supplier}


def validate_supplier_item(db, company, supplier, product, *, postgres=False):
    if postgres:
        row=st.one(db,"SELECT p.id,COALESCE(s.active,1) AS active FROM products p LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id WHERE p.company=? AND p.id=?",(company,product),postgres=True)
        if row is None:
            raise core.Problem(404,'product_not_found')
        if not row['active']:
            raise core.Problem(409,'product_archived')
    else:
        core.sale_product(db,company,product)
    if not st.one(db,'SELECT id FROM suppliers WHERE company=? AND id=?',(company,supplier),postgres=postgres):
        raise core.Problem(404, 'supplier_not_found')


def receive(db, company, user, data, *, postgres=False, scoped=False):
    if set(data) - {'product','supplier','qty','unit_cost','supplier_ref'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    product = core.field(data,'product')
    supplier = core.field(data,'supplier')
    quantity = core.integer(data,'qty')
    cost = data.get('unit_cost')
    if type(cost) is not int or not 0 <= cost <= 1_000_000_000:
        raise core.Problem(400, 'invalid_inventory_cost')
    reference = optional_text(data,'supplier_ref',120)
    validate_supplier_item(db,company,supplier,product,postgres=postgres)
    receipt = core.identifier()
    if postgres:
        from madar import postgres_transactions as tx
        tx._reconciled_position(db,company,product,scoped=scoped)
    st.insert(db,'supplier_receipts',('company','id','supplier','product','actor','qty','unit_cost','supplier_ref'),
              (company,receipt,supplier,product,user['id'],quantity,cost,reference),postgres=postgres,scoped=scoped)
    st.execute(db,'UPDATE products SET stock=stock+? WHERE company=? AND id=?',(quantity,company,product),postgres=postgres)
    if postgres:
        tx._reconciled_position(db,company,product,scoped=scoped)
    st.audit(db,company,user,'supplier_receipt.posted',receipt,{'product':product,'supplier':supplier},postgres=postgres)
    return {'id':receipt,'qty':quantity}
