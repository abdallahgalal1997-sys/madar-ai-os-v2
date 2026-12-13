"""Synthetic PostgreSQL write rehearsals for sales, cash, custody, returns and expenses."""

import argparse
import json
import os

from madar import core, expenses, postgres_recovery as recovery, postgres_storage as postgres, sales_returns, treasury


def _require_member(db, company, actor, *roles):
    member = postgres.one(db,'SELECT role FROM members WHERE company=%s AND user_id=%s',company,actor)
    if member is None:
        raise core.Problem(404,'company_not_found')
    core.require_role(member['role'],*roles)
    return member['role']


def approve_main_order(dsn, schema, bundle, company, actor, order, key):
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        _require_member(db,company,actor,'owner','accountant')

        def post():
            return _approve_and_invoice(db,company,actor,order)

        return core.command(db,company,{'id':actor},key,f'/orders/{order}/approve',{},post,backend=postgres)


def receive_cash(dsn, schema, bundle, company, actor, customer, key, data):
    return _receive_customer(dsn,schema,bundle,company,actor,customer,key,data,
                             debit='CASH',roles=('owner','accountant'))


def receive_custody(dsn, schema, bundle, company, actor, customer, key, data):
    return _receive_customer(dsn,schema,bundle,company,actor,customer,key,data,
                             debit='REP_CUSTODY',roles=('rep',))


def _receive_customer(dsn, schema, bundle, company, actor, customer, key, data, *, debit, roles):
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        _require_member(db,company,actor,*roles)
        member_customer = postgres.one(db,'SELECT rep FROM customers WHERE company=%s AND id=%s',company,customer)
        if member_customer is None or (debit=='REP_CUSTODY' and member_customer['rep']!=actor):
            raise core.Problem(404,'customer_not_found')

        def post():
            return _post_receipt(db,company,actor,customer,core.receipt_amount(data),debit)

        return core.command(db,company,{'id':actor},key,f'/customers/{customer}/receipts',
                            data,post,backend=postgres)


def _post_receipt(db, company, actor, customer, amount, debit, *, sequences=None):
    receipt = core.identifier()
    if sequences is None:
        db.execute('LOCK TABLE receipts,journal IN SHARE ROW EXCLUSIVE MODE')
        sequences = {'receipt_sequence':None, 'journal_sequence':None}
    db.execute("""INSERT INTO receipts(company,id,customer,actor,amount,created,source_sequence)
                  VALUES (%s,%s,%s,%s,%s,date_trunc('second',clock_timestamp()),
                         COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM receipts)))""",
               (company,receipt,customer,actor,amount,sequences['receipt_sequence']))
    _post_journal(db,company,'receipt',receipt,debit,'AR',amount,sequence=sequences['journal_sequence'])
    core.audit(db,company,actor,'receipt.posted',receipt,{'customer':customer,'receipt':receipt},backend=postgres)
    return {'id':receipt,'balance':_customer_balance(db,company,customer)}


def _customer_balance(db, company, customer):
    row = postgres.one(db,"""SELECT COALESCE(SUM(debit-credit),0) AS balance FROM sales_account_entries
                             WHERE company=%s AND customer=%s""",company,customer)
    return int(row['balance'])


def refund_customer(dsn, schema, bundle, company, actor, customer, key, data):
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        _require_member(db,company,actor,'owner','accountant')
        if postgres.one(db,'SELECT id FROM customers WHERE company=%s AND id=%s',company,customer) is None:
            raise core.Problem(404,'customer_not_found')

        def refund():
            amount,reason = treasury.refund_details(data)
            return _post_refund(db,company,actor,customer,amount,reason)

        return core.command(db,company,{'id':actor},key,f'/customers/{customer}/refunds',data,refund,
                            backend=postgres)


