"""Schema-57 to PostgreSQL-035 synthetic cutover rehearsal.

Read-only preflight covers every SQLite table, with explicit credential policy.
Never runs against production. This is data mapping, not runtime acceptance.
"""
from dataclasses import replace
from pathlib import Path
import argparse
import json
import os
import re
from graphlib import TopologicalSorter, CycleError

from madar import core, postgres_migration as migration, postgres_quotations, postgres_sales_migration as sales, storage

T = migration.Table
# Preserve the legacy mappings and their rowid/credential transformations.
LEGACY = tuple(replace(t, columns=(*t.columns, 'commercial_total'),
                       integers=(*t.integers, 'commercial_total'), nullable=(*t.nullable, 'commercial_total'))
               if t.name == 'quotations' else t for t in sales.tables_for_version(29))
EXTRA = (
    T('location_policies', ('company','version','settings'), ('company','version'), integers=('version',)),
    T('location_devices', ('company','id','rep','credential_hash','revoked_at'), ('company','id'),
      integers=('revoked_at',),
      source_projection=('company','id','rep',"'archived:' || id",'COALESCE(revoked_at,0)')),
    T('tracking_sessions', ('company','id','rep','device','policy_version','started_at','expires_at','ended_at'),
      ('company','id'), integers=('policy_version','started_at','expires_at','ended_at'),
      source_projection=('company','id','rep','device','policy_version','started_at','expires_at',
                         """COALESCE(ended_at, MAX(started_at, MIN(expires_at, COALESCE(
                             (SELECT MAX(MIN(e.captured_at,tracking_sessions.expires_at-1))+1
                              FROM location_events e
                              WHERE e.company=tracking_sessions.company AND e.session=tracking_sessions.id),
                             started_at))))""")),
    T('location_events', ('company','id','session','captured_at','received_at','elapsed_ms','kind','latitude','longitude','accuracy','mock'), ('company','id'), integers=('captured_at','received_at','elapsed_ms','mock'), reals=('latitude','longitude','accuracy'), nullable=('elapsed_ms','latitude','longitude','accuracy','mock')),
    T('customer_tracking_sites', ('company','customer','id','version','label','latitude','longitude','active','actor','changed_at','reason'), ('company','customer','id','version'), integers=('version','active','changed_at'), reals=('latitude','longitude')),
    T('commercial_products', ('company','product','pack_size','wholesale_price','retail_price','revision'), ('company','product'), integers=('pack_size','wholesale_price','retail_price','revision'), nullable=('wholesale_price','retail_price')),
    T('commercial_customers', ('company','customer','price_tier'), ('company','customer')),
    T('commercial_policies', ('company','rep_discount_bps','rep_bonus_bps'), ('company',), integers=('rep_discount_bps','rep_bonus_bps')),
    T('sales_documents', ('company','id','kind','number','customer','actor','created','source_quote','receipt_id'), ('company','id'), integers=('number',), timestamps=('created',), nullable=('source_quote','receipt_id')),
    T('sales_document_lines', ('company','document','position','order_id','quote_id','list_price','discount_per_unit','sale_unit','pack_size','paid_qty','bonus_qty','allocated_discount','price_tier'), ('company','document','position'), integers=('position','list_price','discount_per_unit','pack_size','paid_qty','bonus_qty','allocated_discount'), nullable=('order_id','quote_id','paid_qty')),
    T('field_target_defaults', ('company','week','target'), ('company','week'), integers=('target',)),
    T('field_target_overrides', ('company','rep','week','target'), ('company','rep','week'), integers=('target',), nullable=('target',)),
    T('field_prospects', ('company','id','rep','name','region','phone','note','status','customer','created','updated','phase','next_followup','followup_note','loss_reason','latitude','longitude','accuracy','location_at','proposal'), ('company','id'), integers=('location_at',), timestamps=('created','updated'), reals=('latitude','longitude','accuracy'), nullable=('customer','phase','next_followup','latitude','longitude','accuracy','location_at')),
    T('field_performance_policies', ('company','scope','week','sales','collections','customers','commission_bps','bonus'), ('company','scope','week'), integers=('sales','collections','customers','commission_bps','bonus'), nullable=('sales','collections','customers','commission_bps','bonus')),
    T('field_territories', ('company','id','name','rep'), ('company','id'), nullable=('rep',)),
    *tuple(T(f'{prefix}_releases', ('company','version','config','actor','created'), ('company','version'), integers=('version',), timestamps=('created',)) for prefix in ('workspace','access')),
    *tuple(T(f'{prefix}_drafts', ('company','id','base_version','config','actor'), ('company',), integers=('base_version',)) for prefix in ('workspace','access')),
    T('financial_wallets', ('company','id','name','kind'), ('company','id')),
    T('financial_allocations', ('company','id','source','destination','amount','actor','reason','receipt','created'), ('company','id'), integers=('amount',), timestamps=('created',), nullable=('receipt',)),
    T('automation_rules', ('company','id','event','assigned_only','due_days','reason','note','enabled','cursor','actor','created'), ('company','id'), integers=('assigned_only','due_days','enabled','cursor'), timestamps=('created',)),
    T('automation_runs', ('company','rule','event_id','result','detail','followup','created'), ('company','rule','event_id'), integers=('event_id',), timestamps=('created',), nullable=('followup',)),
)
TABLES = (*LEGACY, *EXTRA)
EXCLUDED = {'sessions': ('token_hash','user_id','expires')}
TARGET_VERSION = 35
SOURCE_VERSION = 57


