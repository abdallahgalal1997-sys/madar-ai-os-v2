"""Preserve historical location checks and limit HTTP reads to the existing fields."""

from madar import customer_profiles, postgres_migration


TABLES = (
    postgres_migration.Table('visit_location_policies', ('company','required'), ('company',), integers=('required',)),
    postgres_migration.Table('customer_visit_sites', ('company','customer','first_visit','latitude','longitude'),
                             ('company','customer'), reals=('latitude','longitude')),
    postgres_migration.Table('visit_location_checks', ('company','visit','distance','accuracy'),
                             ('company','visit'), reals=('distance','accuracy')),
)
FIELDS = ('id','visit_date','location_distance')


def validate(db):
    if db.execute("""
        SELECT 1 FROM customer_visit_sites s JOIN visits v ON v.company=s.company AND v.id=s.first_visit
        LEFT JOIN visit_location_checks check_row ON check_row.company=s.company AND check_row.visit=s.first_visit
        WHERE v.customer<>s.customer OR check_row.visit IS NULL OR check_row.distance<>0 LIMIT 1
    """).fetchone():
        raise ValueError('A customer site must reference its own verified visit at zero distance.')
    if db.execute("""
        SELECT 1 FROM visit_location_checks l JOIN visits v ON v.company=l.company AND v.id=l.visit
        LEFT JOIN customer_visit_sites s ON s.company=v.company AND s.customer=v.customer
        WHERE s.customer IS NULL LIMIT 1
    """).fetchone():
        raise ValueError('A location check lacks a reference site for its customer.')


def metrics(db, company, *, postgres=False):
    marker = '%s' if postgres else '?'
    counts = db.execute(f"""
        SELECT COALESCE((SELECT required FROM visit_location_policies WHERE company={marker}),0) AS required,
               (SELECT COUNT(*) FROM customer_visit_sites WHERE company={marker}) AS sites,
               (SELECT COUNT(*) FROM visit_location_checks WHERE company={marker}) AS checks
    """, (company,company,company)).fetchone()
    return {'visit_location':dict(counts)}


def required(db, company):
    row = db.execute('SELECT required FROM visit_location_policies WHERE company=%s',(company,)).fetchone()
    return bool(row and row['required'])


def read_visits(db, company, rep, *, week=None, end=None, customer=None):
    params = dict(company=company,rep=rep,week=week,end=end,customer=customer,
                  limit=customer_profiles.FEED_LIMIT if customer is not None else None)
    rows = db.execute("""
        SELECT v.id,v.visit_date,l.distance AS location_distance
        FROM visits v JOIN customers c ON c.company=v.company AND c.id=v.customer
        LEFT JOIN visit_location_checks l ON l.company=v.company AND l.visit=v.id
        WHERE v.company=%(company)s
          AND (%(rep)s::text IS NULL OR (v.rep=%(rep)s AND c.rep=%(rep)s))
          AND (%(customer)s::text IS NULL OR v.customer=%(customer)s)
          AND (%(week)s::date IS NULL OR v.visit_date BETWEEN %(week)s::date AND %(end)s::date)
        ORDER BY v.created DESC,v.source_sequence DESC LIMIT %(limit)s
    """, params)
    return [{**row,'visit_date':row['visit_date'].isoformat()} for row in rows]


def visible_fields(visits):
    return [{key:row[key] for key in FIELDS} for row in visits]
