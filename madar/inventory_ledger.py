import re

from madar import core, reports, stock_custody

MOVEMENTS = """
WITH movements AS (
    SELECT m.order_id AS ref,'sale' AS kind,m.qty AS delta,0 AS damaged,
           COALESCE(j.posted_at,a.created) AS posted_at,1 AS priority,COALESCE(a.id,j.rowid,m.rowid) AS seq,NULL AS note,o.stock_rep AS rep,a.actor AS actor
      FROM orders o JOIN moves m ON m.company=o.company AND m.order_id=o.id
      LEFT JOIN journal j ON j.company=o.company AND j.kind='invoice' AND j.ref=o.id
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=o.company
                          AND action='invoice.posted' AND subject=o.id)
     WHERE o.company=:company AND o.product=:product
    UNION ALL
    SELECT r.id,'return',COALESCE(r.sellable_qty,0),r.qty-COALESCE(r.sellable_qty,0),
           COALESCE(j.posted_at,r.received_at),1,COALESCE(a.id,j.rowid,r.rowid),NULL,r.stock_rep,a.actor
      FROM orders o JOIN sales_returns r ON r.company=o.company AND r.order_id=o.id
      LEFT JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=r.company
                          AND action='sale_return.received' AND subject=r.id)
     WHERE o.company=:company AND o.product=:product AND r.status='received'
    UNION ALL
    SELECT c.id,'adjustment',c.counted-c.expected,0,r.created,1,COALESCE(a.id,r.rowid),r.reason,c.stock_rep,r.reviewer
      FROM inventory_counts c JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=c.company
                          AND action='inventory_count.adjusted' AND subject=c.id)
     WHERE c.company=:company AND c.product=:product AND r.decision='adjust'
    UNION ALL
    SELECT r.id,'supplier_receipt',r.qty,0,r.created,1,COALESCE(a.id,r.rowid),
           s.name || CASE WHEN r.supplier_ref<>'' THEN ' · ' || r.supplier_ref ELSE '' END,NULL,a.actor
      FROM supplier_receipts r JOIN suppliers s ON s.company=r.company AND s.id=r.supplier
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=r.company
                          AND action='supplier_receipt.posted' AND subject=r.id)
     WHERE r.company=:company AND r.product=:product
    UNION ALL
    SELECT t.id,'supplier_return',-t.qty,0,COALESCE(j.posted_at,t.created),1,COALESCE(a.id,j.rowid,t.rowid),t.credit_ref,NULL,t.actor
      FROM supplier_receipts r JOIN supplier_returns t ON t.company=r.company AND t.receipt=r.id
      LEFT JOIN journal j ON j.company=t.company AND j.kind='supplier_return' AND j.ref=t.id
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=t.company
                          AND action='supplier_return.posted' AND subject=t.id)
     WHERE r.company=:company AND r.product=:product
    UNION ALL
    SELECT t.id,'unbilled_supplier_return',-t.qty,0,t.created,1,COALESCE(a.id,t.rowid),t.reason,NULL,t.actor
      FROM supplier_receipts r JOIN unbilled_supplier_returns t ON t.company=r.company AND t.receipt=r.id
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=t.company
                          AND action='unbilled_supplier_return.posted' AND subject=t.id)
     WHERE r.company=:company AND r.product=:product
    UNION ALL
    SELECT i.id,'dispatch_loss',-i.settled_qty,0,i.reviewed_at,1,COALESCE(a.id,i.rowid),i.review_reason,NULL,i.reviewer
      FROM stock_dispatch_incidents i JOIN stock_transfers t ON t.company=i.company AND t.id=i.transfer
      LEFT JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=i.company
                          AND action='stock_dispatch.incident_approved' AND subject=i.id)
     WHERE t.company=:company AND t.product=:product AND i.status='approved'
)
"""

