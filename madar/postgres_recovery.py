"""Logical backup and recovery for the isolated PostgreSQL sales pilot (003 through 018)."""

import argparse
import json
import os
import subprocess
from contextlib import closing, contextmanager
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory

from psycopg import sql

from madar import postgres_migration as migration
from madar import postgres_sales_migration as sales
from madar import postgres_storage as postgres
from madar import postgres_tenant as tenant


ARCHIVE = 'sales.dump'
MANIFEST = 'manifest.json'
SYSTEM_TABLES = ('storage_migrations', 'tenant_bindings')
VIEWS = ('sales_account_entries', 'sales_stock_check')
SCOPED = {'audit', *tenant.READ_TABLES} - {*VIEWS, 'operating_accounts'}


def _sha256(path):
    with path.open('rb') as contents:
        return file_digest(contents, 'sha256').hexdigest()


def _native(db, program, *args):
    # Effective live-connection parameters pin the subprocess to the same server.
    # DSN secrets go through a private libpq service file, never through argv.
    with TemporaryDirectory(prefix='madar-pg-service-') as directory:
        parameters = db.info.get_parameters()
        parameters.update(host=db.info.host, hostaddr=db.info.hostaddr, port=str(db.info.port))
        if db.info.password:
            parameters['password'] = db.info.password
        if any('\r' in value or '\n' in value or value != value.strip() for value in parameters.values()):
            raise ValueError('The pilot recovery connection requires single-line libpq settings.')
        service = Path(directory) / 'pg_service.conf'
        service.touch(mode=0o600, exist_ok=False)
        service.write_text('[madar_recovery]\n' + ''.join(f'{key}={value}\n' for key, value in parameters.items()),
                           encoding='utf-8')
        env = {key: value for key, value in os.environ.items() if not key.startswith('PG')}
        # libpq omits the password from get_parameters; the current connection provides it above.
        env['PGSERVICEFILE'] = str(service)
        try:
            subprocess.run([program, '--no-password', '--dbname=service=madar_recovery', *args],
                           env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, check=True, timeout=300)
        except FileNotFoundError:
            raise RuntimeError(f'{program} is required for pilot recovery.') from None
        except subprocess.TimeoutExpired:
            raise RuntimeError(f'{program} timed out. Inspect the isolated destination before retrying.') from None
        except subprocess.CalledProcessError as error:
            raise RuntimeError(f'{program} failed (exit {error.returncode}).') from None


def _cluster(db):
    return postgres.one(db, 'SELECT system_identifier::text AS id FROM pg_catalog.pg_control_system()')['id']



