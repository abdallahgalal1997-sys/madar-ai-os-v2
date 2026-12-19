"""Opt-in V2 relational migration candidate and read-only schema-55 preflight.

Also supports an isolated synthetic data rehearsal without switching the runtime.
"""
import argparse
import json
import os
import re
from contextlib import closing

from madar import operational_preflight, postgres_migration as legacy, postgres_sales_migration as sales, storage
from madar.migration_readiness import identifier
from madar.postgres_migration import Table

SOURCE_VERSION = 55
TARGET_VERSION = 31
SCHEMA = re.compile(r'madar_pilot_v2_[a-z0-9_]{1,40}\Z')
TABLES = (
    Table('sales_documents', ('company','id','kind','number','customer','actor','created','source_quote','receipt_id'), ('company','id'), integers=('number',), timestamps=('created',), nullable=('source_quote','receipt_id')),
    Table('sales_document_lines', ('company','document','position','order_id','quote_id','list_price','discount_per_unit','sale_unit','pack_size','paid_qty','bonus_qty','allocated_discount','price_tier'), ('company','document','position'), integers=('position','list_price','discount_per_unit','pack_size','paid_qty','bonus_qty','allocated_discount'), nullable=('order_id','quote_id','paid_qty')),
    Table('commercial_products', ('company','product','pack_size','wholesale_price','retail_price','revision'), ('company','product'), integers=('pack_size','wholesale_price','retail_price','revision'), nullable=('wholesale_price','retail_price')),
    Table('commercial_customers', ('company','customer','price_tier'), ('company','customer')),
    Table('commercial_policies', ('company','rep_discount_bps','rep_bonus_bps'), ('company',), integers=('rep_discount_bps','rep_bonus_bps')),
    Table('field_target_defaults', ('company','week','target'), ('company','week'), integers=('target',)),
    Table('field_target_overrides', ('company','rep','week','target'), ('company','rep','week'), integers=('target',), nullable=('target',)),
    Table('field_prospects', ('company','id','rep','name','region','phone','note','status','customer','created','updated'), ('company','id'), timestamps=('created','updated'), nullable=('customer',)),
    Table('field_performance_policies', ('company','scope','week','sales','collections','customers','commission_bps','bonus'), ('company','scope','week'), integers=('sales','collections','customers','commission_bps','bonus'), nullable=('sales','collections','customers','commission_bps','bonus')),
    Table('field_territories', ('company','id','name','rep'), ('company','id'), nullable=('rep',)),
    Table('workspace_releases', ('company','version','config','actor','created'), ('company','version'), integers=('version',), timestamps=('created',), json_columns=('config',)),
    Table('workspace_drafts', ('company','id','base_version','config','actor'), ('company',), integers=('base_version',), json_columns=('config',)),
    Table('access_releases', ('company','version','config','actor','created'), ('company','version'), integers=('version',), timestamps=('created',), json_columns=('config',)),
    Table('access_drafts', ('company','id','base_version','config','actor'), ('company',), integers=('base_version',), json_columns=('config',)),
    Table('financial_wallets', ('company','id','name','kind'), ('company','id')),
    Table('financial_allocations', ('company','id','source','destination','amount','actor','reason','receipt','created'), ('company','id'), integers=('amount',), timestamps=('created',), nullable=('receipt',)),
    Table('quotations', ('company','id','number','customer','product','actor','qty','unit_price','issued_date','valid_until','status','order_id','commercial_total'), ('company','id'), integers=('number','qty','unit_price','commercial_total'), dates=('issued_date','valid_until'), nullable=('valid_until','order_id','commercial_total')),
)
CANDIDATE_TABLES = frozenset(t.name for t in TABLES if t.name != 'quotations') | {'sessions'}
# Replace the legacy quotation mapping in place so its new field is copied
# without changing the established foreign-key order for the older tables.
IMPORT_TABLES = tuple({t.name: t for t in (*sales.PUSH_HISTORY_TABLES, *TABLES)}.values())
TRACKING_TABLES = (
    Table('location_policies', ('company','version','settings'), ('company','version'),
          integers=('version',), json_columns=('settings',)),
    Table('location_devices', ('company','id','rep','credential_hash','revoked_at'), ('company','id'),
          integers=('revoked_at',),
          # An inert, per-device marker replaces the secret. Zero marks a
          # previously active device retired by the archival import.
          source_projection=('company','id','rep',"'archived:' || id",'COALESCE(revoked_at,0)')),
    Table('tracking_sessions', ('company','id','rep','device','policy_version','started_at','expires_at','ended_at'),
          ('company','id'), integers=('policy_version','started_at','expires_at','ended_at'),
          source_projection=('company','id','rep','device','policy_version','started_at','expires_at',
              """COALESCE(ended_at, MAX(started_at, MIN(expires_at, COALESCE(
                  (SELECT MAX(MIN(e.captured_at,tracking_sessions.expires_at-1))+1 FROM location_events e
                   WHERE e.company=tracking_sessions.company AND e.session=tracking_sessions.id),
                  started_at))))""")),
    Table('location_events', ('company','id','session','captured_at','received_at','elapsed_ms','kind',
                              'latitude','longitude','accuracy','mock'), ('company','id'),
          integers=('captured_at','received_at','elapsed_ms','mock'), reals=('latitude','longitude','accuracy'),
          nullable=('elapsed_ms','latitude','longitude','accuracy','mock')),
    Table('customer_tracking_sites', ('company','customer','id','version','label','latitude','longitude',
                                      'active','actor','changed_at','reason'), ('company','customer','id','version'),
          integers=('version','active','changed_at'), reals=('latitude','longitude')),
)
EXCLUDED_SOURCE = ('sessions', *legacy.FIELD_LOCATION_TABLES)


