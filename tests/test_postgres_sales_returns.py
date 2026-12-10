import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, sales_returns, server
from test_postgres_sales_migration import SalesFixture


class ReturnFixture(SalesFixture):
    def seed_returns(self):
        self.seed()
        self.sales_only = self.snapshot
        self.snapshot = self.sales_only.with_name('returns.sqlite3')
        self.return_ids = {}
        with closing(core.connect(self.live)) as db, core.write(db):
            for company, email, qty, sellable in ((self.a, 'a@example.test', 2, 1),
                                                  (self.b, 'b@example.test', 1, 0)):
                owner = core.one(db, 'SELECT id,master FROM users WHERE email=?', email)
                order = core.one(db, "SELECT * FROM orders WHERE company=? AND status='invoiced'", company)
                identifier = sales_returns.request_return(db, company, owner, order, {'qty': qty})['id']
                sales_returns.advance(db, company, owner, identifier, 'approve', {})
                payload = {'sellable_qty': sellable}
                command = str(uuid4())
                for _ in range(2):
                    result = core.command(db, company, owner, command, 'receive-return', payload,
                                          lambda: sales_returns.advance(db, company, owner, identifier, 'receive', payload))
                    self.assertEqual('received', result['status'])
                self.return_ids[company] = identifier
        operations.snapshot(self.live, self.snapshot)


