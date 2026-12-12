from madar import core, reports

PRODUCTS = """
SELECT p.id,p.name,p.stock,p.reserved,COALESCE(s.active,1) AS active,
       c.unit_cost,COALESCE(c.revision,0) AS revision
  FROM products p
  LEFT JOIN product_reference_costs c ON c.company=p.company AND c.product=p.id
  LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
 WHERE p.company=?
"""


def report(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('page', 'search'))
        page = int(fields.get('page', '1'))
        search = fields.get('search', '').strip()
        if not 1 <= page <= 1_000_000 or len(search) > 120:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    # Value in piastres is serialized as text to preserve precision in a browser.
    items = []
    value = reserved_value = missing_products = missing_units = count = 0
    start = (page-1)*reports.PAGE_SIZE
    statement = (PRODUCTS.replace('?', '%s') + ' AND strpos(lower(p.name),lower(%s))>0 ORDER BY p.name,p.id'
                 if postgres else PRODUCTS + ' AND instr(lower(p.name),lower(?))>0 ORDER BY p.name,p.id')
    for row in db.execute(statement, (company, search)):
        cost, stock, reserved = row['unit_cost'], row['stock'], row['reserved']
        line_value = None if cost is None else stock*cost
        if cost is None:
            missing_products += bool(stock)
            missing_units += stock
        else:
            value += line_value
            reserved_value += reserved*cost
        if start <= count < start + reports.PAGE_SIZE:
            items.append(dict(row) | {'value': None if line_value is None else str(line_value)})
        count += 1
    return {
        'items': items, 'count': count, 'page': page, 'page_size': reports.PAGE_SIZE,
        'valued_stock': str(value), 'valued_reserved': str(reserved_value),
        'missing_products': missing_products, 'missing_units': missing_units,
    }


def set_cost(db, company, user, product, data, *, postgres=False):
    if set(data) != {'unit_cost','revision'}:
        raise core.Problem(400, 'invalid_inventory_cost')
    cost, revision = data['unit_cost'], data['revision']
    if ((cost is not None and (type(cost) is not int or not 0 <= cost <= 1_000_000_000))
            or type(revision) is not int or revision < 0):
        raise core.Problem(400, 'invalid_inventory_cost')
    statement = PRODUCTS + ' AND p.id=?'
    if postgres:
        from madar import postgres_storage as backend
        current = backend.one(db,statement.replace('?','%s'),company,product)
    else:
        from madar import storage as backend
        current = core.one(db,statement,company,product)
    if current is None:
        raise core.Problem(404, 'product_not_found')
    if current['revision'] != revision:
        raise core.Problem(409, 'inventory_cost_changed')
    if current['unit_cost'] != cost:
        revision += 1
        statement = """INSERT INTO product_reference_costs(company,product,unit_cost,revision) VALUES (?,?,?,?)
                      ON CONFLICT(company,product) DO UPDATE SET unit_cost=excluded.unit_cost,revision=excluded.revision"""
        db.execute(statement.replace('?','%s') if postgres else statement,(company,product,cost,revision))
        core.audit(db, company, user['id'], 'product.reference_cost_changed', product,
                   {'previous_cost': current['unit_cost'], 'unit_cost': cost, 'revision': revision,
                    **({'product':product} if postgres else {})},backend=backend)
    return {'id': product, 'unit_cost': cost, 'revision': revision}
