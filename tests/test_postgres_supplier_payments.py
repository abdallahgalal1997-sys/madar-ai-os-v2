import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, server, supplier_accounts
from test_postgres_purchases import PurchaseFixture


class SupplierPaymentFixture(PurchaseFixture):
    def seed_supplier_payments(self):
        self.seed_purchases()
        self.before_supplier_payments = self.snapshot
        self.snapshot = self.before_supplier_payments.with_name('supplier-payments.sqlite3')
        self.supplier_payment_ids = {}
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,suffix,amounts in ((self.a,'a',(200,100)),(self.b,'b',(70,))):
                owner = core.one(db,'SELECT id,master FROM users WHERE email=?',suffix+'@example.test')
                identifiers = []
                for amount in amounts:
                    key = str(uuid4())
                    data = {'amount':amount,'note':'Synthetic payment'}

                    def pay():
                        return supplier_accounts.pay(db,company,owner,self.suppliers[company],data)

                    first = core.command(db,company,owner,key,'supplier-payment',data,pay)
                    self.assertEqual(first,core.command(db,company,owner,key,'supplier-payment',data,pay))
                    identifiers.append(first['id'])
                self.supplier_payment_ids[company] = identifiers
        operations.snapshot(self.live,self.snapshot)


class SupplierPaymentSourceTests(SupplierPaymentFixture,unittest.TestCase):
    def setUp(self):
        self.seed_supplier_payments()

    def test_supplier_liability_and_cash_fall_without_stock_movement(self):
        digest = self.digest()
        before = sales.preflight(self.before_supplier_payments,include_purchases=True)
        report = sales.preflight(self.snapshot,include_supplier_payments=True)
        self.assertEqual(3,report['tables']['supplier_payments']['rows'])
        self.assertEqual(before['tables']['moves'],report['tables']['moves'])
        for company,total_due,cash,before_due,before_cash in ((self.a,600,230,900,530),(self.b,50,20,120,90)):
            previous = before['companies'][company]
            after = report['companies'][company]
            supplier = self.suppliers[company]
            self.assertEqual(total_due,after['suppliers'][supplier])
            self.assertEqual(cash,after['cash'])
            for key in ('products','purchase_receipts','supplier_invoices','customers','custody'):
                self.assertEqual(previous[key],after[key])
            self.assertEqual((before_due,before_cash),
                tuple(after['supplier_payments'][self.supplier_payment_ids[company][0]][key]
                      for key in ('supplier_before','cash_before')))
            self.assertEqual((total_due,cash),
                tuple(after['supplier_payments'][self.supplier_payment_ids[company][-1]][key]
                      for key in ('supplier_after','cash_after')))
        self.assertEqual(digest,self.digest())
        with self.assertRaisesRegex(ValueError,'populated tables: supplier_payments'):
            sales.preflight(self.snapshot,include_purchases=True)

    def test_rejects_payment_before_recognition_and_over_liability(self):
        first = self.supplier_payment_ids[self.a][0]
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            sequence = core.one(db,'SELECT rowid AS seq FROM journal WHERE ref=? AND kind=?',first,'supplier_payment')['seq']
            db.execute('UPDATE journal SET rowid=-1 WHERE rowid=?',(sequence,))
        with self.assertRaisesRegex(ValueError,'supplier liability at posting'):
            sales.preflight(self.snapshot,include_supplier_payments=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE journal SET rowid=? WHERE rowid=-1',(sequence,))
            db.execute('UPDATE supplier_invoices SET amount=60 WHERE company=?',(self.b,))
            db.execute("UPDATE journal SET amount=60 WHERE company=? AND kind='supplier_invoice'",(self.b,))
        with self.assertRaisesRegex(ValueError,'supplier liability at posting'):
            sales.preflight(self.snapshot,include_supplier_payments=True)

    def test_rejects_insufficient_historical_cash_and_wrong_journal_amount(self):
        first = self.supplier_payment_ids[self.a][0]
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE supplier_payments SET amount=550 WHERE id=?',(first,))
            db.execute("UPDATE journal SET amount=550 WHERE ref=? AND kind='supplier_payment'",(first,))
        with self.assertRaisesRegex(ValueError,'main cash at posting'):
            sales.preflight(self.snapshot,include_supplier_payments=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE journal SET amount=200 WHERE ref=? AND kind='supplier_payment'",(first,))
        with self.assertRaisesRegex(ValueError,'dry run requires review'):
            sales.preflight(self.snapshot,include_supplier_payments=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class SupplierPaymentPostgreSQLTests(SupplierPaymentFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_supplier_payments_'+uuid4().hex
        self.seed_supplier_payments()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_supplier_payments=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_supplier_pay_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_preserves_payments_and_payable_balances(self):
        self.assertEqual(9,self.pg.initialize_supplier_payments(self.dsn,self.schema))
        ready = Barrier(2)

        def run():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            results = [job.result(timeout=12) for job in jobs]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_supplier_payments=True)
        for item in results:
            self.assertEqual(expected['companies'],item['verification']['companies'])
            self.assertEqual(expected['tables'],item['tables'])
        with closing(self.connect()) as db,self.pg.read(db):
            self.assertEqual([{'debit':'AP','credit':'CASH','amount':200},{'debit':'AP','credit':'CASH','amount':100}],
                self.pg.rows(db,"SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='supplier_payment' "
                                "ORDER BY source_sequence",self.a))
            self.assertEqual([],self.pg.rows(db,"SELECT ref FROM sales_account_entries WHERE kind='supplier_payment'"))

    def test_wrong_historical_cash_projection_rolls_back_every_row(self):
        from madar import postgres_migration
        self.pg.initialize_supplier_payments(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_supplier_payment_check RENAME TO original_supplier_payment_check')
            db.execute("""CREATE VIEW sales_supplier_payment_check AS
                          SELECT company,id,supplier,amount,posted_amount,cash_before+1 AS cash_before,
                                 cash_after,supplier_before,supplier_after FROM original_supplier_payment_check""")
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.SUPPLIER_PAYMENT_TABLES)
            self.assertTrue(all(item['rows']==0 for item in manifest['tables'].values()))

    def test_008_upgrade_preserves_existing_data_and_grants_without_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_purchases(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 9'):
            self.apply()
        original = sales.apply_snapshot(self.before_supplier_payments,self.dsn,self.schema,include_purchases=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(9,self.pg.initialize_supplier_payments(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_supplier_payments,self.dsn,self.schema,include_supplier_payments=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['suppliers'],
                         replay['verification']['companies'][self.a]['suppliers'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_supplier_payment_check'))

    def test_company_roles_cannot_access_other_payments_or_private_notes(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_supplier_payments(self.dsn,self.schema)
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM supplier_payments'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertCountEqual([{'id':item} for item in self.supplier_payment_ids[company]],
                                          self.pg.rows(db,'SELECT id FROM sales_supplier_payment_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM supplier_payments WHERE company=%s',other))
                for statement in ('SELECT note FROM supplier_payments','UPDATE supplier_payments SET amount=1'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)
        with closing(self.connect()) as admin:
            with self.assertRaises(self.pg.DatabaseError) as denied,self.pg.write(admin):
                admin.execute('UPDATE supplier_payments SET supplier=%s WHERE company=%s',
                              (self.suppliers[self.b],self.a))
            self.assertEqual('23503',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_009_matches_supplier_statement_and_unchanged_stock(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_supplier_payments(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('supplier-payments-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(9,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles,logins = {},{}
        for company in (self.a,self.b):
            roles[company],logins[company] = self.role(target)
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,roles)['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':logins}))
        with closing(self.connect(target)) as db,self.pg.read(db):
            amounts = sales.target_metrics(db,include_supplier_payments=True)
        self.assertEqual(230,amounts[self.a]['cash'])
        self.assertEqual(20,amounts[self.b]['cash'])
        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    payload = json.dumps({'email':'a@example.test','password':'synthetic-fixture-only'})
                    client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    cookie = response.getheader('Set-Cookie').split(';',1)[0]
                    response.read()
                    path = f'/api/v1/companies/{self.a}/products/{self.product_a}/inventory-ledger'
                    client.request('GET',path,headers={'Cookie':cookie})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    self.assertEqual(31,json.loads(response.read())['current']['stock'])
                    path = f'/api/v1/companies/{self.a}/suppliers/{self.suppliers[self.a]}/statement'
                    client.request('GET',path,headers={'Cookie':cookie})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    body = json.loads(response.read())
                    self.assertEqual(str(amounts[self.a]['suppliers'][self.suppliers[self.a]]),body['balance'])
                    self.assertEqual('600',body['balance'])
                    self.assertEqual(2,sum(row['kind']=='supplier_payment' for row in body['entries']))
            finally:
                http.shutdown()
                thread.join(timeout=5)
