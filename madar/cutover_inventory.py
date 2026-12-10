"""M280 schema inventory, not proof of PostgreSQL runtime parity.

Build a disposable SQLite database from the current migrations. Compare its
actual table names with declarations in the PostgreSQL migration sources.
No production data or database connection is used.
"""
import argparse
import json
import re
import tempfile
from contextlib import closing
from pathlib import Path

from madar import core, storage

CREATE_TABLE = re.compile(r'^\s*CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([a-z_][a-z0-9_]*)\s*\(', re.I | re.M)


def collect():
    root = Path(__file__).parent
    migrations = sorted((root / 'postgres_migrations').glob('*.sql'))
    declarations = {}
    for migration in migrations:
        for name in CREATE_TABLE.findall(migration.read_text(encoding='utf-8')):
            declarations.setdefault(name.lower(), []).append(migration.name)
    with tempfile.TemporaryDirectory(prefix='madar-cutover-') as directory:
        path = Path(directory) / 'schema.sqlite3'
        core.initialize(path)
        with closing(storage.connect(path)) as db:
            names = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            entries = []
            for name in names:
                columns = [dict(row) for row in db.execute('PRAGMA table_info("' + name.replace('"','""') + '")')]
                entries.append({'table': name, 'sqlite_columns': [c['name'] for c in columns],
                                'postgres_declarations': declarations.get(name, []),
                                'status': 'NAME_MATCH_UNVERIFIED' if name in declarations else 'NO_SAME_NAME_DECLARATION'})
            version = storage.schema_version(db)
    return {'sqlite_schema':version, 'postgres_migration_files':len(migrations),
            'sqlite_table_count':len(entries), 'same_name_count':sum(bool(e['postgres_declarations']) for e in entries),
            'no_same_name_count':sum(not e['postgres_declarations'] for e in entries),
            'postgres_only_declarations':sorted(set(declarations)-set(names)),
            'release_ready':False, 'method':'Static CREATE TABLE name matching, not operational parity; renamed or transformed tables require mapping.',
            'tables':entries}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print(json.dumps(collect(), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