def restore_unbound_staging_snapshot(source_dsn, target_dsn, schema, archive):
    """Restore a C14+ disposable archive without historical login-role policies.

    Preserve generic RLS policies. Only omit role-specific policies whose roles
    are explicitly bound in the source tenant registry; unknown roles fail closed.
    Callers must use a schema dump excluding sessions and tenant_bindings data,
    and verify restored digests before binding fresh staff credentials.
    """
    from madar import postgres_transactions as tx
    tx._test_scope(source_dsn,schema)
    if (os.environ.get('MADAR_DISPOSABLE_TEST_CLUSTERS')!='yes' or
            target_dsn!=os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') or not target_dsn or
            not schema.startswith('madar_pilot_c14_')):
        raise RuntimeError('Independent disposable restore cluster required.')
    with closing(postgres.connect(source_dsn,schema)) as source, closing(postgres.connect(target_dsn,schema)) as target:
        if _cluster(source)==_cluster(target) or postgres.one(target,'SELECT to_regnamespace(%s) AS present',schema)['present'] is not None:
            raise RuntimeError('Restore destination must be independent and empty.')
        policies=postgres.rows(source, """SELECT 'pg_policy'::regclass::oid AS classid,p.oid,
            NOT EXISTS(SELECT 1 FROM unnest(p.polroles) AS role_id
              WHERE role_id=0 OR NOT EXISTS(SELECT 1 FROM tenant_bindings b WHERE b.principal=role_id)) AS bound
            FROM pg_policy p JOIN pg_class c ON c.oid=p.polrelid JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND p.polroles<>ARRAY[0::oid]""",schema)
        if any(not p['bound'] for p in policies):
            raise RuntimeError('Unrecognized role-specific policy; restore requires review.')
        omit={(str(p['classid']),str(p['oid'])) for p in policies}
        toc=subprocess.check_output(['pg_restore','--list',str(archive)],text=True,timeout=300)
        kept=[];removed=set()
        for line in toc.splitlines():
            fields=line.split(';',1)[-1].split()
            identity=tuple(fields[:2])
            if len(fields)>5 and fields[2:5]==['TABLE','DATA',schema] and fields[5] in ('sessions','tenant_bindings','native_push_tokens','public_mutation_intents'):
                raise RuntimeError('Archive contains historical session or binding data.')
            if len(fields)>2 and fields[2]=='POLICY' and identity in omit:
                removed.add(identity)
            else:
                kept.append(line)
        if removed!=omit:
            raise RuntimeError('Restore archive policy inventory differs from source.')
        with TemporaryDirectory(prefix='madar-unbound-restore-') as directory:
            filtered=Path(directory)/'restore.list'
            filtered.write_text('\n'.join(kept)+'\n',encoding='utf-8')
            _native(target,'pg_restore','--exit-on-error','--single-transaction','--no-owner','--no-privileges',
                    '--use-list='+str(filtered),str(archive))
        # pg_restore --no-privileges omits REVOKE EXECUTE FROM PUBLIC too.
        # PostgreSQL grants function execution to PUBLIC by default. Keep the
        # destination private and revoke before fresh role bindings are allowed.
        with postgres.write(target):
            namespace=sql.Identifier(schema)
            target.execute(sql.SQL('REVOKE ALL ON SCHEMA {} FROM PUBLIC').format(namespace))
            target.execute(sql.SQL('REVOKE ALL ON ALL TABLES IN SCHEMA {} FROM PUBLIC').format(namespace))
            target.execute(sql.SQL('REVOKE ALL ON ALL SEQUENCES IN SCHEMA {} FROM PUBLIC').format(namespace))
            target.execute(sql.SQL('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA {} FROM PUBLIC').format(namespace))
            if postgres.one(target,"""SELECT EXISTS (
                SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                CROSS JOIN LATERAL aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a
                WHERE n.nspname=%s AND p.prosecdef AND a.grantee=0 AND a.privilege_type='EXECUTE'
            ) AS exposed""",schema)['exposed']:
                raise RuntimeError('Restored privileged routines must not be public.')
        # Do not return a restored schema as ready until historical session and
        # binding data have been confirmed absent.
        excluded=('sessions','tenant_bindings')+ (('native_push_tokens',) if postgres.native_push_available(target) else ())
        if postgres.public_intents_available(target):excluded+=('public_mutation_intents',)
        for table in excluded:
            if target.execute(sql.SQL('SELECT EXISTS(SELECT 1 FROM {}) AS present').format(sql.Identifier(table))).fetchone()['present']:
                raise RuntimeError('Restored historical credentials must not be activated.')
        return len(removed)


def _relations(db, schema):
    return postgres.rows(db, """
        SELECT c.relname AS name, c.relkind::text AS kind, c.relrowsecurity AS rls,
               c.reloptions AS options
        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
        WHERE n.nspname=%s AND c.relkind NOT IN ('i','I') ORDER BY c.relname COLLATE "C"
    """, schema)


