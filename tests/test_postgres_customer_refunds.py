import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, server, treasury
from test_postgres_sales_returns import ReturnFixture


class RefundFixture(ReturnFixture):
    def seed_refunds(self):
        self.seed_returns()
        self.with_returns = self.snapshot
        self.snapshot = self.with_returns.with_name('refunds.sqlite3')
        self.refunds = {}
        with closing(core.connect(self.live)) as db, core.write(db):
            for company, customer, email, amount in ((self.a,self.customer_a,'a@example.test',200),
                                                     (self.b,self.customer_b,'b@example.test',50)):
                owner = core.one(db, 'SELECT id,master FROM users WHERE email=?', email)
                if company == self.b:
                    core.receive(db, company, owner, 'owner', customer, {'amount':120})
                payload = {'amount':amount, 'reason':'synthetic customer refund'}
                key = str(uuid4())

                def post():
                    return treasury.refund_customer(db, company, owner, customer, payload)

                first = core.command(db, company, owner, key, 'customer-refund', payload, post)
                replay = core.command(db, company, owner, key, 'customer-refund', payload, post)
                self.assertEqual(first, replay)
                self.refunds[company] = first['id']
        operations.snapshot(self.live, self.snapshot)


class RefundSourceTests(RefundFixture, unittest.TestCase):
    def setUp(self):
        self.seed_refunds()

    def test_refund_reconciles_customer_and_cash_without_inventory_effect(self):
        digest = self.digest()
        before = sales.preflight(self.with_returns, include_returns=True)
        actual = sales.preflight(self.snapshot, include_refunds=True)
        self.assertEqual(2, actual['tables']['customer_refunds']['rows'])
        for company, customer, amount, previous, current in (
            (self.a,self.customer_a,200,600,400), (self.b,self.customer_b,50,120,70)
        ):
            balance = actual['companies'][company]
            self.assertEqual((-current, current), (balance['customers'][customer], balance['cash']))
            self.assertEqual(before['companies'][company]['products'], balance['products'])
            self.assertEqual(before['companies'][company]['returns'], balance['returns'])
            self.assertEqual({'customer':customer,'amount':amount,'journal_amount':amount,
                              'cash_before':previous,'cash_after':current,
                              'customer_before':-previous,'customer_after':-current},
                             balance['refunds'][self.refunds[company]])
        self.assertEqual(before['tables']['moves'], actual['tables']['moves'])
        self.assertEqual(digest, self.digest())
        with self.assertRaisesRegex(ValueError, 'populated tables: customer_refunds'):
            sales.preflight(self.snapshot, include_returns=True)

    def test_refund_posted_before_credit_and_cash_is_rejected(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("UPDATE journal SET rowid=-1 WHERE company=? AND kind='customer_refund'", (self.a,))
        with self.assertRaisesRegex(ValueError, 'exceeds the customer credit or the main cash'):
            sales.preflight(self.snapshot, include_refunds=True)

    def test_journal_mismatch_is_rejected(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("UPDATE journal SET amount=amount-1 WHERE company=? AND kind='customer_refund'", (self.a,))
        with self.assertRaisesRegex(ValueError, 'dry run requires review'):
            sales.preflight(self.snapshot, include_refunds=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'PostgreSQL source DSN is required')
class RefundPostgreSQLTests(RefundFixture, unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_refunds_' + uuid4().hex
        self.seed_refunds()

    def connect(self, dsn=None):
        return self.pg.connect(dsn or self.dsn, self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot, self.dsn, self.schema, include_refunds=True)

    def role(self, dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name, password = 'madar_refunds_' + uuid4().hex, uuid4().hex
        with closing(self.connect(dsn)) as admin, self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name, make_conninfo(dsn,user=name,password=password)

    def test_postgresql_matches_before_and_after_balances_and_replays_once(self):
        self.assertEqual(5, self.pg.initialize_sales_refunds(self.dsn,self.schema))
        before = self.digest()
        expected = sales.preflight(self.snapshot, include_refunds=True)
        ready = Barrier(2)

        def migrate():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(migrate) for _ in range(2)]
            results = [job.result(timeout=10) for job in jobs]
        self.assertCountEqual(['imported','already_imported'], [result['status'] for result in results])
        for result in results:
            self.assertEqual(expected['companies'], result['verification']['companies'])
            self.assertEqual(expected['tables'], result['tables'])
        with closing(self.connect()) as db, self.pg.read(db):
            self.assertEqual([{'customer':self.customer_a,'debit':200,'credit':0}], self.pg.rows(db, """
                SELECT customer,debit,credit FROM sales_account_entries WHERE company=%s AND kind='customer_refund'
            """, self.a))
            self.assertEqual([{'debit':'AR','credit':'CASH','amount':200}], self.pg.rows(db, """
                SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='customer_refund'
            """, self.a))
        self.assertEqual(before,self.digest())

    def test_wrong_refund_projection_rolls_back_whole_import(self):
        from madar import postgres_migration as migration
        self.pg.initialize_sales_refunds(self.dsn,self.schema)
        with closing(self.connect()) as db, self.pg.write(db):
            db.execute('ALTER VIEW sales_refund_check RENAME TO original_refund_check')
            db.execute("""CREATE VIEW sales_refund_check AS
                          SELECT company,id,customer,amount,journal_amount,cash_before,cash_after+0.5 AS cash_after,
                                 customer_before,customer_after FROM original_refund_check""")
        with self.assertRaisesRegex(ValueError, 'fractional minor units'):
            self.apply()
        with closing(self.connect()) as db, self.pg.read(db):
            report = migration.manifest(db, postgres=True, tables=sales.SALES_REFUND_TABLES)
            self.assertTrue(all(row['rows']==0 for row in report['tables'].values()))
            self.assertEqual({'last_value':1,'is_called':False}, self.pg.one(db, 'SELECT last_value,is_called FROM audit_id_seq'))

    def test_upgrade_preserves_existing_004_and_grants_scoped_refund_projection(self):
        from madar import postgres_tenant as tenant
        self.assertEqual(4, self.pg.initialize_sales_returns(self.dsn,self.schema))
        with self.assertRaisesRegex(ValueError, 'version 5'):
            self.apply()
        sales.apply_snapshot(self.with_returns,self.dsn,self.schema,include_returns=True)
        name, login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(5, self.pg.initialize_sales_refunds(self.dsn,self.schema))
        self.assertEqual(5, self.pg.initialize_sales_refunds(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.with_returns,self.dsn,self.schema,include_refunds=True)
        self.assertEqual('already_imported',replay['status'])
        with self.assertRaisesRegex(ValueError, 'No merge'):
            self.apply()
        with closing(self.connect(login)) as db, tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_refund_check'))
            self.assertEqual(-600,self.pg.one(db,'SELECT SUM(debit-credit) AS balance FROM sales_account_entries')['balance'])

    def test_isolates_refunds_and_protects_reasons_and_writes(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_refunds(self.dsn,self.schema)
        self.apply()
        for company, other in ((self.a,self.b),(self.b,self.a)):
            name, login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_refund_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'id':self.refunds[company]}],self.pg.rows(db,'SELECT id FROM sales_refund_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM customer_refunds WHERE company=%s',other))
                for query in ('SELECT reason FROM customer_refunds','UPDATE customer_refunds SET amount=1'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(query)
                    self.assertEqual('42501',denied.exception.sqlstate)
        with closing(self.connect()) as admin:
            with self.assertRaises(self.pg.DatabaseError) as denied,self.pg.write(admin):
                admin.execute('UPDATE customer_refunds SET customer=%s WHERE company=%s',(self.customer_b,self.a))
            self.assertEqual('23503',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'), 'PostgreSQL restore DSN is required')
    def test_restored_refund_matches_http_statement_and_unchanged_inventory(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_sales_refunds(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('refunds-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(5,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles, logins = {}, {}
        for company in (self.a,self.b):
            roles[company],logins[company] = self.role(target)
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,roles)['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':logins}))
        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                for company,email,customer,product,balance,stock in (
                    (self.a,'a@example.test',self.customer_a,self.product_a,-400,19),
                    (self.b,'b@example.test',self.customer_b,self.product_b,-70,11)
                ):
                    with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                        payload = json.dumps({'email':email,'password':'synthetic-fixture-only'})
                        client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
                        response = client.getresponse()
                        self.assertEqual(200,response.status)
                        cookie = response.getheader('Set-Cookie').split(';',1)[0]
                        response.read()
                        prefix = f'/api/v1/companies/{company}'
                        client.request('GET',prefix+f'/customers/{customer}/statement',headers={'Cookie':cookie})
                        response = client.getresponse()
                        self.assertEqual(200,response.status)
                        statement = json.loads(response.read())
                        self.assertEqual(balance,statement['balance'])
                        self.assertEqual([self.refunds[company]],
                                         [row['ref'] for row in statement['entries'] if row['kind']=='customer_refund'])
                        client.request('GET',prefix+f'/products/{product}/inventory-ledger',headers={'Cookie':cookie})
                        response = client.getresponse()
                        self.assertEqual(200,response.status)
                        self.assertEqual(stock,json.loads(response.read())['current']['stock'])
            finally:
                http.shutdown()
                thread.join(timeout=5)