def require_schema(schema):
    if not isinstance(schema, str) or not SCHEMA.fullmatch(schema):
        raise ValueError('Use a dedicated madar_pilot_v2_* test schema.')


def source_catalog(db):
    result = {}
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
        columns = list(db.execute(f'PRAGMA table_info({identifier(name)})'))
        result[name] = {
            'columns': {c[1]: {'type': c[2].upper(), 'required': bool(c[3] or c[5])} for c in columns},
            'primary_key': [c[1] for c in sorted((c for c in columns if c[5]), key=lambda c: c[5])],
        }
    return result


def preflight(source):
    # The legacy 47/48 pilot remains untouched; this is a separate, read-only check.
    with legacy.open_snapshot(source, TABLES, supported_versions=(SOURCE_VERSION,)) as db:
        catalog = source_catalog(db)
        checked = legacy.manifest(db, tables=TABLES)['tables']
        return {'source_schema': SOURCE_VERSION, 'source_table_count': len(catalog),
                'validated_tables': checked, 'sessions_excluded': True,
                'operational_postgres_supported': False, 'import_performed': False}


def import_synthetic(source, dsn, schema, *, include_tracking=False):
    """Import a synthetic schema-55 snapshot into an isolated 031 candidate."""
    require_schema(schema)
    from madar import postgres_storage as pg

    tables = (*IMPORT_TABLES, *TRACKING_TABLES) if include_tracking else IMPORT_TABLES
    excluded_target = ('sessions', 'tenant_bindings') if include_tracking else (*EXCLUDED_SOURCE, 'tenant_bindings')

    def verify_target(db):
        db.execute('LOCK TABLE ' + ','.join(excluded_target) + ' IN SHARE ROW EXCLUSIVE MODE')
        if any(pg.one(db, f'SELECT 1 FROM {table} LIMIT 1') for table in excluded_target):
            raise ValueError('The rehearsal target contains sessions, tracking data or tenant bindings.')
        if include_tracking:
            protected = pg.one(db, """
                SELECT count(*) AS n FROM pg_catalog.pg_class c
                JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
                WHERE n.nspname=%s AND c.relname=ANY(%s::text[]) AND c.relkind='r'
                  AND c.relrowsecurity
                  AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_policy p WHERE p.polrelid=c.oid)
                  AND NOT EXISTS (SELECT 1 FROM pg_catalog.aclexplode(c.relacl) a WHERE a.grantee<>c.relowner)
            """, schema, list(legacy.FIELD_LOCATION_TABLES))
            if protected['n'] != len(TRACKING_TABLES):
                raise ValueError('Tracking archive tables must use default-deny isolation without grants.')

    with legacy.open_snapshot(source, tables, supported_versions=(SOURCE_VERSION,)) as db:
        if set(source_catalog(db)) != {t.name for t in IMPORT_TABLES}.union(EXCLUDED_SOURCE):
            raise ValueError('Unexpected tables in the schema-55 rehearsal source.')
        if not include_tracking:
            legacy.require_no_unmapped_location(db)
        reconciliation = operational_preflight.snapshot_report(db)
        if reconciliation['status'] != 'consistent':
            raise ValueError('The source finance and inventory reconciliation requires review.')
        try:
            report = legacy.import_tables(db, dsn, schema, tables=tables,
                                          target_version=TARGET_VERSION, verify=verify_target,
                                          copy_tables=('sales_documents',), allow_field_location=include_tracking)
        except pg.DatabaseError as error:
            raise ValueError(f'Candidate import failed ({pg.error_kind(error)}).') from None
    return {**report, 'sessions_excluded': True, 'tracking_archived': include_tracking,
            'operational_postgres_supported': False,
            'source_reconciliation': {'status': reconciliation['status'],
                                      'companies': len(reconciliation['companies'])}}


def initialize(dsn, schema):
    require_schema(schema)
    from madar import postgres_storage as pg
    try:
        return pg.migrate(dsn, schema, (*pg.PUSH_HISTORY_MIGRATIONS,
                          '030_field_location.sql', '031_v2_relational_candidate.sql'))
    except pg.DatabaseError as error:
        raise ValueError(f'Candidate migration failed ({pg.error_kind(error)}).') from None


