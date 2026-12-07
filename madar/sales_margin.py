from madar import core, reports

ACTIVITY = reports.ACTIVITY_ROWS + """,
sale_lines AS (
    SELECT a.seq,a.ref,a.kind,a.amount AS revenue,a.posted_at,p.name AS product,o.qty,
           o.qty AS cost_qty,0 AS damaged,c.unit_cost
      FROM activity a JOIN orders o ON o.company=:company AND o.id=a.ref
      JOIN products p ON p.company=o.company AND p.id=o.product
      LEFT JOIN order_reference_costs c ON c.company=o.company AND c.order_id=o.id
     WHERE a.kind='invoice' AND a.posted_at>=:start AND a.posted_at<:end
    UNION ALL
    SELECT a.seq,a.ref,a.kind,-a.amount,a.posted_at,p.name,r.qty,
           -COALESCE(r.sellable_qty,0),r.qty-COALESCE(r.sellable_qty,0),c.unit_cost
      FROM activity a JOIN sales_returns r ON r.company=:company AND r.id=a.ref
      JOIN orders o ON o.company=r.company AND o.id=r.order_id
      JOIN products p ON p.company=o.company AND p.id=o.product
      LEFT JOIN order_reference_costs c ON c.company=o.company AND c.order_id=o.id
     WHERE a.kind='sale_return' AND a.posted_at>=:start AND a.posted_at<:end
)
SELECT ref,kind,revenue,posted_at,product,qty,cost_qty,damaged,unit_cost
  FROM sale_lines ORDER BY posted_at DESC,seq DESC
"""


def report(db, company, role, query):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('from','to','page'))
        first, last, start, end = reports.cairo_period(fields)
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    rows = []
    count = missing = net_sales = covered_sales = reference_cost = 0
    offset = (page-1)*reports.PAGE_SIZE
    for row in db.execute(ACTIVITY, dict(company=company,start=start,end=end)):
        revenue, unit_cost = row['revenue'], row['unit_cost']
        cost = None if unit_cost is None else unit_cost*row['cost_qty']
        net_sales += revenue
        if cost is None:
            missing += 1
        else:
            covered_sales += revenue
            reference_cost += cost
        if offset <= count < offset + reports.PAGE_SIZE:
            rows.append({
                **dict(row), 'revenue': str(revenue), 'cost': None if cost is None else str(cost),
                'margin': None if cost is None else str(revenue-cost),
            })
        count += 1
    return {
        'from':first.isoformat(),'to':last.isoformat(),'page':page,'page_size':reports.PAGE_SIZE,
        'count':count,'missing':missing,'items':rows,
        'net_sales':str(net_sales),'covered_sales':str(covered_sales),
        'reference_cost':str(reference_cost) if count > missing else None,
        'margin':str(covered_sales-reference_cost) if count > missing else None,
    }