def _state(db, schema):
    version = postgres.sales_rls_version(db)
    include_returns = version >= 4
    include_refunds = version >= 5
    tables = sales.tables_for_version(version)
    views = (*VIEWS, 'sales_return_check') if include_returns else VIEWS
    scoped = SCOPED | {'sales_returns'} if include_returns else SCOPED
    if include_refunds:
        views = (*views, 'sales_refund_check')
        scoped |= {'customer_refunds'}
    if version >= 6:
        views = (*views, 'sales_custody_check')
        scoped |= {'cash_handovers'}
    if version >= 7:
        scoped |= {'expenses','expense_categories'}
    if version >= 8:
        views = (*views, 'sales_purchase_receipt_check', 'sales_supplier_invoice_check')
        scoped |= {'suppliers','supplier_receipts','supplier_invoices','supplier_invoice_receipts'}
    if version >= 9:
        views = (*views, 'sales_supplier_payment_check')
        scoped |= {'supplier_payments'}
    if version >= 10:
        views = (*views, 'sales_supplier_return_check')
        scoped |= {'supplier_returns','unbilled_supplier_returns'}
    if version >= 11:
        views = (*views, 'sales_supplier_cash_check', 'sales_supplier_refund_check')
        scoped |= {'supplier_refunds'}
    if version >= 12:
        views = (*views, 'sales_purchase_order_check', 'sales_purchase_document_check')
        scoped |= {'purchase_orders','purchase_order_receipts','purchase_documents','purchase_document_lines'}
    if version >= 13:
        views = (*views, 'sales_inventory_count_check')
        scoped |= {'inventory_counts','inventory_count_reviews'}
    if version >= 14:
        views = (*views, 'sales_cash_count_check')
        scoped |= {'cash_counts','cash_count_reviews','posting_period_locks'}
        guards = postgres.rows(db, """
            SELECT t.tgname AS name,t.tgenabled::text AS enabled,c.relname AS relation,p.proname AS function
            FROM pg_catalog.pg_trigger t JOIN pg_catalog.pg_class c ON c.oid=t.tgrelid
            JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace
            JOIN pg_catalog.pg_proc p ON p.oid=t.tgfoid
            WHERE n.nspname=%s AND t.tgname IN ('posting_period_journal_guard','posting_period_change_guard')
        """,schema)
        if {(g['name'],g['enabled'],g['relation'],g['function']) for g in guards} != {
                ('posting_period_journal_guard','O','journal','guard_posting_period'),
                ('posting_period_change_guard','O','posting_period_locks','guard_posting_period')}:
            raise ValueError('Recovery requires the 014 posting-period guards.')
    if version >= 15:
        views = (*views,'sales_stock_custody_check','sales_main_stock_check')
        scoped |= {'stock_custody','stock_transfer_settings','stock_transfers'}
    if version >= 16:
        views = (*views,'sales_dispatch_progress','sales_stock_transit_check')
        scoped |= {'stock_dispatches','stock_dispatch_movements','stock_dispatch_incidents','stock_dispatch_overdue_alerts'}
    if version >= 18:
        views = (*views,'sales_ledger_journal')
        scoped |= {'company_account_names'}
    if version >= 19:
        views = (*views,'sales_product_catalog')
        scoped |= {'product_categories','product_settings'}
    if version >= 20:
        scoped |= {'company_branding'}
    if version >= 21:
        views = (*views,'sales_order_workflow_check')
        scoped |= {'workflow_drafts'}
    if version >= 22:
        views = (*views,'sales_item_movements')
        scoped |= {'sales_teams','sales_team_members','order_sales_teams'}
    if version >= 23:
        scoped |= {'customer_contacts'}
    if version >= 24:
        views = (*views,'sales_missed_followup_candidates')
        scoped |= {'weekly_plans','plan_items','visits','followup_policies','customer_followups'}
    if version >= 25:
        scoped |= {'visit_location_policies','customer_visit_sites','visit_location_checks'}
    if version >= 26:
        scoped |= {'quotations'}
    if version >= 27:
        scoped |= {'notification_reads'}
    owner_only = {'appearance_preferences'} if version >= 28 else set()
    if version >= 29:
        owner_only |= {'web_push_subscriptions','web_push_deliveries','web_push_tests','web_push_worker'}
    relations = _relations(db, schema)
    expected = {table.name: 'r' for table in tables}
    expected.update({name: 'r' for name in SYSTEM_TABLES})
    expected.update({name: 'v' for name in views})
    expected['audit_id_seq'] = 'S'
    if {r['name']: r['kind'] for r in relations} != expected:
        raise ValueError('The database schema contains missing or unsupported pilot relations.')
    if ({r['name'] for r in relations if r['rls']} != scoped | owner_only
            or any('security_invoker=true' not in (r['options'] or [])
                   for r in relations if r['name'] in views)):
        raise ValueError(f'Recovery requires the {version:03d} row security and view settings.')
    policies = postgres.rows(db, """
        SELECT tablename,policyname FROM pg_catalog.pg_policies WHERE schemaname=%s
    """, schema)
    expected_policies = {(name, 'tenant_scope') for name in scoped - {'tenant_bindings'}}
    expected_policies.add(('tenant_bindings', 'own_binding'))
    if {(row['tablename'], row['policyname']) for row in policies} != expected_policies:
        raise ValueError(f'Recovery requires the {version:03d} row policies.')
    data = migration.manifest(db, postgres=True, tables=tables)
    sequence = postgres.one(db, 'SELECT last_value,is_called FROM audit_id_seq')
    next_audit = sequence['last_value'] + int(sequence['is_called'])
    if not data['max_audit_id'] < next_audit <= migration.MAX_BIGINT:
        raise ValueError('The audit identity is invalid for the captured records.')
    return {**data, 'sequence': sequence, 'companies': sales.target_metrics(db, include_returns=include_returns,
                                                                          include_refunds=include_refunds, include_custody=version >= 6,
                                                                          include_expenses=version >= 7, include_purchases=version >= 8, include_supplier_payments=version >= 9,
                                                                          include_supplier_returns=version >= 10, include_supplier_refunds=version >= 11,
                                                                          include_purchase_orders=version >= 12,
                                                                          include_inventory_counts=version >= 13,
                                                                          include_cash_periods=version >= 14,
                                                                          include_stock_custody=version >= 15,
                                                                          include_stock_dispatch=version >= 16,
                                                                          include_custody_sales=version >= 17,
                                                                          include_finance_reports=version >= 18,
                                                                          include_product_catalog=version >= 19,
                                                                          include_company_branding=version >= 20,
                                                                          include_workflow=version >= 21,
                                                                          include_sales_teams=version >= 22,
                                                                          include_customer_contacts=version >= 23,
                                                                          include_followups=version >= 24,
                                                                          include_visit_location=version >= 25,
                                                                          include_quotations=version >= 26,
                                                                          include_notification_reads=version >= 27,
                                                                          include_appearance_preferences=version >= 28,
                                                                          include_push_history=version >= 29),
            'relations': relations}


