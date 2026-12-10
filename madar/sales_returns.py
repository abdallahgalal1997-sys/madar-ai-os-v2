from madar import core, stock_custody


def workspace(db, company, user, role):
    is_rep = role == 'rep'
    scope = ' AND c.rep=?' if is_rep else ''
    params = (company, user['id']) if is_rep else (company,)
    records = core.rows(db, """SELECT r.id,r.order_id,r.qty,r.amount,r.status,r.sellable_qty,r.created,r.received_at,
                                     COALESCE((SELECT j.posted_at FROM journal j WHERE j.company=r.company AND j.kind='sale_return' AND j.ref=r.id),r.received_at) AS posted_at,
                                     c.name AS customer,p.name AS product,
                                     CASE WHEN r.status='received' THEN r.stock_rep ELSE o.stock_rep END AS stock_rep
                                FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                                JOIN customers c ON c.company=o.company AND c.id=o.customer
                                JOIN products p ON p.company=o.company AND p.id=o.product
                               WHERE r.company=?""" + scope + ' ORDER BY r.rowid DESC', *params)
    for record in records:
        if record['stock_rep'] is None:
            record['stock_rep'] = 'main'
        elif is_rep and record['stock_rep'] != user['id']:
            record['stock_rep'] = None
    return records


def request_quantity(order, data):
    if set(data) != {'qty'}:
        raise core.Problem(400, 'invalid_return_fields')
    if order['status'] != 'invoiced':
        raise core.Problem(409, 'return_requires_invoice')
    return core.integer(data, 'qty', 10000)


def proportional_amount(total, original_qty, qty, committed_qty, committed_amount, *, commercial=False):
    if qty > original_qty - committed_qty:
        raise core.Problem(409, 'return_quantity_exceeded')
    if commercial and qty == original_qty - committed_qty:
        return total - committed_amount
    return total * qty // original_qty


def request_return(db, company, user, order, data):
    qty = request_quantity(order, data)
    committed = core.one(db, """SELECT COALESCE(SUM(qty),0) AS qty,COALESCE(SUM(amount),0) AS amount FROM sales_returns
                               WHERE company=? AND order_id=? AND status<>'rejected'""",
                         company, order['id'])
    commercial_line = core.one(db, 'SELECT paid_qty FROM sales_document_lines WHERE company=? AND order_id=?', company, order['id'])
    amount = proportional_amount(order['total'], order['qty'], qty, committed['qty'], committed['amount'],
                                 commercial=bool(commercial_line and commercial_line['paid_qty'] is not None))
    return_id = core.identifier()
    db.execute('INSERT INTO sales_returns(company,id,order_id,actor,qty,amount) VALUES (?,?,?,?,?,?)',
               (company, return_id, order['id'], user['id'], qty, amount))
    core.audit(db, company, user['id'], 'sale_return.requested', return_id,
               {'return_id':return_id, 'order':order['id']})
    return {'id':return_id, 'status':'pending', 'amount':amount}


TRANSITIONS = {
    'approve': ('approved', ('pending',)),
    'reject': ('rejected', ('pending', 'approved')),
    'receive': ('received', ('approved',)),
}


def receipt_quantity(qty, data):
    if set(data) - {'sellable_qty', 'stock_destination'}:
        raise core.Problem(400, 'invalid_return_fields')
    sellable = data.get('sellable_qty', qty)
    if type(sellable) is not int or not 0 <= sellable <= qty:
        raise core.Problem(400, 'invalid_sellable_qty')
    return sellable


def advance(db, company, user, return_id, action, data):
    record = core.one(db, """SELECT r.order_id,r.status,r.qty,r.amount,o.product,o.stock_rep
                            FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                            WHERE r.company=? AND r.id=?""", company, return_id)
    if record is None:
        raise core.Problem(404, 'return_not_found')
    target, allowed = TRANSITIONS[action]
    if record['status'] not in allowed:
        raise core.Problem(409, 'invalid_return_stage')
    sellable = None
    rep = None
    if target == 'received':
        sellable = receipt_quantity(record['qty'], data)
        rep = record['stock_rep']
        if 'stock_destination' in data:
            rep = stock_custody.validate_location(db, company, data['stock_destination'])
        stock_custody.receive(db, company, record['product'], rep, sellable)
        db.execute('UPDATE products SET stock=stock+? WHERE company=? AND id=?',
                   (sellable, company, record['product']))
        core.post_journal(db, company, 'sale_return', return_id, 'SALES_RETURNS', 'AR', record['amount'])
    elif data:
        raise core.Problem(400, 'invalid_return_fields')
    db.execute("""UPDATE sales_returns SET status=?,sellable_qty=?,stock_rep=?,
                  received_at=CASE WHEN ?='received' THEN CURRENT_TIMESTAMP END
                  WHERE company=? AND id=?""", (target, sellable, rep, target, company, return_id))
    core.audit(db, company, user['id'], 'sale_return.' + target, return_id,
               {'return_id':return_id, 'order':record['order_id']})
    return {'id':return_id, 'status':target, 'amount':record['amount'], 'sellable_qty':sellable}
