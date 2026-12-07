"""Exact SQLite snapshot inventory and isolated PostgreSQL archive rehearsal.

This is NOT a runtime schema or an operational PostgreSQL migration. The archive
retains raw rows and schema metadata so future mappings can be verified losslessly.
"""
import argparse
import hashlib
import json
import os
import re
from base64 import b64encode
from contextlib import contextmanager, closing
from pathlib import Path

from madar import core, operations, storage

SCHEMA = re.compile(r'madar_archive_[a-z0-9_]{1,40}\Z')


def canonical(value):
    return json.dumps(value, ensure_ascii=True, separators=(',', ':'), allow_nan=False)


def encode(value):
    if value is None or type(value) in (str, int):
        return value
    if type(value) is float:
        return {'real_hex': value.hex()}
    if type(value) is bytes:
        return {'blob_base64': b64encode(value).decode('ascii')}
    raise ValueError('Unexpected SQLite value type.')


def identifier(value):
    return '"' + value.replace('"', '""') + '"'


@contextmanager
def snapshot(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
        raise ValueError('Use a standalone backup produced by madar.operations backup.')
    with closing(storage.open_readonly(path)) as db, storage.read(db):
        if db.execute('PRAGMA journal_mode').fetchone()[0] != 'delete':
            raise ValueError('Standalone DELETE-journal backup required.')
        if operations.verify_connection(db) != len(core.MIGRATIONS):
            raise ValueError('Upgrade a COPY of the database to the current SQLite schema first.')
        yield db


def objects(db):
    return [list(row) for row in db.execute('SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name')]


def table_rows(db, table):
    cols = [r[1] for r in db.execute(f'PRAGMA table_info({identifier(table)})')]
    if not cols or any(c.lower() in ('rowid','oid','_rowid_') for c in cols):
        raise ValueError(f'Unsupported row identity in {table}.')
    names = ','.join(map(identifier,cols))
    for row in db.execute(f'SELECT rowid,{names} FROM {identifier(table)} ORDER BY rowid'):
        yield row[0], canonical([encode(v) for v in row[1:]])


def accumulate(digest, rowid, payload):
    digest.update(canonical([rowid,payload]).encode('ascii') + b'\n')


def inventory(db):
    schema = objects(db)
    result = {'sqlite_schema':storage.schema_version(db),'schema_sha256':hashlib.sha256(canonical(schema).encode('ascii')).hexdigest(),
              'operational_postgres_supported':False,'tables':{}}
    for typ,name,_,_ in schema:
        if typ != 'table':
            continue
        digest = hashlib.sha256()
        count = 0
        for rowid,payload in table_rows(db,name):
            accumulate(digest,rowid,payload)
            count += 1
        result['tables'][name] = {'rows':count,'sha256':digest.hexdigest()}
    result['total_rows'] = sum(x['rows'] for x in result['tables'].values())
    return result


def inspect(path):
    with snapshot(path) as db:
        return inventory(db)


def rehearse_restore(source, target):
    # Compare all persistent records except intentionally invalidated credentials.
    before = inspect(source)
    operations.snapshot(source,target,restore=True)
    after = inspect(target)
    ignored = {'sessions','web_push_subscriptions'}
    if before['schema_sha256'] != after['schema_sha256'] or before['tables'].keys() != after['tables'].keys():
        raise ValueError('Restored schema differs.')
    differences = [name for name in before['tables'] if name not in ignored and before['tables'][name] != after['tables'][name]]
    if differences or any(after['tables'][name]['rows'] for name in ignored if name in after['tables']):
        raise ValueError('Restore comparison failed: '+', '.join(differences))
    return {'verified':True,'tables_compared':len(before['tables'].keys()-ignored),'cleared_security_tables':sorted(ignored & before['tables'].keys())}


def stage(path, dsn, schema):
    if not isinstance(schema,str) or not SCHEMA.fullmatch(schema):
        raise ValueError('Use a new isolated madar_archive_* schema.')
    if not dsn:
        raise ValueError('Set MADAR_ARCHIVE_POSTGRES_DSN for an isolated private PostgreSQL database.')
    try:
        import psycopg
        from psycopg import sql
    except ImportError:
        raise ValueError('Install requirements-postgres.txt first.') from None
    with snapshot(path) as source:
        manifest = inventory(source)
        # One transaction; creation must fail if schema exists; no destructive commands.
        with psycopg.connect(dsn, connect_timeout=5) as pg:
            pg.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
            pg.execute(sql.SQL('REVOKE ALL ON SCHEMA {} FROM PUBLIC').format(sql.Identifier(schema)))
            pg.execute(sql.SQL('SET LOCAL search_path TO {}, pg_catalog').format(sql.Identifier(schema)))
            pg.execute('CREATE TABLE archive_metadata (key TEXT PRIMARY KEY, payload TEXT NOT NULL)')
            pg.execute('CREATE TABLE archive_rows (table_name TEXT NOT NULL, source_rowid BIGINT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(table_name, source_rowid))')
            pg.execute('REVOKE ALL ON archive_metadata, archive_rows FROM PUBLIC')
            pg.execute('INSERT INTO archive_metadata VALUES (%s,%s),(%s,%s)',('manifest',canonical(manifest),'sqlite_objects',canonical(objects(source))))
            for name, expected in manifest['tables'].items():
                with pg.cursor().copy('COPY archive_rows (table_name,source_rowid,payload) FROM STDIN') as copy:
                    for rowid,payload in table_rows(source,name):
                        copy.write_row((name,rowid,payload))
                digest = hashlib.sha256()
                count = 0
                with pg.cursor(name='verify_archive_rows') as cur:
                    cur.execute('SELECT source_rowid,payload FROM archive_rows WHERE table_name=%s ORDER BY source_rowid',(name,))
                    for rowid,payload in cur:
                        accumulate(digest,rowid,payload)
                        count += 1
                if {'rows':count,'sha256':digest.hexdigest()} != expected:
                    raise ValueError(f'Archive mismatch in {name}; transaction rolled back.')
            if pg.execute('SELECT count(*) FROM archive_rows').fetchone()[0] != manifest['total_rows']:
                raise ValueError('Archive total mismatch; transaction rolled back.')
            for key, payload in [('manifest',canonical(manifest)),('sqlite_objects',canonical(objects(source)))]:
                if pg.execute('SELECT payload FROM archive_metadata WHERE key=%s',(key,)).fetchone()[0] != payload:
                    raise ValueError('Archive metadata mismatch; transaction rolled back.')
        return {'archive_verified':True,'operational_postgres_supported':False,'tables':len(manifest['tables']),'rows':manifest['total_rows']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('inspect').add_argument('source')
    p=sub.add_parser('restore-rehearsal'); p.add_argument('source');p.add_argument('target')
    p=sub.add_parser('stage');p.add_argument('source');p.add_argument('--schema',required=True)
    args=parser.parse_args()
    try:
        if args.action=='inspect': result=inspect(args.source)
        elif args.action=='restore-rehearsal': result=rehearse_restore(args.source,args.target)
        else: result=stage(args.source,os.environ.get('MADAR_ARCHIVE_POSTGRES_DSN'),args.schema)
    except (ValueError,OSError,storage.DatabaseError) as e:
        parser.exit(1,str(e)+'\n')
    print(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=='__main__': main()
