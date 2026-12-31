"""Company-bound customer account reads for the disposable PostgreSQL HTTP rehearsal."""
import argparse
import json
import os
import re
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import UUID

from psycopg import sql
from psycopg.conninfo import make_conninfo

from madar import core, postgres_storage as pg, postgres_tenant


PROJECTIONS = {
    'tenant_bindings': ('principal','company'),
    'members': ('company','user_id','role'),
    'customers': ('company','id','name','rep'),
    'customer_contacts': ('company','customer','phone','address','revision'),
    'orders': ('company','id','customer','product','qty','total','status','stage','source_sequence'),
    'products': ('company','id','name'),
    'journal': ('company','source_sequence','ref','kind','amount','posted_at'),
    'audit': ('company','action','subject','created'),
    'receipts': ('company','id','customer','created'),
    'sales_returns': ('company','id','order_id','received_at'),
    'customer_refunds': ('company','id','customer','created'),
    'sales_account_entries': ('company','customer','source_sequence','ref','kind','debit','credit','posted_at'),
}


OPENING_PROJECTION={'customer_opening_entries':('company','id','customer','amount','previous_amount')}
WORKSPACE_PROJECTIONS = {
    'access_releases': ('company','version','config'),
    'commercial_customers': ('company','customer','price_tier'),
    'sales_documents': ('company','id','number','customer','kind','created'),
    'sales_document_lines': ('company','document','order_id','position'),
    'online_orders': ('company','document','channel','acquisition_source'),
    'flows': ('company','version','approval','fulfillment'),
    'sales_returns': (*PROJECTIONS['sales_returns'],'qty','status'),
    'orders': (*PROJECTIONS['orders'],'version'),
}
RETURN_READ_PROJECTIONS = {
    'orders': (*WORKSPACE_PROJECTIONS['orders'],'stock_rep'),
    'sales_returns': (*WORKSPACE_PROJECTIONS['sales_returns'],'amount','sellable_qty','stock_rep','source_sequence'),
}
FINANCE_READ_PROJECTIONS = {
    'customer_followups': ('company','customer','due_date','reason','completed_at'),
}
FINANCE_EMAIL_HELPER = {'phone_preview_member_email':'text,text'}
WORKSPACE_POLICY_TABLES = ('access_releases','commercial_customers','sales_documents',
                           'sales_document_lines','online_orders')


def opening_projection(db):
    return OPENING_PROJECTION if pg.opening_balances_available(db) else {}


def bind(dsn, schema, principal, company, *, workspace=False):
    from tools.run_staging_acceptance import preflight

    preflight()
    if dsn != os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}', schema):
        raise ValueError('Account reader binding requires the isolated C14 staging schema.')
    with closing(pg.connect(dsn, schema)) as db, pg.write(db):
        _bind_in_transaction(db, schema, principal, company, workspace=workspace)