def _post_refund(db, company, actor, customer, amount, reason, *, sequences=None, wallet_guard=False):
    # Hold the journal stable while checking the cash and credit used by the refund.
    if sequences is None:
        db.execute('LOCK TABLE customer_refunds,journal IN SHARE ROW EXCLUSIVE MODE')
        sequences = (None, None)
    balance = _customer_balance(db,company,customer)
    if amount > -balance:
        raise core.Problem(409,'insufficient_customer_credit')
    if amount > _cash_balance(db,company):
        raise core.Problem(409,'insufficient_cash')
    if wallet_guard:
        from madar import financial_wallets
        financial_wallets.guard_cash_credit(db,company,amount,postgres=True)
    reference = core.identifier()
    db.execute("""INSERT INTO customer_refunds(company,id,customer,actor,amount,reason,created,source_sequence)
                  VALUES (%s,%s,%s,%s,%s,%s,date_trunc('second',clock_timestamp()),
                          COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM customer_refunds)))""",
               (company,reference,customer,actor,amount,reason,sequences[0]))
    _post_journal(db,company,'customer_refund',reference,'AR','CASH',amount,sequence=sequences[1])
    core.audit(db,company,actor,'customer_refund.posted',reference,
               {'customer':customer,'refund':reference},backend=postgres)
    return {'id':reference,'balance':balance+amount}


def _cash_balance(db, company):
    return postgres.one(db,"""SELECT COALESCE(SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END),0) AS cash
                              FROM journal WHERE company=%s AND (debit='CASH' OR credit='CASH')""",company)['cash']


def create_expense(dsn, schema, bundle, company, actor, key, data):
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        role = _require_member(db,company,actor,'owner','accountant','rep')

        def create():
            category = expenses.expense_category(data)
            if postgres.one(db,'SELECT id FROM expense_categories WHERE company=%s AND id=%s',company,category) is None:
                raise core.Problem(404,'expense_category_not_found')
            amount,note = expenses.expense_details(data)
            return _create_expense(db,company,actor,role,category,amount,note)

        return core.command(db,company,{'id':actor},key,'/expenses',data,create,backend=postgres)


def _create_expense(db, company, actor, role, category, amount, note, *, staging=False, scoped=False):
    # Lock the journal while evaluating the available funds for either source.
    if not staging: db.execute('LOCK TABLE expenses,journal IN SHARE ROW EXCLUSIVE MODE')
    if role=='rep':
        account = _custody(db,company,actor)
        if amount > account['custody']-account['pending']:
            raise core.Problem(409,'insufficient_custody')
        source,status,reviewer = 'custody','pending',None
    else:
        if amount > _cash_balance(db,company):
            raise core.Problem(409,'insufficient_cash')
        if staging:
            from madar import financial_wallets
            financial_wallets.guard_cash_credit(db,company,amount,postgres=True)
        source,status,reviewer = 'cash','approved',actor
    reference = core.identifier()
    db.execute("""INSERT INTO expenses(company,id,category,actor,source,amount,note,status,created,
                                       reviewed_by,reviewed_at,source_sequence)
                  SELECT %s,%s,%s,%s,%s,%s,%s,%s,date_trunc('second',clock_timestamp()),%s,
                         CASE WHEN %s='approved' THEN date_trunc('second',clock_timestamp()) END,
                         COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM expenses))""",
               (company,reference,category,actor,source,amount,note,status,reviewer,status,_staging_sequence(db,company,'expenses',scoped)))
    if status=='approved':
        _post_journal(db,company,'expense',reference,'OPERATING_EXPENSE','CASH',amount,sequence=_staging_sequence(db,company,'journal',scoped))
    core.audit(db,company,actor,'expense.'+status,reference,{'expense':reference},backend=postgres)
    return {'id':reference,'status':status}


def review_expense(dsn, schema, bundle, company, actor, reference, key, decision):
    if decision not in ('approved','rejected'):
        raise core.Problem(400,'invalid_expense_decision')
    action = {'approved':'approve','rejected':'reject'}[decision]
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        _require_member(db,company,actor,'owner','accountant')

        def review():
            return _review_expense(db,company,actor,reference,decision)

        return core.command(db,company,{'id':actor},key,f'/expenses/{reference}/{action}',
                            {},review,backend=postgres)


