"""Company-bound staff order writes for disposable PostgreSQL."""
import argparse
import os
from contextlib import closing
from functools import partial

from psycopg import sql

from madar import core, postgres_receipt_writer as receipts, postgres_storage as pg
from madar import postgres_tenant, postgres_transactions as transactions
from madar.postgres_account_reader import load_company_dsns


READ = {
    'flows': ('company','version','approval','fulfillment'),
    'products': ('company','id','price','stock','reserved'),
    'product_settings': ('company','product','active'),
    'product_reference_costs': ('company','product','unit_cost'),
    'commercial_customers': ('company','customer','price_tier'),
    'commercial_policies': ('company','rep_discount_bps','rep_bonus_bps'),
    'commercial_products': ('company','product','pack_size','wholesale_price','retail_price','revision'),
    'orders': ('version','stock_rep','source_sequence'),
    'moves': ('company','source_sequence'),
    'sales_documents': ('company','id','kind','number','customer','actor'),
    'sales_document_lines': ('company','document','order_id','position'),
    'sales_team_members': ('company','rep','team'),
    'online_orders': ('company','document'),
    'affiliate_attributions': ('company','document','partner'),
}
INSERT = {
    'orders': ('company','id','customer','product','actor','version','qty','total','status',
               'expected_delivery_on','delivery_schedule_revision','source_sequence'),
    'sales_documents': ('company','id','kind','number','customer','actor','source_quote'),
    'sales_document_lines': ('company','document','position','order_id','quote_id','list_price',
                             'discount_per_unit','sale_unit','pack_size','paid_qty','bonus_qty',
                             'allocated_discount','price_tier'),
    'order_sales_teams': ('company','order_id','team'),
    'order_reference_costs': ('company','order_id','unit_cost'),
    'order_delivery_details': ('company','order_id','recipient','note'),
    'moves': ('company','order_id','qty','source_sequence'),
}
UPDATE = {
    'products': ('stock','reserved'),
    'orders': ('status','stage'),
    'sales_documents': ('receipt_id',),
}
ADDED_SCOPE = ('commercial_customers','commercial_policies','commercial_products',
               'sales_documents','sales_document_lines','online_orders','affiliate_attributions')

FUNCTIONS = """
    CREATE OR REPLACE FUNCTION {schema}.lock_staff_sale(company_id text)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        IF NOT EXISTS (
            SELECT 1 FROM {schema}.tenant_bindings b
            WHERE b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
              AND b.company=company_id
              AND b.company=pg_catalog.current_setting('madar.company',true)
        ) THEN
            RAISE EXCEPTION 'sales writer company mismatch' USING ERRCODE='42501';
        END IF;
        LOCK TABLE {locks} IN SHARE ROW EXCLUSIVE MODE;
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_sale_sequence(company_id text, relation text)
    RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        CASE relation
          WHEN 'orders' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.orders);
          WHEN 'moves' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.moves);
          WHEN 'journal' THEN RETURN (SELECT COALESCE(MAX(source_sequence),0)+1 FROM {schema}.journal);
          ELSE RAISE EXCEPTION 'unknown sales sequence' USING ERRCODE='22023';
        END CASE;
    END;
    $body$;
    CREATE OR REPLACE FUNCTION {schema}.staff_sale_stock(company_id text, product_id text)
    RETURNS TABLE(stock bigint,reserved bigint,ledger_stock bigint,ledger_reserved bigint,main_stock bigint,main_reserved bigint)
    LANGUAGE plpgsql SECURITY DEFINER SET search_path TO pg_catalog AS $body$
    BEGIN
        PERFORM {schema}.lock_staff_sale(company_id);
        RETURN QUERY
            SELECT p.stock,p.reserved,s.stock::bigint,s.reserved::bigint,m.stock::bigint,m.reserved::bigint
            FROM {schema}.products p
            JOIN {schema}.sales_stock_check s ON s.company=p.company AND s.id=p.id
            JOIN {schema}.sales_main_stock_check m ON m.company=p.company AND m.id=p.id
            WHERE p.company=company_id AND p.id=product_id;
    END;
    $body$;
"""
ORDER_EVENTS = "'order.created','order.preparing','order.ready','order.shipped','order.delivered','order.cancelled','invoice.posted'"
DOCUMENT_EVENTS = """'sales_document.created','sales_document.approve','sales_document.ready',
                     'sales_document.ship','sales_document.deliver','sales_document.cancel'"""
