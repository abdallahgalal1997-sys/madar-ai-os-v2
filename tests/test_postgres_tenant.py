import os
import unittest
from contextlib import closing
from uuid import uuid4

from test_postgres_sales_migration import SalesFixture


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'Isolated PostgreSQL test DSN is not configured')
class PostgreSQLTenantTests(SalesFixture, unittest.TestCase):
    def setUp(self):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_storage as postgres, postgres_tenant, postgres_sales_migration as sales

        self.postgres = postgres
        self.tenant = postgres_tenant
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_sales_' + uuid4().hex
        self.seed()
        before = self.digest()
        self.assertEqual(2, postgres.initialize_sales(self.dsn, self.schema))
        self.assertEqual(3, postgres.initialize_sales_rls(self.dsn, self.schema))
        self.assertEqual(3, postgres.initialize_sales_rls(self.dsn, self.schema))
        self.assertEqual('imported', sales.apply_snapshot(self.snapshot, self.dsn, self.schema)['status'])
        self.assertEqual('already_imported', sales.apply_snapshot(self.snapshot, self.dsn, self.schema)['status'])
        self.assertEqual(before, self.digest())
        self.roles = {}
        with closing(postgres.connect(self.dsn, self.schema)) as admin, postgres.write(admin):
            self.admin_role = postgres.one(admin, 'SELECT SESSION_USER AS name')['name']
            for company in (self.a, self.b, None):
                login = 'madar_fixture_' + uuid4().hex
                password = uuid4().hex
                admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(
                    sql.Identifier(login), sql.Literal(password)))
                self.roles[company] = (login, make_conninfo(self.dsn, user=login, password=password))
        for company in (self.a, self.b):
            self.assertEqual('bound', self.tenant.bind_role(self.dsn, self.schema, self.roles[company][0], company))

    def connect(self, company):
        return self.postgres.connect(self.roles[company][1], self.schema)

    def rows(self, db, query, *args):
        return self.postgres.rows(db, query, *args)

    def test_limited_login_and_views_show_only_its_company(self):
        for company, order_count in ((self.a, 2), (self.b, 1)):
            with self.subTest(company=company), closing(self.connect(company)) as db:
                self.assertEqual([{'login': self.roles[company][0], 'active': True}], self.rows(
                    db, "SELECT SESSION_USER AS login, row_security_active('orders') AS active"))
                self.assertEqual([], self.rows(db, 'SELECT id FROM orders'))
                self.assertEqual([], self.rows(db, 'SELECT customer FROM sales_account_entries'))
                self.assertEqual([], self.rows(db, 'SELECT id FROM sales_stock_check'))
                with self.tenant.tenant_transaction(db, self.schema, company):
                    self.assertEqual([{'id': company}], self.rows(db, 'SELECT id FROM companies'))
                    self.assertEqual([{'company': company}] * order_count,
                                     self.rows(db, 'SELECT company FROM orders'))
                    self.assertEqual([{'company': company}], self.rows(db, 'SELECT company FROM tenant_bindings'))
                    self.assertEqual([{'company': company}], self.rows(db, 'SELECT DISTINCT company FROM customers'))
                    stock, reserved = (18, 3) if company == self.a else (11, 0)
                    self.assertEqual([{'company': company, 'stock': stock, 'reserved': reserved}],
                                     self.rows(db, 'SELECT company, stock, reserved FROM sales_stock_check'))
                    balances = self.rows(db, 'SELECT company, sum(debit-credit) AS balance '
                                             'FROM sales_account_entries GROUP BY company')
                    if company == self.a:
                        self.assertEqual([{'company': company, 'balance': 1300}], balances)
                    else:
                        self.assertEqual([{'company': company, 'balance': 300}], balances)

    def test_spoofed_context_role_and_row_security_cannot_bypass_isolation(self):
        from psycopg import sql

        with closing(self.connect(self.b)) as db:
            with self.postgres.write(db):
                db.execute("SELECT set_config('madar.company',%s,true)", (self.a,))
                for relation in ('orders', 'sales_account_entries', 'sales_stock_check'):
                    self.assertEqual([], self.rows(db, sql.SQL('SELECT company FROM {}').format(
                        sql.Identifier(relation))))
                self.assertEqual(0, db.execute('UPDATE order_delivery_details SET note=%s WHERE order_id=%s',
                                               ('cross-company', self.order)).rowcount)
            with self.assertRaises(self.postgres.DatabaseError), self.postgres.write(db):
                db.execute(sql.SQL('SET LOCAL ROLE {}').format(sql.Identifier(self.roles[self.a][0])))
            with self.assertRaises(self.postgres.DatabaseError), self.postgres.read(db):
                db.execute('SET LOCAL row_security = off')
                db.execute('SELECT id FROM orders')

    def test_connection_reuse_clears_commit_rollback_and_stale_setting(self):
        with closing(self.connect(self.a)) as db:
            db.execute("SELECT set_config('madar.company',%s,false)", (self.a,))
            with self.tenant.tenant_transaction(db, self.schema, self.a):
                self.assertEqual(2, len(self.rows(db, 'SELECT id FROM orders')))
            self.assertEqual([], self.rows(db, 'SELECT id FROM orders'))
            db.execute('CREATE TEMP TABLE tenant_bindings (principal oid, company text)')
            db.execute('INSERT INTO pg_temp.tenant_bindings VALUES '
                       '((SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER), %s)', (self.b,))
            with self.assertRaises(PermissionError), self.tenant.tenant_transaction(db, self.schema, self.b):
                self.fail('Unexpected cross-company transaction.')
            self.assertEqual([], self.rows(db, 'SELECT id FROM orders'))
            with self.assertRaisesRegex(RuntimeError, 'rollback fixture'), self.tenant.tenant_transaction(db, self.schema, self.a):
                raise RuntimeError('rollback fixture')
            self.assertEqual([], self.rows(db, 'SELECT id FROM orders'))
            with self.tenant.tenant_transaction(db, self.schema, self.a):
                self.assertEqual(2, len(self.rows(db, 'SELECT id FROM orders')))
                with self.assertRaisesRegex(RuntimeError, 'idle connection'):
                    with self.tenant.tenant_transaction(db, self.schema, self.a):
                        self.fail('Unexpected nested tenant transaction.')

    def test_same_company_delivery_edit_and_rollback(self):
        with closing(self.connect(self.a)) as db:
            with self.tenant.tenant_transaction(db, self.schema, self.a, writable=True):
                self.assertEqual(1, db.execute('UPDATE order_delivery_details SET note=%s WHERE order_id=%s',
                                               ('approved local note', self.order)).rowcount)
            with self.assertRaisesRegex(RuntimeError, 'rollback fixture'), self.tenant.tenant_transaction(
                    db, self.schema, self.a, writable=True):
                db.execute('UPDATE order_delivery_details SET note=%s WHERE order_id=%s',
                           ('never committed', self.order))
                raise RuntimeError('rollback fixture')
            with self.tenant.tenant_transaction(db, self.schema, self.a):
                self.assertEqual([{'note': 'approved local note'}], self.rows(
                    db, 'SELECT note FROM order_delivery_details WHERE order_id=%s', self.order))

    def test_protected_relations_and_financial_mutations_are_denied(self):
        with closing(self.connect(self.a)) as db:
            for query in ('SELECT id FROM users', 'SELECT * FROM outbox', 'SELECT * FROM commands',
                          'SELECT actor FROM audit', 'UPDATE products SET price=price+1',
                          "UPDATE tenant_bindings SET company='other'", 'TRUNCATE order_delivery_details'):
                with self.subTest(query=query), self.assertRaises(self.postgres.DatabaseError) as rejected:
                    with self.tenant.tenant_transaction(db, self.schema, self.a, writable=True):
                        db.execute(query)
                self.assertEqual('42501', rejected.exception.sqlstate)

    def test_policy_provisioning_rejects_rebinding_and_extra_privileges(self):
        from psycopg import sql

        a_login = self.roles[self.a][0]
        extra_login = self.roles[None][0]
        self.assertEqual('already_bound', self.tenant.bind_role(self.dsn, self.schema, a_login, self.a))
        with self.assertRaisesRegex(ValueError, 'cannot be rebound'):
            self.tenant.bind_role(self.dsn, self.schema, a_login, self.b)
        with self.assertRaisesRegex(ValueError, 'unprivileged'):
            self.tenant.bind_role(self.dsn, self.schema, self.admin_role, self.a)
        with closing(self.postgres.connect(self.dsn, self.schema)) as admin, self.postgres.write(admin):
            admin.execute(sql.SQL('GRANT SELECT ON users TO {}').format(sql.Identifier(extra_login)))
        with self.assertRaisesRegex(ValueError, 'fresh login'):
            self.tenant.bind_role(self.dsn, self.schema, extra_login, self.a)

    def test_populated_002_upgrades_to_003_without_data_drift(self):
        from madar import postgres_sales_migration as sales

        schema = 'madar_pilot_sales_' + uuid4().hex
        self.assertEqual(2, self.postgres.initialize_sales(self.dsn, schema))
        before = sales.apply_snapshot(self.snapshot, self.dsn, schema)
        self.assertEqual(3, self.postgres.initialize_sales_rls(self.dsn, schema))
        after = sales.apply_snapshot(self.snapshot, self.dsn, schema)
        self.assertEqual('already_imported', after['status'])
        self.assertEqual(before['tables'], after['tables'])
        self.assertEqual(before['verification'], after['verification'])
