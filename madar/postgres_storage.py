"""Opt-in PostgreSQL storage for the commands, audit and outbox pilot."""

import argparse
import os
import re
from contextlib import closing, contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus
from psycopg.rows import dict_row


DatabaseError = psycopg.Error
MIGRATIONS = ('001_commands.sql',)


def connect(dsn, schema):
    if not dsn:
        raise ValueError('Set MADAR_POSTGRES_DSN for the isolated PostgreSQL pilot.')
    if not isinstance(schema, str) or not re.fullmatch(r'madar_pilot_[a-z0-9_]{1,50}', schema):
        raise ValueError('Use a dedicated madar_pilot_* schema.')
    db = psycopg.connect(dsn, autocommit=True, row_factory=dict_row, connect_timeout=5)
    try:
        db.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(schema)))
        db.execute("SET TIME ZONE 'UTC'")
    except BaseException:
        db.close()
        raise
    return db


@contextmanager
def transaction(db, statement):
    if db.info.transaction_status != TransactionStatus.IDLE:
        raise RuntimeError('A storage transaction is already active.')
    with db.transaction():
        db.execute(statement)
        yield


def read(db):
    return transaction(db, 'SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')


def write(db):
    return transaction(db, 'SET TRANSACTION ISOLATION LEVEL READ COMMITTED READ WRITE')


def one(db, statement, *params):
    return db.execute(statement, params).fetchone()


def rows(db, statement, *params):
    return db.execute(statement, params).fetchall()


def error_kind(error):
    state = error.sqlstate or ''
    if state in ('40001','40P01','55P03'):
        return 'contention'
    if state.startswith('23'):
        return 'constraint'
    if state.startswith(('08','28')) or state in ('25006','42501'):
        return 'access'
    return 'database_error'


def lock_schema_migrations(db, schema):
    db.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))', ('madar pilot schema:'+schema,))


def migrate(dsn, schema, migrations):
    with closing(connect(dsn, schema)) as db, write(db):
        lock_schema_migrations(db, schema)
        db.execute(sql.SQL('CREATE SCHEMA IF NOT EXISTS {}').format(sql.Identifier(schema)))
        db.execute('CREATE TABLE IF NOT EXISTS storage_migrations (version INTEGER PRIMARY KEY)')
        versions = [row['version'] for row in rows(db, 'SELECT version FROM storage_migrations ORDER BY version')]
        if versions != list(range(1,len(versions)+1)) or len(versions) > len(migrations):
            raise RuntimeError('Unsupported PostgreSQL pilot migration history.')
        directory = Path(__file__).with_name('postgres_migrations')
        for version, filename in enumerate(migrations[len(versions):], len(versions)+1):
            db.execute((directory/filename).read_text(encoding='utf-8'), prepare=False)
            db.execute('INSERT INTO storage_migrations(version) VALUES (%s)', (version,))
    return len(migrations)


def initialize(dsn, schema):
    return migrate(dsn,schema,MIGRATIONS)