def _load(directory):
    path = Path(directory)
    record = json.loads((path / MANIFEST).read_text(encoding='utf-8'))
    archive = path / ARCHIVE
    if (not isinstance(record, dict) or record.get('format') != 1 or record.get('schema_version') not in (3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29)
            or not isinstance(record.get('state'), dict) or not isinstance(record.get('source_cluster'), str)
            or not isinstance(record.get('schema'), str)):
        raise ValueError('Unsupported recovery manifest.')
    if _sha256(archive) != record.get('archive_sha256'):
        raise ValueError('The archive checksum differs from the manifest.')
    return record, archive


def _verify(db, record):
    state = None
    if postgres.sales_rls_version(db) == record['schema_version']:
        state = _state(db, record['schema'])
    if state != record['state']:
        raise ValueError('Restored data or schema differs from the capture. Keep the destination isolated.')
    return state


def _lock_recovery(db, schema):
    locked = postgres.one(db, "SELECT pg_catalog.pg_try_advisory_lock(pg_catalog.hashtextextended(%s,0)) AS ok",
                          'madar recovery:' + schema)
    if not locked['ok']:
        raise ValueError('A recovery operation is in progress for this schema.')


def _lock_data(db, mode, version):
    tables = sales.tables_for_version(version)
    names = (*(table.name for table in tables), *SYSTEM_TABLES)
    db.execute(sql.SQL('LOCK TABLE {} IN ' + mode + ' MODE').format(
        sql.SQL(', ').join(sql.Identifier(name) for name in names)))


