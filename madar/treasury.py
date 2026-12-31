from madar import core, procurement_storage as st, operational_queries


def balances(db, company, rep=None, *, postgres=False):
    scope = ' AND m.user_id=?' if rep is not None else ''
    params = (company, rep) if rep is not None else (company,)
    return st.rows(db, operational_queries.BALANCES + scope + ' ORDER BY u.email',
                     (company, company, company, company, company, *params),postgres=postgres)


def workspace(db, company, user, role, *, postgres=False):
    rep = user['id'] if role == 'rep' else None
    params = (company, rep) if rep is not None else (company,)
    scope = ' AND h.rep=?' if rep is not None else ''
    result = {
        'balances': balances(db, company, rep,postgres=postgres),
        'handovers': st.rows(db, operational_queries.HANDOVERS + scope + ' ORDER BY h.rowid DESC', params,postgres=postgres),
    }
    if rep is None:
        result['cash'] = cash_balance(db, company,postgres=postgres)
    return result


def cash_position(db, company, *, postgres=False):
    statement = operational_queries.CASH
    if postgres: statement=statement.replace('MAX(rowid)','MAX(source_sequence)')
    return st.one(db,statement,(company,),postgres=postgres)


def cash_balance(db, company, *, postgres=False):
    return cash_position(db, company,postgres=postgres)['expected']


def refund_details(data):
    if set(data) != {'amount', 'reason'}:
        raise core.Problem(400, 'invalid_refund_fields')
    return core.integer(data, 'amount', 10**13), core.field(data, 'reason', 250)


def refund_customer(db, company, user, customer_id, data):
    amount, reason = refund_details(data)
    balance = core.customer_balance(db, company, customer_id)
    if amount > -balance:
        raise core.Problem(409, 'insufficient_customer_credit')
    if amount > cash_balance(db, company):
        raise core.Problem(409, 'insufficient_cash')
    refund_id = core.identifier()
    db.execute("""INSERT INTO customer_refunds(company,id,customer,actor,amount,reason)
                  VALUES (?,?,?,?,?,?)""", (company, refund_id, customer_id, user['id'], amount, reason))
    core.post_journal(db, company, 'customer_refund', refund_id, 'AR', 'CASH', amount)
    core.audit(db, company, user['id'], 'customer_refund.posted', refund_id,
               {'customer':customer_id,'refund':refund_id})
    return {'id':refund_id, 'balance':balance + amount}


def handover_amount(data):
    if set(data) != {'amount'}:
        raise core.Problem(400, 'invalid_handover_fields')
    return core.integer(data, 'amount', 10**13)


def request_handover(db, company, user, data):
    amount = handover_amount(data)
    account, = balances(db, company, user['id'])
    if amount > account['custody'] - account['pending']:
        raise core.Problem(409, 'insufficient_custody')
    handover = core.identifier()
    db.execute('INSERT INTO cash_handovers(company,id,rep,amount) VALUES (?,?,?,?)',
               (company, handover, user['id'], amount))
    core.audit(db, company, user['id'], 'handover.requested', handover,
               {'handover':handover, 'rep':user['id']})
    return {'id':handover, 'status':'pending'}


def review_handover(db, company, user, handover_id, decision):
    handover = core.one(db, 'SELECT rep,amount,status FROM cash_handovers WHERE company=? AND id=?',
                        company, handover_id)
    if handover is None:
        raise core.Problem(404, 'handover_not_found')
    if handover['status'] != 'pending':
        raise core.Problem(409, 'handover_reviewed')
    if decision == 'approved':
        account, = balances(db, company, handover['rep'])
        if handover['amount'] > account['custody']:
            raise core.Problem(409, 'insufficient_custody')
        core.post_journal(db, company, 'handover', handover_id, 'CASH', 'REP_CUSTODY', handover['amount'])
    db.execute("""UPDATE cash_handovers SET status=?,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP
                  WHERE company=? AND id=?""", (decision, user['id'], company, handover_id))
    core.audit(db, company, user['id'], 'handover.' + decision, handover_id,
               {'handover':handover_id, 'rep':handover['rep']})
    return {'id':handover_id, 'status':decision}
