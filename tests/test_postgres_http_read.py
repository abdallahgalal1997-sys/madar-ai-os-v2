import json
import os
import unittest
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from threading import Thread
from uuid import uuid4

from madar import core, operations, server
from test_postgres_sales_migration import SalesFixture


PASSWORD = 'synthetic-fixture-only'


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'PostgreSQL source and restored cluster DSNs are required for the HTTP drill')
class PostgreSQLHTTPReadTests(SalesFixture, unittest.TestCase):
    def setUp(self):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_recovery, postgres_sales_migration, postgres_storage

        self.pg = postgres_storage
        source_dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.target_dsn = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.schema = 'madar_pilot_read_' + uuid4().hex
        self.seed()
        with closing(core.connect(self.live)) as db, core.write(db):
            owner = core.one(db, "SELECT id,master FROM users WHERE email='a@example.test'")
            self.rep = core.add_member(db, self.a, owner, {'email': 'rep@example.test',
                                       'password': PASSWORD, 'role': 'rep'})['id']
            self.other_rep = core.add_member(db, self.a, owner, {'email': 'other-rep@example.test',
                                             'password': PASSWORD, 'role': 'rep'})['id']
            accountant = core.add_member(db, self.a, owner, {'email': 'account@example.test',
                                         'password': PASSWORD, 'role': 'accountant'})['id']
            db.execute("INSERT INTO members(company,user_id,role) VALUES (?,?,'accountant')", (self.b, accountant))
            db.execute('UPDATE customers SET rep=? WHERE company=? AND id=?', (self.rep, self.a, self.customer_a))
            db.execute("UPDATE journal SET posted_at='2026-12-02 08:00:00' WHERE kind='invoice'")
            db.execute("UPDATE journal SET posted_at='2026-12-01 21:45:00' WHERE kind='receipt'")
        capture = self.snapshot.with_name('http-backup.sqlite3')
        bundle = self.snapshot.with_name('pg-bundle')
        self.config = self.snapshot.with_name('pg-read.json')
        operations.snapshot(self.live, capture)
        self.assertEqual(3, self.pg.initialize_sales_rls(source_dsn, self.schema))
        self.assertEqual('imported', postgres_sales_migration.apply_snapshot(capture, source_dsn, self.schema)['status'])
        self.assertEqual('backed_up', postgres_recovery.backup(source_dsn, self.schema, bundle)['status'])
        self.assertEqual('restored', postgres_recovery.restore(self.target_dsn, self.schema, bundle)['status'])
        bindings = {}
        self.logins = {}
        with closing(self.pg.connect(self.target_dsn, self.schema)) as admin, self.pg.write(admin):
            for company in (self.a, self.b):
                login, password = 'madar_http_' + uuid4().hex, uuid4().hex
                admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(
                    sql.Identifier(login), sql.Literal(password)))
                bindings[company] = login
                self.logins[company] = make_conninfo(self.target_dsn, user=login, password=password)
        self.assertEqual('activated', postgres_recovery.activate(self.target_dsn, self.schema, bundle, bindings)['status'])
        self.configure(self.logins)

    def configure(self, companies):
        self.config.touch(mode=0o600, exist_ok=True)
        self.config.write_text(json.dumps({'schema': self.schema, 'companies': companies}))

    @contextmanager
    def serve(self, enabled=True):
        http = server.make_server(self.live, 0, postgres_read_config=self.config if enabled else None)
        with http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                yield http.server_port
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def request(self, port, path, cookie=None, payload=None):
        headers = {'Cookie': cookie} if cookie else {}
        if payload is not None:
            headers['Content-Type'] = 'application/json'
            headers['Idempotency-Key'] = str(uuid4())
        with closing(HTTPConnection('127.0.0.1', port, timeout=5)) as connection:
            connection.request('POST' if payload is not None else 'GET', path,
                               json.dumps(payload) if payload is not None else None, headers)
            response = connection.getresponse()
            return response.status, json.loads(response.read()), response.getheader('Set-Cookie')

    def login(self, port, email):
        status, _, cookie = self.request(port, '/api/v1/login', payload={'email': email, 'password': PASSWORD})
        self.assertEqual(200, status)
        return cookie.split(';', 1)[0]

    def statement_path(self, company=None, customer=None):
        return f'/api/v1/companies/{company or self.a}/customers/{customer or self.customer_a}/statement'

    def inventory_path(self, company=None, product=None):
        return f'/api/v1/companies/{company or self.a}/products/{product or self.product_a}/inventory-ledger'

    def test_full_period_and_inventory_match_default_http_responses(self):
        paths = (self.statement_path(), self.statement_path()+'?from=2026-12-02&to=2026-12-02',
                 self.inventory_path()+'?from=2026-01-01&to=2026-12-31')
        with self.serve(False) as port:
            cookie = self.login(port, 'a@example.test')
            expected = [self.request(port, path, cookie)[:2] for path in paths]
        with self.serve() as port:
            for email in ('a@example.test', 'account@example.test'):
                with self.subTest(email=email):
                    cookie = self.login(port, email)
                    self.assertEqual(expected, [self.request(port, path, cookie)[:2] for path in paths])
        self.assertTrue(all(code == 200 for code, _ in expected))
        self.assertEqual(1300, expected[0][1]['balance'])
        self.assertEqual([1900, 1300], [entry['balance'] for entry in expected[0][1]['entries']])
        self.assertEqual(-600, expected[1][1]['period']['opening'])
        self.assertEqual([1900], [entry['debit'] for entry in expected[1][1]['entries']])
        self.assertEqual({'stock': 18, 'reserved': 3, 'available': 15}, expected[2][1]['current'])

    def test_one_cookie_switches_between_companies_without_data_leak(self):
        with self.serve() as port:
            cookie = self.login(port, 'account@example.test')
            a_statement = self.statement_path()
            b_statement = self.statement_path(self.b, self.customer_b)
            for path, expected in ((a_statement, 1300), (b_statement, 300), (a_statement, 1300)):
                status, body, _ = self.request(port, path, cookie)
                self.assertEqual((200, expected), (status, body['balance']))
            self.assertEqual(404, self.request(port, self.statement_path(self.a, self.customer_b), cookie)[0])
            self.assertEqual(404, self.request(port, self.inventory_path(self.a, self.product_b), cookie)[0])

    def test_rep_sees_assigned_customer_and_own_location_only(self):
        with self.serve() as port:
            cookie = self.login(port, 'rep@example.test')
            self.assertEqual(1300, self.request(port, self.statement_path(), cookie)[1]['balance'])
            self.assertEqual((403, {'error': 'forbidden'}),
                             self.request(port, self.inventory_path(), cookie)[:2])
            self.assertEqual(404, self.request(port, self.inventory_path()+'?location='+self.other_rep, cookie)[0])
            status, body, _ = self.request(port, self.inventory_path()+'?location='+self.rep, cookie)
            self.assertEqual((200, {'stock': 0, 'reserved': 0, 'available': 0}), (status, body['current']))
            wrong_cookie = self.login(port, 'other-rep@example.test')
            self.assertEqual((404, {'error': 'customer_not_found'}),
                             self.request(port, self.statement_path(), wrong_cookie)[:2])

    def test_wrong_login_and_missing_database_fail_only_after_sqlite_authorization(self):
        from psycopg.conninfo import make_conninfo

        invalid_dsn = make_conninfo(self.logins[self.a], dbname='absent_' + uuid4().hex)
        for kind, dsn in (('other-company', self.logins[self.b]), ('missing-database', invalid_dsn),
                          ('administrator', self.target_dsn)):
            with self.subTest(kind=kind):
                self.configure({self.a: dsn})
                with self.serve() as port:
                    a = self.login(port, 'a@example.test')
                    b = self.login(port, 'b@example.test')
                    self.assertEqual(401, self.request(port, self.statement_path())[0])
                    self.assertEqual(404, self.request(port, self.statement_path(), b)[0])
                    self.assertEqual(400, self.request(port, self.statement_path()+'?from=invalid', a)[0])
                    self.assertEqual((503, {'error': 'postgres_pilot_unavailable'}),
                                     self.request(port, self.statement_path(), a)[:2])
                    self.assertEqual((503, {'error': 'postgres_pilot_unavailable'}),
                                     self.request(port, self.inventory_path(), a)[:2])
                    self.assertEqual(200, self.request(port, self.statement_path(self.b, self.customer_b), b)[0])

    def test_finance_or_stock_differences_return_no_pilot_numbers(self):
        with closing(self.pg.connect(self.target_dsn, self.schema)) as admin, self.pg.write(admin):
            admin.execute("UPDATE journal SET amount=amount+1 WHERE company=%s AND kind='receipt'", (self.a,))
            admin.execute('UPDATE products SET stock=stock+1 WHERE company=%s AND id=%s', (self.a, self.product_a))
        with self.serve() as port:
            owner = self.login(port, 'a@example.test')
            for path in (self.statement_path(), self.inventory_path()):
                self.assertEqual((503, {'error': 'postgres_pilot_mismatch'}), self.request(port, path, owner)[:2])
        with self.serve(False) as port:
            owner = self.login(port, 'a@example.test')
            self.assertEqual(1300, self.request(port, self.statement_path(), owner)[1]['balance'])
            self.assertEqual(18, self.request(port, self.inventory_path(), owner)[1]['current']['stock'])

    def test_existing_receipt_write_stays_on_sqlite_and_stale_read_is_rejected(self):
        with self.serve() as port:
            owner = self.login(port, 'a@example.test')
            path = self.statement_path().removesuffix('statement')+'receipts'
            status, _, _ = self.request(port, path, owner, {'amount': 100})
            self.assertEqual(200, status)
            self.assertEqual((503, {'error': 'postgres_pilot_mismatch'}),
                             self.request(port, self.statement_path(), owner)[:2])
        with self.serve(False) as port:
            owner = self.login(port, 'a@example.test')
            self.assertEqual(1200, self.request(port, self.statement_path(), owner)[1]['balance'])
        with closing(self.pg.connect(self.target_dsn, self.schema)) as admin, self.pg.read(admin):
            self.assertEqual(1, self.pg.one(admin, 'SELECT count(*) AS n FROM receipts WHERE company=%s', self.a)['n'])

    def test_configured_pilot_refuses_non_loopback_or_public_origin(self):
        with self.assertRaisesRegex(ValueError, 'loopback'):
            server.make_server(self.live, 0, bind='0.0.0.0', postgres_read_config=self.config)
        with self.assertRaisesRegex(ValueError, 'loopback'):
            server.make_server(self.live, 0, public_origin='https://example.test', postgres_read_config=self.config)

    def test_legacy_offset_near_cairo_midnight_keeps_default_and_rejects_filtered_mismatch(self):
        with closing(core.connect(self.live)) as db, core.write(db):
            db.execute("UPDATE journal SET posted_at='2026-12-01T23:45:00+02:00' WHERE kind='receipt'")
        filtered = self.statement_path()+'?from=2026-12-02&to=2026-12-02'
        with self.serve(False) as port:
            owner = self.login(port, 'a@example.test')
            status, body, _ = self.request(port, filtered, owner)
            self.assertEqual((200, 0), (status, body['period']['opening']))
        with self.serve() as port:
            owner = self.login(port, 'a@example.test')
            self.assertEqual(1300, self.request(port, self.statement_path(), owner)[1]['balance'])
            self.assertEqual((503, {'error': 'postgres_pilot_mismatch'}), self.request(port, filtered, owner)[:2])

    def test_disabled_database_row_security_blocks_pilot(self):
        with closing(self.pg.connect(self.target_dsn, self.schema)) as admin, self.pg.write(admin):
            admin.execute('ALTER TABLE journal DISABLE ROW LEVEL SECURITY')
        with self.serve() as port:
            owner = self.login(port, 'a@example.test')
            self.assertEqual((503, {'error': 'postgres_pilot_unavailable'}),
                             self.request(port, self.statement_path(), owner)[:2])
