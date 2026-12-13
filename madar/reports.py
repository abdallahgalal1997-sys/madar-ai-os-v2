from datetime import date, datetime, time, timedelta, timezone
from urllib.parse import parse_qs
from zoneinfo import ZoneInfo

from madar import core, treasury, procurement_storage as st

CAIRO = ZoneInfo('Africa/Cairo')
KINDS = ('invoice', 'sale_return', 'receipt', 'customer_refund', 'expense', 'handover', 'cash_shortage', 'cash_surplus', 'supplier_invoice', 'supplier_payment', 'supplier_return', 'supplier_refund', 'visit')
ADMIN_KINDS = ('customer_refund', 'cash_shortage', 'cash_surplus', 'supplier_invoice', 'supplier_payment', 'supplier_return', 'supplier_refund')
PAGE_SIZE = 30

ACTIVITY_ROWS = """
WITH activity AS (
    SELECT j.rowid AS seq,j.ref,j.kind,j.amount,COALESCE(j.posted_at,a.created) AS posted_at,c.name AS customer,
           o.actor,c.rep AS customer_rep,NULL AS own_actor
      FROM journal j JOIN orders o ON o.company=j.company AND o.id=j.ref
      JOIN customers c ON c.company=o.company AND c.id=o.customer
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=j.company
                           AND action='invoice.posted' AND subject=j.ref)
     WHERE j.company=:company AND j.kind='invoice'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,r.received_at),c.name,r.actor,c.rep,NULL
      FROM journal j JOIN sales_returns r ON r.company=j.company AND r.id=j.ref
      JOIN orders o ON o.company=r.company AND o.id=r.order_id
      JOIN customers c ON c.company=o.company AND c.id=o.customer
     WHERE j.company=:company AND j.kind='sale_return'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,r.created),c.name,r.actor,c.rep,r.actor
      FROM journal j JOIN receipts r ON r.company=j.company AND r.id=j.ref
      JOIN customers c ON c.company=r.company AND c.id=r.customer
     WHERE j.company=:company AND j.kind='receipt'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,r.created),c.name,r.actor,c.rep,NULL
      FROM journal j JOIN customer_refunds r ON r.company=j.company AND r.id=j.ref
      JOIN customers c ON c.company=r.company AND c.id=r.customer
     WHERE j.company=:company AND j.kind='customer_refund'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,e.reviewed_at),NULL,e.actor,NULL,e.actor
      FROM journal j JOIN expenses e ON e.company=j.company AND e.id=j.ref
     WHERE j.company=:company AND j.kind='expense'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,h.reviewed_at),NULL,h.rep,NULL,h.rep
      FROM journal j JOIN cash_handovers h ON h.company=j.company AND h.id=j.ref
     WHERE j.company=:company AND j.kind='handover'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,r.created),NULL,r.reviewer,NULL,NULL
      FROM journal j JOIN cash_count_reviews r ON r.company=j.company AND r.count_id=j.ref
     WHERE j.company=:company AND j.kind IN ('cash_shortage','cash_surplus')
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,i.created),s.name,i.actor,NULL,NULL
      FROM journal j JOIN supplier_invoices i ON i.company=j.company AND i.receipt=j.ref
      JOIN supplier_receipts r ON r.company=i.company AND r.id=i.receipt
      JOIN suppliers s ON s.company=r.company AND s.id=r.supplier
     WHERE j.company=:company AND j.kind='supplier_invoice'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,p.created),s.name,p.actor,NULL,NULL
      FROM journal j JOIN supplier_payments p ON p.company=j.company AND p.id=j.ref
      JOIN suppliers s ON s.company=p.company AND s.id=p.supplier
     WHERE j.company=:company AND j.kind='supplier_payment'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,t.created),s.name,t.actor,NULL,NULL
      FROM journal j JOIN supplier_returns t ON t.company=j.company AND t.id=j.ref
      JOIN supplier_receipts r ON r.company=t.company AND r.id=t.receipt
      JOIN suppliers s ON s.company=r.company AND s.id=r.supplier
     WHERE j.company=:company AND j.kind='supplier_return'
    UNION ALL
    SELECT j.rowid,j.ref,j.kind,j.amount,COALESCE(j.posted_at,r.created),s.name,r.actor,NULL,NULL
      FROM journal j JOIN supplier_refunds r ON r.company=j.company AND r.id=j.ref
      JOIN suppliers s ON s.company=r.company AND s.id=r.supplier
     WHERE j.company=:company AND j.kind='supplier_refund'
    UNION ALL
    SELECT v.rowid,v.id,'visit',0,v.created,c.name,v.rep,c.rep,v.rep
      FROM visits v JOIN customers c ON c.company=v.company AND c.id=v.customer WHERE v.company=:company
)
"""

ACTIVITY = ACTIVITY_ROWS + """, visible AS (
    SELECT * FROM activity WHERE posted_at>=:start AND posted_at<:end
      AND (:rep IS NULL
           OR (kind IN ('invoice','sale_return') AND customer_rep=:rep)
           OR (kind IN ('receipt','visit') AND own_actor=:rep AND customer_rep=:rep)
           OR (kind IN ('expense','handover') AND own_actor=:rep))
)
"""