def catalog_diff(source, target):
    """Compare names, required columns, PKs and storage types; never a parity certificate."""
    missing = sorted(source.keys() - target.keys())
    extra = sorted(target.keys() - source.keys())
    differences = {}
    for name in sorted(source.keys() & target.keys()):
        a, b = source[name], target[name]
        ac, bc = a['columns'], b['columns']
        changes = {'missing_columns': sorted(ac.keys() - bc.keys()),
                   'extra_columns': sorted(bc.keys() - ac.keys()),
                   'primary_key_differs': a['primary_key'] != b['primary_key'],
                   'nullability_differences': [], 'type_conversions': []}
        for column in sorted(ac.keys() & bc.keys()):
            if ac[column]['required'] != bc[column]['required']:
                changes['nullability_differences'].append(column)
            x, y = ac[column]['type'], bc[column]['type']
            if x.lower() != y.lower():
                changes['type_conversions'].append({'column': column, 'sqlite': x, 'postgres': y})
        if any(changes.values()):
            differences[name] = changes
    return {'missing_tables': missing, 'extra_tables': extra, 'table_differences': differences,
            'operational_postgres_supported': False}


def postgres_catalog(db, schema):
    # Schema-filtered catalog only: no business records or credentials are read.
    result = {}
    for r in db.execute('''SELECT c.table_name,c.column_name,c.data_type,c.is_nullable
        FROM information_schema.columns c JOIN information_schema.tables t
        ON t.table_schema=c.table_schema AND t.table_name=c.table_name
        WHERE c.table_schema=%s AND t.table_type='BASE TABLE'
        ORDER BY c.table_name,c.ordinal_position''', (schema,)):
        result.setdefault(r['table_name'], {'columns': {}, 'primary_key': []})['columns'][r['column_name']] = {
            'type': r['data_type'], 'required': r['is_nullable'] == 'NO'}
    for r in db.execute('''SELECT k.table_name,k.column_name FROM information_schema.table_constraints t
        JOIN information_schema.key_column_usage k ON t.constraint_catalog=k.constraint_catalog
        AND t.constraint_schema=k.constraint_schema AND t.constraint_name=k.constraint_name
        AND t.table_schema=k.table_schema AND t.table_name=k.table_name
        WHERE t.table_schema=%s AND t.constraint_type='PRIMARY KEY'
        ORDER BY k.table_name,k.ordinal_position''', (schema,)):
        if r['table_name'] in result:
            result[r['table_name']]['primary_key'].append(r['column_name'])
    return result


def compare(source, dsn, schema):
    require_schema(schema)
    from madar import postgres_storage as pg
    with legacy.open_snapshot(source, TABLES, supported_versions=(SOURCE_VERSION,)) as sqlite:
        a = source_catalog(sqlite)
    try:
        with closing(pg.connect(dsn, schema)) as db, pg.read(db):
            versions = [r['version'] for r in pg.rows(db, 'SELECT version FROM storage_migrations ORDER BY version')]
            if versions != list(range(1, TARGET_VERSION + 1)):
                raise ValueError('Expected the dedicated PostgreSQL candidate schema 31.')
            b = postgres_catalog(db, schema)
            return {'source_schema': SOURCE_VERSION, 'target_schema': TARGET_VERSION,
                    'source_table_count': len(a), 'target_table_count': len(b), **catalog_diff(a, b)}
    except pg.DatabaseError as error:
        raise ValueError(f'Candidate catalog read failed ({pg.error_kind(error)}).') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('initialize')
    sub.add_parser('preflight').add_argument('source')
    sub.add_parser('compare').add_argument('source')
    rehearsal = sub.add_parser('import-synthetic')
    rehearsal.add_argument('source')
    rehearsal.add_argument('--synthetic', action='store_true',
                           help='Confirm this snapshot contains synthetic data only.')
    rehearsal.add_argument('--include-tracking', action='store_true',
                           help='Archive synthetic tracking history and retire its device credentials.')
    args = parser.parse_args()
    if args.action == 'import-synthetic' and not args.synthetic:
        rehearsal.error('--synthetic is required for a disposable rehearsal')
    dsn, schema = os.getenv('MADAR_POSTGRES_DSN'), os.getenv('MADAR_POSTGRES_SCHEMA')
    try:
        if args.action == 'initialize':
            result = {'target_schema': initialize(dsn, schema), 'operational_postgres_supported': False}
        elif args.action == 'preflight':
            result = preflight(args.source)
        elif args.action == 'import-synthetic':
            result = import_synthetic(args.source, dsn, schema, include_tracking=args.include_tracking)
        else:
            result = compare(args.source, dsn, schema)
    except (ImportError, OSError, ValueError, RuntimeError, storage.DatabaseError):
        parser.exit(1, 'V2 candidate operation failed; verify isolated configuration, schema and source.\n')
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == '__main__':
    main()
