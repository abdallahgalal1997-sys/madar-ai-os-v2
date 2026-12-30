"""Company-bound independent receipt writes for disposable PostgreSQL staging."""
import argparse
import os
import re
from contextlib import closing
from functools import partial

from psycopg import sql

from madar import core, postgres_storage as pg, postgres_tenant, postgres_transactions
from madar.postgres_account_reader import PROJECTIONS, load_company_dsns, opening_projection


READ_COLUMNS = {
    name: columns for name, columns in PROJECTIONS.items()
    if name not in ('products', 'customer_contacts')
}
READ_COLUMNS.update(
    access_releases=('company','version','config'),
    posting_period_locks=('company','cutoff_utc'),
    commands=('company','command_key','actor','fingerprint','result'),
)
READ_COLUMNS['audit'] += ('id', 'actor')
READ_COLUMNS['receipts'] += ('actor', 'amount')

INSERT_COLUMNS = {
    'receipts': ('company','id','customer','actor','amount','created','source_sequence'),
    'journal': ('company','kind','ref','debit','credit','amount','posted_at','source_sequence'),
    'audit': ('company','actor','action','subject'),
    'outbox': ('id','event','payload'),
    'commands': ('company','command_key','actor','fingerprint','result'),
}

# Serialize with the existing privileged writer before reading global numeric keys.
# The definer can see the high-water marks but returns no tenant rows.
ALLOCATOR = """
    CREATE OR REPLACE FUNCTION {schema}.receipt_write_sequences(company_id text)
    RETURNS TABLE(receipt_sequence bigint,journal_sequence bigint)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM {schema}.tenant_bindings b
            WHERE b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=company_id
              AND b.company=pg_catalog.current_setting('madar.company',true)
        ) THEN
            RAISE EXCEPTION 'receipt writer company mismatch' USING ERRCODE='42501';
        END IF;
        LOCK TABLE {schema}.access_releases,{schema}.customers,{schema}.journal,
                   {schema}.members,{schema}.posting_period_locks,{schema}.receipts
            IN SHARE ROW EXCLUSIVE MODE;
        RETURN QUERY SELECT
          (SELECT COALESCE(MAX(r.source_sequence),0)+1 FROM {schema}.receipts r),
          (SELECT COALESCE(MAX(j.source_sequence),0)+1 FROM {schema}.journal j);
    END;
    $body$
"""
COMPANY_SCOPE = """
    company = (SELECT b.company FROM {schema}.tenant_bindings b
               WHERE b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
                 AND b.company=pg_catalog.current_setting('madar.company',true))
"""
CHECKS = {
    'receipts': """
        EXISTS (SELECT 1 FROM {schema}.members m JOIN {schema}.customers c
                ON c.company=m.company AND c.id=receipts.customer
                WHERE m.company=receipts.company AND m.user_id=receipts.actor
                  AND (m.role IN ('owner','accountant') OR (m.role='rep' AND c.rep=m.user_id)))
    """,
    'journal': """
        kind='receipt' AND credit='AR' AND EXISTS (
            SELECT 1 FROM {schema}.receipts r JOIN {schema}.members m
            ON m.company=r.company AND m.user_id=r.actor
            WHERE r.company=journal.company AND r.id=journal.ref AND r.amount=journal.amount
              AND journal.debit=CASE WHEN m.role='rep' THEN 'REP_CUSTODY' ELSE 'CASH' END)
    """,
    'audit': """
        action='receipt.posted' AND EXISTS (
            SELECT 1 FROM {schema}.receipts r WHERE r.company=audit.company
            AND r.id=audit.subject AND r.actor=audit.actor)
    """,
    'outbox': """
        event='receipt.posted' AND EXISTS (
            SELECT 1 FROM {schema}.audit a WHERE a.id=outbox.id AND a.action='receipt.posted'
            AND a.company=outbox.payload::jsonb->>'company' AND a.subject=outbox.payload::jsonb->>'receipt')
    """,
}


def bind(dsn, schema, principal, company, *, extend=None):
    from tools.run_staging_acceptance import preflight

    preflight()
    if dsn != os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}', schema):
        raise ValueError('Receipt writer binding requires the isolated C14 staging schema.')
    with closing(pg.connect(dsn, schema)) as db, pg.write(db):
        _bind_in_transaction(db, schema, principal, company, extend=extend)


