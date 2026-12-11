"""Staging-only commercial price preview using the existing pricing engine.

Caller must use a trusted server connection in a repeatable-read transaction.
No checkout, stock reservation, document write, or public route is enabled.
"""
from madar import commercial, core, postgres_storage as pg
from psycopg.pq import TransactionStatus


def preview(db, company, actor, customer, lines, document_discount=0):
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('Commercial preview requires an active transaction.')
    isolation = pg.one(db, 'SHOW transaction_isolation')['transaction_isolation']
    if isolation not in ('repeatable read', 'serializable'):
        raise RuntimeError('Commercial preview requires a consistent snapshot.')
    return _calculate_locked(db, company, actor, customer, lines, document_discount)


def _calculate_locked(db, company, actor, customer, lines, document_discount=0):
    # Internal helper: caller must hold a consistent snapshot or write locks.
    member = pg.one(db, 'SELECT role FROM members WHERE company=%s AND user_id=%s', company, actor)
    if member is None:
        raise core.Problem(404, 'company_not_found')
    role = member['role']
    core.require_role(role, 'owner', 'accountant', 'rep')
    record = pg.one(db, 'SELECT rep FROM customers WHERE company=%s AND id=%s', company, customer)
    if record is None or (role == 'rep' and record['rep'] != actor):
        raise core.Problem(404, 'customer_not_found')
    tier = pg.one(db, 'SELECT price_tier FROM commercial_customers WHERE company=%s AND customer=%s', company, customer)
    limits = pg.one(db, 'SELECT rep_discount_bps,rep_bonus_bps FROM commercial_policies WHERE company=%s', company)

    def settings_lookup(product):
        return pg.one(db, '''SELECT pack_size,wholesale_price,retail_price,revision FROM commercial_products
                            WHERE company=%s AND product=%s''', company, product) or {
            'pack_size':1,'wholesale_price':None,'retail_price':None,'revision':0}

    return commercial.calculate(role, lines, document_discount,
        tier_name=tier['price_tier'] if tier else 'standard',
        limits=limits or {'rep_discount_bps':0,'rep_bonus_bps':0},
        product_lookup=lambda product: sale_product(db, company, product), settings_lookup=settings_lookup)


def sale_product(db, company, product):
    row = pg.one(db, '''SELECT p.id,p.price,COALESCE(s.active,1) AS active FROM products p
                       LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
                       WHERE p.company=%s AND p.id=%s''', company, product)
    if row is None:
        raise core.Problem(404, 'product_not_found')
    if not row['active']:
        raise core.Problem(409, 'product_archived')
    return row