SALE_EVENTS = {
    'journal': """kind='invoice' AND debit='AR' AND credit='SALES' AND EXISTS (
        SELECT 1 FROM {schema}.orders o WHERE o.company=journal.company
          AND o.id=journal.ref AND o.total=journal.amount AND o.stock_rep IS NULL)""",
    'audit': """(action IN ({order_events},'order.approved')
        AND EXISTS (SELECT 1 FROM {schema}.orders o WHERE o.company=audit.company AND o.id=audit.subject))
        OR (action IN ({document_events}) AND EXISTS (
        SELECT 1 FROM {schema}.sales_documents d WHERE d.company=audit.company AND d.id=audit.subject
          AND d.kind='orders'))
        OR (action='affiliate.commission.updated' AND EXISTS (
        SELECT 1 FROM {schema}.affiliate_attributions t
        WHERE t.company=audit.company AND t.document=audit.subject))""",
    'outbox': """EXISTS (
        SELECT 1 FROM {schema}.audit a WHERE a.id=outbox.id AND a.action=outbox.event
          AND a.company=outbox.payload::jsonb->>'company'
          AND ((a.action IN ({order_events}) AND a.subject=outbox.payload::jsonb->>'order')
            OR (a.action IN ({document_events}) AND a.subject=outbox.payload::jsonb->>'document')
            OR (a.action='affiliate.commission.updated' AND EXISTS (
                SELECT 1 FROM {schema}.affiliate_attributions t WHERE t.company=a.company
                  AND t.document=a.subject AND t.document=outbox.payload::jsonb->>'document'
                  AND t.partner=outbox.payload::jsonb->>'partner'))))""",
}


def _extend(db, schema, login, oid):
    namespace = sql.Identifier(schema)
    db.execute(sql.SQL(FUNCTIONS).format(schema=namespace,locks=sql.SQL(', ').join(
        sql.Identifier(schema,table) for table in transactions.runtime_lock_tables(35))),prepare=False)
    for name, signature in (('lock_staff_sale','text'),('staff_sale_sequence','text,text'),
                            ('staff_sale_stock','text,text')):
        qualified = sql.Identifier(schema,name)
        db.execute(sql.SQL('REVOKE ALL ON FUNCTION {}({}) FROM PUBLIC').format(qualified,sql.SQL(signature)))
        db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {}({}) TO {}').format(qualified,sql.SQL(signature),login))
    for privilege, contracts in (('SELECT',READ),('INSERT',INSERT),('UPDATE',UPDATE)):
        for relation, columns in contracts.items():
            db.execute(sql.SQL('GRANT {} ({}) ON {} TO {}').format(
                sql.SQL(privilege),sql.SQL(', ').join(map(sql.Identifier,columns)),
                sql.Identifier(schema,relation),login))
    scope = sql.SQL(receipts.COMPANY_SCOPE).format(schema=namespace)
    policy = sql.Identifier('staff_sale_'+str(oid))
    for relation in ADDED_SCOPE:
        company_policy = scope
        if relation == 'sales_documents':
            company_policy = sql.SQL("({}) AND kind='orders'").format(scope)
        if relation == 'sales_document_lines':
            company_policy = sql.SQL('({}) AND order_id IS NOT NULL AND quote_id IS NULL').format(scope)
        db.execute(sql.SQL('CREATE POLICY {} ON {} TO {} USING ({}) WITH CHECK ({})').format(
            policy,sql.Identifier(schema,relation),login,company_policy,company_policy))
    db.execute(sql.SQL("""
        CREATE POLICY {} ON {} AS RESTRICTIVE FOR INSERT TO {}
        WITH CHECK (source_quote IS NULL)
    """).format(sql.Identifier('staff_sale_create_'+str(oid)),sql.Identifier(schema,'sales_documents'),login))
    for relation, rule in SALE_EVENTS.items():
        condition = sql.SQL('({}) OR ({})').format(
            sql.SQL(receipts.CHECKS[relation]).format(schema=namespace),sql.SQL(rule).format(
                schema=namespace,order_events=sql.SQL(ORDER_EVENTS),document_events=sql.SQL(DOCUMENT_EVENTS)))
        db.execute(sql.SQL('ALTER POLICY {} ON {} WITH CHECK ({})').format(
            sql.Identifier('stage_receipts_'+str(oid)),sql.Identifier(schema,relation),condition))