def _require_isolated(db, record, schema):
    if record['schema'] != schema:
        raise ValueError('The destination schema name must match the captured schema.')
    if _cluster(db) == record['source_cluster']:
        raise ValueError('Use a separate PostgreSQL cluster for the recovery destination.')
    if postgres.one(db, """
        SELECT 1 FROM pg_catalog.pg_auth_members m JOIN pg_catalog.pg_roles r ON r.oid=m.roleid
        WHERE r.rolname IN (CURRENT_USER,'pg_read_all_data','pg_write_all_data')
    """):
        raise ValueError('The recovery owner and global data roles must have no members in the destination.')


def _unpublished(db, schema):
    if postgres.one(db, """
        SELECT EXISTS (
            SELECT 1 FROM pg_catalog.pg_namespace n
            CROSS JOIN LATERAL pg_catalog.aclexplode(
                COALESCE(n.nspacl, pg_catalog.acldefault('n',n.nspowner))) acl
            WHERE n.nspname=%s AND acl.grantee<>n.nspowner
        ) AS shared
    """, schema)['shared'] or postgres.one(db, 'SELECT 1 FROM tenant_bindings LIMIT 1'):
        raise ValueError('The restored schema is already shared or has bindings. Keep it isolated.')


@contextmanager
def isolated_write(dsn, schema, directory, *, version):
    record, _ = _load(directory)
    with closing(postgres.connect(dsn,schema)) as db:
        _require_isolated(db,record,schema)
        with postgres.write(db):
            db.execute("SET LOCAL lock_timeout = '5s'")
            postgres.lock_schema_migrations(db,schema)
            _unpublished(db,schema)
            if record['schema_version'] != version or postgres.sales_rls_version(db) != version:
                raise ValueError(f'This write rehearsal requires a restored schema {version:03d}.')
            yield db


def backup(dsn, schema, directory):
    path = Path(directory).resolve()
    path.mkdir(mode=0o700)
    archive = path / ARCHIVE
    try:
        with closing(postgres.connect(dsn, schema)) as db, postgres.read(db):
            db.execute("SET LOCAL lock_timeout = '5s'")
            version = postgres.sales_rls_version(db)
            _lock_data(db, 'ACCESS SHARE', version)
            before = _state(db, schema)
            snapshot = postgres.one(db, 'SELECT pg_catalog.pg_export_snapshot() AS id')['id']
            _native(db, 'pg_dump', '--format=custom', '--no-owner', '--no-privileges',
                    '--strict-names', f'--schema={schema}', f'--snapshot={snapshot}',
                    '--lock-wait-timeout=5000', f'--exclude-table-data={schema}.tenant_bindings',
                    f'--file={archive}')
            if postgres.one(db, 'SELECT last_value,is_called FROM audit_id_seq') != before['sequence']:
                raise ValueError('The audit identity advanced during backup. Pause pilot writes and retry.')
            record = {'format': 1, 'schema_version': version, 'schema': schema, 'source_cluster': _cluster(db),
                      'archive_sha256': _sha256(archive), 'state': before}
        with (path / MANIFEST).open('x', encoding='utf-8') as output:
            json.dump(record, output, ensure_ascii=False, indent=2, sort_keys=True)
            output.write('\n')
            output.flush()
            os.fsync(output.fileno())
        return {'status': 'backed_up', 'archive_sha256': record['archive_sha256']}
    except BaseException:
        (path / MANIFEST).unlink(missing_ok=True)
        archive.unlink(missing_ok=True)
        path.rmdir()
        raise


def restore(dsn, schema, directory):
    record, archive = _load(directory)
    with closing(postgres.connect(dsn, schema)) as db:
        _require_isolated(db, record, schema)
        _lock_recovery(db, schema)
        if postgres.one(db, 'SELECT 1 FROM pg_catalog.pg_namespace WHERE nspname=%s', schema):
            with postgres.read(db):
                _unpublished(db, schema)
                _verify(db, record)
            return {'status': 'already_restored', 'archive_sha256': record['archive_sha256']}
        if postgres.one(db, """
            SELECT 1 FROM pg_catalog.pg_default_acl
            WHERE defaclnamespace=0
              AND defaclrole=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=CURRENT_USER)
        """):
            raise ValueError('Use a clean recovery owner with standard default privileges.')
        _native(db, 'pg_restore', '--single-transaction', '--exit-on-error', '--no-owner',
                '--no-privileges', str(archive))
        with postgres.read(db):
            _unpublished(db, schema)
            _verify(db, record)
        return {'status': 'restored', 'archive_sha256': record['archive_sha256']}


