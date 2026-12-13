from madar import core, reports, procurement_storage as st

# The source documents determine which operations should have a journal entry.
DOCUMENTS = """
WITH documents AS (
    SELECT 'invoice' AS kind,id AS ref,total AS amount,'AR' AS debit,'SALES' AS credit,
           status='invoiced' AS posted
      FROM orders WHERE company=:company
    UNION ALL
    SELECT 'receipt',id,amount,NULL,'AR',1 FROM receipts WHERE company=:company
    UNION ALL
    SELECT 'sale_return',id,amount,'SALES_RETURNS','AR',status='received'
      FROM sales_returns WHERE company=:company
    UNION ALL
    SELECT 'customer_refund',id,amount,'AR','CASH',1 FROM customer_refunds WHERE company=:company
    UNION ALL
    SELECT 'handover',id,amount,'CASH','REP_CUSTODY',status='approved'
      FROM cash_handovers WHERE company=:company
    UNION ALL
    SELECT 'expense',id,amount,'OPERATING_EXPENSE',
           CASE source WHEN 'cash' THEN 'CASH' ELSE 'REP_CUSTODY' END,status='approved'
      FROM expenses WHERE company=:company
    UNION ALL
    SELECT CASE WHEN c.counted<c.expected THEN 'cash_shortage' ELSE 'cash_surplus' END,
           c.id,ABS(c.counted-c.expected),
           CASE WHEN c.counted<c.expected THEN 'CASH_SHORTAGE' ELSE 'CASH' END,
           CASE WHEN c.counted<c.expected THEN 'CASH' ELSE 'CASH_SURPLUS' END,1
      FROM cash_counts c JOIN cash_count_reviews r ON r.company=c.company AND r.count_id=c.id
     WHERE c.company=:company AND r.decision='adjust'
    UNION ALL
    SELECT 'supplier_invoice',receipt,amount,'PURCHASES_CLEARING','AP',1
      FROM supplier_invoices WHERE company=:company
    UNION ALL
    SELECT 'supplier_payment',id,amount,'AP','CASH',1
      FROM supplier_payments WHERE company=:company
    UNION ALL
    SELECT 'supplier_return',id,amount,'AP','PURCHASES_CLEARING',1
      FROM supplier_returns WHERE company=:company
    UNION ALL
    SELECT 'supplier_refund',id,amount,'CASH','AP',1
      FROM supplier_refunds WHERE company=:company
),
checked AS (
    SELECT d.kind,d.ref,d.amount AS document_amount,j.amount AS journal_amount,
           d.debit AS expected_debit,d.credit AS expected_credit,j.debit,j.credit,
           CASE WHEN j.ref IS NULL THEN 'missing' ELSE 'mismatch' END AS issue,
           j.amount<>d.amount AS wrong_amount,
           (j.credit<>d.credit OR CASE WHEN d.kind='receipt' THEN j.debit NOT IN ('CASH','REP_CUSTODY')
                                       ELSE j.debit<>d.debit END) AS wrong_accounts
      FROM documents d
      LEFT JOIN journal j ON j.company=:company AND j.kind=d.kind AND j.ref=d.ref
     WHERE d.posted
    UNION ALL
    SELECT j.kind,j.ref,d.amount,j.amount,d.debit,d.credit,j.debit,j.credit,
           CASE WHEN d.ref IS NULL THEN 'orphan' ELSE 'premature' END,0,0
      FROM journal j
      LEFT JOIN documents d ON d.kind=j.kind AND d.ref=j.ref
     WHERE j.company=:company AND (d.ref IS NULL OR NOT d.posted)
),
issues AS (
    SELECT * FROM checked WHERE issue<>'mismatch' OR wrong_amount OR wrong_accounts
)
"""


def report(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    params = dict(company=company, size=reports.PAGE_SIZE, offset=(page-1)*reports.PAGE_SIZE)
    counts = {key: 0 for key in ('missing', 'orphan', 'premature', 'mismatch')}
    sql=DOCUMENTS
    if postgres:
        from madar import postgres_storage as pg
        if pg.opening_balances_available(db):
            sql=sql.replace("),\nchecked AS (","""
    UNION ALL
    SELECT 'opening_balance',id,ABS(amount-previous_amount),
           CASE WHEN amount>previous_amount THEN 'AR' ELSE 'OPENING_EQUITY' END,
           CASE WHEN amount>previous_amount THEN 'OPENING_EQUITY' ELSE 'AR' END,
           amount<>previous_amount FROM customer_opening_entries WHERE company=:company
),
checked AS (""")
        if pg.affiliate_finance_available(db):
            sql=sql.replace("),\nchecked AS (","""
    UNION ALL
    SELECT kind,id,amount,debit,credit,TRUE FROM affiliate_financial_entries WHERE company=:company
),
checked AS (""")
        # PostgreSQL requires consistent boolean types across UNION branches.
        sql=sql.replace(",1 FROM",",TRUE FROM").replace(",1\n",",TRUE\n").replace("END,1\n","END,TRUE\n").replace("END,0,0","END,FALSE,FALSE")
    for row in st.rows(db,sql+'SELECT issue,COUNT(*) AS count FROM issues GROUP BY issue',params,postgres=postgres):
        counts[row['issue']]=row['count']
    checked=st.scalar(db,sql+'SELECT COUNT(*) AS count FROM documents WHERE posted',params,postgres=postgres)
    issues=st.rows(db,sql+"""
        SELECT * FROM issues ORDER BY issue,kind,ref LIMIT :size OFFSET :offset""",params,postgres=postgres)
    if postgres:
        for issue in issues:
            for key in ('wrong_amount','wrong_accounts'):
                if issue[key] is not None: issue[key]=int(issue[key])
    return {
        'checked_documents': checked, 'counts': counts, 'count': sum(counts.values()),
        'page': page, 'page_size': reports.PAGE_SIZE, 'issues': issues,
    }
