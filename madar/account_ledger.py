from madar import chart_accounts, core, reports, trial_balance

ACCOUNT_ROWS = trial_balance.DATED_JOURNAL + """,
account_rows AS (
    SELECT seq,ref,kind,posted_at,customer,
           CASE WHEN debit=:account THEN amount ELSE 0 END AS debit_amount,
           CASE WHEN credit=:account THEN amount ELSE 0 END AS credit_amount,
           CASE WHEN debit=:account THEN credit ELSE debit END AS other_account
      FROM dated WHERE debit=:account OR credit=:account
)
"""

SUMMARY = ACCOUNT_ROWS + """
SELECT COUNT(*) AS all_entries,
       COUNT(CASE WHEN posted_at IS NULL THEN 1 END) AS undated_entries,
       COUNT(CASE WHEN posted_at>=:start AND posted_at<:end THEN 1 END) AS count,
       COALESCE(SUM(CASE WHEN posted_at<:start THEN debit_amount-credit_amount END),0) AS opening,
       COALESCE(SUM(CASE WHEN posted_at>=:start AND posted_at<:end THEN debit_amount END),0) AS debit,
       COALESCE(SUM(CASE WHEN posted_at>=:start AND posted_at<:end THEN credit_amount END),0) AS credit
  FROM account_rows
"""

ENTRIES = ACCOUNT_ROWS + """
SELECT ref,kind,posted_at,customer,other_account,debit_amount,credit_amount,
       :opening+SUM(debit_amount-credit_amount) OVER (
           ORDER BY posted_at,seq ROWS UNBOUNDED PRECEDING
       ) AS balance
  FROM account_rows WHERE posted_at>=:start AND posted_at<:end
 ORDER BY posted_at,seq LIMIT :size OFFSET :offset
"""


def report(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('account', 'from', 'to', 'page'))
        account = core.field(fields, 'account', 100)
        first, last, start, end = reports.cairo_period(fields)
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    if postgres:
        from madar import postgres_finance_reports
        return postgres_finance_reports.ledger_report(db,company,{'account':account,'from':first.isoformat(),'to':last.isoformat(),'page':page},staff=True)
    params = dict(company=company, account=account, start=start, end=end,
                  size=reports.PAGE_SIZE, offset=(page-1)*reports.PAGE_SIZE)
    names = {row['code']: row['name'] for row in chart_accounts.accounts(db, company)}
    totals = dict(db.execute(SUMMARY, params).fetchone())
    exists = totals.pop('all_entries') > 0
    if account not in names and not exists:
        raise core.Problem(404, 'ledger_account_not_found')
    opening = totals['opening']
    entries = [dict(row) for row in db.execute(ENTRIES, {**params, 'opening': opening})]
    return render(account,first,last,page,totals,entries,names)


def render(account,first,last,page,totals,entries,names):
    opening = totals['opening']
    for entry in entries:
        entry['other_name'] = names.get(entry['other_account'], entry['other_account'])
    return {
        'account': account, 'name': names.get(account, account),
        'from': first.isoformat(), 'to': last.isoformat(),
        'page': page, 'page_size': reports.PAGE_SIZE, 'entries': entries,
        **totals, 'closing': opening + totals['debit'] - totals['credit'],
    }
