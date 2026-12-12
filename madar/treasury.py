from madar import core, procurement_storage as st


def balances(db, company, rep=None, *, postgres=False):
    scope = ' AND m.user_id=?' if rep is not None else ''
    params = (company, rep) if rep is not None else (company,)
    return st.rows(db, """WITH collected AS (
        SELECT r.company,r.actor,SUM(j.amount) AS total FROM receipts r JOIN journal j
            ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id AND j.debit='REP_CUSTODY'
        WHERE r.company=? GROUP BY r.company,r.actor
    ), debit_custody AS (
        SELECT h.company,h.rep,j.amount FROM cash_handovers h JOIN journal j
            ON j.company=h.company AND j.kind='handover' AND j.ref=h.id
        WHERE h.company=?
        UNION ALL
        SELECT e.company,e.actor,j.amount FROM expenses e JOIN journal j
            ON j.company=e.company AND j.kind='expense' AND j.ref=e.id AND j.credit='REP_CUSTODY'
        WHERE e.company=?
    ), transferred AS (
        SELECT company,rep,SUM(amount) AS total FROM debit_custody GROUP BY company,rep
    ), pending_items AS (
        SELECT company,rep,amount FROM cash_handovers WHERE company=? AND status='pending'
        UNION ALL
        SELECT company,actor,amount FROM expenses WHERE company=? AND source='custody' AND status='pending'
    ), pending AS (
        SELECT company,rep,SUM(amount) AS total FROM pending_items GROUP BY company,rep
    )
    SELECT m.user_id AS rep,u.email,COALESCE(c.total,0)-COALESCE(t.total,0) AS custody,
           COALESCE(p.total,0) AS pending
      FROM members m JOIN users u ON u.id=m.user_id
      LEFT JOIN collected c ON c.company=m.company AND c.actor=m.user_id
      LEFT JOIN transferred t ON t.company=m.company AND t.rep=m.user_id
      LEFT JOIN pending p ON p.company=m.company AND p.rep=m.user_id
     WHERE m.company=? AND m.role='rep'""" + scope + ' ORDER BY u.email',
                     (company, company, company, company, company, *params),postgres=postgres)


def workspace(db, company, user, role, *, postgres=False):
    rep = user['id'] if role == 'rep' else None
    params = (company, rep) if rep is not None else (company,)
    scope = ' AND h.rep=?' if rep is not None else ''
    result = {
        'balances': balances(db, company, rep,postgres=postgres),
        'handovers': st.rows(db, """SELECT h.id,h.amount,h.status,h.created,h.reviewed_at,
                                            u.email,reviewer.email AS reviewer
                                       FROM cash_handovers h JOIN users u ON u.id=h.rep
                                       LEFT JOIN users reviewer ON reviewer.id=h.reviewed_by
                                      WHERE h.company=?""" + scope + ' ORDER BY h.rowid DESC', params,postgres=postgres),
    }
    if rep is None:
        result['cash'] = cash_balance(db, company,postgres=postgres)
    return result


def cash_position(db, company, *, postgres=False):
    statement = """SELECT COALESCE(SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END),0) AS expected,
                                      COALESCE(MAX(rowid),0) AS journal_revision
                               FROM journal WHERE company=? AND (debit='CASH' OR credit='CASH')"""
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