def _review_expense(db, company, actor, reference, decision, *, staging=False, scoped=False):
    entry = postgres.one(db,"""SELECT actor,amount,status FROM expenses
                               WHERE company=%s AND id=%s FOR UPDATE""",company,reference)
    if entry is None:
        raise core.Problem(404,'expense_not_found')
    if entry['status']!='pending':
        raise core.Problem(409,'expense_reviewed')
    if decision=='approved':
        if not staging: db.execute('LOCK TABLE journal IN SHARE ROW EXCLUSIVE MODE')
        if entry['amount'] > _custody(db,company,entry['actor'])['custody']:
            raise core.Problem(409,'insufficient_custody')
        _post_journal(db,company,'expense',reference,'OPERATING_EXPENSE','REP_CUSTODY',entry['amount'],sequence=_staging_sequence(db,company,'journal',scoped))
    db.execute("""UPDATE expenses SET status=%s,reviewed_by=%s,reviewed_at=date_trunc('second',clock_timestamp())
                  WHERE company=%s AND id=%s""",(decision,actor,company,reference))
    core.audit(db,company,actor,'expense.'+decision,reference,{'expense':reference},backend=postgres)
    return {'id':reference,'status':decision}


def request_handover(dsn, schema, bundle, company, actor, key, data):
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        _require_member(db,company,actor,'rep')

        def request():
            return _request_handover(db,company,actor,treasury.handover_amount(data))

        return core.command(db,company,{'id':actor},key,'/handovers',data,request,backend=postgres)


def _request_handover(db, company, rep, amount, *, staging=False, scoped=False):
    if not staging: db.execute('LOCK TABLE cash_handovers IN SHARE ROW EXCLUSIVE MODE')
    account = _custody(db,company,rep)
    if amount > account['custody']-account['pending']:
        raise core.Problem(409,'insufficient_custody')
    handover = core.identifier()
    db.execute("""INSERT INTO cash_handovers(company,id,rep,amount,status,created,source_sequence)
                  SELECT %s,%s,%s,%s,'pending',date_trunc('second',clock_timestamp()),
                         COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM cash_handovers))""",
               (company,handover,rep,amount,_staging_sequence(db,company,'cash_handovers',scoped)))
    core.audit(db,company,rep,'handover.requested',handover,{'handover':handover,'rep':rep},backend=postgres)
    return {'id':handover,'status':'pending'}


def review_handover(dsn, schema, bundle, company, actor, handover, key, decision):
    if decision not in ('approved','rejected'):
        raise core.Problem(400,'invalid_handover_decision')
    action = {'approved':'approve','rejected':'reject'}[decision]
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        _require_member(db,company,actor,'owner','accountant')

        def review():
            return _review_handover(db,company,actor,handover,decision)

        return core.command(db,company,{'id':actor},key,f'/handovers/{handover}/{action}',
                            {},review,backend=postgres)


def _review_handover(db, company, actor, handover, decision, *, staging=False, scoped=False):
    entry = postgres.one(db,"""SELECT rep,amount,status FROM cash_handovers
                               WHERE company=%s AND id=%s FOR UPDATE""",company,handover)
    if entry is None:
        raise core.Problem(404,'handover_not_found')
    if entry['status']!='pending':
        raise core.Problem(409,'handover_reviewed')
    if decision=='approved':
        if not staging: db.execute('LOCK TABLE journal IN SHARE ROW EXCLUSIVE MODE')
        if entry['amount'] > _custody(db,company,entry['rep'])['custody']:
            raise core.Problem(409,'insufficient_custody')
        _post_journal(db,company,'handover',handover,'CASH','REP_CUSTODY',entry['amount'],sequence=_staging_sequence(db,company,'journal',scoped))
    db.execute("""UPDATE cash_handovers SET status=%s,reviewed_by=%s,reviewed_at=date_trunc('second',clock_timestamp())
                  WHERE company=%s AND id=%s""",(decision,actor,company,handover))
    core.audit(db,company,actor,'handover.'+decision,handover,
               {'handover':handover,'rep':entry['rep']},backend=postgres)
    return {'id':handover,'status':decision}


