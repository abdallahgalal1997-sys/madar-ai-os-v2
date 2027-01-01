"""Explicit restricted projections. No legacy workspace data or financial fields."""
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
    if (scope not in master_access.READ_VIEWS and scope!=master_access.WAREHOUSE_VIEW) or access['read'] is None or scope not in access['read']:
        raise core.Problem(403, 'profile_read_denied')
    q = parse_qs(query, keep_blank_values=True)
    if scope=='warehouse':
        return warehouse(db,company,q,postgres=postgres)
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



def warehouse_filters(q):
    # Bounded, independently paged projections avoid sending the full catalog,
    # staff directory or transfer journal to a restricted account.
    if set(q)-{'page','search','section'} or any(len(v)!=1 for v in q.values()):
        raise core.Problem(400,'invalid_restricted_filter')
    try:
        page=int(q.get('page',['1'])[0]); search=q.get('search',[''])[0].strip()
        section=q.get('section',['stock'])[0]
        if not 1<=page<=10000 or len(search)>120 or section not in ('stock','transfers','reps'):
            raise ValueError()
    except ValueError:
        raise core.Problem(400,'invalid_restricted_filter') from None
    return section,page,search


def warehouse_sql(section,*,postgres=False):
    if section=='stock':
        table,idcol=('sales_main_stock_check','id') if postgres else ('main_stock','product')
        sql=f'''SELECT p.id,p.name,s.stock,s.reserved,s.stock-s.reserved AS available
            FROM {table} s JOIN products p ON p.company=s.company AND p.id=s.{idcol}
            WHERE s.company=:company AND instr(lower(p.name),lower(:search))>0
            ORDER BY p.name,p.id'''
    elif section=='reps':
        sql='''SELECT u.id,u.email FROM members m JOIN users u ON u.id=m.user_id
            WHERE m.company=:company AND m.role='rep' AND instr(lower(u.email),lower(:search))>0
            ORDER BY u.email,u.id'''
    elif section=='transfers':
        progress='sales_dispatch_progress' if postgres else 'stock_dispatch_progress'
        sequence='source_sequence' if postgres else 'rowid'
        sql=f'''SELECT t.id,t.rep,t.product,p.name AS product_name,u.email AS rep_email,
            t.direction,t.qty,COALESCE(d.received,CASE WHEN t.status='posted' AND t.direction='issue' THEN t.qty ELSE 0 END) AS received,
            COALESCE(d.remaining,0) AS remaining,
            CASE WHEN d.remaining>0 AND d.remaining=d.qty THEN 'in_transit'
                 WHEN d.remaining>0 THEN 'partial' WHEN d.recovered>0 OR d.lost>0 THEN 'closed'
                 ELSE t.status END AS status
            FROM stock_transfers t JOIN products p ON p.company=t.company AND p.id=t.product
            JOIN users u ON u.id=t.rep
            LEFT JOIN {progress} d ON d.company=t.company AND d.id=t.id
            WHERE t.company=:company AND (instr(lower(p.name),lower(:search))>0 OR instr(lower(u.email),lower(:search))>0)
            ORDER BY t.{sequence} DESC,t.id'''
    else:
        raise ValueError('Unknown warehouse section')
    if postgres: sql=sql.replace('instr(','strpos(')
    return sql+' LIMIT :limit OFFSET :offset'

def warehouse(db,company,q,*,postgres=False):
    section,page,search=warehouse_filters(q)
    params=dict(company=company,search=search,limit=PAGE_SIZE+1,offset=(page-1)*PAGE_SIZE)
    rows=st.rows(db,warehouse_sql(section,postgres=postgres),params,postgres=postgres)
    return warehouse_result(rows,section,page)

def warehouse_result(rows,section,page):
    return {'items':rows[:PAGE_SIZE],'page':page,'has_more':len(rows)>PAGE_SIZE,'section':section}

def native_warehouse_envelope(company,user,role,access,result,*,commands=True):
    if not master_access.warehouse_only(role,access):
        raise core.Problem(403,'profile_read_denied')
    actions=['stock_issue','stock_approve','stock_reject'] if commands and access['write']==['inventory'] else []
    return {'company':company,'account_id':user['id'],'role':role,'workspace':'warehouse',
            'access_version':access['version'],'limit':PAGE_SIZE,'actions':actions,**result}

def native_warehouse(db,company,user,role,access,query,*,postgres=False,commands=True):
    if not master_access.warehouse_only(role,access):
        raise core.Problem(403,'profile_read_denied')
    result=warehouse(db,company,parse_qs(query,keep_blank_values=True),postgres=postgres)
    return native_warehouse_envelope(company,user,role,access,result,commands=commands)
