import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, procurement, server, supplier_accounts
from test_postgres_expenses import ExpenseFixture


class PurchaseFixture(ExpenseFixture):
    def seed_purchases(self):
        self.seed_expenses()
        self.before_purchases = self.snapshot
        self.snapshot = self.before_purchases.with_name('purchases.sqlite3')
        self.suppliers, self.receipts, self.unbilled = {}, {}, {}
        with closing(core.connect(self.live)) as db, core.write(db):
            for company,suffix,product,lines,amount in (
                (self.a,'a',self.product_a,[(4,80),(6,90)],900),
                (self.b,'b',self.product_b,[(3,40)],120),
            ):
                owner = core.one(db,'SELECT id,master FROM users WHERE email=?',suffix+'@example.test')
                supplier = procurement.add_supplier(db,company,owner,{'name':'Synthetic source','phone':'000'})['id']
                self.suppliers[company] = supplier
                received = []
                for quantity,cost in lines:
                    data = {'product':product,'supplier':supplier,'qty':quantity,'unit_cost':cost}
                    key = str(uuid4())
                    for _ in range(2):
                        result = core.command(db,company,owner,key,'supplier-receipt',data,
                                              lambda:procurement.receive(db,company,owner,data))
                    received.append(result['id'])
                self.receipts[company] = received
                extra = procurement.add_supplier(db,company,owner,{'name':'Unbilled source'})['id']
                self.unbilled[company] = procurement.receive(db,company,owner,
                    {'product':product,'supplier':extra,'qty':2,'unit_cost':100})['id']
                self.assertEqual(0,supplier_accounts.balance(db,company,supplier))
                mid_stock = core.one(db,'SELECT stock FROM products WHERE company=? AND id=?',company,product)
                data = {'invoice_ref':'synthetic-invoice','amount':amount}
                if len(received)>1:
                    data['receipts'] = received

                    def issue():
                        return supplier_accounts.consolidated_invoice(db,company,owner,supplier,data)
                else:
                    def issue():
                        return supplier_accounts.invoice(db,company,owner,received[0],data)
                key = str(uuid4())
                for _ in range(2):
                    invoice = core.command(db,company,owner,key,'recognize-invoice',data,issue)
                    self.assertEqual(received[0],invoice['id'])
                self.assertEqual(mid_stock,core.one(db,'SELECT stock FROM products WHERE company=? AND id=?',company,product))
        operations.snapshot(self.live,self.snapshot)


