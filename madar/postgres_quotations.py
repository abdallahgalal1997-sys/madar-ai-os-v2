"""Reconcile saved quotations, linked orders and authorized pilot reads."""

from hashlib import sha256
import json

from madar import postgres_migration, quotations


TABLE = postgres_migration.Table(
    'quotations', ('company','id','number','customer','product','actor','qty','unit_price',
                  'issued_date','valid_until','status','order_id'), ('company','id'),
    integers=('number','qty','unit_price'), dates=('issued_date','valid_until'),
    nullable=('valid_until','order_id'),
)
ORDER_MISMATCH = """
    o.id IS NULL OR o.customer<>q.customer OR o.product<>q.product
    OR o.qty<>q.qty OR o.total<>{total}
"""
JOIN_ORDER = 'LEFT JOIN orders o ON o.company=q.company AND o.id=q.order_id'


def validate(db, *, postgres=False, commercial_totals=False):
    base_total = 'q.qty::numeric*q.unit_price' if postgres else 'q.qty*q.unit_price'
    total = f'COALESCE(q.commercial_total,{base_total})' if commercial_totals else base_total
    mismatch = ORDER_MISMATCH.format(total=total)
    if db.execute(f"""
        SELECT 1 FROM quotations q {JOIN_ORDER}
        WHERE q.status='converted' AND ({mismatch}) LIMIT 1
    """).fetchone():
        if commercial_totals:
            raise ValueError('Commercial quotation does not reconcile to its converted order.')
        raise ValueError('A converted quotation differs from its linked order.')


def metrics(db, company, *, postgres=False):
    marker = '%s' if postgres else '?'
    digest = sha256()
    rows = converted = 0
    for row in db.execute(f"""
        SELECT q.id,q.number,q.status,q.order_id,o.qty,o.total
        FROM quotations q {JOIN_ORDER} WHERE q.company={marker} ORDER BY q.number
    """, (company,)):
        values = [row[key] for key in ('id','number','status','order_id','qty','total')]
        digest.update(json.dumps(values,separators=(',',':')).encode())
        digest.update(b'\n')
        rows += 1
        converted += row['order_id'] is not None
    return {'quotations':{'rows':rows,'converted':converted,'sha256':digest.hexdigest()}}


def read_quotes(db, company, rep, *, customer=None, quote_id=None, limit=None):
    # Migration 033 adds commercial totals. Preserve the response contract on
    # version-locked legacy pilots while requiring actual column access on 033+.
    has_commercial_total = db.execute("""
        SELECT 1 FROM pg_catalog.pg_attribute
        WHERE attrelid=pg_catalog.to_regclass('quotations')
          AND attname='commercial_total' AND NOT attisdropped
    """).fetchone()
    commercial_total = 'q.commercial_total' if has_commercial_total else 'NULL::bigint'
    total = f'COALESCE({commercial_total},q.qty::numeric*q.unit_price)'
    mismatch = ORDER_MISMATCH.format(total=total)
    rows = list(db.execute(f"""
        SELECT q.id,q.number,q.customer,q.product,q.qty,q.unit_price,{total} AS total,
               {commercial_total} AS commercial_total,
               q.issued_date,q.valid_until,q.status,q.order_id,c.name AS customer_name,p.name AS product_name,c.rep,
               (q.status='converted' AND ({mismatch})) AS broken_link
        FROM quotations q
        JOIN customers c ON c.company=q.company AND c.id=q.customer
        JOIN products p ON p.company=q.company AND p.id=q.product
        {JOIN_ORDER}
        WHERE q.company=%(company)s AND (%(rep)s::text IS NULL OR c.rep=%(rep)s)
          AND (%(customer)s::text IS NULL OR q.customer=%(customer)s)
          AND (%(quote)s::text IS NULL OR q.id=%(quote)s)
        ORDER BY q.number DESC LIMIT %(limit)s
    """, dict(company=company,rep=rep,customer=customer,quote=quote_id,limit=limit)))
    for row in rows:
        if row.pop('broken_link'):
            raise ValueError('A converted quotation differs from its linked order.')
        row['total'] = int(row['total'])
        for key in ('issued_date','valid_until'):
            if row[key] is not None:
                row[key] = row[key].isoformat()
    return rows


def workspace(db, company, rep, *, customer=None, limit=None):
    items = read_quotes(db,company,rep,customer=customer,limit=limit)
    for item in items:
        item.pop('rep')
        item['status'] = quotations.lifecycle(item)
    return items
