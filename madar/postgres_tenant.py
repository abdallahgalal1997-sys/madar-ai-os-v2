"""Tenant-bound login and transaction helpers for PostgreSQL sales schemas 003 through 027."""

import argparse
import os
from contextlib import closing, contextmanager

from psycopg import sql
from psycopg.pq import TransactionStatus

from madar import postgres_storage as postgres


READ_TABLES = (
    'tenant_bindings','companies','members','flows','customers','products','inventory_openings',
    'product_reference_costs','orders','order_reference_costs','order_delivery_details','moves',
    'receipts','journal','operating_accounts','sales_account_entries','sales_stock_check',
)


def eligible_role(db, schema, principal):
    return postgres.one(db, """
        SELECT r.oid FROM pg_catalog.pg_roles r WHERE r.rolname=%s AND r.rolcanlogin
        AND NOT (r.rolsuper OR r.rolbypassrls OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication)
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_auth_members m WHERE m.member=r.oid)
        AND NOT has_schema_privilege(r.oid,%s,'CREATE')
        AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n
                        ON n.oid=c.relnamespace WHERE n.nspname=%s AND c.relowner=r.oid)
    """,principal,schema,schema)


def bind_role(dsn, schema, principal, company):
    with closing(postgres.connect(dsn,schema)) as db, postgres.write(db):
        return bind_role_in_transaction(db, schema, principal, company)


