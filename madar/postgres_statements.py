"""Customer-account entries and balances from PostgreSQL."""
from madar import postgres_storage as pg


def statement(db, company, customer, period=None):
    """Read an already authorized customer in the caller's transaction."""
    if period is None:
        opening = 0
        metadata = {}
        order='posted_at NULLS FIRST,source_sequence' if pg.opening_balances_available(db) else 'source_sequence'
        entries = pg.rows(db, f'''
            SELECT ref,kind,debit,credit,posted_at,
                   SUM(debit-credit) OVER (ORDER BY {order} ROWS UNBOUNDED PRECEDING) AS balance
            FROM sales_account_entries WHERE company=%s AND customer=%s ORDER BY {order}
        ''', company, customer['id'])
    else:
        first, last, start, end = period
        summary = pg.one(db, '''
            SELECT COALESCE(SUM(debit-credit) FILTER (WHERE posted_at<%s::timestamptz),0) AS opening,
                   COUNT(*) FILTER (WHERE posted_at IS NULL) AS undated
            FROM sales_account_entries WHERE company=%s AND customer=%s
        ''', start, company, customer['id'])
        opening = None if summary['undated'] else int(summary['opening'])
        metadata = {'period':{'from':first.isoformat(),'to':last.isoformat(),
                              'opening':opening,'undated':summary['undated']}}
        entries = pg.rows(db, '''
            SELECT ref,kind,debit,credit,posted_at,
                   %s::numeric + SUM(debit-credit) OVER (
                       ORDER BY posted_at,source_sequence ROWS UNBOUNDED PRECEDING) AS balance
            FROM sales_account_entries
            WHERE company=%s AND customer=%s AND posted_at>=%s::timestamptz AND posted_at<%s::timestamptz
            ORDER BY posted_at,source_sequence
        ''', opening, company, customer['id'], start, end)
    for entry in entries:
        if entry['balance'] is not None:
            entry['balance'] = int(entry['balance'])
    return {'customer':customer,'entries':entries,'balance':entries[-1]['balance'] if entries else opening,
            **metadata}