class ReturnSourceTests(ReturnFixture, unittest.TestCase):
    def setUp(self):
        self.seed_returns()

    def test_source_reconciles_customer_credit_and_only_sellable_stock(self):
        before = self.digest()
        result = sales.preflight(self.snapshot, include_returns=True)
        self.assertEqual('dry_run', result['status'])
        self.assertEqual(2, result['tables']['sales_returns']['rows'])
        a = result['companies'][self.a]
        b = result['companies'][self.b]
        self.assertEqual((-600, 600), (a['customers'][self.customer_a], a['cash']))
        self.assertEqual((0, 0), (b['customers'][self.customer_b], b['cash']))
        self.assertEqual({'stock':19, 'reserved':3}, a['products'][self.product_a])
        self.assertEqual({'stock':11, 'reserved':0}, b['products'][self.product_b])
        self.assertEqual({'debit':1900, 'credit':0}, a['accounts']['SALES_RETURNS'])
        one = a['returns'][self.return_ids[self.a]]
        self.assertEqual((self.order, self.customer_a, 2, 1, 1, 1900),
                         tuple(one[k] for k in ('order_id','customer','qty','sellable_qty','damaged_qty','journal_amount')))
        self.assertEqual((0, 1), tuple(b['returns'][self.return_ids[self.b]][k]
                                      for k in ('sellable_qty','damaged_qty')))
        self.assertEqual(before, self.digest())
        with self.assertRaisesRegex(ValueError, 'populated tables: sales_returns'):
            sales.preflight(self.snapshot)

    def test_pending_return_or_unauthorized_destination_is_outside_slice(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("""UPDATE sales_returns SET status='pending',received_at=NULL,sellable_qty=NULL
                          WHERE company=?""", (self.a,))
        with self.assertRaisesRegex(ValueError, 'valid received document'):
            sales.preflight(self.snapshot, include_returns=True)
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("""UPDATE sales_returns SET status='received',received_at=CURRENT_TIMESTAMP,sellable_qty=1,
                          stock_rep=actor WHERE company=?""", (self.a,))
        with self.assertRaisesRegex(ValueError, 'valid received document'):
            sales.preflight(self.snapshot, include_returns=True)

    def test_cumulative_over_return_and_journal_mismatch_are_blocked(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("""INSERT INTO sales_returns(company,id,order_id,actor,qty,amount,status,created,
                             received_at,sellable_qty,stock_rep)
                          SELECT company,'extra-fixture',order_id,actor,qty,amount,status,created,
                             received_at,sellable_qty,stock_rep FROM sales_returns WHERE company=?""", (self.a,))
        with self.assertRaisesRegex(ValueError, 'Cumulative return quantity'):
            sales.preflight(self.snapshot, include_returns=True)
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("DELETE FROM sales_returns WHERE id='extra-fixture'")
            db.execute("UPDATE journal SET amount=amount+1 WHERE company=? AND kind='sale_return'", (self.a,))
        with self.assertRaisesRegex(ValueError, 'dry run requires review'):
            sales.preflight(self.snapshot, include_returns=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'PostgreSQL source DSN is required')
class ReturnPostgreSQLTests(ReturnFixture, unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_returns_' + uuid4().hex
        self.seed_returns()

    def connect(self, dsn=None):
        return self.pg.connect(dsn or self.dsn, self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot, self.dsn, self.schema, include_returns=True)

    def roles(self, dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo

        roles, logins = {}, {}
        with closing(self.connect(dsn)) as admin, self.pg.write(admin):
            for company in (self.a, self.b):
                name = 'madar_returns_' + uuid4().hex
                password = uuid4().hex
                admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(
                    sql.Identifier(name), sql.Literal(password)))
                roles[company] = name
                logins[company] = make_conninfo(dsn, user=name, password=password)
        return roles, logins

    def test_real_import_concurrency_and_replay_preserve_history(self):
        self.assertEqual(4, self.pg.initialize_sales_returns(self.dsn, self.schema))
        before = self.digest()
        ready = Barrier(2)

        def migrate():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(migrate) for _ in range(2)]
            results = [job.result(timeout=10) for job in jobs]
        self.assertCountEqual(['imported','already_imported'], [result['status'] for result in results])
        expected = sales.preflight(self.snapshot, include_returns=True)
        with closing(self.connect()) as db, self.pg.read(db):
            self.assertEqual(expected['companies'], sales.target_metrics(db, include_returns=True))
            entry = self.pg.one(db, 'SELECT * FROM sales_account_entries WHERE company=%s AND ref=%s',
                                self.a, self.return_ids[self.a])
            self.assertEqual(('sale_return', self.customer_a, 0, 1900),
                             tuple(entry[k] for k in ('kind','customer','debit','credit')))
            document = self.pg.one(db, 'SELECT created,received_at,source_sequence FROM sales_returns WHERE id=%s',
                                   self.return_ids[self.a])
            self.assertGreaterEqual(document['received_at'], document['created'])
            self.assertEqual(1, document['source_sequence'])
        for result in results:
            self.assertEqual(expected['tables'], result['tables'])
        self.assertEqual(before, self.digest())

    def test_upgrade_preserves_existing_003_rows_and_role_grants_without_merge(self):
        from madar import postgres_tenant as tenant

        self.assertEqual(3, self.pg.initialize_sales_rls(self.dsn, self.schema))
        original = sales.apply_snapshot(self.sales_only, self.dsn, self.schema)
        roles, logins = self.roles(self.dsn)
        tenant.bind_role(self.dsn, self.schema, roles[self.a], self.a)
        with self.assertRaisesRegex(ValueError, 'version 4'):
            self.apply()
        ready = Barrier(2)

        def upgrade():
            ready.wait(timeout=5)
            return self.pg.initialize_sales_returns(self.dsn, self.schema)

        def bind():
            ready.wait(timeout=5)
            return tenant.bind_role(self.dsn, self.schema, roles[self.b], self.b)

        with ThreadPoolExecutor(max_workers=2) as pool:
            upgrading, binding = pool.submit(upgrade), pool.submit(bind)
            self.assertEqual(4, upgrading.result(timeout=10))
            self.assertEqual('bound', binding.result(timeout=10))
        self.assertEqual(4, self.pg.initialize_sales_returns(self.dsn, self.schema))
        replay = sales.apply_snapshot(self.sales_only, self.dsn, self.schema, include_returns=True)
        self.assertEqual('already_imported', replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['customers'],
                         replay['verification']['companies'][self.a]['customers'])
        with self.assertRaisesRegex(ValueError, 'No merge'):
            self.apply()
        for company, balance in ((self.a, 1300), (self.b, 300)):
            with closing(self.connect(logins[company])) as login, tenant.tenant_transaction(login, self.schema, company):
                self.assertEqual([], self.pg.rows(login, 'SELECT id FROM sales_return_check'))
                self.assertEqual(balance, self.pg.one(
                    login, 'SELECT SUM(debit-credit) AS value FROM sales_account_entries')['value'])

    def test_verification_failure_rolls_back_every_imported_row(self):
        from madar import postgres_migration as migration

        self.pg.initialize_sales_returns(self.dsn, self.schema)
        with closing(self.connect()) as db, self.pg.write(db):
            db.execute("""CREATE OR REPLACE VIEW sales_return_check WITH (security_invoker=true) AS
                          SELECT r.company,r.id,r.order_id,o.customer,o.product,r.qty,r.sellable_qty,
                                 r.qty-r.sellable_qty+1 AS damaged_qty,r.amount,j.amount AS journal_amount
                          FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
                          JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id""")
        with self.assertRaisesRegex(ValueError, 'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db, self.pg.read(db):
            state = migration.manifest(db, postgres=True, tables=sales.SALES_RETURN_TABLES)
            self.assertTrue(all(row['rows'] == 0 for row in state['tables'].values()))
            self.assertEqual({'last_value':1,'is_called':False}, self.pg.one(db,'SELECT last_value,is_called FROM audit_id_seq'))

    def test_postgresql_role_cannot_read_or_change_other_company_returns(self):
        from madar import postgres_tenant as tenant

        self.pg.initialize_sales_returns(self.dsn, self.schema)
        self.apply()
        roles, logins = self.roles(self.dsn)
        for company in (self.a, self.b):
            tenant.bind_role(self.dsn, self.schema, roles[company], company)
            other = self.b if company == self.a else self.a
            with closing(self.connect(logins[company])) as login:
                self.assertEqual([], self.pg.rows(login, 'SELECT id FROM sales_returns'))
                with tenant.tenant_transaction(login, self.schema, company):
                    self.assertEqual([{'id': self.return_ids[company]}], self.pg.rows(login, 'SELECT id FROM sales_return_check'))
                    self.assertEqual([], self.pg.rows(login, 'SELECT id FROM sales_returns WHERE company=%s', other))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(login, self.schema, company, writable=True):
                        login.execute('UPDATE sales_returns SET sellable_qty=0 WHERE company=%s', (other,))
                self.assertEqual('42501', denied.exception.sqlstate)
        with closing(self.connect()) as admin:
            with self.assertRaises(self.pg.DatabaseError) as invalid_reference, self.pg.write(admin):
                admin.execute('UPDATE sales_returns SET order_id=%s WHERE company=%s', (self.order, self.b))
            self.assertEqual('23503', invalid_reference.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'), 'PostgreSQL restore DSN is required')
    def test_restored_004_matches_existing_http_customer_and_inventory_contract(self):
        from madar import postgres_recovery as recovery

        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_sales_returns(self.dsn, self.schema)
        self.apply()
        bundle = self.snapshot.with_name('returns-pg-backup')
        recovery.backup(self.dsn, self.schema, bundle)
        self.assertEqual(4, json.loads((bundle / 'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored', recovery.restore(target, self.schema, bundle)['status'])
        self.assertEqual('already_restored', recovery.restore(target, self.schema, bundle)['status'])
        roles, logins = self.roles(target)
        self.assertEqual('activated', recovery.activate(target, self.schema, bundle, roles)['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema': self.schema, 'companies': logins}))
        with server.make_server(self.live, 0, postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                for company,email,customer,product,balance,stock in (
                    (self.a,'a@example.test',self.customer_a,self.product_a,-600,19),
                    (self.b,'b@example.test',self.customer_b,self.product_b,0,11),
                ):
                    with closing(HTTPConnection('127.0.0.1', http.server_port, timeout=5)) as client:
                        payload = json.dumps({'email':email,'password':'synthetic-fixture-only'})
                        client.request('POST', '/api/v1/login', payload, {'Content-Type':'application/json'})
                        response = client.getresponse()
                        self.assertEqual(200, response.status)
                        cookie = response.getheader('Set-Cookie').split(';',1)[0]
                        response.read()
                        prefix = f'/api/v1/companies/{company}'
                        client.request('GET', prefix + f'/customers/{customer}/statement', headers={'Cookie':cookie})
                        response = client.getresponse()
                        self.assertEqual(200, response.status)
                        statement = json.loads(response.read())
                        self.assertEqual(balance, statement['balance'])
                        self.assertEqual([self.return_ids[company]],
                                         [row['ref'] for row in statement['entries'] if row['kind']=='sale_return'])
                        client.request('GET', prefix + f'/products/{product}/inventory-ledger', headers={'Cookie':cookie})
                        response = client.getresponse()
                        self.assertEqual(200, response.status)
                        self.assertEqual(stock, json.loads(response.read())['current']['stock'])
            finally:
                http.shutdown()
                thread.join(timeout=5)