def initialize_sales(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql'))


def initialize_sales_rls(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql'))


def initialize_sales_returns(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql'))


def initialize_sales_refunds(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql'))


def initialize_sales_custody(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql'))


def initialize_sales_expenses(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql'))


def initialize_sales_purchases(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql'))


def initialize_supplier_payments(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql'))


def initialize_supplier_returns(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql'))


def initialize_supplier_refunds(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql'))


def initialize_purchase_orders(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql'))


def initialize_inventory_counts(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql'))


def initialize_cash_periods(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql'))


def initialize_stock_custody(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql'))


def initialize_stock_dispatch(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql'))


def initialize_custody_sales(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql'))


def initialize_finance_reports(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql'))


def initialize_product_catalog(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql'))


def initialize_company_branding(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql'))


def initialize_workflow(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql'))


def initialize_sales_teams(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql','022_sales_teams.sql'))


def initialize_customer_contacts(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql','022_sales_teams.sql','023_customer_contacts.sql'))


def initialize_followups(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql','022_sales_teams.sql','023_customer_contacts.sql',
                               '024_customer_followups.sql'))


def initialize_visit_location(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql','022_sales_teams.sql','023_customer_contacts.sql',
                               '024_customer_followups.sql','025_visit_location.sql'))


def initialize_quotations(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql','022_sales_teams.sql','023_customer_contacts.sql',
                               '024_customer_followups.sql','025_visit_location.sql',
                               '026_quotations.sql'))


def initialize_notification_reads(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql','022_sales_teams.sql','023_customer_contacts.sql',
                               '024_customer_followups.sql','025_visit_location.sql',
                               '026_quotations.sql','027_notification_reads.sql'))


def initialize_appearance_preferences(dsn, schema):
    return migrate(dsn,schema,(*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
                               '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
                               '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
                               '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
                               '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
                               '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
                               '021_workflow_drafts.sql','022_sales_teams.sql','023_customer_contacts.sql',
                               '024_customer_followups.sql','025_visit_location.sql',
                               '026_quotations.sql','027_notification_reads.sql','028_appearance_preferences.sql'))


PUSH_HISTORY_MIGRATIONS = (*MIGRATIONS,'002_sales.sql','003_sales_rls.sql','004_sales_returns.sql',
    '005_customer_refunds.sql','006_cash_custody.sql','007_expenses.sql',
    '008_purchase_recognition.sql','009_supplier_payments.sql','010_supplier_returns.sql',
    '011_supplier_refunds.sql','012_purchase_orders.sql','013_inventory_counts.sql',
    '014_cash_periods.sql','015_stock_custody.sql','016_stock_dispatch.sql',
    '017_custody_sales.sql','018_finance_reports.sql','019_product_catalog.sql','020_company_branding.sql',
    '021_workflow_drafts.sql','022_sales_teams.sql','023_customer_contacts.sql',
    '024_customer_followups.sql','025_visit_location.sql',
    '026_quotations.sql','027_notification_reads.sql','028_appearance_preferences.sql','029_push_history.sql')


def initialize_push_history(dsn, schema):
    return migrate(dsn,schema,PUSH_HISTORY_MIGRATIONS)


def initialize_field_location(dsn, schema):
    return migrate(dsn,schema,(*PUSH_HISTORY_MIGRATIONS,'030_field_location.sql'))


SERVER_AUTH_MIGRATIONS = (*PUSH_HISTORY_MIGRATIONS, '030_field_location.sql', '031_server_sessions.sql')


def initialize_server_auth(dsn, schema):
    return migrate(dsn, schema, SERVER_AUTH_MIGRATIONS)


def initialize_commercial_documents(dsn, schema):
    return migrate(dsn, schema, (*SERVER_AUTH_MIGRATIONS, '032_commercial_documents.sql'))


def initialize_business_schema(dsn, schema):
    return migrate(dsn, schema, (*SERVER_AUTH_MIGRATIONS, '032_commercial_documents.sql', '033_remaining_business_tables.sql'))


def initialize_online_commerce(dsn, schema):
    return migrate(dsn, schema, (*SERVER_AUTH_MIGRATIONS, '032_commercial_documents.sql',
                                 '033_remaining_business_tables.sql', '034_online_commerce.sql'))


def initialize_affiliate(dsn, schema):
    return migrate(dsn, schema, (*SERVER_AUTH_MIGRATIONS, '032_commercial_documents.sql',
                                 '033_remaining_business_tables.sql', '034_online_commerce.sql', '035_affiliate.sql'))


def initialize_opening_balances(dsn, schema):
    # Never migrate a production or arbitrary schema via this rehearsal entry.
    import os, re
    from tools.run_staging_acceptance import preflight
    preflight()
    if dsn!=os.environ.get('MADAR_TEST_POSTGRES_DSN') or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
        raise ValueError('Opening balance migration requires the disposable C14 schema.')
    with closing(connect(dsn,schema)) as db, read(db):
        if [row['version'] for row in rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,36)),list(range(1,37))):
            raise ValueError('Import and reconcile the C14 snapshot before migration 036.')
        if one(db,'SELECT 1 AS bound FROM tenant_bindings LIMIT 1') and not opening_balances_available(db):
            raise ValueError('Run migration 036 before binding fresh staging staff logins.')
    return migrate(dsn,schema,(*SERVER_AUTH_MIGRATIONS,'032_commercial_documents.sql',
        '033_remaining_business_tables.sql','034_online_commerce.sql','035_affiliate.sql','036_opening_balances.sql'))


def initialize_commerce_identity(dsn, schema):
    from tools.run_staging_acceptance import preflight
    preflight()
    if dsn!=os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
        raise ValueError('Commerce identity migration requires disposable C14 staging.')
    with closing(connect(dsn,schema)) as db,read(db):
        if [r['version'] for r in rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,37)),list(range(1,38))):
            raise ValueError('Complete migration 036 before adding commerce identity.')
    return migrate(dsn,schema,(*SERVER_AUTH_MIGRATIONS,'032_commercial_documents.sql',
        '033_remaining_business_tables.sql','034_online_commerce.sql','035_affiliate.sql',
        '036_opening_balances.sql','037_commerce_identity.sql'))


def initialize_affiliate_finance(dsn,schema):
    from tools.run_staging_acceptance import preflight
    preflight()
    if dsn!=os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
        raise ValueError('Affiliate finance requires disposable C14 staging.')
    with closing(connect(dsn,schema)) as db,read(db):
        if [r['version'] for r in rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,38)),list(range(1,39))):
            raise ValueError('Complete migration 037 before affiliate finance.')
    return migrate(dsn,schema,(*SERVER_AUTH_MIGRATIONS,'032_commercial_documents.sql',
        '033_remaining_business_tables.sql','034_online_commerce.sql','035_affiliate.sql',
        '036_opening_balances.sql','037_commerce_identity.sql','038_affiliate_finance.sql'))


def initialize_affiliate_automation(dsn,schema):
    from tools.run_staging_acceptance import preflight
    preflight()
    if dsn!=os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
        raise ValueError('Affiliate automation requires disposable C14 staging.')
    with closing(connect(dsn,schema)) as db,read(db):
        if [r['version'] for r in rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,39)),list(range(1,40))):
            raise ValueError('Complete migration 038 before affiliate automation.')
    return migrate(dsn,schema,(*SERVER_AUTH_MIGRATIONS,'032_commercial_documents.sql',
        '033_remaining_business_tables.sql','034_online_commerce.sql','035_affiliate.sql',
        '036_opening_balances.sql','037_commerce_identity.sql','038_affiliate_finance.sql','039_affiliate_automation.sql'))


def initialize_native_push(dsn,schema):
    from tools.run_staging_acceptance import preflight
    preflight()
    if dsn!=os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
        raise ValueError('Native push requires disposable C14 staging.')
    with closing(connect(dsn,schema)) as db,read(db):
        if [r['version'] for r in rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,40)),list(range(1,41))):
            raise ValueError('Complete migration 039 before native push.')
    return migrate(dsn,schema,(*SERVER_AUTH_MIGRATIONS,'032_commercial_documents.sql','033_remaining_business_tables.sql',
        '034_online_commerce.sql','035_affiliate.sql','036_opening_balances.sql','037_commerce_identity.sql',
        '038_affiliate_finance.sql','039_affiliate_automation.sql','040_native_push.sql'))


def initialize_public_mutation_intents(dsn,schema):
    from tools.run_staging_acceptance import preflight
    preflight()
    if dsn!=os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema):
        raise ValueError('Public mutation intents require disposable C14 staging.')
    with closing(connect(dsn,schema)) as db,read(db):
        if [r['version'] for r in rows(db,'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,41)),list(range(1,42))):
            raise ValueError('Complete migration 040 before public mutation intents.')
    return migrate(dsn,schema,(*SERVER_AUTH_MIGRATIONS,'032_commercial_documents.sql','033_remaining_business_tables.sql',
        '034_online_commerce.sql','035_affiliate.sql','036_opening_balances.sql','037_commerce_identity.sql',
        '038_affiliate_finance.sql','039_affiliate_automation.sql','040_native_push.sql','041_public_mutation_intents.sql'))


def public_intents_available(db):
    return one(db,"SELECT to_regclass('public_mutation_intents') IS NOT NULL AS enabled")['enabled']


def native_push_available(db):
    return one(db,"SELECT to_regclass('native_push_devices') IS NOT NULL AS enabled")['enabled']


def affiliate_automation_available(db):
    return one(db,"SELECT EXISTS(SELECT 1 FROM pg_catalog.pg_attribute WHERE attrelid=to_regclass('affiliate_finance_policies') AND attname='automatic_reconciliation' AND NOT attisdropped) AS enabled")['enabled']


def affiliate_finance_available(db):
    return one(db,"SELECT to_regclass('affiliate_financial_entries') IS NOT NULL AS enabled")['enabled']


def commerce_identity_available(db):
    return one(db,"SELECT to_regclass('commerce_identities') IS NOT NULL AS enabled")['enabled']


def opening_balances_available(db):
    return one(db,"SELECT to_regclass('customer_opening_entries') IS NOT NULL AS enabled")['enabled']


def find_login_user(db, email):
    return one(db, 'SELECT id,password FROM users WHERE email=%s', email)


def lock_user_sessions(db, user_id):
    """Serialize session creation with administrative invalidation of a user's existing sessions."""
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('A PostgreSQL user session lock requires an active transaction.')
    db.execute("SELECT pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(current_schema()||':user-sessions:'||%s,0))",(user_id,))


def create_session(db, token_hash, user_id, now, expires):
    lock_user_sessions(db,user_id)
    db.execute('DELETE FROM sessions WHERE expires<=%s', (now,))
    db.execute('INSERT INTO sessions(token_hash,user_id,expires) VALUES (%s,%s,%s)',
               (token_hash,user_id,expires))


def session_identity(db, token_hash, now):
    return one(db, 'SELECT u.id,u.email,u.master FROM sessions s JOIN users u ON u.id=s.user_id '
                   'WHERE s.token_hash=%s AND s.expires>%s', token_hash, now)


def lock_session(db, token_hash, *, shared=False):
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('A PostgreSQL session lock requires an active transaction.')
    lock = 'pg_advisory_xact_lock_shared' if shared else 'pg_advisory_xact_lock'
    db.execute(sql.SQL("SELECT pg_catalog.{}(pg_catalog.hashtextextended(current_schema()||':'||%s,0))")
               .format(sql.Identifier(lock)), (token_hash,))


def delete_session(db, token_hash):
    lock_session(db, token_hash)
    db.execute('DELETE FROM sessions WHERE token_hash=%s', (token_hash,))


def sales_rls_version(db):
    versions = [row['version'] for row in rows(db, 'SELECT version FROM storage_migrations ORDER BY version')]
    if not 3 <= len(versions) <= 29 or versions != list(range(1,len(versions)+1)):
        raise ValueError('Expected PostgreSQL sales RLS migrations 003 through 029.')
    return versions[-1]


def find_command(db, company, key):
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('Command lookup requires an active write transaction.')
    db.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))', ('madar command:'+company+':'+key,))
    return one(db, 'SELECT actor,fingerprint,result FROM commands WHERE company=%s AND command_key=%s',
               company, key)


def record_command(db, company, key, actor, fingerprint, result):
    db.execute('INSERT INTO commands(company,command_key,actor,fingerprint,result) VALUES (%s,%s,%s,%s,%s)',
               (company, key, actor, fingerprint, result))


def record_audit(db, company, actor, action, subject):
    return one(db, 'INSERT INTO audit(company,actor,action,subject) VALUES (%s,%s,%s,%s) RETURNING id',
               company, actor, action, subject)['id']


def record_event(db, event_id, action, payload):
    db.execute('INSERT INTO outbox(id,event,payload) VALUES (%s,%s,%s)', (event_id, action, payload))


def main():
    parser = argparse.ArgumentParser(description='MADAR isolated PostgreSQL command/outbox pilot')
    parser.add_argument('action', choices=('check','initialize','initialize-sales','initialize-sales-rls','initialize-sales-returns','initialize-sales-refunds','initialize-sales-custody','initialize-sales-expenses','initialize-sales-purchases','initialize-supplier-payments','initialize-supplier-returns','initialize-supplier-refunds','initialize-purchase-orders','initialize-inventory-counts','initialize-cash-periods','initialize-stock-custody','initialize-stock-dispatch','initialize-custody-sales','initialize-finance-reports','initialize-product-catalog','initialize-company-branding','initialize-workflow','initialize-sales-teams','initialize-customer-contacts','initialize-followups','initialize-visit-location','initialize-quotations','initialize-notification-reads','initialize-appearance-preferences','initialize-push-history','initialize-field-location','initialize-server-auth','initialize-commercial-documents','initialize-business-schema'))
    args = parser.parse_args()
    dsn = os.environ.get('MADAR_POSTGRES_DSN')
    schema = os.environ.get('MADAR_POSTGRES_SCHEMA')
    try:
        if args.action == 'initialize':
            print(f'PostgreSQL pilot schema version: {initialize(dsn,schema)}')
        elif args.action == 'initialize-sales':
            print(f'PostgreSQL sales pilot schema version: {initialize_sales(dsn,schema)}')
        elif args.action == 'initialize-sales-rls':
            print(f'PostgreSQL sales RLS pilot schema version: {initialize_sales_rls(dsn,schema)}')
        elif args.action == 'initialize-sales-returns':
            print(f'PostgreSQL sales returns pilot schema version: {initialize_sales_returns(dsn,schema)}')
        elif args.action == 'initialize-sales-refunds':
            print(f'PostgreSQL customer refunds pilot schema version: {initialize_sales_refunds(dsn,schema)}')
        elif args.action == 'initialize-sales-custody':
            print(f'PostgreSQL custody pilot schema version: {initialize_sales_custody(dsn,schema)}')
        elif args.action == 'initialize-sales-expenses':
            print(f'PostgreSQL expenses pilot schema version: {initialize_sales_expenses(dsn,schema)}')
        elif args.action == 'initialize-sales-purchases':
            print(f'PostgreSQL purchases pilot schema version: {initialize_sales_purchases(dsn,schema)}')
        elif args.action == 'initialize-supplier-payments':
            print(f'PostgreSQL supplier payments pilot schema version: {initialize_supplier_payments(dsn,schema)}')
        elif args.action == 'initialize-supplier-returns':
            print(f'PostgreSQL supplier returns pilot schema version: {initialize_supplier_returns(dsn,schema)}')
        elif args.action == 'initialize-supplier-refunds':
            print(f'PostgreSQL supplier refunds pilot schema version: {initialize_supplier_refunds(dsn,schema)}')
        elif args.action == 'initialize-purchase-orders':
            print(f'PostgreSQL purchase orders pilot schema version: {initialize_purchase_orders(dsn,schema)}')
        elif args.action == 'initialize-inventory-counts':
            print(f'PostgreSQL inventory counts pilot schema version: {initialize_inventory_counts(dsn,schema)}')
        elif args.action == 'initialize-cash-periods':
            print(f'PostgreSQL cash and periods pilot schema version: {initialize_cash_periods(dsn,schema)}')
        elif args.action == 'initialize-stock-custody':
            print(f'PostgreSQL stock custody pilot schema version: {initialize_stock_custody(dsn,schema)}')
        elif args.action == 'initialize-stock-dispatch':
            print(f'PostgreSQL stock dispatch pilot schema version: {initialize_stock_dispatch(dsn,schema)}')
        elif args.action == 'initialize-custody-sales':
            print(f'PostgreSQL custody sales pilot schema version: {initialize_custody_sales(dsn,schema)}')
        elif args.action == 'initialize-finance-reports':
            print(f'PostgreSQL finance reports pilot schema version: {initialize_finance_reports(dsn,schema)}')
        elif args.action == 'initialize-product-catalog':
            print(f'PostgreSQL product catalog pilot schema version: {initialize_product_catalog(dsn,schema)}')
        elif args.action == 'initialize-company-branding':
            print(f'PostgreSQL company branding pilot schema version: {initialize_company_branding(dsn,schema)}')
        elif args.action == 'initialize-workflow':
            print(f'PostgreSQL workflow pilot schema version: {initialize_workflow(dsn,schema)}')
        elif args.action == 'initialize-sales-teams':
            print(f'PostgreSQL sales teams pilot schema version: {initialize_sales_teams(dsn,schema)}')
        elif args.action == 'initialize-customer-contacts':
            print(f'PostgreSQL customer contacts pilot schema version: {initialize_customer_contacts(dsn,schema)}')
        elif args.action == 'initialize-followups':
            print(f'PostgreSQL follow-ups pilot schema version: {initialize_followups(dsn,schema)}')
        elif args.action == 'initialize-visit-location':
            print(f'PostgreSQL visit location pilot schema version: {initialize_visit_location(dsn,schema)}')
        elif args.action == 'initialize-business-schema':
            print(f'PostgreSQL isolated business schema version: {initialize_business_schema(dsn,schema)}')
        elif args.action == 'initialize-commercial-documents':
            print(f'PostgreSQL isolated commercial schema version: {initialize_commercial_documents(dsn,schema)}')
        elif args.action == 'initialize-server-auth':
            print(f'PostgreSQL isolated server auth schema version: {initialize_server_auth(dsn,schema)}')
        elif args.action == 'initialize-field-location':
            print(f'PostgreSQL field location schema version: {initialize_field_location(dsn,schema)}')
        elif args.action == 'initialize-push-history':
            print(f'PostgreSQL Push history pilot schema version: {initialize_push_history(dsn,schema)}')
        elif args.action == 'initialize-appearance-preferences':
            print(f'PostgreSQL appearance preferences pilot schema version: {initialize_appearance_preferences(dsn,schema)}')
        elif args.action == 'initialize-notification-reads':
            print(f'PostgreSQL notification reads pilot schema version: {initialize_notification_reads(dsn,schema)}')
        elif args.action == 'initialize-quotations':
            print(f'PostgreSQL quotations pilot schema version: {initialize_quotations(dsn,schema)}')
        else:
            with closing(connect(dsn,schema)) as db, read(db):
                print('PostgreSQL', one(db, 'SHOW server_version')['server_version'])
    except (ValueError, RuntimeError):
        parser.exit(1, 'PostgreSQL pilot configuration or migration history is invalid.\n')
    except DatabaseError as error:
        parser.exit(1, f'PostgreSQL pilot operation failed ({error_kind(error)}).\n')


if __name__ == '__main__':
    main()
