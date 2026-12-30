"""Dedicated authentication credentials for isolated PostgreSQL HTTP staging."""
import argparse
import json
import os
import re
from contextlib import closing, contextmanager
from pathlib import Path

from psycopg import sql
from psycopg.conninfo import make_conninfo

from madar import core, postgres_storage as pg, postgres_tenant


def bind(dsn, schema, principal):
    from tools.run_staging_acceptance import preflight

    preflight()
    if dsn != os.environ['MADAR_TEST_POSTGRES_DSN'] or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}', schema):
        raise ValueError('Authentication binding requires the isolated C14 staging schema.')
    with closing(pg.connect(dsn, schema)) as db, pg.write(db):
        _bind_in_transaction(db, schema, principal)


def _bind_in_transaction(db, schema, principal):
    """Grant the existing contract inside an explicitly authorized owner transaction."""
    from psycopg.pq import TransactionStatus
    if db.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError('Binding requires an active database transaction.')
    pg.lock_schema_migrations(db, schema)
    if [row['version'] for row in pg.rows(db, 'SELECT version FROM storage_migrations ORDER BY version')] not in (list(range(1,36)),list(range(1,37)),list(range(1,38)),list(range(1,39)),list(range(1,40)),list(range(1,41)),list(range(1,42))):
        raise ValueError('Authentication binding requires PostgreSQL migration 035–041.')
    if postgres_tenant.eligible_role(db, schema, principal) is None:
        raise ValueError('Use a dedicated unprivileged authentication login.')
    if pg.one(db, """
        SELECT EXISTS (
            SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','f')
            AND (has_table_privilege(%s,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                 OR has_any_column_privilege(%s,c.oid,'SELECT,INSERT,UPDATE,REFERENCES'))
        ) AS granted
    """,schema,principal,principal)['granted']:
        raise ValueError('Use a fresh login without existing relation privileges.')
    login = sql.Identifier(principal)
    db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema),login))
    db.execute(sql.SQL('GRANT SELECT (id,email,password,master) ON {} TO {}').format(
        sql.Identifier(schema,'users'),login))
    db.execute(sql.SQL('GRANT SELECT (token_hash,user_id,expires), INSERT (token_hash,user_id,expires), DELETE ON {} TO {}').format(
        sql.Identifier(schema,'sessions'),login))



class Authentication:
    def __init__(self, dsn, schema, filename):
        self.schema = schema
        self.dsn = dsn
        self.restricted = filename is not None
        if self.restricted:
            try:
                from madar.postgres_account_reader import unique_binding_fields
                from madar.postgres_activation import _private_file
                config = json.loads(_private_file(Path(filename)).read_text(encoding='utf-8'),
                                    object_pairs_hook=unique_binding_fields)
                if (not isinstance(config,dict) or set(config) != {'user','password'}
                        or any(not isinstance(value,str) or not value for value in config.values())):
                    raise ValueError()
                self.dsn = make_conninfo(dsn,**config)
                with self.connection():
                    pass
            except (OSError, ValueError, pg.DatabaseError):
                raise ValueError('Invalid or unavailable PostgreSQL staging authentication configuration.') from None

    @contextmanager
    def connection(self):
        with closing(pg.connect(self.dsn,self.schema)) as db:
            if self.restricted:
                self.check_privileges(db)
            yield db

    def check_privileges(self, db):
        if postgres_tenant.eligible_role(db,self.schema,db.info.user) is None:
            raise ValueError('Authentication requires an eligible dedicated login.')
        safe = pg.one(db, """
            SELECT has_column_privilege('users','id','SELECT')
               AND has_column_privilege('users','email','SELECT')
               AND has_column_privilege('users','password','SELECT')
               AND has_column_privilege('users','master','SELECT')
               AND has_table_privilege('sessions','DELETE')
               AND NOT EXISTS (
                   SELECT 1 FROM unnest(ARRAY['token_hash','user_id','expires']) AS fields(name)
                   WHERE NOT (has_column_privilege('sessions',name,'SELECT')
                          AND has_column_privilege('sessions',name,'INSERT'))
               )
               AND NOT EXISTS (
                   SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                   WHERE n.nspname=current_schema() AND c.relkind IN ('r','p','v','m','f')
                   AND (has_table_privilege(c.oid,'UPDATE,TRUNCATE,REFERENCES,TRIGGER')
                     OR has_any_column_privilege(c.oid,'UPDATE,REFERENCES')
                     OR (c.relname NOT IN ('users','sessions') AND has_any_column_privilege(c.oid,'SELECT'))
                     OR (c.relname <> 'sessions' AND (has_table_privilege(c.oid,'DELETE')
                         OR has_any_column_privilege(c.oid,'INSERT'))))
               ) AS safe
        """)
        if not safe['safe']:
            raise ValueError('Authentication login has missing or unexpected privileges.')

    def login(self, data):
        with self.connection() as db:
            return core.login(db,data,backend=pg)

    def logout(self, token):
        with self.connection() as db, pg.write(db):
            core.revoke_session(db,token,backend=pg)

    def identity(self, token):
        with self.connection() as db:
            return core.identity(db,token,backend=pg)

    @contextmanager
    def command_actor(self, token):
        with self.connection() as db, pg.transaction(db, 'SET TRANSACTION ISOLATION LEVEL READ COMMITTED READ ONLY'):
            # The snapshot for authentication must be acquired after waiting for revocation.
            pg.lock_session(db,core.digest(token),shared=True)
            yield core.identity(db,token,backend=pg)['id']



