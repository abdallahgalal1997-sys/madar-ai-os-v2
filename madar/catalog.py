from madar import core


def products(db, company):
    return core.rows(db, """SELECT p.id,p.name,p.price,p.stock,p.reserved,p.stock-p.reserved-COALESCE(t.qty,0) AS available,
                              COALESCE(t.qty,0) AS in_transit,
                              COALESCE(d.qty,0) AS damaged,s.category,
                              COALESCE(s.active,1) AS active,COALESCE(s.revision,0) AS revision
                       FROM products p LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
                       LEFT JOIN stock_in_transit t ON t.company=p.company AND t.product=p.id
                       LEFT JOIN (
                           SELECT o.product,SUM(r.qty-r.sellable_qty) AS qty
                             FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                            WHERE r.company=? AND r.status='received' GROUP BY o.product
                       ) d ON d.product=p.id WHERE p.company=? ORDER BY p.name,p.id""", company, company)


def categories(db, company):
    return core.rows(db, 'SELECT id,name FROM product_categories WHERE company=? ORDER BY name,id', company)


def create_category(db, company, user, data):
    if set(data) != {'name'}:
        raise core.Problem(400,'invalid_product_fields')
    name = core.field(data,'name',100)
    if core.one(db,'SELECT id FROM product_categories WHERE company=? AND name=?',company,name):
        raise core.Problem(409,'product_category_exists')
    category = core.identifier()
    db.execute('INSERT INTO product_categories VALUES (?,?,?)',(company,category,name))
    core.audit(db,company,user['id'],'product_category.created',category)
    return {'id':category}


def update_product(db, company, user, product, data):
    if (set(data) != {'price','category','active','revision'}
            or type(data['revision']) is not int or type(data['active']) is not bool):
        raise core.Problem(400,'invalid_product_fields')
    price = core.integer(data,'price')
    category = core.product_category(db,company,data['category'])
    current = core.one(db,"""SELECT p.price,s.category,COALESCE(s.active,1) AS active,
                                    COALESCE(s.revision,0) AS revision FROM products p
                               LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
                              WHERE p.company=? AND p.id=?""",company,product)
    if current is None:
        raise core.Problem(404,'product_not_found')
    if current['revision'] != data['revision']:
        raise core.Problem(409,'product_changed')
    if (price, category, data['active']) == (current['price'], current['category'], bool(current['active'])):
        return {'id':product,'revision':current['revision']}
    revision = current['revision']+1
    db.execute('UPDATE products SET price=? WHERE company=? AND id=?',(price,company,product))
    db.execute("""INSERT INTO product_settings VALUES (?,?,?,?,?) ON CONFLICT(company,product)
                  DO UPDATE SET category=excluded.category,active=excluded.active,revision=excluded.revision""",
               (company,product,category,data['active'],revision))
    core.audit(db,company,user['id'],'product.settings_changed',product,
               {'before':dict(current),'after':{'price':price,'category':category,'active':data['active'],'revision':revision}})
    return {'id':product,'revision':revision}