def _bind_in_transaction(db, schema, principal, company, *, workspace=False, returns_read=False, finance_read=False, operational_read=False):
    """Grant the existing contract inside an explicitly authorized owner transaction."""
    if (returns_read or finance_read or operational_read) and not workspace or sum((returns_read,finance_read,operational_read))>1:
        raise ValueError("Use one dedicated company workspace read binding.")
    from psycopg.pq import TransactionStatus
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('Binding requires an active database transaction.')
    pg.lock_schema_migrations(db, schema)
    versions = pg.rows(db, 'SELECT version FROM storage_migrations ORDER BY version')
    if [row['version'] for row in versions] not in (list(range(1,36)),list(range(1,37)),list(range(1,38)),list(range(1,39)),list(range(1,40)),list(range(1,41)),list(range(1,42))):
        raise ValueError('Account reader binding requires PostgreSQL migration 035–041.')
    role = postgres_tenant.eligible_role(db, schema, principal)
    if role is None or not pg.one(db, 'SELECT id FROM companies WHERE id=%s', company):
        raise ValueError('Use a dedicated unprivileged login and an existing company.')
    if pg.one(db, 'SELECT company FROM tenant_bindings WHERE principal=%s', role['oid']):
        raise ValueError('Use an unbound login for this account reader.')
    if pg.one(db, """
        SELECT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','f')
            AND (has_table_privilege(%s,c.oid,'INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
              OR has_any_column_privilege(%s,c.oid,'SELECT, INSERT, UPDATE, REFERENCES'))
        ) AS granted
    """,schema,principal,principal)['granted']:
        raise ValueError('Use a fresh account reader login without existing relation privileges.')
    db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)', (role['oid'],company))
    login = sql.Identifier(principal)
    db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema),login))
    projections = PROJECTIONS | opening_projection(db)
    if workspace:
        projections.update(WORKSPACE_PROJECTIONS)
    if returns_read:
        projections.update(RETURN_READ_PROJECTIONS)
    if finance_read:
        projections.update(FINANCE_READ_PROJECTIONS)
    for relation, fields in projections.items():
        db.execute(sql.SQL('GRANT SELECT ({}) ON {} TO {}').format(
            sql.SQL(', ').join(map(sql.Identifier,fields)),sql.Identifier(schema,relation),login))
    if workspace:
        for relation in (*WORKSPACE_POLICY_TABLES,*FINANCE_READ_PROJECTIONS) if finance_read else WORKSPACE_POLICY_TABLES:
            scope = sql.SQL("""
                company=current_setting('madar.company',true)
                AND EXISTS (SELECT 1 FROM {} b WHERE b.company={}.company
                    AND b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER))
            """).format(sql.Identifier(schema,'tenant_bindings'),sql.Identifier(relation))
            for mode in ('PERMISSIVE','RESTRICTIVE'):
                name = sql.Identifier(f"staff_workspace_{mode.lower()}_{role['oid']}")
                db.execute(sql.SQL('CREATE POLICY {} ON {} AS {} FOR SELECT TO {} USING ({})').format(
                    name,sql.Identifier(schema,relation),sql.SQL(mode),login,scope))

    if operational_read:
        from madar import postgres_operational_reader
        postgres_operational_reader.bind(db,schema,principal)

    if finance_read:
        # The global users table is deliberately not granted to the company role.
        # Expose only one matching member's email, constrained by role binding and
        # the transaction scope, with a fixed search path and no write routine.
        fn=sql.Identifier(schema,'phone_preview_member_email')
        body=sql.SQL("""SELECT u.email FROM {} u JOIN {} m ON m.user_id=u.id
            JOIN {} b ON b.company=m.company
            WHERE m.company=p_company AND m.user_id=p_user
              AND b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=pg_catalog.current_setting('madar.company',true)""").format(
                 sql.Identifier(schema,'users'),sql.Identifier(schema,'members'),sql.Identifier(schema,'tenant_bindings'))
        db.execute(sql.SQL("CREATE OR REPLACE FUNCTION {}(p_company text,p_user text) RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}").format(
            fn,sql.Identifier(schema),sql.Literal(body.as_string(db))))
        db.execute(sql.SQL("REVOKE ALL ON FUNCTION {}(text,text) FROM PUBLIC").format(fn))
        db.execute(sql.SQL("GRANT EXECUTE ON FUNCTION {}(text,text) TO {}").format(fn,login))



def unique_binding_fields(pairs):
    # Validate decoded JSON member names before duplicate entries are lost.
    values = {}
    for name, value in pairs:
        if name in values:
            raise ValueError('Duplicate PostgreSQL configuration field.')
        values[name] = value
    return values


def validate_company_bindings(config, *, allow_empty=False):
    if not isinstance(config, dict) or (not config and not allow_empty):
        raise ValueError('Invalid company bindings.')
    users = set()
    for company, info in config.items():
        if (str(UUID(company)) != company or not isinstance(info,dict) or set(info) != {'user','password'}
                or any(not isinstance(value,str) or not value for value in info.values())):
            raise ValueError('Invalid company binding.')
        if info['user'] in users:
            raise ValueError('Use a distinct login for each company.')
        users.add(info['user'])


def load_company_dsns(dsn, filename):
    from madar.postgres_activation import _private_file
    config = json.loads(_private_file(Path(filename)).read_text(encoding='utf-8'),
                        object_pairs_hook=unique_binding_fields)
    validate_company_bindings(config)
    return {company:make_conninfo(dsn,**info) for company,info in config.items()}


