from madar import core, reports


def period(query):
    try:
        fields = reports.query_fields(query, ('from', 'to'))
        return reports.cairo_period(fields)
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_statement_period') from None


def read(db, company, user, role, customer_id, query=''):
    if not query:
        return core.customer_statement(db, company, user, role, customer_id)
    customer = core.permitted_customer(db, company, user, role, customer_id)
    first, last, start, end = period(query)
    params = dict(company=company,customer=customer_id,start=start,end=end)
    opening = db.execute("""SELECT COALESCE(SUM(CASE WHEN posted_at<:start THEN debit-credit END),0) AS balance,
                                   COUNT(CASE WHEN posted_at IS NULL THEN 1 END) AS undated
                              FROM account_entries WHERE company=:company AND customer=:customer""", params).fetchone()
    initial = None if opening['undated'] else opening['balance']
    entries = [dict(row) for row in db.execute("""
        SELECT ref,kind,debit,credit,posted_at,
               :opening+SUM(debit-credit) OVER (ORDER BY posted_at,sequence ROWS UNBOUNDED PRECEDING) AS balance
          FROM account_entries
         WHERE company=:company AND customer=:customer AND posted_at>=:start AND posted_at<:end
         ORDER BY posted_at,sequence
    """, {**params, 'opening': initial})]
    closing = entries[-1]['balance'] if entries else initial
    return {'customer': dict(customer), 'entries': entries, 'balance': closing,
            'period': {'from': first.isoformat(), 'to': last.isoformat(), 'opening': initial, 'undated': opening['undated']}}
