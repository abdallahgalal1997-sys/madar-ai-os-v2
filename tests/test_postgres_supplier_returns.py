import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, server, supplier_accounts, supplier_returns
from test_postgres_supplier_payments import SupplierPaymentFixture


class SupplierReturnFixture(SupplierPaymentFixture):
    def seed_supplier_returns(self):
        self.seed_supplier_payments()
        self.before_supplier_returns = self.snapshot
        self.snapshot = self.before_supplier_returns.with_name('supplier-returns.sqlite3')
        self.billed, self.unbilled_return = {}, {}
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,suffix,qty,credit in ((self.a,'a',2,180),(self.b,'b',1,30)):
                owner = core.one(db,'SELECT id,master FROM users WHERE email=?',suffix+'@example.test')
                linked = self.receipts[company][0]
                data = {'qty':qty,'amount':credit,'credit_ref':'synthetic-credit'}
                key = str(uuid4())
                for _ in range(2):
                    entry = core.command(db,company,owner,key,'supplier-return',data,
                                         lambda:supplier_returns.post(db,company,owner,linked,data))
                self.billed[company] = entry['id']
                self.unbilled_return[company] = supplier_returns.post_unbilled(db,company,owner,self.unbilled[company],
                                                     {'qty':1,'reason':'synthetic pre-invoice return'})['id']
                if company == self.a:
                    supplier_accounts.invoice(db,company,owner,self.unbilled[company],
                                              {'amount':100,'invoice_ref':'synthetic-after-return'})
                    self.later_payment = supplier_accounts.pay(db,company,owner,self.suppliers[company],{'amount':40})['id']
        operations.snapshot(self.live,self.snapshot)


