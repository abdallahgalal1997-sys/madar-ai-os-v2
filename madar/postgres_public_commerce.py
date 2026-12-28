"""Narrow, company-bound public read service for the isolated BLANCA gateway.

No public login can SELECT business tables. The dedicated login may call only
fixed projections; order history derives customer identity from a live session
and the approved commerce identity rather than an arbitrary customer identifier.
The trusted historical pilot remains available only in its existing test scope.
"""
from contextlib import closing, contextmanager
from psycopg import sql
from madar import core, online_commerce as online, postgres_storage as pg, postgres_tenant
from madar.postgres_account_reader import load_company_dsns
from madar.postgres_online_commerce import _scope

# Shared projection with historical gateway; no customer details or ledger exposed.
ORDER_HISTORY = '''SELECT d.id, SUM(o.total)::BIGINT AS total,
    CASE WHEN COUNT(DISTINCT COALESCE(o.stage,o.status))=1 THEN MIN(COALESCE(o.stage,o.status)) ELSE 'mixed' END AS status
    FROM online_orders x JOIN sales_documents d ON d.company=x.company AND d.id=x.document
    JOIN sales_document_lines l ON l.company=d.company AND l.document=d.id
    JOIN orders o ON o.company=l.company AND o.id=l.order_id
    WHERE d.company={company} AND d.customer={customer}
    GROUP BY d.id,d.created ORDER BY d.created DESC,d.id'''

FUNCTIONS = {
    'public_store_catalog': ('p_company text', 'text', '''
        SELECT p.id AS product,p.name,o.collection,o.description,o.image_url,o.online_price,o.revision,
          CASE WHEN p.stock=s.stock AND p.reserved=s.reserved AND m.reserved BETWEEN 0 AND m.stock
               THEN (m.stock-m.reserved)::bigint ELSE NULL END AS available
        FROM online_products o JOIN products p ON p.company=o.company AND p.id=o.product
        LEFT JOIN product_settings ps ON ps.company=p.company AND ps.product=p.id
        LEFT JOIN sales_stock_check s ON s.company=p.company AND s.id=p.id
        LEFT JOIN sales_main_stock_check m ON m.company=p.company AND m.id=p.id
        WHERE o.company=p_company AND o.published AND COALESCE(ps.active,1)=1 ORDER BY p.name,p.id
    ''','product text,name text,collection text,description text,image_url text,online_price bigint,revision bigint,available bigint'),
    'public_store_offers': ('p_company text','text','''
        SELECT code,title,quantity,fixed_total,collection,revision FROM online_offers
        WHERE company=p_company AND published ORDER BY code
    ''','code text,title text,quantity integer,fixed_total bigint,collection text,revision bigint'),
    'public_store_policy': ('p_company text','text','''
        SELECT COALESCE((SELECT signup_enabled FROM commerce_store_policies WHERE company=p_company),false)
    ''','signup_enabled boolean'),
    'public_store_orders': ('p_company text,p_hash text','text,text',ORDER_HISTORY.format(
        company='p_company',customer='''(SELECT i.customer FROM commerce_identities i
           JOIN sessions s ON s.user_id=i.user_id JOIN users u ON u.id=i.user_id
           WHERE i.company=p_company AND i.status='active' AND i.kind IN ('customer','both')
             AND u.master=0 AND s.token_hash=p_hash AND s.expires>EXTRACT(epoch FROM statement_timestamp())
             AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id))'''),
        'id text,total bigint,status text'),
}

# A stale or forged madar.company GUC cannot override the authenticated login.
BINDING = '''EXISTS (SELECT 1 FROM tenant_bindings b
 WHERE b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
 AND b.company=p_company AND b.company=pg_catalog.current_setting('madar.company',true))'''


def _safe(db,schema,principal,allowed_functions=FUNCTIONS):
    """Reject elevated roles, unexpected grants and executable unsafe routines."""
    return postgres_tenant.eligible_role(db,schema,principal) is not None and pg.one(db,'''
      SELECT NOT EXISTS (
         SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
         WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','f','S')
           AND (CASE WHEN c.relkind='S' THEN has_sequence_privilege(%s,c.oid,'USAGE,SELECT,UPDATE')
                 ELSE (has_table_privilege(%s,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                   OR has_any_column_privilege(%s,c.oid,'INSERT,UPDATE,REFERENCES')
                   OR (c.relname<>'tenant_bindings' AND has_any_column_privilege(%s,c.oid,'SELECT'))) END)
      ) AND NOT EXISTS (
        SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname=%s AND p.prosecdef AND p.proname<>ALL(%s::text[])
         AND has_function_privilege(%s,p.oid,'EXECUTE')
      ) AS safe
    ''',schema,principal,principal,principal,principal,schema,list(allowed_functions),principal)['safe']