def _bind_in_transaction(db, schema, principal, company, *, extend=None):
    """Grant the existing contract inside an explicitly authorized owner transaction."""
    from psycopg.pq import TransactionStatus
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('Binding requires an active database transaction.')
    pg.lock_schema_migrations(db,schema)
    if [row['version'] for row in pg.rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,36)),list(range(1,37)),list(range(1,38)),list(range(1,39)),list(range(1,40)),list(range(1,41)),list(range(1,42))):
        raise ValueError('Receipt writer binding requires PostgreSQL migration 035–041.')
    role = postgres_tenant.eligible_role(db,schema,principal)
    if role is None or not pg.one(db,'SELECT id FROM companies WHERE id=%s',company):
        raise ValueError('Use a dedicated unprivileged login and an existing company.')
    if pg.one(db,'SELECT company FROM tenant_bindings WHERE principal=%s',role['oid']):
        raise ValueError('Use an unbound login for the receipt writer.')
    if pg.one(db, """
        SELECT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','f')
              AND (has_table_privilege(%s,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
               OR has_any_column_privilege(%s,c.oid,'SELECT,INSERT,UPDATE,REFERENCES'))
        ) AS granted
    """,schema,principal,principal)['granted']:
        raise ValueError('Use a fresh receipt writer login without existing relation privileges.')

    db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)', (role['oid'],company))
    login, namespace = sql.Identifier(principal), sql.Identifier(schema)
    db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(namespace,login))
    db.execute(sql.SQL(ALLOCATOR).format(schema=namespace))
    allocator = sql.Identifier(schema,'receipt_write_sequences')
    db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}(text) FROM PUBLIC').format(allocator))
    db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}(text) TO {}').format(allocator,login))
    for access, projections in (('SELECT',READ_COLUMNS|opening_projection(db)),('INSERT',INSERT_COLUMNS)):
        for relation, fields in projections.items():
            db.execute(sql.SQL('GRANT {} ({}) ON {} TO {}').format(
                sql.SQL(access),sql.SQL(', ').join(map(sql.Identifier,fields)),
                sql.Identifier(schema,relation),login))

    scope = sql.SQL(COMPANY_SCOPE).format(schema=namespace)
    policy = sql.Identifier('stage_receipts_'+str(role['oid']))
    for relation in ('commands','outbox'):
        db.execute(sql.SQL('ALTER TABLE {} ENABLE ROW LEVEL SECURITY').format(sql.Identifier(schema,relation)))
    for relation in ('commands','access_releases'):
        db.execute(sql.SQL('CREATE POLICY {} ON {} FOR SELECT TO {} USING ({})').format(
            policy,sql.Identifier(schema,relation),login,scope))
    db.execute(sql.SQL('CREATE POLICY {} ON {} FOR INSERT TO {} WITH CHECK ({})').format(
        sql.Identifier('stage_receipts_insert_'+str(role['oid'])),sql.Identifier(schema,'commands'),login,scope))
    for relation, expression in CHECKS.items():
        check = sql.SQL(expression).format(schema=namespace)
        mode = sql.SQL('RESTRICTIVE') if relation != 'outbox' else sql.SQL('PERMISSIVE')
        db.execute(sql.SQL('CREATE POLICY {} ON {} AS {} FOR INSERT TO {} WITH CHECK ({})').format(
            policy,sql.Identifier(schema,relation),mode,login,check))
    if extend is not None:
        extend(db, schema, login, role['oid'])



class ReceiptWriter:
    def __init__(self, dsn, schema, filename):
        self.schema = schema
        try:
            self.dsns = load_company_dsns(dsn,filename)
            for company, company_dsn in self.dsns.items():
                with closing(pg.connect(company_dsn,schema)) as db, postgres_tenant.tenant_transaction(db,schema,company):
                    self.require_role(db)
        except (OSError, ValueError, pg.DatabaseError):
            raise ValueError('Invalid or unavailable PostgreSQL staging receipt writer configuration.') from None

    def require_role(self, db):
        read_columns=READ_COLUMNS|opening_projection(db)
        if opening_projection(db) and not pg.one(db,"SELECT has_column_privilege('customer_opening_entries','customer','SELECT') AS ok")['ok']:
            raise PermissionError('Migration 036 needs a fresh receipt writer binding.')
        if postgres_tenant.eligible_role(db,self.schema,db.info.user) is None:
            raise PermissionError('Receipt writer requires an eligible login.')
        if not pg.one(db, """
            SELECT bool_and(row_security_active(name::regclass))
              AND NOT has_any_column_privilege('users','SELECT,INSERT,UPDATE')
              AND NOT has_any_column_privilege('sessions','SELECT,INSERT,UPDATE')
              AND has_function_privilege('receipt_write_sequences(text)','EXECUTE')
              AND NOT EXISTS (
                  SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                  WHERE n.nspname=current_schema() AND c.relkind IN ('r','p','v','m','f')
                    AND (has_table_privilege(c.oid,'UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                      OR has_any_column_privilege(c.oid,'UPDATE,REFERENCES')
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'SELECT'))
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'INSERT')))
              ) AS safe
            FROM unnest(%s::text[]) AS tables(name)
        """,list(read_columns),list(INSERT_COLUMNS),sorted((read_columns.keys()|INSERT_COLUMNS.keys())-{'sales_account_entries'}))['safe']:
            raise PermissionError('Receipt writer has missing or unsafe privileges.')

    def receive(self, company, actor, customer, key, data):
        core.receipt_amount(data)
        dsn = self.dsns.get(company)
        if dsn is None:
            raise core.Problem(503, 'postgres_staging_unavailable')
        try:
            with closing(pg.connect(dsn,self.schema)) as db, postgres_tenant.tenant_transaction(
                    db,self.schema,company,writable=True):
                self.require_role(db)
                sequences = pg.one(db,'SELECT * FROM receipt_write_sequences(%s)',company)
                return postgres_transactions.authorized_command(
                    db,company,actor,key,f'/customers/{customer}/receipts',data,
                    partial(postgres_transactions.receipt_operation,sequences=sequences),
                    customer_lookup=lambda conn,c:customer)
        except PermissionError:
            raise core.Problem(503, 'postgres_staging_unavailable') from None


def main():
    parser = argparse.ArgumentParser(description='Bind a dedicated receipt writer to one staging company.')
    parser.add_argument('schema')
    parser.add_argument('login')
    parser.add_argument('company')
    args = parser.parse_args()
    try:
        bind(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.login,args.company)
    except (ValueError, pg.DatabaseError):
        parser.exit(1,'Unable to bind the staging receipt writer. Check the schema, login and company.\n')


if __name__ == '__main__':
    main()