def verify(dsn, schema, directory):
    record, _ = _load(directory)
    with closing(postgres.connect(dsn, schema)) as db:
        _require_isolated(db, record, schema)
        _lock_recovery(db, schema)
        with postgres.read(db):
            db.execute("SET LOCAL lock_timeout = '5s'")
            _lock_data(db, 'ACCESS SHARE', record['schema_version'])
            state = _verify(db, record)
    return {'status':'verified','schema_version':record['schema_version'],
            'archive_sha256':record['archive_sha256'],'companies':len(state['companies']),
            'tables':len(state['tables']),'rows':sum(table['rows'] for table in state['tables'].values())}


def activate(dsn, schema, directory, bindings):
    record, _ = _load(directory)
    if (not isinstance(bindings, dict) or not bindings
            or any(not isinstance(role, str) or not role.strip() for role in bindings.values())
            or len(set(bindings.values())) != len(bindings)):
        raise ValueError('Supply one distinct target login for every captured company.')
    with closing(postgres.connect(dsn, schema)) as db:
        _require_isolated(db, record, schema)
        _lock_recovery(db, schema)
        with postgres.write(db):
            db.execute("SET LOCAL lock_timeout = '5s'")
            postgres.lock_schema_migrations(db, schema)
            _lock_data(db, 'SHARE ROW EXCLUSIVE', record['schema_version'])
            _verify(db, record)
            if bindings.keys() != record['state']['companies'].keys():
                raise ValueError('The activation map must cover all and only the captured companies.')
            existing = postgres.rows(db, """
                SELECT b.company,r.rolname AS role FROM tenant_bindings b
                LEFT JOIN pg_catalog.pg_roles r ON r.oid=b.principal
            """)
            if existing:
                if len(existing) != len(bindings) or {row['company']: row['role'] for row in existing} != bindings:
                    raise ValueError('The destination already has different bindings.')
                for company, role in sorted(bindings.items()):
                    tenant.bind_role_in_transaction(db, schema, role, company)
                return {'status': 'already_activated', 'companies': len(bindings)}
            _unpublished(db, schema)
            for company, role in sorted(bindings.items()):
                tenant.bind_role_in_transaction(db, schema, role, company)
        return {'status': 'activated', 'companies': len(bindings)}


def main():
    parser = argparse.ArgumentParser(description='Isolated MADAR PostgreSQL sales backup and recovery')
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('backup', 'restore', 'verify', 'activate'):
        command = commands.add_parser(action)
        command.add_argument('bundle')
        command.add_argument('--synthetic', action='store_true', required=True)
        if action == 'activate':
            command.add_argument('bindings')
    args = parser.parse_args()
    dsn = os.environ.get('MADAR_POSTGRES_DSN')
    schema = os.environ.get('MADAR_POSTGRES_SCHEMA')
    try:
        if args.action == 'activate':
            bindings = json.loads(Path(args.bindings).read_text(encoding='utf-8'))
            result = activate(dsn, schema, args.bundle, bindings)
        else:
            action = {'backup':backup,'restore':restore,'verify':verify}[args.action]
            result = action(dsn, schema, args.bundle)
    except (ValueError, RuntimeError) as error:
        parser.exit(1, json.dumps({'status': 'blocked', 'reason': str(error)}) + '\n')
    except postgres.DatabaseError as error:
        parser.exit(1, json.dumps({'status': 'blocked', 'reason': postgres.error_kind(error)}) + '\n')
    except OSError:
        parser.exit(1, '{"status":"blocked","reason":"Check the bundle path and file permissions."}\n')
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
