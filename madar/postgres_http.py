"""Loopback PostgreSQL-only rehearsal for migrated MADAR API routes."""
import os
import re
from contextlib import closing

from madar import appearance, core, customer_statements, postgres_quotations, postgres_statements, postgres_storage as pg
from madar import postgres_transactions as transactions, postgres_write

COMPANY_ROUTE = re.compile(r'/api/v1/companies/([a-f0-9-]+)(/.*)')
CUSTOMER_ROUTE = re.compile(r'/customers/([a-f0-9-]+)(?:/(statement|receipts))?')
ORDER_ACTION = re.compile(r'/orders/([a-f0-9-]+)/(approve|ready|ship|deliver|cancel)')
QUOTE_ROUTE = re.compile(r'/quotations(?:/([a-f0-9-]+))?')


class StagingRuntime:
    database_error = pg.DatabaseError

    def __init__(self, schema):
        if not isinstance(schema, str) or not re.fullmatch(r'madar_pilot_c14_[a-f0-9]{32}', schema):
            raise ValueError('Use a dedicated C14 PostgreSQL staging schema.')
        from tools.run_staging_acceptance import preflight
        try:
            preflight()
            self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
            self.schema = schema
            ready = self.ready()
        except pg.DatabaseError:
            raise ValueError('PostgreSQL staging database is unavailable.') from None
        if not ready:
            raise ValueError('PostgreSQL staging schema 035 is unavailable.')

    def connect(self):
        return pg.connect(self.dsn, self.schema)

    def ready(self):
        with closing(self.connect()) as db, pg.read(db):
            versions = pg.rows(db, 'SELECT version FROM storage_migrations ORDER BY version')
            return [row['version'] for row in versions] == list(range(1, 36))

    def login(self, data):
        with closing(self.connect()) as db:
            return core.login(db, data, backend=pg)

    def logout(self, token):
        with closing(self.connect()) as db, pg.write(db):
            core.revoke_session(db, token, backend=pg)

    def read(self, token, path, query):
        if query and not path.endswith('/statement'):
            raise core.Problem(400, 'unexpected_query')
        with closing(self.connect()) as db, pg.read(db):
            user = core.identity(db, token, backend=pg)
            if path == '/api/v1/me':
                return self.me(db, user)
            route = COMPANY_ROUTE.fullmatch(path)
            if route is None:
                raise core.Problem(404, 'not_found')
            company, action = route.groups()
            actor = user['id']
            role = postgres_write._require_member(db, company, actor, 'owner', 'accountant', 'rep')
            access = transactions.effective_access(db, company, actor, role)
            if access['read'] is not None:
                raise core.Problem(403, 'profile_read_denied')
            rep = actor if role == 'rep' else None
            if action == '/customers':
                return pg.rows(db, '''
                    SELECT id,name,rep FROM customers
                    WHERE company=%s AND (%s::text IS NULL OR rep=%s)
                    ORDER BY name,id
                ''', company, rep, rep)
            customer_path = CUSTOMER_ROUTE.fullmatch(action)
            if customer_path and customer_path[2] != 'receipts':
                customer = pg.one(db, '''
                    SELECT id,name,rep FROM customers
                    WHERE company=%s AND id=%s AND (%s::text IS NULL OR rep=%s)
                ''', company, customer_path[1], rep, rep)
                if customer is None:
                    raise core.Problem(404, 'customer_not_found')
                if customer_path[2] == 'statement':
                    bounds = customer_statements.period(query) if query else None
                    statement = postgres_statements.statement(db, company, customer, bounds)
                    for entry in statement['entries']:
                        if entry['posted_at'] is not None:
                            entry['posted_at'] = entry['posted_at'].isoformat()
                    return statement
                return customer
            quote_path = QUOTE_ROUTE.fullmatch(action)
            if quote_path:
                if not quote_path[1]:
                    return postgres_quotations.workspace(db, company, rep)
                rows = postgres_quotations.read_quotes(db, company, rep, quote_id=quote_path[1])
                if not rows:
                    raise core.Problem(404, 'quotation_not_found')
                return rows[0]
            raise core.Problem(404, 'not_found')

    @staticmethod
    def me(db, user):
        settings = pg.one(db, '''
            SELECT mode,light_theme,dark_theme,font_size,revision
            FROM appearance_preferences WHERE user_id=%s
        ''', user['id'])
        return {
            'email': user['email'],
            'appearance': settings if settings is not None else appearance.DEFAULT.copy(),
            'master': bool(user['master']),
            'companies': pg.rows(db, '''
                SELECT c.id,c.name,m.role FROM companies c JOIN members m ON c.id=m.company
                WHERE m.user_id=%s ORDER BY c.name
            ''', user['id']),
        }

    def write(self, token, path, key, data):
        route = COMPANY_ROUTE.fullmatch(path)
        if route is None:
            raise core.Problem(404, 'not_found')
        company, action = route.groups()
        if action == '/sales-documents/orders':
            return transactions.create_order_document(
                self.dsn, self.schema, company, None, key, data, session_token=token)
        transition = ORDER_ACTION.fullmatch(action)
        if transition:
            return transactions.advance_order_line_for_session(
                self.dsn, self.schema, company, transition[1], key, transition[2], data, token)
        customer = CUSTOMER_ROUTE.fullmatch(action)
        if customer and customer[2] == 'receipts':
            return transactions.receive_for_session(
                self.dsn, self.schema, company, customer[1], key, data, token)
        raise core.Problem(404, 'not_found')