def bind_role_in_transaction(db, schema, principal, company):
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('Binding requires an active database transaction.')
    postgres.lock_schema_migrations(db, schema)
    version = postgres.sales_rls_version(db)
    role = eligible_role(db, schema, principal)
    if role is None:
        raise ValueError('Use a dedicated, unprivileged PostgreSQL login without memberships or ownership.')
    if postgres.one(db,'SELECT id FROM companies WHERE id=%s',company) is None:
        raise ValueError('The company must already exist in the pilot schema.')
    db.execute('LOCK TABLE tenant_bindings IN SHARE ROW EXCLUSIVE MODE')
    old = postgres.one(db,'SELECT company FROM tenant_bindings WHERE principal=%s', role['oid'])
    if old:
        if old['company'] != company:
            raise ValueError('An existing login cannot be rebound to a different company.')
        return 'already_bound'
    has_grants = postgres.one(db, """
        SELECT EXISTS (
            SELECT 1 FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN LATERAL pg_catalog.aclexplode(c.relacl) acl
            WHERE n.nspname=%s AND acl.grantee=%s
            UNION ALL
            SELECT 1 FROM pg_catalog.pg_attribute a JOIN pg_catalog.pg_class c ON c.oid=a.attrelid
            JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            CROSS JOIN LATERAL pg_catalog.aclexplode(a.attacl) acl
            WHERE n.nspname=%s AND acl.grantee=%s
        ) AS found""",schema,role['oid'],schema,role['oid'])
    if has_grants['found']:
        raise ValueError('Use a fresh login without existing table or column grants in the pilot schema.')
    db.execute('INSERT INTO tenant_bindings(principal,company) VALUES (%s,%s)', (role['oid'],company))
    login = sql.Identifier(principal)
    db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema),login))
    tables = (*READ_TABLES, 'sales_returns', 'sales_return_check') if version >= 4 else READ_TABLES
    if version >= 6:
        tables = (*tables, 'cash_handovers', 'sales_custody_check')
    if version >= 7:
        tables = (*tables, 'expense_categories')
        db.execute(sql.SQL('GRANT SELECT(company,id,category,actor,source,amount,status,created,reviewed_by,reviewed_at) '
                           'ON {} TO {}').format(sql.Identifier(schema,'expenses'),login))
    if version >= 8:
        tables = (*tables, 'supplier_invoice_receipts', 'sales_purchase_receipt_check', 'sales_supplier_invoice_check')
        for table, columns in (
            ('suppliers', 'company,id,name'),
            ('supplier_receipts', 'company,id,supplier,product,qty,unit_cost,created'),
            ('supplier_invoices', 'company,receipt,amount,created'),
        ):
            db.execute(sql.SQL('GRANT SELECT({}) ON {} TO {}').format(
                sql.SQL(',').join(map(sql.Identifier,columns.split(','))),sql.Identifier(schema,table),login))
    if version >= 9:
        tables = (*tables, 'sales_supplier_payment_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,supplier,amount,created) ON {} TO {}').format(
            sql.Identifier(schema,'supplier_payments'),login))
    if version >= 10:
        tables = (*tables, 'sales_supplier_return_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,receipt,qty,amount) ON {} TO {}').format(
            sql.Identifier(schema,'supplier_returns'),login))
        db.execute(sql.SQL('GRANT SELECT(company,id,receipt,qty) ON {} TO {}').format(
            sql.Identifier(schema,'unbilled_supplier_returns'),login))
    if version >= 11:
        tables = (*tables, 'sales_supplier_cash_check', 'sales_supplier_refund_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,supplier,amount,created) ON {} TO {}').format(
            sql.Identifier(schema,'supplier_refunds'),login))
    if version >= 12:
        tables = (*tables, 'purchase_order_receipts', 'purchase_document_lines',
                  'sales_purchase_order_check', 'sales_purchase_document_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,supplier,product,qty,cancelled_at,expected_on,schedule_revision) ON {} TO {}').format(
            sql.Identifier(schema,'purchase_orders'),login))
        db.execute(sql.SQL('GRANT SELECT(company,id,supplier,expected_on,schedule_revision) ON {} TO {}').format(
            sql.Identifier(schema,'purchase_documents'),login))
    if version >= 13:
        tables = (*tables, 'sales_inventory_count_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,product,expected,counted,movement_revision) ON {} TO {}').format(
            sql.Identifier(schema,'inventory_counts'),login))
        db.execute(sql.SQL('GRANT SELECT(company,count_id,decision) ON {} TO {}').format(
            sql.Identifier(schema,'inventory_count_reviews'),login))
    if version >= 14:
        tables = (*tables, 'sales_cash_count_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,expected,counted,journal_revision) ON {} TO {}').format(
            sql.Identifier(schema,'cash_counts'),login))
        db.execute(sql.SQL('GRANT SELECT(company,count_id,decision) ON {} TO {}').format(
            sql.Identifier(schema,'cash_count_reviews'),login))
        db.execute(sql.SQL('GRANT SELECT(company,closed_through,cutoff_utc,revision) ON {} TO {}').format(
            sql.Identifier(schema,'posting_period_locks'),login))
    if version >= 15:
        tables = (*tables,'stock_custody','stock_transfer_settings','sales_stock_custody_check','sales_main_stock_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,product,rep,direction,qty,status,expected_on,schedule_revision) '
                           'ON {} TO {}').format(sql.Identifier(schema,'stock_transfers'),login))
    if version >= 16:
        tables = (*tables,'stock_dispatches','stock_dispatch_overdue_alerts',
                  'sales_dispatch_progress','sales_stock_transit_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,transfer,kind,qty) ON {} TO {}').format(
            sql.Identifier(schema,'stock_dispatch_movements'),login))
        db.execute(sql.SQL('GRANT SELECT(company,id,transfer,qty,status,settled_qty) ON {} TO {}').format(
            sql.Identifier(schema,'stock_dispatch_incidents'),login))
    if version >= 17:
        db.execute(sql.SQL('GRANT SELECT(stock_rep) ON {} TO {}').format(sql.Identifier(schema,'inventory_counts'),login))
    if version >= 18:
        tables = (*tables,'company_account_names','sales_ledger_journal')
        db.execute(sql.SQL('GRANT SELECT(created) ON {} TO {}').format(
            sql.Identifier(schema,'cash_count_reviews'),login))
        db.execute(sql.SQL('GRANT SELECT(receipt,created) ON {} TO {}').format(
            sql.Identifier(schema,'supplier_returns'),login))
    if version >= 19:
        tables = (*tables,'product_categories','product_settings','sales_product_catalog')
    if version >= 20:
        tables = (*tables,'company_branding')
    if version >= 21:
        tables = (*tables,'sales_order_workflow_check')
        db.execute(sql.SQL('GRANT SELECT(company,id,base_version,approval,fulfillment) ON {} TO {}').format(
            sql.Identifier(schema,'workflow_drafts'),login))
    if version >= 22:
        tables = (*tables,'sales_teams','sales_team_members','order_sales_teams','sales_item_movements')
        db.execute(sql.SQL('GRANT SELECT(id) ON {} TO {}').format(sql.Identifier(schema,'audit'),login))
    if version >= 23:
        tables = (*tables,'customer_contacts')
    if version >= 24:
        tables = (*tables,'weekly_plans','plan_items','visits','followup_policies','customer_followups',
                  'sales_missed_followup_candidates')
    if version >= 25:
        tables = (*tables,'visit_location_policies')
        db.execute(sql.SQL('GRANT SELECT(company,visit,distance) ON {} TO {}').format(
            sql.Identifier(schema,'visit_location_checks'),login))
    if version >= 26:
        db.execute(sql.SQL('GRANT SELECT(company,id,number,customer,product,qty,unit_price,issued_date,valid_until,status,order_id)'
                           ' ON {} TO {}').format(sql.Identifier(schema,'quotations'),login))
    if version >= 27:
        tables = (*tables,'notification_reads')
    db.execute(sql.SQL('GRANT SELECT ON {} TO {}').format(
        sql.SQL(', ').join(sql.Identifier(schema,table) for table in tables),login))
    if version >= 5:
        db.execute(sql.SQL('GRANT SELECT(company,id,customer,amount,created) ON {} TO {}').format(
            sql.Identifier(schema,'customer_refunds'),login))
        db.execute(sql.SQL('GRANT SELECT ON {} TO {}').format(
            sql.Identifier(schema,'sales_refund_check'),login))
    # The balance view needs historical timestamps, not audit actors or outbox data.
    db.execute(sql.SQL('GRANT SELECT(company, action, subject, created) ON {} TO {}').format(
        sql.Identifier(schema,'audit'),login))
    db.execute(sql.SQL('GRANT UPDATE(note) ON {} TO {}').format(
        sql.Identifier(schema,'order_delivery_details'),login))
    return 'bound'


