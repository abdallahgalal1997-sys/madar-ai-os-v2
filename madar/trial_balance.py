from madar import chart_accounts, core, reports

TOTAL_FIELDS = ('opening_debit', 'opening_credit', 'debit', 'credit', 'closing_debit', 'closing_credit')

DATED_JOURNAL = reports.ACTIVITY_ROWS + """,
dated AS (
    SELECT j.rowid AS seq,j.ref,j.kind,j.debit,j.credit,j.amount,
           COALESCE(j.posted_at,a.posted_at) AS posted_at,a.customer
      FROM journal j
      LEFT JOIN activity a ON a.seq=j.rowid AND a.kind=j.kind
      WHERE j.company=:company
)
"""

BALANCES = DATED_JOURNAL + """,
sides AS (
    SELECT debit AS account,amount AS debit,0 AS credit,posted_at FROM dated
    UNION ALL
    SELECT credit,0,amount,posted_at FROM dated
)
SELECT account,
       SUM(CASE WHEN posted_at<:start THEN debit-credit ELSE 0 END) AS opening,
       SUM(CASE WHEN posted_at>=:start AND posted_at<:end THEN debit ELSE 0 END) AS debit,
       SUM(CASE WHEN posted_at>=:start AND posted_at<:end THEN credit ELSE 0 END) AS credit,
       SUM(CASE WHEN posted_at IS NULL THEN 1 ELSE 0 END) AS undated_sides
  FROM sides
 WHERE posted_at<:end OR posted_at IS NULL
 GROUP BY account
"""


def report(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('from', 'to'))
        first, last, start, end = reports.cairo_period(fields)
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    if postgres:
        from madar import postgres_finance_reports
        return postgres_finance_reports.trial_report(db,company,{'from':first.isoformat(),'to':last.isoformat()})
    entries = {row['account']: row for row in db.execute(BALANCES, dict(company=company, start=start, end=end))}
    names = {row['code']: row['name'] for row in chart_accounts.accounts(db, company)}
    return render(first,last,entries,names)


def render(first,last,entries,names):
    accounts = []
    for account in dict.fromkeys((*names, *sorted(entries))):
        row = entries.get(account)
        opening, debit, credit = (row['opening'], row['debit'], row['credit']) if row else (0, 0, 0)
        closing = opening + debit - credit
        accounts.append({
            'account': account, 'name': names.get(account, account),
            'opening_debit': max(opening, 0), 'opening_credit': max(-opening, 0),
            'debit': debit, 'credit': credit,
            'closing_debit': max(closing, 0), 'closing_credit': max(-closing, 0),
        })
    return {
        'from': first.isoformat(), 'to': last.isoformat(), 'accounts': accounts,
        'totals': {field: sum(row[field] for row in accounts) for field in TOTAL_FIELDS},
        'undated_entries': sum(row['undated_sides'] for row in entries.values()) // 2,
    }