def bind(dsn,schema,principal,company):
    _scope(dsn,schema)
    if not schema.startswith('madar_pilot_c14_'):raise ValueError('Public scope requires C14.')
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        pg.lock_schema_migrations(db,schema)
        role=postgres_tenant.eligible_role(db,schema,principal)
        if not pg.commerce_identity_available(db) or role is None or not _safe(db,schema,principal):
            raise ValueError('Use a fresh unprivileged public commerce login and migration 037 or later.')
        if pg.one(db,'SELECT 1 AS found FROM tenant_bindings WHERE principal=%s',role['oid']) or not pg.one(db,'SELECT id FROM companies WHERE id=%s',company):
            raise ValueError('Public commerce login must be unbound and company must exist.')
        db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)',(role['oid'],company))
        login=sql.Identifier(principal);namespace=sql.Identifier(schema)
        db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(namespace,login))
        db.execute(sql.SQL('GRANT SELECT(principal,company) ON {} TO {}').format(sql.Identifier(schema,'tenant_bindings'),login))
        for name,(args,signature,query,returns) in FUNCTIONS.items():
            # Static reviewed functions with a fixed, non-writable schema search path.
            qualified=sql.Identifier(schema,name)
            body=f'BEGIN IF NOT ({BINDING}) THEN RAISE EXCEPTION \'public commerce scope mismatch\' USING ERRCODE=\'42501\'; END IF; RETURN QUERY {query}; END'
            # PL/pgSQL output variable names can overlap relation columns. Resolve
            # SQL names as columns, and all input names have the p_ prefix.
            body='#variable_conflict use_column\n'+body
            db.execute(sql.SQL('CREATE OR REPLACE FUNCTION {}({}) RETURNS TABLE ({}) LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}').format(
                qualified,sql.SQL(args),sql.SQL(returns),namespace,sql.Literal(body)))
            db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(qualified,sql.SQL(signature)))
            db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(qualified,sql.SQL(signature),login))


class PublicReader:
    functions=FUNCTIONS
    writable=False
    def __init__(self,dsn,schema,company,config):
        _scope(dsn,schema)
        self.schema=schema;self.company=company
        try:
            self.dsn=load_company_dsns(dsn,config)[company]
            with self.transaction():pass
        except (OSError,ValueError,KeyError,PermissionError,pg.DatabaseError,core.Problem):
            raise ValueError('Invalid or unavailable scoped public commerce configuration.') from None

    @contextmanager
    def transaction(self):
        try:
            with closing(pg.connect(self.dsn,self.schema)) as db,postgres_tenant.tenant_transaction(db,self.schema,self.company,writable=self.writable):
                if not _safe(db,self.schema,db.info.user,self.functions) or not pg.one(db,'''
                    SELECT bool_and(has_function_privilege(f,'EXECUTE')) AS ok FROM unnest(%s::text[]) f
                ''',[name+'('+signature+')' for name,(_,signature,_,_) in self.functions.items()])['ok']:
                    raise PermissionError('Public commerce role has unexpected privileges.')
                yield db
        except (PermissionError,pg.DatabaseError):
            raise core.Problem(503,'commerce_public_scope_unavailable') from None

    def catalog(self):
        with self.transaction() as db:
            products=pg.rows(db,'SELECT * FROM public_store_catalog(%s)',self.company)
            if any(p['available'] is None for p in products):
                raise core.Problem(409,'postgres_stock_reconciliation_required')
            return {'mode':'TEST_ONLY','products':[online.public_item(p,p['available']) for p in products],
                    'offers':pg.rows(db,'SELECT * FROM public_store_offers(%s)',self.company),
                    'identity_enabled':True,'signup_enabled':pg.one(db,'SELECT * FROM public_store_policy(%s)',self.company)['signup_enabled']}

    def orders(self,token):
        with self.transaction() as db:
            return {'orders':pg.rows(db,'SELECT * FROM public_store_orders(%s,%s)',self.company,core.digest(token))}

    def b2b_catalog(self,token):
        if not isinstance(token,str) or not token:
            raise core.Problem(403,'commerce_b2b_access_denied')
        with self.transaction() as db:
            rows=pg.rows(db,'SELECT * FROM public_store_b2b_catalog(%s,%s)',self.company,core.digest(token))
            if not rows or not rows[0]['authorized']:
                raise core.Problem(403,'commerce_b2b_access_denied')
            products=[p for p in rows if p['product'] is not None]
            if any(p['available'] is None for p in products):
                raise core.Problem(409,'postgres_stock_reconciliation_required')
            return {'mode':'TEST_ONLY','products':[dict(online.public_item(p,p['available']),pack_size=p['pack_size']) for p in products]}


# A single statement verifies admission and reads price/stock in one snapshot.
# Its security-definer binding is installed by the existing bind() registry.
FUNCTIONS['public_store_b2b_catalog']=('p_company text,p_hash text','text,text','''
    WITH admission AS (
        SELECT EXISTS(SELECT 1 FROM commerce_identities i
            JOIN sessions s ON s.user_id=i.user_id JOIN users u ON u.id=i.user_id
            JOIN commercial_customers cc ON cc.company=i.company AND cc.customer=i.customer
            WHERE i.company=p_company AND i.status='active' AND i.kind IN ('customer','both')
              AND u.master=0 AND s.token_hash=p_hash AND s.expires>EXTRACT(epoch FROM statement_timestamp())
              AND cc.price_tier='wholesale'
              AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id)) AS allowed
    )
    SELECT a.allowed,p.product,p.name,p.collection,p.description,p.image_url,p.online_price,p.revision,p.available,p.pack_size
    FROM admission a LEFT JOIN LATERAL (
        SELECT c.product,c.name,c.collection,c.description,c.image_url,cp.wholesale_price AS online_price,
               c.revision,c.available,cp.pack_size
        FROM public_store_catalog(p_company) c
        JOIN commercial_products cp ON cp.company=p_company AND cp.product=c.product
        WHERE a.allowed AND cp.wholesale_price IS NOT NULL
    ) p ON true ORDER BY p.name,p.product
''','authorized boolean,product text,name text,collection text,description text,image_url text,online_price bigint,revision bigint,available bigint,pack_size integer')