def bind(dsn, schema, principal, company):
    receipts.bind(dsn,schema,principal,company,extend=_extend)


class SalesWriter:
    def __init__(self, dsn, schema, filename):
        self.schema = schema
        try:
            self.dsns = load_company_dsns(dsn,filename)
            for company, company_dsn in self.dsns.items():
                with closing(pg.connect(company_dsn,schema)) as db, postgres_tenant.tenant_transaction(db,schema,company):
                    self.require_role(db)
        except (OSError, ValueError, pg.DatabaseError):
            raise ValueError('Invalid or unavailable PostgreSQL staging sales writer configuration.') from None

    def require_role(self, db):
        if postgres_tenant.eligible_role(db,self.schema,db.info.user) is None:
            raise PermissionError('Sales writer requires an eligible login.')
        if not pg.one(db, """
            SELECT bool_and(row_security_active(name::regclass))
              AND has_function_privilege('lock_staff_sale(text)','EXECUTE')
              AND NOT EXISTS (
                  SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                  WHERE n.nspname=current_schema() AND c.relkind IN ('r','p','v','m','f')
                    AND (has_table_privilege(c.oid,'DELETE,TRUNCATE,REFERENCES,TRIGGER')
                      OR has_any_column_privilege(c.oid,'REFERENCES')
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'SELECT'))
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'INSERT'))
                      OR (c.relname <> ALL(%s::text[]) AND has_any_column_privilege(c.oid,'UPDATE')))
              ) AS safe
            FROM unnest(%s::text[]) AS tables(name)
        """,sorted(receipts.READ_COLUMNS.keys()|READ.keys()),sorted(receipts.INSERT_COLUMNS.keys()|INSERT.keys()),
            list(UPDATE),sorted((receipts.READ_COLUMNS.keys()|receipts.INSERT_COLUMNS.keys()|READ.keys()|INSERT.keys())-
                                {'sales_account_entries'}))['safe']:
            raise PermissionError('Sales writer has missing or unsafe privileges.')

    def run(self, company, actor, key, route, data, operation, **scope):
        dsn = self.dsns.get(company)
        if dsn is None:
            raise core.Problem(503, 'postgres_staging_unavailable')
        try:
            with closing(pg.connect(dsn,self.schema)) as db, postgres_tenant.tenant_transaction(
                    db,self.schema,company,writable=True):
                self.require_role(db)
                db.execute('SELECT lock_staff_sale(%s)',(company,))
                return transactions.authorized_command(db,company,actor,key,route,data,operation,**scope)
        except PermissionError:
            raise core.Problem(503, 'postgres_staging_unavailable') from None

    def create(self, company, actor, key, data):
        transactions.validate_order_document(data)
        return self.run(company,actor,key,'/sales-documents/orders',data,
                        partial(transactions._sale,lifecycle=True,scoped=True))

    def transition(self, company, actor, order, key, action, data):
        roles = transactions._order_action_roles(action,data)

        def advance(db, company, actor, role, customer, data):
            line = pg.one(db, """
                SELECT l.document FROM sales_document_lines l
                JOIN sales_documents d ON d.company=l.company AND d.id=l.document
                LEFT JOIN online_orders o ON o.company=d.company AND o.document=d.id
                WHERE l.company=%s AND l.order_id=%s AND (%s <> 'approve' OR o.document IS NULL)
            """, company, order, action)
            if line is None:
                raise core.Problem(409,'postgres_write_scope')
            return transactions._advance(db,company,actor,role,customer,line['document'],action,data,scoped=True)

        return self.run(company,actor,key,f'/orders/{order}/{action}',data,advance,roles=roles,
                        customer_lookup=lambda db,c:transactions._order_customer(db,c,order))


def main():
    parser = argparse.ArgumentParser(description='Bind a dedicated staff sales writer to one staging company.')
    parser.add_argument('schema')
    parser.add_argument('login')
    parser.add_argument('company')
    args = parser.parse_args()
    try:
        bind(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.login,args.company)
    except (ValueError, pg.DatabaseError):
        parser.exit(1,'Unable to bind the staging sales writer. Check the schema, login and company.\n')


if __name__ == '__main__':
    main()