def _staging_sequence(db,company,relation,scoped):
    from madar import postgres_transactions as tx
    return tx._sale_sequence(db,company,relation,scoped)


def _custody(db, company, rep):
    account = postgres.one(db,'SELECT custody,pending FROM sales_custody_check WHERE company=%s AND rep=%s',company,rep)
    if account is None:
        raise core.Problem(409,'custody_owner_missing')
    return account


def request_main_return(dsn, schema, bundle, company, actor, order, key, data):
    return _request_return(dsn,schema,bundle,company,actor,order,key,data,custody=False)


def request_custody_return(dsn, schema, bundle, company, actor, order, key, data):
    return _request_return(dsn,schema,bundle,company,actor,order,key,data,custody=True)


def _request_return(dsn, schema, bundle, company, actor, order, key, data, *, custody):
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        role = _require_member(db,company,actor,'owner','accountant','rep')
        sale = postgres.one(db,"""SELECT o.id,o.qty,o.total,o.status,o.stock_rep,c.rep
                                  FROM orders o JOIN customers c ON c.company=o.company AND c.id=o.customer
                                  WHERE o.company=%s AND o.id=%s FOR UPDATE OF o""",company,order)
        if sale is None or (role=='rep' and sale['rep']!=actor):
            raise core.Problem(404,'order_not_found')

        _require_return_source(sale,custody)

        def request():
            return _record_return_request(db,company,actor,sale,data)

        return core.command(db,company,{'id':actor},key,f'/orders/{order}/returns',data,request,backend=postgres)


def _require_return_source(sale, custody):
    if (sale['stock_rep'] is not None) != custody:
        raise core.Problem(409,'postgres_write_scope')


def _record_return_request(db, company, actor, sale, data, *, commercial=False, sequence=None):
    qty = sales_returns.request_quantity(sale,data)
    if sequence is None:
        db.execute('LOCK TABLE sales_returns IN SHARE ROW EXCLUSIVE MODE')
    committed = postgres.one(db,"""SELECT COALESCE(SUM(qty),0) AS qty,COALESCE(SUM(amount),0) AS amount FROM sales_returns
                                    WHERE company=%s AND order_id=%s AND status<>'rejected'""",
                             company,sale['id'])
    # SUM(bigint) is numeric in PostgreSQL. Keep quantity and minor units as
    # integers for shared rounding and the idempotency response.
    amount = sales_returns.proportional_amount(
        sale['total'],sale['qty'],qty,int(committed['qty']),int(committed['amount']),commercial=commercial)
    reference = core.identifier()
    db.execute("""INSERT INTO sales_returns(company,id,order_id,actor,qty,amount,status,created,source_sequence)
                  VALUES (%s,%s,%s,%s,%s,%s,'pending',date_trunc('second',clock_timestamp()),
                          COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM sales_returns)))""",
               (company,reference,sale['id'],actor,qty,amount,sequence))
    core.audit(db,company,actor,'sale_return.requested',reference,
               {'return_id':reference,'order':sale['id']},backend=postgres)
    return {'id':reference,'status':'pending','amount':amount}


def advance_main_return(dsn, schema, bundle, company, actor, reference, key, action, data):
    return _advance_return(dsn,schema,bundle,company,actor,reference,key,action,data,custody=False)


def advance_custody_return(dsn, schema, bundle, company, actor, reference, key, action, data):
    return _advance_return(dsn,schema,bundle,company,actor,reference,key,action,data,custody=True)


