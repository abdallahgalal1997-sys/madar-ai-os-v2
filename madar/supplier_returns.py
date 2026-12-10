from madar import core, stock_custody


def post(db, company, user, receipt, data):
    if set(data) != {'qty','amount','credit_ref'}:
        raise core.Problem(400,'invalid_procurement_fields')
    qty = core.integer(data,'qty')
    amount = core.integer(data,'amount',10**13)
    reference = core.field(data,'credit_ref')
    original = core.one(db, """SELECT r.product,q.remaining_qty,b.invoice_receipt,j.amount
                                FROM supplier_receipts r
                                JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
                                LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
                                LEFT JOIN journal j ON j.company=b.company AND j.kind='supplier_invoice' AND j.ref=b.invoice_receipt
                               WHERE r.company=? AND r.id=?""",company,receipt)
    if original is None:
        raise core.Problem(404,'supplier_receipt_not_found')
    if original['amount'] is None:
        raise core.Problem(409,'supplier_return_requires_invoice')
    if qty > original['remaining_qty']:
        raise core.Problem(409,'supplier_return_quantity_exceeded')
    credited = db.execute("""SELECT COALESCE(SUM(t.amount),0) FROM supplier_returns t
                              JOIN supplier_invoice_receipts b ON b.company=t.company AND b.receipt=t.receipt
                             WHERE b.company=? AND b.invoice_receipt=?""",
                            (company,original['invoice_receipt'])).fetchone()[0]
    if amount > original['amount'] - credited:
        raise core.Problem(409,'supplier_return_credit_exceeded')
    deduct(db, company, original['product'], qty)
    return_id = core.identifier()
    db.execute("""INSERT INTO supplier_returns (company,id,receipt,actor,qty,amount,credit_ref)
                  VALUES (?,?,?,?,?,?,?)""",(company,return_id,receipt,user['id'],qty,amount,reference))
    core.post_journal(db,company,'supplier_return',return_id,'AP','PURCHASES_CLEARING',amount)
    core.audit(db,company,user['id'],'supplier_return.posted',return_id,{'receipt':receipt,'qty':qty})
    return {'id':return_id,'qty':qty,'amount':amount}


def deduct(db, company, product, qty):
    stock_custody.require_available(db, company, product, qty)
    db.execute('UPDATE products SET stock=stock-? WHERE company=? AND id=?', (qty, company, product))


def post_unbilled(db, company, user, receipt, data):
    if set(data) != {'qty','reason'}:
        raise core.Problem(400,'invalid_procurement_fields')
    qty = core.integer(data,'qty')
    reason = core.field(data,'reason',250)
    original = core.one(db, """SELECT r.product,q.remaining_qty,b.invoice_receipt
                                FROM supplier_receipts r
                                JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
                                LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
                               WHERE r.company=? AND r.id=?""",company,receipt)
    if original is None:
        raise core.Problem(404,'supplier_receipt_not_found')
    if original['invoice_receipt'] is not None:
        raise core.Problem(409,'supplier_return_requires_credit')
    if qty > original['remaining_qty']:
        raise core.Problem(409,'supplier_return_quantity_exceeded')
    deduct(db, company, original['product'], qty)
    return_id = core.identifier()
    db.execute("""INSERT INTO unbilled_supplier_returns (company,id,receipt,actor,qty,reason)
                  VALUES (?,?,?,?,?,?)""",(company,return_id,receipt,user['id'],qty,reason))
    core.audit(db,company,user['id'],'unbilled_supplier_return.posted',return_id,{'receipt':receipt,'qty':qty})
    return {'id':return_id,'qty':qty}
