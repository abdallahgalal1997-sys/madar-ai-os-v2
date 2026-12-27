"""Opt-in one-shot worker for SQLite-primary or isolated PostgreSQL staging.
Requires trusted local database write access. Never migrates or starts itself.
"""
import argparse
import json
from contextlib import closing
from pathlib import Path
from madar import automation, core, storage


def tick(database, company, master_email):
    path = Path(database)
    if not path.is_file():
        raise ValueError('Existing SQLite database required')
    with closing(storage.connect(path)) as db, storage.write(db):
        if storage.schema_version(db) != len(core.MIGRATIONS):
            raise ValueError('Migrate database before running automation')
        actor = core.one(db,'SELECT id,email,master FROM users WHERE email=? AND master=1',master_email)
        if actor is None:
            raise ValueError('Existing platform master required')
        return automation.run(db,company,actor,{'confirm':True})


def tick_postgres(schema,company,master_email):
    """Only disposable staging clusters; never an implicit production worker."""
    import os
    from tools.run_staging_acceptance import preflight
    from madar import postgres_storage as pg, postgres_transactions as tx
    preflight()
    dsn=os.environ['MADAR_TEST_POSTGRES_DSN']
    tx._test_scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema)
        actor=pg.one(db,'SELECT id,email,master FROM users WHERE email=%s AND master=1',master_email)
        if actor is None:raise ValueError('Existing platform master required')
        return automation.run(db,company,actor,{'confirm':True},postgres=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database')
    parser.add_argument('--company',required=True)
    parser.add_argument('--master-email',required=True)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--sqlite-primary',action='store_true',help='Confirm no PostgreSQL pilot/dual runtime is active')
    mode.add_argument('--postgres-staging-schema',help='Disposable PostgreSQL staging schema; uses test DSNs only')
    args=parser.parse_args()
    if bool(args.database)!=bool(args.sqlite_primary):parser.error('--database is required only for --sqlite-primary')
    try:
        if args.sqlite_primary:
            result = tick(args.database,args.company,args.master_email)
        else:
            from madar.postgres_storage import DatabaseError as PostgresDatabaseError
            try:
                result = tick_postgres(args.postgres_staging_schema,args.company,args.master_email)
            except PostgresDatabaseError:
                parser.exit(1, 'Automation failed: database operation failed\n')
        print(json.dumps(result))
    except storage.DatabaseError:
        parser.exit(1, 'Automation failed: database operation failed\n')
    except (ValueError,core.Problem) as error:
        parser.exit(1, f'Automation failed: {getattr(error,"code",str(error))}\n')


if __name__=='__main__':main()