def _advance_return(dsn, schema, bundle, company, actor, reference, key, action, data, *, custody):
    if action not in sales_returns.TRANSITIONS:
        raise core.Problem(400,'invalid_return_action')
    with recovery.isolated_write(dsn,schema,bundle,version=29) as db:
        _require_member(db,company,actor,'owner','accountant')
        record = postgres.one(db,"""SELECT r.order_id,r.status,r.qty,r.amount,o.product,o.stock_rep
                                    FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                                    WHERE r.company=%s AND r.id=%s FOR UPDATE OF r""",company,reference)
        if record is None:
            raise core.Problem(404,'return_not_found')
        _require_return_source(record,custody)

        def advance():
            return _record_return_transition(db,company,actor,reference,record,action,data,custody=custody)

        return core.command(db,company,{'id':actor},key,f'/returns/{reference}/{action}',
                            data,advance,backend=postgres)


def _record_return_transition(db, company, actor, reference, record, action, data, *, custody, journal_sequence=None):
    target,allowed = sales_returns.TRANSITIONS[action]
    if record['status'] not in allowed:
        raise core.Problem(409,'invalid_return_stage')
    sellable = None
    rep = None
    if target=='received':
        sellable = sales_returns.receipt_quantity(record['qty'],data)
        rep = _return_destination(db,company,record['stock_rep'],data,custody=custody)
        if journal_sequence is None:
            db.execute('LOCK TABLE journal IN SHARE ROW EXCLUSIVE MODE')
        if rep is not None and sellable:
            db.execute("""INSERT INTO stock_custody(company,product,rep,stock,reserved)
                          VALUES (%s,%s,%s,%s,0)
                          ON CONFLICT (company,product,rep) DO UPDATE
                              SET stock=stock_custody.stock+EXCLUDED.stock""",
                       (company,record['product'],rep,sellable))
        db.execute('UPDATE products SET stock=stock+%s WHERE company=%s AND id=%s',
                   (sellable,company,record['product']))
    elif data:
        raise core.Problem(400,'invalid_return_fields')
    db.execute("""UPDATE sales_returns SET status=%s,sellable_qty=%s,stock_rep=%s,
                  received_at=CASE WHEN %s='received' THEN date_trunc('second',clock_timestamp()) END
                  WHERE company=%s AND id=%s""",(target,sellable,rep,target,company,reference))
    if target=='received':
        _post_journal(db,company,'sale_return',reference,'SALES_RETURNS','AR',record['amount'],sequence=journal_sequence)
    core.audit(db,company,actor,'sale_return.'+target,reference,
               {'return_id':reference,'order':record['order_id']},backend=postgres)
    return {'id':reference,'status':target,'amount':record['amount'],'sellable_qty':sellable}


def _return_destination(db, company, source, data, *, custody):
    if not custody:
        if data.get('stock_destination','main')!='main':
            raise core.Problem(409,'postgres_write_scope')
        return None
    if 'stock_destination' not in data:
        return source
    location = data['stock_destination']
    if location=='main':
        return None
    if not isinstance(location,str) or not postgres.one(
            db,"SELECT 1 FROM members WHERE company=%s AND user_id=%s AND role='rep'",company,location):
        raise core.Problem(404,'stock_location_not_found')
    return location


def _post_journal(db, company, kind, ref, debit, credit, amount, *, sequence=None, effective_at=None):
    try:
        db.execute("""INSERT INTO journal(company,kind,ref,debit,credit,amount,posted_at,source_sequence)
                      VALUES (%s,%s,%s,%s,%s,%s,COALESCE(%s::timestamptz,date_trunc('second',clock_timestamp())),
                             COALESCE(%s::bigint,(SELECT COALESCE(MAX(source_sequence),0)+1 FROM journal)))""",
                   (company,kind,ref,debit,credit,amount,effective_at,sequence))
    except postgres.DatabaseError as error:
        if error.sqlstate=='23514' and error.diag.message_primary=='posting_period_closed':
            raise core.Problem(409,'posting_period_closed') from None
        raise


