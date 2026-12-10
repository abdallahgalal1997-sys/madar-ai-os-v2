import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, server, supplier_accounts, supplier_returns, treasury
from test_postgres_supplier_returns import SupplierReturnFixture


class SupplierRefundFixture(SupplierReturnFixture):
    def seed_supplier_refunds(self):
        self.seed_supplier_returns()
        self.before_supplier_refunds = self.snapshot
        self.snapshot = self.snapshot.with_name('supplier-refunds.sqlite3')
        self.refund_ids = {}
        with closing(core.connect(self.live)) as db, core.write(db):
            for company,suffix,receipt,credit,amount in (
                (self.a,'a',self.receipts[self.a][1],450,50),
                (self.b,'b',self.receipts[self.b][0],40,20),
            ):
                owner = core.one(db,'SELECT id,master FROM users WHERE email=?',suffix+'@example.test')
                supplier = self.suppliers[company]
                supplier_returns.post(db,company,owner,receipt,
                                      {'qty':1,'amount':credit,'credit_ref':'synthetic-extra'})
                stock_before = core.rows(db,'SELECT id,stock,reserved FROM products WHERE company=?',company)
                cash_before = treasury.cash_balance(db,company)
                due_before = supplier_accounts.balance(db,company,supplier)
                data = {'amount':amount,'note':'Synthetic supplier refund'}
                key = str(uuid4())

                def refund():
                    return supplier_accounts.refund(db,company,owner,supplier,data)

                first = core.command(db,company,owner,key,'supplier-refund',data,refund)
                self.assertEqual(first,core.command(db,company,owner,key,'supplier-refund',data,refund))
                self.refund_ids[company] = first['id']
                self.assertEqual(cash_before+amount,treasury.cash_balance(db,company))
                self.assertEqual(due_before+amount,supplier_accounts.balance(db,company,supplier))
                self.assertEqual(stock_before,core.rows(db,'SELECT id,stock,reserved FROM products WHERE company=?',company))
        operations.snapshot(self.live,self.snapshot)


class SupplierRefundSourceTests(SupplierRefundFixture,unittest.TestCase):
    def setUp(self):
        self.seed_supplier_refunds()

    def test_refund_increases_cash_and_reduces_credit_without_stock_movement(self):
        digest = self.digest()
        plan = sales.preflight(self.snapshot,include_supplier_refunds=True)
        self.assertEqual(2,plan['tables']['supplier_refunds']['rows'])
        for company,product,stock,due,amount,cash_before,cash_after in (
            (self.a,self.product_a,27,-20,50,190,240),(self.b,self.product_b,13,0,20,20,40)
        ):
            row = plan['companies'][company]
            supplier = self.suppliers[company]
            self.assertEqual(stock,row['products'][product]['stock'])
            self.assertEqual(due,row['suppliers'][supplier])
            self.assertEqual(cash_after,row['cash'])
            self.assertEqual(dict(supplier=supplier,amount=amount,posted_amount=amount,
                                  cash_before=cash_before,cash_after=cash_after,
                                  supplier_before=due-amount,supplier_after=due),
                             row['supplier_refunds'][self.refund_ids[company]])
        self.assertEqual(digest,self.digest())

    def test_rejects_refund_without_credit_at_posting(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE journal SET rowid=-1 WHERE kind='supplier_refund' AND ref=?",(self.refund_ids[self.a],))
        with self.assertRaisesRegex(ValueError,'supplier credit at posting'):
            sales.preflight(self.snapshot,include_supplier_refunds=True)

    def test_refund_requires_explicit_scope_and_matching_journal_amount(self):
        with self.assertRaisesRegex(ValueError,'supplier_refunds'):
            sales.preflight(self.snapshot,include_supplier_returns=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE supplier_refunds SET amount=51 WHERE id=?',(self.refund_ids[self.a],))
        with self.assertRaisesRegex(ValueError,'operational dry run requires review'):
            sales.preflight(self.snapshot,include_supplier_refunds=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class SupplierRefundPostgreSQLTests(SupplierRefundFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_supply_refurns_'+uuid4().hex
        self.seed_supplier_refunds()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_supplier_refunds=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_supply_ref_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_reconciles_both_refunds_once(self):
        self.assertEqual(11,self.pg.initialize_supplier_refunds(self.dsn,self.schema))
        ready = Barrier(2)

        def run():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            results = [job.result(timeout=12) for job in jobs]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_supplier_refunds=True)
        for item in results:
            self.assertEqual(expected['companies'],item['verification']['companies'])
            self.assertEqual(expected['tables'],item['tables'])
        with closing(self.connect()) as db,self.pg.read(db):
            self.assertEqual([{'debit':'CASH','credit':'AP','amount':50}],self.pg.rows(db,
                "SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='supplier_refund'",self.a))

    def test_supplier_refund_projection_error_rolls_back_whole_import(self):
        from madar import postgres_migration
        self.pg.initialize_supplier_refunds(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_supplier_refund_check RENAME TO original_refund_check')
            db.execute('CREATE VIEW sales_supplier_refund_check AS SELECT company,id,supplier,amount,posted_amount,cash_before,cash_after+1 AS cash_after,supplier_before,supplier_after '
                       'FROM original_refund_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.SUPPLIER_REFUND_TABLES)
            self.assertTrue(all(item['rows']==0 for item in manifest['tables'].values()))

    def test_010_upgrade_preserves_bound_roles_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_supplier_returns(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 11'):
            self.apply()
        original = sales.apply_snapshot(self.before_supplier_refunds,self.dsn,self.schema,include_supplier_returns=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(11,self.pg.initialize_supplier_refunds(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_supplier_refunds,self.dsn,self.schema,include_supplier_refunds=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['suppliers'],
                         replay['verification']['companies'][self.a]['suppliers'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_supplier_refund_check'))

    def test_supplier_refund_roles_are_company_scoped_and_cannot_write(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_supplier_refunds(self.dsn,self.schema)
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_supplier_refund_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertCountEqual([{'id':self.refund_ids[company]}],
                                          self.pg.rows(db,'SELECT id FROM sales_supplier_refund_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_supplier_refund_check WHERE company=%s',other))
                for action in ('SELECT note FROM supplier_refunds','UPDATE supplier_refunds SET amount=1'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(action)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_011_matches_supplier_statement_and_inventory(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_supplier_refunds(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('supplier-returns-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(11,json.loads((bundle/'manifest.json').read_text())['schema_version'])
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
            amounts = sales.target_metrics(db,include_supplier_refunds=True)
        self.assertEqual(240,amounts[self.a]['cash'])
        self.assertEqual(40,amounts[self.b]['cash'])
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
                    self.assertEqual(27,json.loads(response.read())['current']['stock'])
                    path = f'/api/v1/companies/{self.a}/suppliers/{self.suppliers[self.a]}/statement'
                    client.request('GET',path,headers={'Cookie':cookie})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    self.assertEqual(str(amounts[self.a]['suppliers'][self.suppliers[self.a]]),
                                     json.loads(response.read())['balance'])
            finally:
                http.shutdown()
                thread.join(timeout=5)
