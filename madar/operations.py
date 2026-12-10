import argparse
import os
import tempfile
from contextlib import closing
from pathlib import Path

from madar import core, storage
from madar.storage import open_readonly, schema_version


def verify_connection(db):
    version = schema_version(db)
    if not 1 <= version <= len(core.MIGRATIONS):
        raise ValueError('The file does not have a supported MADAR database version.')
    for table in ('users', 'companies', 'sessions'):
        db.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone()
    storage.verify_integrity(db)
    return version


def verify(path):
    with closing(open_readonly(path)) as db:
        return verify_connection(db)


def snapshot(source, destination, *, restore=False):
    target = Path(destination).absolute()
    if target.exists():
        raise FileExistsError(f'Destination already exists: {target}')
    fd, working = tempfile.mkstemp(prefix='.madar-', suffix='.sqlite3', dir=target.parent)
    os.close(fd)
    try:
        with closing(open_readonly(source)) as original, closing(storage.connect(working)) as copy:
            storage.copy_snapshot(original, copy)
            version = verify_connection(copy)
            if restore:
                with storage.write(copy):
                    copy.execute('DELETE FROM sessions')
                    if storage.has_table(copy, 'web_push_subscriptions'):
                        copy.execute('DELETE FROM web_push_subscriptions')
        os.link(working, target)
        return version
    finally:
        os.unlink(working)


def main():
    parser = argparse.ArgumentParser(description='MADAR SQLite backup and restore')
    actions = parser.add_subparsers(dest='action', required=True)
    for name in ('backup', 'restore'):
        operands = actions.add_parser(name)
        operands.add_argument('source')
        operands.add_argument('destination')
    check = actions.add_parser('verify')
    check.add_argument('source')
    args = parser.parse_args()
    try:
        if args.action == 'verify':
            version = verify(args.source)
        else:
            version = snapshot(args.source, args.destination, restore=args.action == 'restore')
    except (ValueError, OSError, storage.DatabaseError) as error:
        parser.exit(1, str(error) + '\n')
    print(f'MADAR {args.action} complete. Database schema version: {version}')


if __name__ == '__main__':
    main()
