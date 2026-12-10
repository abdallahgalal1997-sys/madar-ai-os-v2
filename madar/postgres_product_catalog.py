"""PostgreSQL catalog projection and snapshot comparison."""

from madar import catalog, postgres_migration

TABLES = (
    postgres_migration.Table('product_categories', ('company','id','name'), ('company','id')),
    postgres_migration.Table('product_settings', ('company','product','category','active','revision'),
                             ('company','product'), integers=('active','revision'), nullable=('category',)),
)


def projection(db, company, *, rep=None):
    categories = list(db.execute("""
        SELECT id,name FROM product_categories WHERE company=%s ORDER BY name COLLATE "C",id COLLATE "C"
    """, (company,)))
    if rep is None:
        products = list(db.execute("""
            SELECT id,name,price,stock,reserved,available,in_transit,damaged,category,active,revision
            FROM sales_product_catalog WHERE company=%s ORDER BY name COLLATE "C",id COLLATE "C"
        """, (company,)))
        for row in products:
            for key in ('available','in_transit','damaged'):
                row[key] = int(row[key])
    else:
        products = list(db.execute("""
            SELECT p.id,p.name,p.price,COALESCE(c.stock,0) AS stock,COALESCE(c.reserved,0) AS reserved,
                   COALESCE(c.stock-c.reserved,0) AS available,p.category,p.active,p.revision
            FROM sales_product_catalog p
            LEFT JOIN stock_custody c ON c.company=p.company AND c.product=p.id AND c.rep=%s AND c.stock>0
            WHERE p.company=%s ORDER BY p.name COLLATE "C",p.id COLLATE "C"
        """, (rep,company)))
    return {'product_categories':categories,'products':products}


def migration_metrics(db, company, *, postgres=False):
    result = (projection(db,company) if postgres else
              {'product_categories':catalog.categories(db,company),'products':catalog.products(db,company)})
    return {'product_catalog':result}