def _approve_and_invoice(db, company, actor, order):
    selected = postgres.one(db, """
        SELECT o.id,o.product,o.qty,o.total,o.status,o.stage,o.stock_rep,o.version,f.approval,f.fulfillment
        FROM orders o JOIN flows f ON f.company=o.company AND f.version=o.version
        WHERE o.company=%s AND o.id=%s FOR UPDATE OF o
    """,company,order)
    if selected is None:
        raise core.Problem(404,'order_not_found')
    if selected['status']!='waiting' or selected['stage'] is not None or not selected['approval']:
        raise core.Problem(409,'order_not_waiting')
    if selected['stock_rep'] is not None or selected['fulfillment']:
        raise core.Problem(409,'postgres_write_scope')
    product = selected['product']
    qty = selected['qty']
    # The pilot preserves SQLite's historical source sequence. The table locks
    # serialize allocating the next movement and journal positions.
    db.execute('LOCK TABLE moves,journal IN SHARE ROW EXCLUSIVE MODE')
    position = postgres.one(db,'SELECT stock,reserved FROM sales_main_stock_check WHERE company=%s AND id=%s',
                            company,product)
    if position is None or position['stock']-position['reserved'] < qty:
        raise core.Problem(409,'stock_short')
    if db.execute("""UPDATE products SET stock=stock-%s WHERE company=%s AND id=%s
                     AND stock-reserved>=%s""",(qty,company,product,qty)).rowcount != 1:
        raise core.Problem(409,'stock_short')
    db.execute("""INSERT INTO moves(company,order_id,qty,source_sequence)
                  SELECT %s,%s,%s,COALESCE(MAX(source_sequence),0)+1 FROM moves""",(company,order,-qty))
    _post_journal(db,company,'invoice',order,'AR','SALES',selected['total'])
    db.execute("""INSERT INTO order_reference_costs(company,order_id,unit_cost)
                  SELECT company,%s,unit_cost FROM product_reference_costs
                  WHERE company=%s AND product=%s AND unit_cost IS NOT NULL""",(order,company,product))
    db.execute("UPDATE orders SET status='invoiced' WHERE company=%s AND id=%s",(company,order))
    core.audit(db,company,actor,'invoice.posted',order,{'order':order},backend=postgres)
    core.audit(db,company,actor,'order.approved',order,backend=postgres)
    return {'id':selected['id'],'status':'invoiced','stage':None,'version':selected['version']}


RETURN_OPERATIONS = {
    'request-return': ('request', False),
    'approve-return': ('approve', False),
    'reject-return': ('reject', False),
    'receive-return': ('receive', False),
    'request-custody-return': ('request', True),
    'approve-custody-return': ('approve', True),
    'reject-custody-return': ('reject', True),
    'receive-custody-return': ('receive', True),
}


