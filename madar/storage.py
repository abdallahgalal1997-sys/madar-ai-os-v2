"""SQLite storage primitives. Domain modules retain their existing SQL."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from madar.runtime_policy import require_sqlite_development


DatabaseError = sqlite3.Error


def connect(path):
    require_sqlite_development()
    db = sqlite3.connect(path, timeout=10)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
    except BaseException:
        db.close()
        raise
    return db


def open_readonly(path):
    uri = Path(path).resolve().as_uri() + '?mode=ro'
    return sqlite3.connect(uri, uri=True, timeout=5)


@contextmanager
def read(db):
    db.execute('BEGIN')
    try:
        yield
    finally:
        db.rollback()


@contextmanager
def write(db):
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def rows(db, sql, *params):
    return [dict(row) for row in db.execute(sql, params)]


def one(db, sql, *params):
    return db.execute(sql, params).fetchone()


def insert_id(db, sql, *params):
    return db.execute(sql, params).lastrowid


def find_command(db, company, key):
    return one(db, 'SELECT actor,fingerprint,result FROM commands WHERE company=? AND command_key=?',
               company, key)


def record_command(db, company, key, actor, fingerprint, result):
    db.execute('INSERT INTO commands(company,command_key,actor,fingerprint,result) VALUES (?,?,?,?,?)',
               (company, key, actor, fingerprint, result))


def record_audit(db, company, actor, action, subject):
    return insert_id(db, 'INSERT INTO audit(company,actor,action,subject) VALUES (?,?,?,?)',
                     company, actor, action, subject)


def record_event(db, event_id, action, payload):
    db.execute('INSERT INTO outbox(id,event,payload) VALUES (?,?,?)', (event_id, action, payload))


def schema_version(db):
    return one(db, 'PRAGMA user_version')[0]


def error_kind(error):
    code = getattr(error, 'sqlite_errorcode', 0) & 0xff
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
        return 'contention'
    if code == sqlite3.SQLITE_CONSTRAINT:
        return 'constraint'
    if code in (sqlite3.SQLITE_READONLY, sqlite3.SQLITE_CANTOPEN):
        return 'access'
    return 'database_error'


def execute_migration(db, script):
    # Execute statements individually so executescript cannot commit the transaction.
    start = 0
    for end, char in enumerate(script, 1):
        if char == ';':
            statement = script[start:end]
            if sqlite3.complete_statement(statement):
                db.execute(statement)
                start = end
    remainder = script[start:]
    if remainder.strip():
        db.execute(remainder)


def migrate(path, migrations):
    with closing(connect(path)) as db:
        one(db, 'PRAGMA journal_mode = WAL')
        with write(db):
            version = schema_version(db)
            if version > len(migrations):
                raise RuntimeError('Database version is newer than this application')
            for version, source in enumerate(migrations[version:], version+1):
                execute_migration(db, source.read_text(encoding='utf-8'))
                db.execute(f'PRAGMA user_version = {version}')


def copy_snapshot(source, target):
    source.backup(target)
    one(target, 'PRAGMA journal_mode = DELETE')


def verify_integrity(db):
    if [row[0] for row in db.execute('PRAGMA quick_check')] != ['ok']:
        raise ValueError('SQLite integrity check failed.')
    if one(db, 'PRAGMA foreign_key_check') is not None:
        raise ValueError('SQLite foreign key check failed.')


def has_table(db, name):
    return one(db, "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", name) is not None


def find_login_user(db, email):
    return one(db, 'SELECT id,password FROM users WHERE email=?', email)


def create_session(db, token_hash, user_id, now, expires):
    db.execute('DELETE FROM sessions WHERE expires<=?', (now,))
    db.execute('INSERT INTO sessions(token_hash,user_id,expires) VALUES (?,?,?)',
               (token_hash,user_id,expires))


def session_identity(db, token_hash, now):
    return one(db, 'SELECT u.id,u.email,u.master FROM sessions s JOIN users u ON u.id=s.user_id '
                   'WHERE s.token_hash=? AND s.expires>?', token_hash, now)


def delete_session(db, token_hash):
    db.execute('DELETE FROM sessions WHERE token_hash=?', (token_hash,))