@contextmanager
def tenant_transaction(db, schema, company, *, writable=False):
    if db.info.transaction_status != TransactionStatus.IDLE:
        raise RuntimeError('A tenant transaction requires an idle connection.')
    # Erase a session-level setting in a recycled connection before opening the transaction.
    db.execute("SELECT pg_catalog.set_config('madar.company','',false), "
               "pg_catalog.set_config('madar.contact_customer','',false), "
               "pg_catalog.set_config('madar.notification_user','',false)")
    boundary = postgres.write if writable else postgres.read
    with boundary(db):
        binding = postgres.one(db, sql.SQL("""
            SELECT company FROM {}
            WHERE principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)
        """).format(sql.Identifier(schema,'tenant_bindings')))
        if binding is None or binding['company'] != company:
            raise PermissionError('The authenticated pilot login is not bound to the requested company.')
        db.execute("SELECT pg_catalog.set_config('madar.company',%s,true)", (company,))
        yield db


def main():
    parser = argparse.ArgumentParser(description='Bind an existing limited PostgreSQL login to a pilot company')
    parser.add_argument('principal')
    parser.add_argument('company')
    args = parser.parse_args()
    try:
        print(bind_role(os.environ.get('MADAR_POSTGRES_DSN'),os.environ.get('MADAR_POSTGRES_SCHEMA'),
                        args.principal,args.company))
    except ValueError as error:
        parser.exit(1,str(error)+'\n')
    except postgres.DatabaseError as error:
        parser.exit(1,f'PostgreSQL pilot binding failed ({postgres.error_kind(error)}).\n')


if __name__ == '__main__':
    main()