def check_coverage(db):
    actual = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    mapped = {t.name for t in TABLES}
    if len(mapped) != len(TABLES) or mapped & EXCLUDED.keys() or actual != mapped | EXCLUDED.keys():
        raise ValueError('Current snapshot has missing, duplicate or unexpected table mappings.')
    for table, columns in EXCLUDED.items():
        if tuple(r[1] for r in db.execute(f'PRAGMA table_info({table})')) != columns:
            raise ValueError('Unexpected session schema; credential policy must be reviewed.')


def report_open(db):
    check_coverage(db)
    postgres_quotations.validate(db, commercial_totals=True)
    result = migration.manifest(db, tables=TABLES)
    # Only metadata and fingerprints are reported, never source row payloads.
    return {'status':'mapped_not_imported','production_approved':False,
            'source_schema':storage.schema_version(db),'target_schema':TARGET_VERSION,
            'mapped_tables':len(TABLES),'source_tables':len(TABLES)+len(EXCLUDED),
            'fresh_login_required':True,'excluded_sessions':db.execute('SELECT count(*) FROM sessions').fetchone()[0],
            'credential_columns_omitted':{t.name:[c for c in t.source_columns if c not in t.sqlite_columns]
                                          for t in TABLES if t.source_columns},
            'location_device_credentials':'archived markers only; re-register devices and open new tracking sessions',
            'location_tracking_sessions':'existing end times preserved; open sessions closed from their last retained event',
            **result}


def preflight(source):
    with migration.open_snapshot(source,TABLES,supported_versions=(SOURCE_VERSION,)) as db:
        return report_open(db)


def ordered_documents(rows):
    """Self-referencing documents must be inserted parent-first, not by UUID."""
    pending = {(r[0],r[1]):r for r in rows}
    graph = {}
    for key, row in pending.items():
        parent = (row[0],row[7]) if row[7] is not None else None
        if parent is not None and parent not in pending:
            raise ValueError('Sales document source reference is missing.')
        graph[key] = () if parent is None else (parent,)
    try:
        order = list(TopologicalSorter(graph).static_order())
    except CycleError:
        raise ValueError('Sales document source references are cyclic.') from None
    for key in order:
        yield pending[key]


def rehearse(source, dsn, schema, *, synthetic=False):
    # Existing importer is used, with explicit permission for mapped location rows.
    # Refuse production configuration and arbitrary/non-test schema names.
    if (not synthetic or os.environ.get('MADAR_ENV') != 'test' or
            os.environ.get('MADAR_DISPOSABLE_TEST_CLUSTERS') != 'yes' or
            not dsn or dsn != os.environ.get('MADAR_TEST_POSTGRES_DSN') or
            not isinstance(schema,str) or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}',schema)):
        raise ValueError('Synthetic disposable PostgreSQL rehearsal required.')
    from tools.run_staging_acceptance import preflight as staging_preflight
    staging_preflight()
    from madar import postgres_storage as pg
    with migration.open_snapshot(source,TABLES,supported_versions=(SOURCE_VERSION,)) as db:
        plan = report_open(db)
        def verify(target):
            if pg.one(target,'SELECT count(*) AS n FROM sessions')['n']:
                raise ValueError('Target sessions must be empty.')
            postgres_quotations.validate(target, postgres=True, commercial_totals=True)
            return {'mapped_fingerprints_equal':True,'sessions_empty':True}
        result = migration.import_tables(db,dsn,schema,tables=TABLES,target_version=TARGET_VERSION,
                                         verify=verify,allow_mapped_location=True,
                                         row_order={'sales_documents':ordered_documents})
        return {'status':result['status'],'production_approved':False,'preflight':plan,'import':result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    args=parser.parse_args()
    print(json.dumps(preflight(args.source),indent=2,ensure_ascii=False))

if __name__=='__main__':
    main()
