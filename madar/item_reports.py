from madar import core, reports


MOVEMENT_ROWS = """
WITH movement_rows AS (
    SELECT o.product,t.team,c.rep,a.created AS moved_at,o.qty AS sold,0 AS returned,0 AS sellable,0 AS damaged
      FROM orders o JOIN customers c ON c.company=o.company AND c.id=o.customer
      JOIN moves m ON m.company=o.company AND m.order_id=o.id
      JOIN audit a ON a.id=(SELECT MIN(id) FROM audit WHERE company=o.company
                           AND action='invoice.posted' AND subject=o.id)
      LEFT JOIN order_sales_teams t ON t.company=o.company AND t.order_id=o.id
     WHERE o.company=:company
    UNION ALL
    SELECT o.product,t.team,c.rep,r.received_at,0,r.qty,r.sellable_qty,r.qty-r.sellable_qty
      FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
      JOIN customers c ON c.company=o.company AND c.id=o.customer
      LEFT JOIN order_sales_teams t ON t.company=o.company AND t.order_id=o.id
     WHERE r.company=:company AND r.status='received'
)
"""
MOVEMENTS = MOVEMENT_ROWS + """, movements AS (
    SELECT * FROM movement_rows
    WHERE moved_at>=:start AND moved_at<:end AND (:rep IS NULL OR rep=:rep)
)
"""
QUANTITIES = ('sold', 'returned', 'sellable', 'damaged')


def report(db, company, user, role, query):
    try:
        fields = reports.query_fields(query, ('from','to','first','second'))
        first, last, start, end = reports.cairo_period(fields)
        selected = [fields[key] for key in ('first','second') if key in fields]
        if len(set(selected)) != len(selected) or ('second' in fields and 'first' not in fields):
            raise ValueError()
    except (ValueError, OverflowError):
        raise core.Problem(400, 'invalid_report_filter') from None
    rep = user['id'] if role == 'rep' else None
    groups = []
    if selected:
        core.require_role(role, 'owner', 'accountant')
        for team in selected:
            row = core.one(db, 'SELECT id,name FROM sales_teams WHERE company=? AND id=?', company, team)
            if row is None:
                raise core.Problem(404, 'sales_team_not_found')
            groups.append(dict(row))
    else:
        groups.append({'id':None, 'name':None})
    params = dict(company=company, rep=rep, start=start, end=end, filter=bool(selected),
                  team_a=selected[0] if selected else None, team_b=selected[1] if len(selected) > 1 else None)
    quantities = db.execute(MOVEMENTS + """
        SELECT m.product,p.name,CASE WHEN :filter THEN m.team END AS report_team,
               SUM(sold) AS sold,SUM(returned) AS returned,SUM(sellable) AS sellable,SUM(damaged) AS damaged
          FROM movements m JOIN products p ON p.company=:company AND p.id=m.product
         WHERE NOT :filter OR m.team IN (:team_a,:team_b)
         GROUP BY m.product,report_team ORDER BY p.name,m.product""", params)
    return render(first,last,groups,quantities)


def render(first,last,groups,quantities):
    grouped = {}
    for row in quantities:
        product = grouped.setdefault(row['product'], {'id':row['product'], 'name':row['name'], 'values':{}})
        product['values'][row['report_team']] = {key:row[key] for key in QUANTITIES}
    empty = {key:0 for key in QUANTITIES}
    products = []
    for product in grouped.values():
        quantities = [product['values'].get(group['id'], empty) for group in groups]
        products.append({'id':product['id'], 'name':product['name'], 'quantities':quantities})
    return {'from':first.isoformat(), 'to':last.isoformat(), 'groups':groups, 'products':products}
