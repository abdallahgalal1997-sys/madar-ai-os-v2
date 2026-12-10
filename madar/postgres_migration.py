"""Read-only preflight and exact-snapshot import for the PostgreSQL pilot."""

import argparse
from base64 import b64encode
import json
import os
import re
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from hashlib import sha256
from math import isfinite
from pathlib import Path

from madar import operations, storage


SUPPORTED_SQLITE_VERSIONS = (47, 48)
SCOPED_SQLITE_VERSIONS = (*SUPPORTED_SQLITE_VERSIONS, 57)
FIELD_LOCATION_TABLES = (
    'location_policies', 'location_devices', 'tracking_sessions', 'location_events', 'customer_tracking_sites',
)
POSTGRES_VERSION = 1
MAX_BIGINT = 2**63 - 1
TIMESTAMP = re.compile(
    r'[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?'
    r'(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?'
)


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple
    key: tuple
    integers: tuple = ()
    timestamps: tuple = ()
    nullable: tuple = ()
    json_columns: tuple = ()
    dates: tuple = ()
    source_rowid: bool = False
    binary_columns: tuple = ()
    reals: tuple = ()
    source_columns: tuple | None = None
    source_projection: tuple | None = None

    @property
    def sqlite_columns(self):
        # The explicit migration sequence is last and is read from SQLite rowid.
        return self.columns[:-1] if self.source_rowid else self.columns


TABLES = (
    Table('companies', ('id','name'), ('id',)),
    Table('users', ('id','email','password','master'), ('id',), integers=('master',)),
    Table('commands', ('company','command_key','actor','fingerprint','result'),
          ('company','command_key'), json_columns=('result',)),
    Table('audit', ('id','company','actor','action','subject','created'), ('id',),
          integers=('id',), timestamps=('created',), nullable=('company',)),
    Table('outbox', ('id','event','payload','created'), ('id',),
          integers=('id',), timestamps=('created',), json_columns=('payload',)),
)


@contextmanager
def open_snapshot(path, tables=TABLES, *, supported_versions=SUPPORTED_SQLITE_VERSIONS):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
        raise ValueError('Use a standalone SQLite backup without sidecar files.')
    with closing(storage.open_readonly(path)) as db, storage.read(db):
        if storage.one(db, 'PRAGMA journal_mode')[0] != 'delete':
            raise ValueError('Create the source snapshot with madar.operations backup.')
        version = operations.verify_connection(db)
        if version not in supported_versions:
            if supported_versions == SUPPORTED_SQLITE_VERSIONS:
                raise ValueError('This pilot requires a SQLite schema 47 or 48 snapshot.')
            if supported_versions == SCOPED_SQLITE_VERSIONS:
                raise ValueError('This pilot requires a SQLite schema 47, 48 or 57 snapshot.')
            raise ValueError('Unsupported SQLite schema for this read-only audit.')
        for table in tables:
            columns = list(db.execute(f'PRAGMA table_info({table.name})'))
            actual_columns = tuple(row[1] for row in columns)
            expected_columns = table.source_columns or table.sqlite_columns
            if (version == 57 and table.name == 'quotations'
                    and 'commercial_total' not in expected_columns
                    and actual_columns == (*expected_columns, 'commercial_total')):
                if storage.one(db, 'SELECT 1 FROM quotations WHERE commercial_total IS NOT NULL LIMIT 1'):
                    raise ValueError('Commercial quotation totals require the current snapshot migration.')
                actual_columns = actual_columns[:-1]
            keys = sorted((row[5],row[1]) for row in columns if row[5])
            if (actual_columns != expected_columns
                    or tuple(name for _, name in keys) != table.key):
                raise ValueError(f'Unexpected columns or primary key in {table.name}.')
        yield db