def revoke_company_sessions(db, schema, company, actor, target, data, *, platform=False):
    """Revoke stored sessions for a single-company employee, not their account.

    Lock order: target's session-creation lock, token locks, then business table
    locks. In-flight commands finish first; subsequent old-token commands fail.
    A new login after revocation is permitted. Never cross company boundaries.
    """
    from madar import postgres_transactions as tx,postgres_write
    if data!={'confirm':True} or type(data.get('confirm')) is not bool:
        raise core.Problem(400,'session_revocation_confirmation_required')

    def authorize():
        if platform:
            user=pg.one(db,'SELECT id,email,master FROM users WHERE id=%s',actor)
            core.require_master(user)
        else:
            postgres_write._require_member(db,company,actor,'owner')
        employee=pg.one(db,"""SELECT u.master,m.role,
            (SELECT count(*) FROM members all_m WHERE all_m.user_id=u.id) AS memberships
            FROM users u JOIN members m ON m.user_id=u.id
            WHERE m.company=%s AND u.id=%s""",company,target)
        if employee is None:
            raise core.Problem(404,'member_not_found')
        if employee['master'] or employee['role'] not in ('rep','accountant') or target==actor:
            raise core.Problem(403,'forbidden')
        if employee['memberships']!=1:
            raise core.Problem(409,'multi_company_session_revocation_unavailable')

    authorize()
    pg.lock_user_sessions(db,target)
    tokens=pg.rows(db,'SELECT token_hash FROM sessions WHERE user_id=%s ORDER BY token_hash',target)
    for row in tokens:
        pg.lock_session(db,row['token_hash'])
    tx._lock_runtime(db,schema)
    authorize()
    count=db.execute('DELETE FROM sessions WHERE user_id=%s',(target,)).rowcount
    core.audit(db,company,actor,'member.sessions_revoked',target,backend=pg)
    return {'revoked_sessions':count}


def main():
    parser = argparse.ArgumentParser(description='Grant isolated staging authentication privileges to a dedicated login.')
    parser.add_argument('schema')
    parser.add_argument('login')
    args = parser.parse_args()
    try:
        bind(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.login)
    except (ValueError, pg.DatabaseError):
        parser.exit(1,'Unable to bind the staging authentication login. Check the schema and dedicated login.\n')


if __name__ == '__main__':
    main()
