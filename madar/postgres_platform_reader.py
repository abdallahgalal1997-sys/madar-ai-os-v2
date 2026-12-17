"""Narrow platform configuration reads for the disposable PostgreSQL rehearsal."""
import argparse
import os
from contextlib import closing, contextmanager

from psycopg import sql
from psycopg.conninfo import make_conninfo

from madar import automation, core, master_access, postgres_activation, postgres_storage as pg
from madar.postgres_online_commerce import _scope
from madar.postgres_public_commerce import _safe
from madar.postgres_public_execution import require_role

READS = {
    'tenant_bindings': ('principal', 'company'),
    'companies': ('id', 'name'),
    'followup_policies': ('company', 'enabled'),
    'visit_location_policies': ('company', 'required'),
    'audit': ('id', 'company', 'action', 'subject'),
    'flows': ('company', 'version', 'approval', 'fulfillment', 'created'),
    'orders': ('company', 'status', 'stage'),
    'workflow_drafts': ('company', 'id', 'base_version', 'approval', 'fulfillment'),
    'workspace_drafts': ('company', 'id', 'base_version', 'config'),
    'workspace_releases': ('company', 'version', 'created', 'config'),
    'access_drafts': ('company', 'id', 'base_version', 'config'),
    'access_releases': ('company', 'version', 'created', 'config'),
    'company_branding': ('company', 'display_name', 'footer', 'accent', 'logo_type', 'revision'),
    'location_policies': ('company', 'version', 'settings'),
    'automation_rules': ('company', 'id', 'event', 'assigned_only', 'due_days', 'reason',
                         'note', 'enabled', 'cursor', 'actor', 'created'),
    'automation_runs': ('company', 'rule', 'event_id', 'result', 'detail', 'followup', 'created'),
}
POLICY_TABLES = tuple(name for name in READS if name != 'tenant_bindings')
DIRECTORY_TABLES = ('companies', 'followup_policies', 'visit_location_policies', 'audit')
ROUTINES = {'platform_reader_authorized': '', 'platform_reader_members': 'text'}

MASTER_CHECK = """SELECT EXISTS (
    SELECT 1 FROM sessions s JOIN users u ON u.id=s.user_id
    WHERE s.token_hash=current_setting('madar.platform_session',true)
      AND s.expires>EXTRACT(EPOCH FROM statement_timestamp()) AND u.master=1)"""


def bind(dsn, schema, principal):
    if not isinstance(schema,str) or not schema.startswith('madar_pilot_c14_'):
        raise ValueError('Platform reader requires the isolated C14 rehearsal.')
    _scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db, pg.write(db):
        pg.lock_schema_migrations(db,schema)
        if not _safe(db,schema,principal,{}) or pg.one(db, '''
            SELECT 1 FROM tenant_bindings b JOIN pg_roles r ON r.oid=b.principal WHERE r.rolname=%s
        ''',principal):
            raise ValueError('Use a fresh unbound platform reader login.')
        role = pg.one(db,'SELECT oid FROM pg_roles WHERE rolname=%s',principal)['oid']
        namespace, login = sql.Identifier(schema), sql.Identifier(principal)
        db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(namespace,login))
        authorized = sql.Identifier(schema,'platform_reader_authorized')
        members = master_access.MEMBERS_QUERY.format(company='p_company AND p_company=current_setting(\'madar.platform_company\',true) AND platform_reader_authorized()')
        for name, arguments, result, body in (
            ('platform_reader_authorized', '', 'boolean', MASTER_CHECK),
            ('platform_reader_members', 'p_company text', 'TABLE(id text,email text,role text)', members),
        ):
            function = sql.Identifier(schema,name)
            identity = sql.SQL('{}({})').format(function,sql.SQL(ROUTINES[name]))
            db.execute(sql.SQL('CREATE OR REPLACE FUNCTION {}({}) RETURNS {} LANGUAGE sql STABLE '
                               'SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}').format(
                function,sql.SQL(arguments),sql.SQL(result),namespace,sql.Literal(body)))
            db.execute(sql.SQL('REVOKE ALL ON FUNCTION {} FROM PUBLIC').format(identity))
            db.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {} TO {}').format(identity,login))
        active_company = sql.SQL("current_setting('madar.platform_company',true)")
        for name, fields in READS.items():
            relation = sql.Identifier(schema,name)
            db.execute(sql.SQL('GRANT SELECT ({}) ON {} TO {}').format(
                sql.SQL(', ').join(map(sql.Identifier,fields)),relation,login))
            if name=='tenant_bindings':
                continue
            column = sql.Identifier('id' if name=='companies' else 'company')
            scope = sql.SQL('{}={}').format(column,active_company)
            if name=='audit':
                events = sql.SQL(', ').join(map(sql.Literal,automation.EVENTS))
                scope = sql.SQL('({} AND action IN ({})) OR ({}=\'\' AND action={} AND subject=company)').format(
                    scope,events,active_company,sql.Literal(postgres_activation.REQUEST))
            elif name in DIRECTORY_TABLES:
                scope = sql.SQL("({} OR {}='')").format(scope,active_company)
            for mode in ('PERMISSIVE','RESTRICTIVE'):
                policy = sql.Identifier(f'platform_read_{mode.lower()}_{role}')
                db.execute(sql.SQL('CREATE POLICY {} ON {} AS {} FOR SELECT TO {} '
                                   'USING ((SELECT {}()) AND ({}))').format(
                    policy,relation,sql.SQL(mode),login,authorized,scope))


