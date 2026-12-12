"""Staff catalog and CRM writes on the isolated runtime using shared services."""
import re
from contextlib import closing
from madar import core, catalog, commercial, customer_profiles, customer_workbook, master_access
from madar import postgres_storage as pg, postgres_transactions as tx, postgres_write as writer

PRODUCT=re.compile(r'/products/([a-f0-9-]+)/(settings|commercial)')
CUSTOMER=re.compile(r'/customers/([a-f0-9-]+)/(profile|commercial)')
ROUTES=('/customers','/customers/import','/customers/import/preview','/customers/import/workbook',
        '/products','/product-categories','/commercial-policy')


def write_route(route):
    return route in ROUTES or PRODUCT.fullmatch(route or '') is not None or CUSTOMER.fullmatch(route or '') is not None


def management(db,company,role):
    core.require_role(role,'owner','accountant')
    products=catalog.products(db,company,postgres=True)
    settings={r['product']:r for r in pg.rows(db,'''SELECT product,pack_size,wholesale_price,retail_price,revision
        FROM commercial_products WHERE company=%s''',company)}
    for product in products:
        value=settings.get(product['id'],commercial.DEFAULT_PRODUCT_SETTINGS)
        product['commercial']={k:value[k] for k in commercial.DEFAULT_PRODUCT_SETTINGS}
    return {'products':products,'categories':catalog.categories(db,company,postgres=True),
            'commercial_policy':commercial.policy(db,company,postgres=True)}


def command(db,company,actor,key,route,data):
    role=writer._require_member(db,company,actor,'owner','accountant','rep')
    master_access.require_command(tx.effective_access(db,company,actor,role),route,data)
    match=CUSTOMER.fullmatch(route)
    if match and match[2]=='profile':
        core.require_role(role,'owner','accountant')
    else:
        core.require_role(role,'owner')
    user={'id':actor}
    # Preview is explicitly nonmutating and needs no idempotency record.
    if route=='/customers/import/preview':
        return customer_profiles.preview_import(db,company,role,data,postgres=True)
    if route=='/customers/import/workbook':
        return customer_workbook.inspect(data)
    def apply():
        if route=='/customers':
            return core.add_customer(db,company,user,data,postgres=True)
        if route=='/customers/import':
            return customer_profiles.import_batch(db,company,user,role,data,postgres=True)
        if route=='/products':
            return core.add_product(db,company,user,data,postgres=True)
        if route=='/product-categories':
            return catalog.create_category(db,company,user,data,postgres=True)
        if route=='/commercial-policy':
            return commercial.configure(db,company,user,role,data,postgres=True)
        product=PRODUCT.fullmatch(route)
        if product:
            if product[2]=='settings':
                return catalog.update_product(db,company,user,product[1],data,postgres=True)
            return commercial.configure_product(db,company,user,role,product[1],data,postgres=True)
        if match[2]=='commercial':
            return commercial.configure_customer(db,company,user,role,match[1],data,postgres=True)
        if not pg.one(db,'SELECT id FROM customers WHERE company=%s AND id=%s',company,match[1]):
            raise core.Problem(404,'customer_not_found')
        return customer_profiles.update_contact(db,company,user,match[1],data,postgres=True)
    return core.command(db,company,user,key,route,data,apply,backend=pg)


def write_staged(dsn,schema,company,actor,key,route,data):
    tx._test_scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema)
        return command(db,company,actor,key,route,data)