def canonical_value(table, column, value, postgres):
    if value is None and column in table.nullable:
        return None
    if column in table.integers:
        if type(value) is not int or (column == 'master' and value not in (0,1)):
            raise ValueError('invalid integer')
        return value
    if column in table.timestamps:
        if not postgres:
            if not isinstance(value, str) or not TIMESTAMP.fullmatch(value):
                raise ValueError('invalid timestamp')
            value = datetime.fromisoformat(value)
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if column in table.dates:
        if postgres and type(value) is date:
            return value
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError('invalid date')
        return parsed
    if column in table.reals:
        if type(value) not in (int,float) or not isfinite(value):
            raise ValueError('invalid finite real')
        return float(value)
    if column in table.binary_columns:
        if not isinstance(value,bytes):
            raise ValueError('invalid binary value')
        return value
    if not isinstance(value, str) or '\x00' in value:
        raise ValueError('invalid text')
    if column in table.json_columns:
        json.loads(value)
    return value


def canonical_rows(db, table, *, postgres=False):
    collation = '"C"' if postgres else 'BINARY'
    order_by = ','.join(column if column in (*table.integers,*table.reals) else f'{column} COLLATE {collation}'
                        for column in table.key)
    columns = ','.join(table.columns if postgres else table.source_projection or table.sqlite_columns)
    if table.source_rowid and not postgres:
        columns += ',rowid AS source_sequence'
    cursor = db.execute(f'SELECT {columns} FROM {table.name} ORDER BY {order_by}')
    for index, row in enumerate(cursor, 1):
        values = (row[column] for column in table.columns) if postgres else row
        try:
            yield tuple(canonical_value(table,column,value,postgres) for column,value in zip(table.columns,values))
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f'Invalid value in {table.name}, ordered row {index}.') from error


def json_value(value):
    if isinstance(value, datetime):
        return value.isoformat(timespec='microseconds')
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value,bytes):
        return {'base64':b64encode(value).decode('ascii')}
    raise TypeError('Unsupported migration value.')


def manifest(db, *, postgres=False, tables=TABLES):
    fingerprints = {}
    max_audit_id = 0
    for table in tables:
        digest = sha256()
        count = 0
        for count, row in enumerate(canonical_rows(db,table,postgres=postgres),1):
            digest.update(json.dumps(row,ensure_ascii=False,separators=(',',':'),default=json_value).encode('utf-8'))
            digest.update(b'\n')
            if table.name == 'audit':
                max_audit_id = max(max_audit_id,row[0])
        fingerprints[table.name] = {'rows':count,'sha256':digest.hexdigest()}
    if max_audit_id == MAX_BIGINT:
        raise ValueError('Audit identifiers exhaust the PostgreSQL identity range.')
    return {'tables':fingerprints,'max_audit_id':max_audit_id}


def preflight(source):
    with open_snapshot(source,supported_versions=SCOPED_SQLITE_VERSIONS) as db:
        require_basic_scope(db)
        return {'status':'dry_run','source_schema':storage.schema_version(db),**manifest(db)}


def require_no_unmapped_location(db):
    if storage.schema_version(db) >= 48 and any(
            storage.one(db, 'SELECT 1 FROM ' + table + ' LIMIT 1') for table in FIELD_LOCATION_TABLES):
        raise ValueError('Field location data is outside the PostgreSQL import pilot scope.')


def require_basic_scope(db):
    require_no_unmapped_location(db)
    if storage.schema_version(db) == 57:
        # The global chart is seeded by migrations. Company-specific account
        # names and journal rows are still rejected as unmapped.
        covered = {'operating_accounts', *(table.name for table in TABLES)}
        for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"):
            name = row[0]
            if name in covered or name.startswith('sqlite_'):
                continue
            identifier = '"' + name.replace('"', '""') + '"'
            if storage.one(db, f'SELECT 1 FROM {identifier} LIMIT 1'):
                raise ValueError('Populated tables outside the five-table pilot require the current snapshot migration.')