class PlatformReader:
    def __init__(self, dsn, schema, config):
        self.schema = schema
        try:
            credentials = postgres_activation._read(config)
            if (not isinstance(credentials,dict) or set(credentials)!={'user','password'}
                    or any(not isinstance(value,str) or not value for value in credentials.values())):
                raise ValueError('Invalid reader credentials.')
            self.dsn = make_conninfo(dsn,**credentials)
            with closing(pg.connect(self.dsn,self.schema)) as db:
                self.check_role(db)
        except (OSError, ValueError, PermissionError, pg.DatabaseError):
            raise ValueError('Invalid or unavailable staging platform reader.') from None

    def check_role(self, db):
        require_role(db,self.schema,db.info.user,reads=READS,inserts={},helpers=ROUTINES,functions={})
        count = pg.one(db, """
            SELECT COUNT(*) AS count FROM pg_policies
            WHERE schemaname=%s AND tablename=ANY(%s::text[]) AND cmd='SELECT'
              AND roles=ARRAY[current_user::name] AND policyname='platform_read_'||lower(permissive)
                  ||'_'||(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=current_user)
        """,self.schema,list(POLICY_TABLES))['count']
        if count != 2*len(POLICY_TABLES):
            raise PermissionError('Platform reader policies are incomplete.')

    @contextmanager
    def transaction(self, token, company):
        try:
            with closing(pg.connect(self.dsn,self.schema)) as db:
                db.execute("SET statement_timeout = '5s'")
                digest = core.digest(token)
                # Lock before taking the read snapshot. Closing this dedicated connection releases it.
                db.execute("SELECT pg_advisory_lock_shared(hashtextextended(current_schema()||':'||%s,0))",
                           (digest,))
                with pg.read(db):
                    self.check_role(db)
                    db.execute("SELECT set_config('madar.platform_session',%s,true), "
                               "set_config('madar.platform_company',%s,true)",(digest,company or ''))
                    if not pg.one(db,'SELECT platform_reader_authorized() AS allowed')['allowed']:
                        raise core.Problem(403,'forbidden')
                    yield db
        except (PermissionError, pg.DatabaseError):
            raise core.Problem(503,'postgres_staging_unavailable') from None

    @staticmethod
    def members(db, company):
        return pg.rows(db,'SELECT * FROM platform_reader_members(%s) ORDER BY email',company)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('schema')
    parser.add_argument('login')
    args = parser.parse_args()
    try:
        bind(os.environ.get('MADAR_TEST_POSTGRES_DSN'),args.schema,args.login)
    except (ValueError, RuntimeError, pg.DatabaseError):
        parser.exit(1,'Unable to bind the staging platform reader.\n')


if __name__=='__main__':
    main()
