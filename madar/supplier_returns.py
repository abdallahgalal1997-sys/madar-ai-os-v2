from madar import core, stock_custody, procurement_storage as st


def post(db, company, user, receipt, data, *, postgres=False, scoped=False):
    if set(data) != {'qty','amount','credit_ref'}:
        raise core.Problem(400,'invalid_procurement_fields')
    qty = core.integer(data,'qty')
    amount = core.integer(data,'amount',10**13)
    reference = core.field(data,'credit_ref')
    original = st.one(db, """SELECT r.product,q.remaining_qty,b.invoice_receipt,j.amount
                                FROM supplier_receipts r
                                JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
                                LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
                                LEFT JOIN journal j ON j.company=b.company AND j.kind='supplier_invoice' AND j.ref=b.invoice_receipt
                               WHERE r.company=? AND r.id=?""",(company,receipt),postgres=postgres)
    if original is None:
        raise core.Problem(404,'supplier_receipt_not_found')
    if original['amount'] is None:
        raise core.Problem(409,'supplier_return_requires_invoice')
    if qty > original['remaining_qty']:
        raise core.Problem(409,'supplier_return_quantity_exceeded')
    credited = st.scalar(db,"""SELECT COALESCE(SUM(t.amount),0) FROM supplier_returns t
                              JOIN supplier_invoice_receipts b ON b.company=t.company AND b.receipt=t.receipt
                             WHERE b.company=? AND b.invoice_receipt=?""",
                            (company,original['invoice_receipt']),postgres=postgres)
    if amount > original['amount'] - credited:
        raise core.Problem(409,'supplier_return_credit_exceeded')
    deduct(db, company, original['product'], qty,postgres=postgres,scoped=scoped)
    return_id = core.identifier()
    st.insert(db,'supplier_returns',('company','id','receipt','actor','qty','amount','credit_ref'),
              (company,return_id,receipt,user['id'],qty,amount,reference),postgres=postgres,scoped=scoped)
    if postgres:
        from madar import postgres_transactions as tx
        tx._reconciled_position(db,company,original['product'],scoped=scoped)
    st.post_journal(db,company,'supplier_return',return_id,'AP','PURCHASES_CLEARING',amount,postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'supplier_return.posted',return_id,{'receipt':receipt,'qty':qty},postgres=postgres)
    return {'id':return_id,'qty':qty,'amount':amount}


def deduct(db, company, product, qty, *, postgres=False, scoped=False):
    if postgres:
        from madar import postgres_transactions as tx
        position=tx._sale_location_balance(db,company,{'product':product},scoped=scoped)
        stock_custody.require_quantity(position,qty)
    else:
        stock_custody.require_available(db,company,product,qty)
    st.execute(db,'UPDATE products SET stock=stock-? WHERE company=? AND id=?',(qty,company,product),postgres=postgres)


def post_unbilled(db, company, user, receipt, data, *, postgres=False, scoped=False):
    if set(data) != {'qty','reason'}:
        raise core.Problem(400,'invalid_procurement_fields')
    qty = core.integer(data,'qty')
    reason = core.field(data,'reason',250)
    original = st.one(db, """SELECT r.product,q.remaining_qty,b.invoice_receipt
                                FROM supplier_receipts r
                                JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
                                LEFT JOIN supplier_invoice_receipts b ON b.company=r.company AND b.receipt=r.id
                               WHERE r.company=? AND r.id=?""",(company,receipt),postgres=postgres)
    if original is None:
        raise core.Problem(404,'supplier_receipt_not_found')
    if original['invoice_receipt'] is not None:
        raise core.Problem(409,'supplier_return_requires_credit')
    if qty > original['remaining_qty']:
        raise core.Problem(409,'supplier_return_quantity_exceeded')
    deduct(db, company, original['product'], qty,postgres=postgres,scoped=scoped)
    return_id = core.identifier()
    st.insert(db,'unbilled_supplier_returns',('company','id','receipt','actor','qty','reason'),
              (company,return_id,receipt,user['id'],qty,reason),postgres=postgres,scoped=scoped)
    if postgres:
        from madar import postgres_transactions as tx
        tx._reconciled_position(db,company,original['product'],scoped=scoped)
    st.audit(db,company,user,'unbilled_supplier_return.posted',return_id,{'receipt':receipt,'qty':qty},postgres=postgres)
    return {'id':return_id,'qty':qty}