def main():
    parser = argparse.ArgumentParser(description='Rehearse a MADAR sale, receipt, custody handover, return, refund or expense on an isolated synthetic recovery target')
    parser.add_argument('bundle')
    parser.add_argument('company')
    parser.add_argument('actor')
    parser.add_argument('order',metavar='TARGET',
                        help='Order, customer, return, handover, expense or expense category ID. Use - to request a handover.')
    parser.add_argument('--operation',choices=('collect-custody','request-handover','approve-handover','reject-handover',
                                               *RETURN_OPERATIONS,'refund-customer',
                                               'create-expense','approve-expense','reject-expense'))
    parser.add_argument('--qty',type=int,help='Units requested for return.')
    parser.add_argument('--sellable-qty',type=int,help='Units returned to sellable stock. Defaults to all returned units.')
    parser.add_argument('--stock-destination',help='Use main or the destination rep ID for custody return receipt.')
    parser.add_argument('idempotency_key')
    parser.add_argument('--amount',type=int,help='Cash amount in integer minor currency units.')
    parser.add_argument('--reason',help='Required reason for a cash refund.')
    parser.add_argument('--note',help='Required note for an expense.')
    parser.add_argument('--synthetic',action='store_true',required=True)
    args = parser.parse_args()
    try:
        scope = (os.environ.get('MADAR_POSTGRES_DSN'),os.environ.get('MADAR_POSTGRES_SCHEMA'),
                 args.bundle,args.company,args.actor,args.order,args.idempotency_key)
        result = _run_cli(scope,args.operation,args.amount,args.qty,args.sellable_qty,args.reason,args.note,args.stock_destination)
    except core.Problem as error:
        parser.exit(1,json.dumps({'status':'blocked','reason':error.code})+'\n')
    except (ValueError,OSError) as error:
        parser.exit(1,json.dumps({'status':'blocked','reason':str(error)})+'\n')
    except postgres.DatabaseError as error:
        parser.exit(1,json.dumps({'status':'blocked','reason':postgres.error_kind(error)})+'\n')
    print(json.dumps(result,sort_keys=True))


def _run_cli(scope, operation, amount, qty=None, sellable=None, reason=None, note=None, destination=None):
    if destination is not None and operation!='receive-custody-return':
        raise ValueError('--stock-destination applies to custody return receipt.')
    if operation in ('create-expense','approve-expense','reject-expense'):
        if qty is not None or sellable is not None or reason is not None:
            raise ValueError('Quantity and refund options cannot be used for an expense.')
        if operation=='create-expense':
            if amount is None or note is None:
                raise ValueError('Use --amount and --note to create an expense.')
            return create_expense(*scope[:-2],scope[-1],{'category':scope[-2],'amount':amount,'note':note})
        if amount is not None or note is not None:
            raise ValueError('Review uses the recorded expense fields.')
        decision = 'approved' if operation=='approve-expense' else 'rejected'
        return review_expense(*scope,decision)
    if note is not None:
        raise ValueError('--note applies to expense creation.')
    if operation=='refund-customer':
        if amount is None or reason is None or qty is not None or sellable is not None:
            raise ValueError('Use --amount and --reason for the cash refund.')
        return refund_customer(*scope,{'amount':amount,'reason':reason})
    if reason is not None:
        raise ValueError('--reason applies to cash refunds.')
    if operation in RETURN_OPERATIONS:
        action,custody = RETURN_OPERATIONS[operation]
        if amount is not None:
            raise ValueError('Return value uses the amount on the original order.')
        if action=='request':
            if qty is None or sellable is not None:
                raise ValueError('Use --qty to request a return.')
            return _request_return(*scope,{'qty':qty},custody=custody)
        if qty is not None or (sellable is not None and action!='receive'):
            raise ValueError('Only receipt accepts --sellable-qty.')
        data = {} if sellable is None else {'sellable_qty':sellable}
        if destination is not None:
            data['stock_destination'] = destination
        return _advance_return(*scope,action,data,custody=custody)
    if qty is not None or sellable is not None:
        raise ValueError('Quantity options apply to return operations.')
    if operation is None:
        return approve_main_order(*scope) if amount is None else receive_cash(*scope,{'amount':amount})
    if operation in ('collect-custody','request-handover'):
        if amount is None:
            raise ValueError('Use --amount for collection or a handover request.')
        if operation=='collect-custody':
            return receive_custody(*scope,{'amount':amount})
        if scope[-2]!='-':
            raise ValueError('Use - for the target when requesting a handover.')
        return request_handover(*scope[:-2],scope[-1],{'amount':amount})
    if amount is not None:
        raise ValueError('Review uses the amount recorded on the handover request.')
    decision = {'approve-handover':'approved','reject-handover':'rejected'}[operation]
    return review_handover(*scope,decision)


if __name__ == '__main__':
    main()