TIMELINE = MOVEMENTS + """,
timeline AS (
    SELECT * FROM movements WHERE :location='all' OR (kind<>'dispatch_loss' AND rep IS :rep)
    UNION ALL
    SELECT :product,'opening',:seed,0,:created,0,0,NULL,NULL,NULL WHERE :seed>0
    UNION ALL
    SELECT t.id,'transfer_' || t.direction,
           CASE WHEN (t.direction='issue')=(:rep IS NOT NULL) THEN t.qty ELSE -t.qty END,
           0,t.reviewed_at,1,a.id,NULL,:rep,t.reviewer
      FROM stock_transfers t JOIN audit a ON a.company=t.company AND a.action='stock_transfer.posted' AND a.subject=t.id
     WHERE :location<>'all' AND t.company=:company AND t.product=:product AND t.status='posted'
       AND (:rep IS NULL OR t.rep=:rep)
       AND (:rep IS NULL OR NOT EXISTS (SELECT 1 FROM stock_dispatches d WHERE d.company=t.company AND d.transfer=t.id))
    UNION ALL
    SELECT m.transfer,'transfer_' || m.kind,m.qty,0,m.created,1,a.id,m.note,:rep,m.actor
      FROM stock_dispatch_movements m JOIN stock_transfers t ON t.company=m.company AND t.id=m.transfer
      JOIN audit a ON a.company=m.company AND a.action='stock_dispatch.' || m.kind AND a.subject=m.id
     WHERE :location<>'all' AND t.company=:company AND t.product=:product
       AND ((m.kind='receive' AND t.rep=:rep) OR (m.kind='recover' AND :rep IS NULL))
)
"""

SUMMARY = TIMELINE + """
SELECT COUNT(CASE WHEN posted_at>=:start AND posted_at<:end THEN 1 END) AS count,
       COUNT(CASE WHEN posted_at IS NULL THEN 1 END) AS undated,
       COALESCE(SUM(delta),0) AS total_delta,
       COALESCE(SUM(CASE WHEN posted_at<:start THEN delta END),0) AS opening,
       COALESCE(SUM(CASE WHEN posted_at>=:start AND posted_at<:end AND delta>0 THEN delta END),0) AS incoming,
       COALESCE(SUM(CASE WHEN posted_at>=:start AND posted_at<:end AND delta<0 THEN -delta END),0) AS outgoing,
       COALESCE(SUM(CASE WHEN posted_at>=:start AND posted_at<:end THEN damaged END),0) AS damaged
  FROM timeline
"""

ENTRIES = TIMELINE + """
SELECT ref,kind,delta,damaged,posted_at,note,
       (SELECT email FROM users WHERE id=timeline.actor) AS actor,
       :opening+SUM(delta) OVER (ORDER BY posted_at,priority,seq,kind,ref ROWS UNBOUNDED PRECEDING) AS balance
  FROM timeline WHERE posted_at>=:start AND posted_at<:end
 ORDER BY posted_at,priority,seq,kind,ref LIMIT :size OFFSET :offset
"""


def postgres_statement(statement):
    """Translate only known placeholders and storage-specific expressions."""
    statement = statement.replace('.rowid','.source_sequence').replace('rep IS :rep','rep IS NOT DISTINCT FROM :rep')
    types = {'rep':'text','company':'text','product':'text','location':'text',
             'start':'timestamptz','end':'timestamptz','created':'timestamptz',
             'seed':'bigint','opening':'bigint','offset':'bigint','size':'bigint'}
    return re.sub(r':([a-z_]+)\b',lambda m: f"%({m[1]})s::{types[m[1]]}",statement)