class PurchaseSourceTests(PurchaseFixture,unittest.TestCase):
    def setUp(self):
        self.seed_purchases()

    def test_stock_and_supplier_liability_are_separate_and_unbilled_receipts_stay_open(self):
        digest = self.digest()
        previous = sales.preflight(self.before_purchases,include_expenses=True)
        plan = sales.preflight(self.snapshot,include_purchases=True)
        self.assertEqual(5,plan['tables']['supplier_receipts']['rows'])
        self.assertEqual(2,plan['tables']['supplier_invoices']['rows'])
        self.assertEqual(3,plan['tables']['supplier_invoice_receipts']['rows'])
        for company,product,stock,balance,qty,value in (
            (self.a,self.product_a,31,900,10,860),(self.b,self.product_b,16,120,3,120)
        ):
            company_plan = plan['companies'][company]
            self.assertEqual(stock,company_plan['products'][product]['stock'])
            self.assertEqual(balance,company_plan['suppliers'][self.suppliers[company]])
            self.assertEqual(previous['companies'][company]['customers'],company_plan['customers'])
            self.assertEqual(previous['companies'][company]['cash'],company_plan['cash'])
            invoice = company_plan['supplier_invoices'][self.receipts[company][0]]
            self.assertEqual((qty,value,balance,len(self.receipts[company])),
                             tuple(invoice[key] for key in ('qty','receipt_value','posted_amount','receipt_count')))
            self.assertIsNone(company_plan['purchase_receipts'][self.unbilled[company]]['invoice_receipt'])
            self.assertEqual(0,company_plan['suppliers'][company_plan['purchase_receipts'][self.unbilled[company]]['supplier']])
        self.assertEqual(digest,self.digest())
        with self.assertRaisesRegex(ValueError,'populated tables: supplier_invoice_receipts'):
            sales.preflight(self.snapshot,include_expenses=True)

    def test_rejects_other_supplier_links_and_missing_anchor(self):
        company = self.a
        anchor = self.receipts[company][0]
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('INSERT INTO supplier_invoice_receipts VALUES (?,?,?)',(company,self.unbilled[company],anchor))
        with self.assertRaisesRegex(ValueError,'different supplier'):
            sales.preflight(self.snapshot,include_purchases=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('DELETE FROM supplier_invoice_receipts WHERE company=? AND receipt IN (?,?)',
                       (company,self.unbilled[company],anchor))
        with self.assertRaisesRegex(ValueError,'link its anchor'):
            sales.preflight(self.snapshot,include_purchases=True)

    def test_rejects_journal_differences_and_supplier_payments(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE journal SET amount=amount+1 WHERE company=? AND kind='supplier_invoice'",(self.a,))
        with self.assertRaisesRegex(ValueError,'dry run requires review'):
            sales.preflight(self.snapshot,include_purchases=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE journal SET amount=amount-1 WHERE company=? AND kind='supplier_invoice'",(self.a,))
            owner = core.one(db,"SELECT id,master FROM users WHERE email='a@example.test'")
            supplier_accounts.pay(db,self.a,owner,self.suppliers[self.a],{'amount':10})
        with self.assertRaisesRegex(ValueError,'populated tables: supplier_payments'):
            sales.preflight(self.snapshot,include_purchases=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class PurchasePostgreSQLTests(PurchaseFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_purchases_'+uuid4().hex
        self.seed_purchases()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_purchases=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_purchases_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_posts_one_invoice_per_group_and_reconciles_stock(self):
        self.assertEqual(8,self.pg.initialize_sales_purchases(self.dsn,self.schema))
        ready = Barrier(2)

        def run():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            results = [item.result(timeout=12) for item in jobs]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_purchases=True)
        for item in results:
            self.assertEqual(expected['companies'],item['verification']['companies'])
            self.assertEqual(expected['tables'],item['tables'])
        with closing(self.connect()) as db,self.pg.read(db):
            self.assertEqual([{'debit':'PURCHASES_CLEARING','credit':'AP','amount':900}],self.pg.rows(db,
                "SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='supplier_invoice'",self.a))
            self.assertEqual([],self.pg.rows(db,"SELECT ref FROM sales_account_entries WHERE kind='supplier_invoice'"))

    def test_wrong_reconstructed_stock_rolls_back_import(self):
        from madar import postgres_migration
        self.pg.initialize_sales_purchases(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_stock_check RENAME TO original_stock_check')
            db.execute('CREATE VIEW sales_stock_check AS SELECT company,id,stock+1 AS stock,reserved '
                       'FROM original_stock_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.SALES_PURCHASE_TABLES)
            self.assertTrue(all(row['rows']==0 for row in manifest['tables'].values()))

    def test_007_upgrade_preserves_data_and_grants_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_expenses(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 8'):
            self.apply()
        original = sales.apply_snapshot(self.before_purchases,self.dsn,self.schema,include_expenses=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(8,self.pg.initialize_sales_purchases(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_purchases,self.dsn,self.schema,include_purchases=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['products'],
                         replay['verification']['companies'][self.a]['products'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT receipt FROM sales_supplier_invoice_check'))

    def test_company_roles_cannot_access_other_suppliers_or_protected_fields(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_purchases(self.dsn,self.schema)
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM suppliers'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'receipt':self.receipts[company][0]}],
                                     self.pg.rows(db,'SELECT receipt FROM sales_supplier_invoice_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM supplier_receipts WHERE company=%s',other))
                    self.assertEqual([],self.pg.rows(db,'SELECT receipt FROM supplier_invoice_receipts WHERE company=%s',other))
                for statement in ('SELECT phone FROM suppliers','SELECT invoice_ref FROM supplier_invoices',
                                  'UPDATE supplier_receipts SET qty=1'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_008_matches_stock_http_and_supplier_accounts(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_sales_purchases(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('purchases-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(8,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        roles,logins = {},{}
        for company in (self.a,self.b):
            roles[company],logins[company] = self.role(target)
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,roles)['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':logins}))
        with closing(self.connect(target)) as db,self.pg.read(db):
            amounts = sales.target_metrics(db,include_purchases=True)
        self.assertEqual(900,amounts[self.a]['suppliers'][self.suppliers[self.a]])
        self.assertEqual(120,amounts[self.b]['suppliers'][self.suppliers[self.b]])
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
                    self.assertEqual('900',json.loads(response.read())['balance'])
            finally:
                http.shutdown()
                thread.join(timeout=5)