class AccountReader:
    workspace = False
    returns_read = False
    finance_read = False
    operational_read = False

    def __init__(self, dsn, schema, filename):
        self.schema = schema
        try:
            self.dsns = load_company_dsns(dsn, filename)
            for company in self.dsns:
                with self.transaction(company):
                    pass
        except (OSError, ValueError, PermissionError, pg.DatabaseError):
            raise ValueError('Invalid or unavailable PostgreSQL staging account reader configuration.') from None

    @contextmanager
    def transaction(self, company):
        dsn = self.dsns.get(company)
        if dsn is None:
            raise core.Problem(503, 'postgres_staging_unavailable')
        with closing(pg.connect(dsn,self.schema)) as db:
            db.execute("SET statement_timeout = '5s'")
            with postgres_tenant.tenant_transaction(db,self.schema,company):
                if self.workspace:
                    from madar.postgres_public_execution import require_role
                    from madar import postgres_operational_reader
                    require_role(db,self.schema,db.info.user,
                                 reads=PROJECTIONS | opening_projection(db) | WORKSPACE_PROJECTIONS |
                                       (RETURN_READ_PROJECTIONS if self.returns_read else {}) |
                                       (FINANCE_READ_PROJECTIONS if self.finance_read else {}),
                                 inserts={}, helpers=FINANCE_EMAIL_HELPER if self.finance_read else postgres_operational_reader.HELPERS if self.operational_read else {}, functions={}, invoker_views={'sales_account_entries'})
                    policy_tables=(*WORKSPACE_POLICY_TABLES,*FINANCE_READ_PROJECTIONS) if self.finance_read else WORKSPACE_POLICY_TABLES
                    registered = pg.one(db, """
                        SELECT COUNT(*) AS count FROM pg_policies
                        WHERE schemaname=%s AND tablename=ANY(%s::text[]) AND cmd='SELECT'
                          AND roles=ARRAY[current_user::name]
                          AND policyname='staff_workspace_'||lower(permissive)||'_'||
                              (SELECT oid FROM pg_catalog.pg_roles WHERE rolname=current_user)
                    """,self.schema,list(policy_tables))['count']
                    if registered != 2*len(policy_tables):
                        raise PermissionError('Workspace reader policies are incomplete.')
                    yield db
                    return
                tables = [name for name in PROJECTIONS|opening_projection(db) if name != 'sales_account_entries']
                if opening_projection(db) and not pg.one(db,"SELECT has_column_privilege('customer_opening_entries','customer','SELECT') AS ok")['ok']:
                    raise PermissionError('Migration 036 needs a fresh account reader binding.')
                if postgres_tenant.eligible_role(db,self.schema,db.info.user) is None:
                    raise PermissionError('Account reader no longer has an eligible login.')
                if not pg.one(db, """
                    SELECT bool_and(row_security_active(name::regclass))
                      AND NOT has_any_column_privilege('users','SELECT,INSERT,UPDATE')
                      AND NOT has_any_column_privilege('sessions','SELECT,INSERT,UPDATE')
                      AND NOT EXISTS (
                          SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                          WHERE n.nspname=current_schema() AND c.relkind IN ('r','p','v','m','f')
                            AND (has_table_privilege(c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                              OR has_any_column_privilege(c.oid,'INSERT,UPDATE,REFERENCES'))
                      ) AS safe
                    FROM unnest(%s::text[]) AS tables(name)
                """,tables)['safe']:
                    raise PermissionError('Account reader has unexpected database privileges.')
                yield db


class WorkspaceReader(AccountReader):
    workspace = True


class ReturnReader(WorkspaceReader):
    """Separate read-only login, not a writer or ordinary workspace credential."""
    returns_read = True


class FinanceReader(WorkspaceReader):
    """Company-bound receivables reader, no direct users or write grant."""
    finance_read = True


class OperationalReader(WorkspaceReader):
    """Dedicated read-only role for native operational projections."""
    operational_read = True


def main():
    parser = argparse.ArgumentParser(description='Bind a dedicated read-only login to one staging company.')
    parser.add_argument('schema')
    parser.add_argument('login')
    parser.add_argument('company')
    parser.add_argument('--workspace', action='store_true', help='Include staff customer and order projections.')
    args = parser.parse_args()
    try:
        bind(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.login,args.company,workspace=args.workspace)
    except (ValueError, pg.DatabaseError):
        parser.exit(1,'Unable to bind the staging account reader. Check the schema, company and dedicated login.\n')


if __name__ == '__main__':
    main()
