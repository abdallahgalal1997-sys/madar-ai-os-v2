"""Read-only reconciliation of source documents and current stock projections."""
from madar import core, reports

# The main warehouse is a derived view, not an independent stock record.
# Reconstruct expected balances from source documents, not the current projections.
CHECKS = """
WITH business AS (
    SELECT product,stock_rep AS rep,-qty AS delta FROM orders
      WHERE company=:company AND status='invoiced'
    UNION ALL
    SELECT o.product,r.stock_rep,COALESCE(r.sellable_qty,0)
      FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
      WHERE r.company=:company AND r.status='received'
    UNION ALL
    SELECT c.product,c.stock_rep,c.counted-c.expected
      FROM inventory_counts c JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
      WHERE c.company=:company AND r.decision='adjust'
    UNION ALL
    SELECT product,NULL,qty FROM supplier_receipts WHERE company=:company
    UNION ALL
    SELECT r.product,NULL,-t.qty FROM supplier_returns t JOIN supplier_receipts r
      ON r.company=t.company AND r.id=t.receipt WHERE t.company=:company
    UNION ALL
    SELECT r.product,NULL,-t.qty FROM unbilled_supplier_returns t JOIN supplier_receipts r
      ON r.company=t.company AND r.id=t.receipt WHERE t.company=:company
), losses AS (
    SELECT t.product,-i.settled_qty AS delta FROM stock_dispatch_incidents i
      JOIN stock_transfers t ON t.company=i.company AND t.id=i.transfer
      WHERE i.company=:company AND i.status='approved'
), totals AS (
    SELECT product,SUM(delta) AS qty FROM (SELECT product,delta FROM business UNION ALL SELECT * FROM losses)
    GROUP BY product
), location_events AS (
    SELECT product,COALESCE(rep,'main') AS location,delta FROM business
    UNION ALL
    SELECT product,'main',quantity FROM inventory_openings WHERE company=:company
    UNION ALL
    SELECT product,'main',CASE direction WHEN 'issue' THEN -qty ELSE qty END
      FROM stock_transfers WHERE company=:company AND status='posted'
    UNION ALL
    SELECT t.product,t.rep,CASE t.direction WHEN 'issue' THEN t.qty ELSE -t.qty END
      FROM stock_transfers t LEFT JOIN stock_dispatches d ON d.company=t.company AND d.transfer=t.id
      WHERE t.company=:company AND t.status='posted' AND d.transfer IS NULL
    UNION ALL
    SELECT t.product,CASE m.kind WHEN 'receive' THEN t.rep ELSE 'main' END,m.qty
      FROM stock_dispatch_movements m JOIN stock_transfers t ON t.company=m.company AND t.id=m.transfer
      WHERE m.company=:company
), expected_locations AS (
    SELECT product,location,SUM(delta) AS qty FROM location_events GROUP BY product,location
), reservations AS (
    SELECT product,COALESCE(stock_rep,'main') AS location,SUM(qty) AS qty FROM orders
      WHERE company=:company AND status='waiting' AND stage IN ('preparing','ready','shipped')
      GROUP BY product,COALESCE(stock_rep,'main')
), actual_locations AS (
    SELECT product,'main' AS location,stock,reserved FROM main_stock WHERE company=:company
    UNION ALL
    SELECT product,rep,stock,reserved FROM stock_custody WHERE company=:company
), location_keys AS (
    SELECT product,location FROM actual_locations UNION SELECT product,location FROM expected_locations
    UNION SELECT product,location FROM reservations
), compared AS (
    SELECT k.product,k.location,COALESCE(e.qty,0) AS expected_stock,COALESCE(a.stock,0) AS actual_stock,
           COALESCE(r.qty,0) AS expected_reserved,COALESCE(a.reserved,0) AS actual_reserved,
           o.quantity IS NOT NULL AS has_opening
      FROM location_keys k LEFT JOIN actual_locations a USING(product,location)
      LEFT JOIN expected_locations e USING(product,location) LEFT JOIN reservations r USING(product,location)
      LEFT JOIN inventory_openings o ON o.company=:company AND o.product=k.product
), issues AS (
    SELECT p.id AS product,'all' AS location,'opening_unknown' AS kind,p.id AS ref,
           NULL AS expected,p.stock AS actual FROM products p LEFT JOIN inventory_openings o
      ON o.company=p.company AND o.product=p.id WHERE p.company=:company AND o.product IS NULL
    UNION ALL
    SELECT p.id,'all','total_stock',p.id,o.quantity+COALESCE(t.qty,0),p.stock
      FROM products p JOIN inventory_openings o ON o.company=p.company AND o.product=p.id
      LEFT JOIN totals t ON t.product=p.id WHERE p.company=:company AND p.stock<>o.quantity+COALESCE(t.qty,0)
    UNION ALL
    SELECT product,location,'location_stock',product,expected_stock,actual_stock FROM compared
      WHERE (location<>'main' OR has_opening) AND expected_stock<>actual_stock
    UNION ALL
    SELECT product,location,'reservation',product,expected_reserved,actual_reserved FROM compared
      WHERE expected_reserved<>actual_reserved
    UNION ALL
    SELECT product,location,'invalid_position',product,0,MIN(actual_stock,actual_reserved,actual_stock-actual_reserved)
      FROM compared WHERE actual_stock<0 OR actual_reserved<0 OR actual_reserved>actual_stock
    UNION ALL
    SELECT o.product,COALESCE(o.stock_rep,'main'),'sale_movement',o.id,
           CASE WHEN o.status='invoiced' THEN -o.qty ELSE 0 END,COALESCE(m.qty,0)
      FROM orders o LEFT JOIN moves m ON m.company=o.company AND m.order_id=o.id
      WHERE o.company=:company AND COALESCE(m.qty,0)<>CASE WHEN o.status='invoiced' THEN -o.qty ELSE 0 END
    UNION ALL
    SELECT product,'transit','dispatch_overdraw',id,0,remaining FROM stock_dispatch_progress
      WHERE company=:company AND remaining<0
)
"""


def report(db, company, role, query):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    params = dict(company=company, size=reports.PAGE_SIZE, offset=(page-1)*reports.PAGE_SIZE)
    counts = dict(db.execute(CHECKS + 'SELECT kind,COUNT(*) FROM issues GROUP BY kind', params))
    issues = [dict(row) for row in db.execute(CHECKS + '''
        SELECT i.*,p.name AS product_name,u.email AS location_name FROM issues i
        JOIN products p ON p.company=:company AND p.id=i.product
        LEFT JOIN members m ON m.company=:company AND m.user_id=i.location
        LEFT JOIN users u ON u.id=m.user_id
        ORDER BY i.kind,i.product,i.location,i.ref LIMIT :size OFFSET :offset''', params)]
    checked = db.execute('SELECT COUNT(*) FROM products WHERE company=?', (company,)).fetchone()[0]
    unknown = counts.get('opening_unknown', 0)
    return {'checked_products':checked, 'unknown_openings':unknown,
            'difference_count':sum(counts.values())-unknown, 'count':sum(counts.values()),
            'counts':counts, 'issues':issues, 'page':page, 'page_size':reports.PAGE_SIZE}