def report(db, company, role, product, query, user=None, *, postgres=False):
    try:
        fields = reports.query_fields(query, ('from', 'to', 'page', 'location'))
        first, last, start, end = reports.cairo_period(fields)
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    location = fields.get('location', 'all')
    if location == 'all':
        core.require_role(role, 'owner', 'accountant')
        rep = None
    else:
        if postgres:
            from madar import postgres_inventory_counts
            rep = postgres_inventory_counts.location(db,company,user['id'],role,location)
        else:
            rep = stock_custody.validate_location(db, company, location, user['id'] if role == 'rep' else None)
    statement = """SELECT p.name,p.stock,p.reserved,p.stock-p.reserved-COALESCE(t.qty,0) AS available,
                                  COALESCE(t.qty,0) AS in_transit,i.quantity,
                                  (SELECT MIN(created) FROM audit WHERE company=p.company
                                   AND action='product.created' AND subject=p.id) AS created
                             FROM products p LEFT JOIN inventory_openings i ON i.company=p.company AND i.product=p.id
                             LEFT JOIN stock_in_transit t ON t.company=p.company AND t.product=p.id
                            WHERE p.company=? AND p.id=?"""
    if postgres:
        item = db.execute(statement.replace('stock_in_transit','sales_stock_transit_check').replace('?','%s'),
                          (company,product)).fetchone()
        if item:
            for key in ('stock','reserved','available','in_transit','quantity'):
                if item[key] is not None:
                    item[key]=int(item[key])
    else:
        item = core.one(db,statement,company,product)
    if item is None:
        raise core.Problem(404, 'product_not_found')
    params = dict(company=company, product=product, start=start, end=end,
                  size=reports.PAGE_SIZE, offset=(page-1)*reports.PAGE_SIZE, location=location, rep=rep)
    inferred = rep is None and item['quantity'] is None
    if inferred:
        statement = MOVEMENTS + 'SELECT COALESCE(SUM(delta),0) AS movement FROM movements'
        movement = (int(db.execute(postgres_statement(statement),params).fetchone()['movement']) if postgres
                    else db.execute(statement,params).fetchone()[0])
        seed = item['stock'] - movement
    else:
        seed = item['quantity'] if rep is None else 0
    current = {key: item[key] for key in ('stock', 'reserved', 'available')}
    if location != 'all':
        if postgres:
            if rep is None:
                # Actual balances, not the reconstructed ledger calculation.
                custody = db.execute('SELECT COALESCE(SUM(stock),0) AS stock,COALESCE(SUM(reserved),0) AS reserved FROM stock_custody WHERE company=%s AND product=%s',
                                     (company,product)).fetchone()
                current = {'stock':item['stock']-int(custody['stock'])-item['in_transit'],
                           'reserved':item['reserved']-int(custody['reserved'])}
            else:
                current = db.execute('SELECT stock,reserved FROM stock_custody WHERE company=%s AND product=%s AND rep=%s',
                                     (company,product,rep)).fetchone() or {'stock':0,'reserved':0}
        else:
            current = stock_custody.position(db, company, product, rep)
        current['available'] = current['stock'] - current['reserved']
    params.update(seed=seed, created=item['created'])
    totals = dict(db.execute(postgres_statement(SUMMARY) if postgres else SUMMARY,params).fetchone())
    if postgres:
        totals = {key:int(value) for key,value in totals.items()}
    reliable = seed >= 0 and not totals['undated']
    opening = totals['opening'] if reliable else None
    closing = opening + totals['incoming'] - totals['outgoing'] if reliable else None
    entries = [dict(row) for row in db.execute(postgres_statement(ENTRIES) if postgres else ENTRIES,
                                               {**params, 'opening':opening})]
    if postgres:
        for row in entries:
            row['posted_at']=row['posted_at'].strftime('%Y-%m-%d %H:%M:%S')
            for key in ('delta','damaged','balance'):
                if row[key] is not None:
                    row[key]=int(row[key])
    total_delta = totals.pop('total_delta')
    return {
        'product': {'id': product, 'name': item['name']}, 'from': first.isoformat(), 'to': last.isoformat(),
        'page': page, 'page_size': reports.PAGE_SIZE, 'entries': entries, **totals,
        'opening': opening, 'closing': closing, 'inferred_seed': inferred,
        'stock_difference': None if inferred else current['stock'] - total_delta,
        'invalid_seed': seed < 0,
        'current': current,
        'in_transit': item['in_transit'] if location == 'all' else None,
    }
