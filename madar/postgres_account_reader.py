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


def opening_projection(db):
    return OPENING_PROJECTION if pg.opening_balances_available(db) else {}


def bind(dsn, schema, principal, company):
    from tools.run_staging_acceptance import preflight

    preflight()
    if dsn != os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}', schema):
        raise ValueError('Account reader binding requires the isolated C14 staging schema.')
    with closing(pg.connect(dsn, schema)) as db, pg.write(db):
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
        for relation, fields in (PROJECTIONS|opening_projection(db)).items():
            db.execute(sql.SQL('GRANT SELECT ({}) ON {} TO {}').format(
                sql.SQL(', ').join(map(sql.Identifier,fields)),sql.Identifier(schema,relation),login))


def load_company_dsns(dsn, filename):
    config = json.loads(Path(filename).read_text(encoding='utf-8'))
    if not isinstance(config, dict) or not config:
        raise ValueError()
    for company, info in config.items():
        if (str(UUID(company)) != company or not isinstance(info,dict) or set(info) != {'user','password'}
                or any(not isinstance(value,str) or not value for value in info.values())):
            raise ValueError()
    return {company:make_conninfo(dsn,**info) for company,info in config.items()}


class AccountReader:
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


def main():
    parser = argparse.ArgumentParser(description='Bind a dedicated read-only login to one staging company.')
    parser.add_argument('schema')
    parser.add_argument('login')
    parser.add_argument('company')
    args = parser.parse_args()
    try:
        bind(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.login,args.company)
    except (ValueError, pg.DatabaseError):
        parser.exit(1,'Unable to bind the staging account reader. Check the schema, company and dedicated login.\n')


if __name__ == '__main__':
    main()