def utc_bounds(params,postgres,*keys):
    """Bind Cairo-derived UTC instants explicitly; independent of database timezone."""
    if not postgres:return params
    return {**params,**{key:datetime.fromisoformat(params[key]).replace(tzinfo=timezone.utc) for key in keys}}


def activity_sql(sql,postgres=False):
    if not postgres:return sql
    return (sql.replace(':rep IS NULL','CAST(:rep AS text) IS NULL')
               .replace(':kind IS NULL','CAST(:kind AS text) IS NULL'))


def date_option(value):
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError()
    return result


def query_fields(query, allowed):
    fields = parse_qs(query, keep_blank_values=True, max_num_fields=len(allowed), strict_parsing=True)
    if set(fields) - set(allowed) or any(len(items) != 1 for items in fields.values()):
        raise ValueError()
    return {key: items[0] for key, items in fields.items()}


def cairo_period(fields):
    first = date_option(fields.get('from', fields.get('to', datetime.now(CAIRO).date().isoformat())))
    last = date_option(fields.get('to', first.isoformat()))
    if first > last:
        raise ValueError()
    start = datetime.combine(first, time.min, CAIRO).astimezone(timezone.utc)
    end = datetime.combine(last + timedelta(days=1), time.min, CAIRO).astimezone(timezone.utc)
    return first, last, start.strftime('%Y-%m-%d %H:%M:%S'), end.strftime('%Y-%m-%d %H:%M:%S')


def criteria(query):
    try:
        fields = query_fields(query, ('from','to','kind','page'))
        first, last, start, end = cairo_period(fields)
        kind = fields.get('kind')
        page = int(fields.get('page', '1'))
        if (kind is not None and kind not in KINDS) or not 1 <= page <= 1_000_000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    return first, last, kind, page, start, end


def report(db, company, user, role, query, *, postgres=False):
    first, last, kind, page, start, end = criteria(query)
    rep = user['id'] if role == 'rep' else None
    params = dict(company=company, rep=rep, start=start, end=end, kind=kind,
                  size=PAGE_SIZE, offset=(page-1)*PAGE_SIZE)
    params=utc_bounds(params,postgres,'start','end')
    # Group operational invoice counts and amounts; journal and item reports remain line-level.
    activity = ACTIVITY + """, report_visible AS (
        SELECT v.seq,v.ref,v.kind,v.amount,v.posted_at,v.customer,v.actor
          FROM visible v WHERE v.kind<>'invoice' OR NOT EXISTS(SELECT 1 FROM sales_document_lines l WHERE l.company=:company AND l.order_id=v.ref)
        UNION ALL
        SELECT MIN(v.seq),MIN(v.ref),v.kind,SUM(v.amount),MIN(v.posted_at),v.customer,v.actor
          FROM visible v JOIN sales_document_lines l ON l.company=:company AND l.order_id=v.ref
          WHERE v.kind='invoice' GROUP BY l.document,v.kind,v.customer,v.actor
    )"""
    totals = {key: {'amount':0,'count':0} for key in KINDS if rep is None or key not in ADMIN_KINDS}
    for row in st.rows(db,activity_sql(activity + 'SELECT kind,SUM(amount) AS amount,COUNT(*) AS count FROM report_visible GROUP BY kind',postgres),params,postgres=postgres):
        totals[row['kind']] = {'amount':row['amount'], 'count':row['count']}
    operations = st.rows(db,activity_sql(activity + """
        SELECT v.ref,v.kind,v.amount,v.posted_at,v.customer,u.email FROM report_visible v
        JOIN users u ON u.id=v.actor WHERE :kind IS NULL OR v.kind=:kind
        ORDER BY v.posted_at DESC,v.seq DESC LIMIT :size OFFSET :offset""",postgres),params,postgres=postgres)
    balance_sql = """WITH balances AS (
        SELECT c.id,SUM(a.debit-a.credit) AS amount FROM customers c JOIN account_entries a
          ON a.company=c.company AND a.customer=c.id
        WHERE c.company=:company AND (:rep IS NULL OR c.rep=:rep) GROUP BY c.id
    ) SELECT COALESCE(SUM(CASE WHEN amount>0 THEN amount END),0) AS due,
             COALESCE(SUM(CASE WHEN amount<0 THEN -amount END),0) AS credit FROM balances"""
    if postgres: balance_sql=balance_sql.replace("JOIN account_entries","JOIN sales_account_entries")
    receivables=st.one(db,activity_sql(balance_sql,postgres),params,postgres=postgres)
    custody = sum(row['custody'] for row in treasury.balances(db, company, rep,postgres=postgres))
    snapshot = {**receivables, 'custody':custody}
    if rep is None:
        snapshot['cash'] = treasury.cash_balance(db, company,postgres=postgres)
    count = totals.get(kind, {}).get('count', 0) if kind else sum(v['count'] for v in totals.values())
    return {
        'from':first.isoformat(), 'to':last.isoformat(), 'page':page, 'page_size':PAGE_SIZE,
        'count':count, 'totals':totals, 'snapshot':snapshot, 'operations':operations,
        'net_sales':totals['invoice']['amount']-totals['sale_return']['amount'],
    }