def import_tables(original, dsn, schema, *, tables, target_version, verify=None, max_target_version=None,
                  allow_mapped_location=False, row_order=None):
    from madar import postgres_storage as postgres

    if allow_mapped_location:
        if not set(FIELD_LOCATION_TABLES) <= {t.name for t in tables}:
            raise ValueError('Location override requires complete location mappings.')
    else:
        require_no_unmapped_location(original)
    expected = manifest(original,tables=tables)
    with closing(postgres.connect(dsn,schema)) as target, postgres.write(target):
        versions = postgres.rows(target, 'SELECT version FROM storage_migrations ORDER BY version')
        latest = max_target_version or target_version
        installed = len(versions)
        if (not target_version <= installed <= latest
                or versions != [{'version':version} for version in range(1,installed+1)]):
            raise ValueError(f'This pilot requires a PostgreSQL schema from version {target_version} to {latest}.')
        # Freeze target state across manifest comparison, insertion and verification.
        target.execute('LOCK TABLE '+','.join(table.name for table in tables)+' IN SHARE ROW EXCLUSIVE MODE')
        actual = manifest(target,postgres=True,tables=tables)
        details = {'source_schema':storage.schema_version(original),'target_schema':installed,**expected}
        seq = postgres.one(target, 'SELECT last_value,is_called FROM audit_id_seq')
        target_next = seq['last_value']+int(seq['is_called'])
        if actual == expected:
            if not expected['max_audit_id'] < target_next <= MAX_BIGINT:
                raise ValueError('Target audit identity is not ahead of the imported identifiers.')
            if verify is not None:
                details['verification'] = verify(target)
            return {'status':'already_imported',**details}
        if any(entry['rows'] for entry in actual['tables'].values()):
            different = [name for name in expected['tables'] if expected['tables'][name] != actual['tables'][name]]
            raise ValueError('Target has different data in: '+', '.join(different)+'. No merge was attempted.')
        for table in tables:
            columns = ','.join(table.columns)
            bind = ','.join(['%s']*len(table.columns))
            records = canonical_rows(original,table)
            if row_order and table.name in row_order:
                records = row_order[table.name](records)
            with target.cursor() as cursor:
                cursor.executemany(f'INSERT INTO {table.name} ({columns}) VALUES ({bind})', records)
        if manifest(target,postgres=True,tables=tables) != expected:
            raise ValueError('Post-import verification found differences.')
        if verify is not None:
            details['verification'] = verify(target)
        next_audit_id = max(expected['max_audit_id']+1,target_next)
        if next_audit_id > MAX_BIGINT:
            raise ValueError('Target audit identity range is exhausted.')
        # RESTART is transactional. setval would survive a rollback.
        target.execute(f'ALTER TABLE audit ALTER COLUMN id RESTART WITH {next_audit_id}')
        return {'status':'imported','next_audit_id':next_audit_id,**details}


def import_snapshot(source, dsn, schema):
    with open_snapshot(source,supported_versions=SCOPED_SQLITE_VERSIONS) as original:
        require_basic_scope(original)
        return import_tables(original,dsn,schema,tables=TABLES,target_version=POSTGRES_VERSION)


def main():
    parser = argparse.ArgumentParser(description='MADAR five-table synthetic SQLite to PostgreSQL pilot')
    sub = parser.add_subparsers(dest='action',required=True)
    sub.add_parser('dry-run').add_argument('source')
    apply = sub.add_parser('apply')
    apply.add_argument('source')
    apply.add_argument('--synthetic',action='store_true',required=True,
                       help='Confirm the source and target contain synthetic test data only.')
    args = parser.parse_args()
    try:
        if args.action == 'dry-run':
            result = preflight(args.source)
        else:
            from madar import postgres_storage as postgres

            try:
                result = import_snapshot(args.source,os.environ.get('MADAR_POSTGRES_DSN'),
                                         os.environ.get('MADAR_POSTGRES_SCHEMA'))
            except postgres.DatabaseError as error:
                parser.exit(1,json.dumps({'status':'blocked','reason':f'PostgreSQL {postgres.error_kind(error)}'})+'\n')
    except ValueError as error:
        parser.exit(1,json.dumps({'status':'blocked','reason':str(error)})+'\n')
    except (OSError, storage.DatabaseError):
        parser.exit(1,'{"status":"blocked","reason":"SQLite snapshot could not be read or validated."}\n')
    except ModuleNotFoundError:
        parser.exit(1,'{"status":"blocked","reason":"Install the optional PostgreSQL driver."}\n')
    print(json.dumps(result,ensure_ascii=False,sort_keys=True,indent=2))


if __name__ == '__main__':
    main()
