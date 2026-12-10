"""Check customer contacts without including their fields in migration reports."""

from hashlib import sha256
import json

from madar import postgres_migration

TABLE = postgres_migration.Table(
    'customer_contacts', ('company','customer','phone','address','revision'), ('company','customer'),
    integers=('revision',),
)
FIELDS = ('phone','address','revision')
PROFILES = """
    SELECT c.id,c.rep,COALESCE(d.phone,'') AS phone,COALESCE(d.address,'') AS address,
           COALESCE(d.revision,0) AS revision
    FROM customers c
    LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id
    WHERE c.company=
"""


def profile_contact(db, company, customer, representative):
    db.execute("SELECT pg_catalog.set_config('madar.contact_customer',%s,true)", (customer,))
    row = db.execute(PROFILES+"""
        %s AND c.id=%s AND c.rep IS NOT DISTINCT FROM %s
    """, (company,customer,representative)).fetchone()
    return {key:row[key] for key in FIELDS} if row is not None else None


def metrics(db, company, *, postgres=False):
    query = PROFILES + ('%s ORDER BY c.id COLLATE "C"' if postgres else '? ORDER BY c.id COLLATE BINARY')
    digest = sha256()
    count = saved = 0
    for row in db.execute(query, (company,)):
        values = [row[key] for key in ('id','rep',*FIELDS)]
        digest.update(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
        digest.update(b'\n')
        count += 1
        saved += row['revision']>0
    return {'customer_contacts':{'profiles':count,'saved':saved,'sha256':digest.hexdigest()}}