class SupplierReturnSourceTests(SupplierReturnFixture,unittest.TestCase):
    def setUp(self):
        self.seed_supplier_returns()

    def test_returns_change_stock_and_only_billed_return_changes_supplier_balance(self):
        digest = self.digest()
        plan = sales.preflight(self.snapshot,include_supplier_returns=True)
        self.assertEqual(2,plan['tables']['supplier_returns']['rows'])
        self.assertEqual(2,plan['tables']['unbilled_supplier_returns']['rows'])
        for company,product,stock,due,credit,cash in (
            (self.a,self.product_a,28,380,180,190),(self.b,self.product_b,14,20,30,20)
        ):
            row = plan['companies'][company]
            self.assertEqual(stock,row['products'][product]['stock'])
            self.assertEqual(due,row['suppliers'][self.suppliers[company]])
            self.assertEqual(cash,row['cash'])
            self.assertEqual(credit,row['supplier_returns']['billed:'+self.billed[company]]['posted_amount'])
            self.assertIsNone(row['supplier_returns']['unbilled:'+self.unbilled_return[company]]['posted_amount'])
            self.assertEqual(1,row['purchase_receipts'][self.unbilled[company]]['invoiceable_qty'])
        company = plan['companies'][self.a]
        self.assertEqual(1,company['supplier_invoices'][self.unbilled[self.a]]['qty'])
        self.assertEqual(100,company['supplier_invoices'][self.unbilled[self.a]]['receipt_value'])
        self.assertEqual(420,company['supplier_payments'][self.later_payment]['supplier_before'])
        self.assertEqual(digest,self.digest())

    def test_rejects_returns_exceeding_quantity_or_consolidated_invoice_credit(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE supplier_returns SET qty=5 WHERE id=?',(self.billed[self.a],))
            db.execute('UPDATE products SET stock=stock-3 WHERE company=? AND id=?',(self.a,self.product_a))
        with self.assertRaisesRegex(ValueError,'exceed the received quantity'):
            sales.preflight(self.snapshot,include_supplier_returns=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE products SET stock=stock+3 WHERE company=? AND id=?',(self.a,self.product_a))
            db.execute('UPDATE supplier_returns SET qty=2,amount=901 WHERE id=?',(self.billed[self.a],))
            db.execute("UPDATE journal SET amount=901 WHERE kind='supplier_return' AND ref=?",(self.billed[self.a],))
        with self.assertRaisesRegex(ValueError,'credits exceed the invoice'):
            sales.preflight(self.snapshot,include_supplier_returns=True)

    def test_rejects_unclear_unbilled_chronology_and_payment_above_return_adjusted_liability(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE audit SET action='synthetic.unverified' WHERE company=? AND subject=?",
                       (self.a,self.unbilled_return[self.a]))
        with self.assertRaisesRegex(ValueError,'evidence that it preceded'):
            sales.preflight(self.snapshot,include_supplier_returns=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE audit SET action='unbilled_supplier_return.posted' WHERE company=? AND subject=?",
                       (self.a,self.unbilled_return[self.a]))
            db.execute('UPDATE supplier_returns SET amount=590 WHERE id=?',(self.billed[self.a],))
            db.execute("UPDATE journal SET amount=590 WHERE kind='supplier_return' AND ref=?",(self.billed[self.a],))
        with self.assertRaisesRegex(ValueError,'supplier liability at posting'):
            sales.preflight(self.snapshot,include_supplier_returns=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class SupplierReturnPostgreSQLTests(SupplierReturnFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_supply_returns_'+uuid4().hex
        self.seed_supplier_returns()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_supplier_returns=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_supply_ret_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_reconciles_both_returns_once(self):
        self.assertEqual(10,self.pg.initialize_supplier_returns(self.dsn,self.schema))
        ready = Barrier(2)

        def run():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            results = [job.result(timeout=12) for job in jobs]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_supplier_returns=True)
        for item in results:
            self.assertEqual(expected['companies'],item['verification']['companies'])
            self.assertEqual(expected['tables'],item['tables'])
        with closing(self.connect()) as db,self.pg.read(db):
            self.assertEqual([{'debit':'AP','credit':'PURCHASES_CLEARING','amount':180}],self.pg.rows(db,
                "SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='supplier_return'",self.a))
            self.assertEqual([],self.pg.rows(db,'SELECT ref FROM journal WHERE ref=%s',self.unbilled_return[self.a]))

    def test_supplier_return_projection_error_rolls_back_whole_import(self):
        from madar import postgres_migration
        self.pg.initialize_supplier_returns(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_stock_check RENAME TO original_stock_check')
            db.execute('CREATE VIEW sales_stock_check AS SELECT company,id,stock+1 AS stock,reserved '
                       'FROM original_stock_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.SUPPLIER_RETURN_TABLES)
            self.assertTrue(all(item['rows']==0 for item in manifest['tables'].values()))

    def test_009_upgrade_preserves_bound_roles_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_supplier_payments(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 10'):
            self.apply()
        original = sales.apply_snapshot(self.before_supplier_returns,self.dsn,self.schema,include_supplier_payments=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(10,self.pg.initialize_supplier_returns(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_supplier_returns,self.dsn,self.schema,include_supplier_returns=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['suppliers'],
                         replay['verification']['companies'][self.a]['suppliers'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_supplier_return_check'))

    def test_supplier_return_roles_are_company_scoped_and_cannot_write(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_supplier_returns(self.dsn,self.schema)
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_supplier_return_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertCountEqual([{'id':self.billed[company]},{'id':self.unbilled_return[company]}],
                                          self.pg.rows(db,'SELECT id FROM sales_supplier_return_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_supplier_return_check WHERE company=%s',other))
                for action in ('SELECT reason FROM unbilled_supplier_returns','UPDATE supplier_returns SET qty=1'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(action)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_010_matches_supplier_statement_and_inventory(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_supplier_returns(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('supplier-returns-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(10,json.loads((bundle/'manifest.json').read_text())['schema_version'])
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
            amounts = sales.target_metrics(db,include_supplier_returns=True)
        self.assertEqual(190,amounts[self.a]['cash'])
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
                    self.assertEqual(28,json.loads(response.read())['current']['stock'])
                    path = f'/api/v1/companies/{self.a}/suppliers/{self.suppliers[self.a]}/statement'
                    client.request('GET',path,headers={'Cookie':cookie})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    self.assertEqual(str(amounts[self.a]['suppliers'][self.suppliers[self.a]]),
                                     json.loads(response.read())['balance'])
            finally:
                http.shutdown()
                thread.join(timeout=5)
