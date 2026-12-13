"""Explicit read-only projections. No legacy workspace data or mixed read endpoints."""
from urllib.parse import parse_qs
from madar import core, branding, master_access, procurement_storage as st

PAGE_SIZE = 50


def workspace(db, company, role, access, *, postgres=False):
    if postgres:
        from madar import postgres_branding
        identity=postgres_branding.settings(db,company)
    else: identity = branding.settings(db, company)
    return {'restricted': True, 'role': role,
            'branding': {k:identity[k] for k in ('public_name','accent','logo_url')},
            'access_config': access}


def read(db, company, user, role, scope, query, access, *, postgres=False):
    if scope not in master_access.READ_VIEWS or access['read'] is None or scope not in access['read']:
        raise core.Problem(403, 'profile_read_denied')
    q = parse_qs(query, keep_blank_values=True)
    if set(q) - {'page','search'} or any(len(v)!=1 for v in q.values()):
        raise core.Problem(400, 'invalid_restricted_filter')
    try:
        page = int(q.get('page',['1'])[0]); search = q.get('search',[''])[0].strip()
        if not 1 <= page <= 10000 or len(search)>120: raise ValueError()
    except ValueError:
        raise core.Problem(400,'invalid_restricted_filter') from None
    params = {'company':company,'rep':user['id'] if role=='rep' else None,'search':search,
              'limit':PAGE_SIZE+1,'offset':(page-1)*PAGE_SIZE}
    # All fields are allowlisted. Customer scope follows the base role, never the profile name.
    if scope=='customers':
        sql = """SELECT c.name,COALESCE(d.phone,'') AS phone,COALESCE(d.address,'') AS address
            FROM customers c LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id
            WHERE c.company=:company AND (:rep IS NULL OR c.rep=:rep)
            AND (instr(lower(c.name),lower(:search))>0 OR instr(COALESCE(d.phone,''),:search)>0)
            ORDER BY c.name,c.id"""
    elif scope=='catalog':
        sql = """SELECT p.name,p.price,COALESCE(c.name,'') AS category
            FROM products p LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
            LEFT JOIN product_categories c ON c.company=p.company AND c.id=s.category
            WHERE p.company=:company AND COALESCE(s.active,1)=1 AND instr(lower(p.name),lower(:search))>0
            ORDER BY p.name,p.id"""
    elif scope=='orders':
        sql = """SELECT c.name AS customer,p.name AS product,o.qty,o.total,o.status
            FROM orders o JOIN customers c ON c.company=o.company AND c.id=o.customer
            JOIN products p ON p.company=o.company AND p.id=o.product
            WHERE o.company=:company AND (:rep IS NULL OR c.rep=:rep)
            AND (instr(lower(c.name),lower(:search))>0 OR instr(lower(p.name),lower(:search))>0)
            ORDER BY o.rowid DESC"""
    else:
        sql = """SELECT c.name,COALESCE(SUM(a.debit-a.credit),0) AS balance
            FROM customers c LEFT JOIN account_entries a ON a.company=c.company AND a.customer=c.id
            WHERE c.company=:company AND (:rep IS NULL OR c.rep=:rep) AND instr(lower(c.name),lower(:search))>0
            GROUP BY c.id,c.name ORDER BY c.name,c.id"""
    if postgres:
        sql=sql.replace(':rep IS NULL','CAST(:rep AS text) IS NULL').replace('instr(','strpos(').replace('account_entries a','sales_account_entries a')
    rows=st.rows(db,sql+' LIMIT :limit OFFSET :offset',params,postgres=postgres)
    return {'items':rows[:PAGE_SIZE],'page':page,'has_more':len(rows)>PAGE_SIZE}
