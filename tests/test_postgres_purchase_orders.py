import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, purchase_documents, purchase_orders
from madar import server, supplier_accounts
from test_postgres_supplier_refunds import SupplierRefundFixture


class PurchaseOrderFixture(SupplierRefundFixture):
    def seed_purchase_orders(self):
        self.seed_supplier_refunds()
        self.before_purchase_orders = self.snapshot
        self.snapshot = self.snapshot.with_name('purchase-orders.sqlite3')
        with closing(core.connect(self.live)) as db, core.write(db):
            owner_a = core.one(db,"SELECT id,master FROM users WHERE email='a@example.test'")
            owner_b = core.one(db,"SELECT id,master FROM users WHERE email='b@example.test'")
            self.extra_product = core.add_product(db,self.a,owner_a,{'name':'Synthetic extra','price':80,'stock':3})['id']
            self.document = purchase_documents.create(db,self.a,owner_a,{
                'supplier':self.suppliers[self.a],'note':'Synthetic document','expected_on':'2030-03-04',
                'lines':[{'product':self.product_a,'qty':10},{'product':self.extra_product,'qty':5}],
            })['id']
            self.first,self.second = (
                row['order_id'] for row in core.rows(db,
                    'SELECT order_id FROM purchase_document_lines WHERE company=? AND document=? ORDER BY line_no',
                    self.a,self.document)
            )
            purchase_documents.reschedule(db,self.a,owner_a,self.document,{'expected_on':'2030-03-07','revision':0})
            data = {'qty':2,'unit_cost':10}
            key = str(uuid4())

            def receive_first():
                return purchase_orders.receive(db,self.a,owner_a,self.first,data)

            first = core.command(db,self.a,owner_a,key,'receive-purchase-order',data,receive_first)
            self.assertEqual(first,core.command(db,self.a,owner_a,key,'receive-purchase-order',data,receive_first))
            self.a_receipts = [first['id'],receive_first()['id']]
            self.extra_receipt = purchase_orders.receive(
                db,self.a,owner_a,self.second,{'qty':5,'unit_cost':10})['id']
            purchase_orders.cancel(db,self.a,owner_a,self.first,{'reason':'Synthetic cancelled remainder'})
            supplier_accounts.consolidated_invoice(db,self.a,owner_a,self.suppliers[self.a],
                {'receipts':self.a_receipts+[self.extra_receipt],'amount':90,'invoice_ref':'synthetic-grouped-partials'})
            self.standalone = purchase_orders.create(db,self.b,owner_b,{
                'supplier':self.suppliers[self.b],'product':self.product_b,'qty':5,'note':'Synthetic standalone',
            })['id']
            purchase_documents.reschedule(db,self.b,owner_b,self.standalone,{'expected_on':'2030-04-21','revision':0})
            self.b_receipt = purchase_orders.receive(db,self.b,owner_b,self.standalone,{'qty':2,'unit_cost':10})['id']
        operations.snapshot(self.live,self.snapshot)


class PurchaseOrderSourceTests(PurchaseOrderFixture,unittest.TestCase):
    def setUp(self):
        self.seed_purchase_orders()

    def test_grouped_and_standalone_orders_match_stock_invoice_and_schedule(self):
        digest = self.digest()
        report = sales.preflight(self.snapshot,include_purchase_orders=True)
        self.assertEqual(3,report['tables']['purchase_orders']['rows'])
        self.assertEqual(4,report['tables']['purchase_order_receipts']['rows'])
        self.assertEqual(1,report['tables']['purchase_documents']['rows'])
        a,b = (report['companies'][company] for company in (self.a,self.b))
        document = a['purchase_documents'][self.document]
        self.assertEqual(([self.first,self.second],'2030-03-07',1,'closed_partial'),
                         tuple(document[k] for k in ('lines','expected_on','schedule_revision','status')))
        for row,values in (
            (a['purchase_orders'][self.first],(10,4,6,'cancelled',sorted(self.a_receipts))),
            (a['purchase_orders'][self.second],(5,5,0,'complete',[self.extra_receipt])),
            (b['purchase_orders'][self.standalone],(5,2,3,'open',[self.b_receipt])),
        ):
            self.assertEqual(values,tuple(row[k] for k in ('qty','received','remaining','status','receipts')))
        standalone = b['purchase_orders'][self.standalone]
        self.assertEqual((None,'2030-04-21',1),
                         tuple(standalone[k] for k in ('document','expected_on','schedule_revision')))
        for r in self.a_receipts+[self.extra_receipt]:
            self.assertEqual(self.a_receipts[0],a['purchase_receipts'][r]['invoice_receipt'])
        self.assertEqual((90,9),(a['supplier_invoices'][self.a_receipts[0]]['posted_amount'],
                                 a['supplier_invoices'][self.a_receipts[0]]['qty']))
        self.assertEqual((31,8,15),(a['products'][self.product_a]['stock'],a['products'][self.extra_product]['stock'],
                                   b['products'][self.product_b]['stock']))
        self.assertEqual((240,70,0),(a['cash'],a['suppliers'][self.suppliers[self.a]],
                                    b['suppliers'][self.suppliers[self.b]]))
        self.assertEqual(digest,self.digest())

    def test_rejects_out_of_scope_orders_and_wrong_receipt_product(self):
        with self.assertRaisesRegex(ValueError,'purchase_order'):
            sales.preflight(self.snapshot,include_supplier_refunds=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE purchase_order_receipts SET purchase_order=? WHERE company=? AND receipt=?',
                       (self.second,self.a,self.a_receipts[0]))
        with self.assertRaisesRegex(ValueError,'order supplier and product'):
            sales.preflight(self.snapshot,include_purchase_orders=True)

    def test_rejects_received_above_order_and_invalid_group_numbering(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE purchase_orders SET qty=3 WHERE company=? AND id=?',(self.a,self.first))
        with self.assertRaisesRegex(ValueError,'exceed the order quantity'):
            sales.preflight(self.snapshot,include_purchase_orders=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE purchase_orders SET qty=10 WHERE company=? AND id=?',(self.a,self.first))
            db.execute('UPDATE purchase_document_lines SET line_no=4 WHERE company=? AND order_id=?',
                       (self.a,self.second))
        with self.assertRaisesRegex(ValueError,'line numbers'):
            sales.preflight(self.snapshot,include_purchase_orders=True)

    def test_rejects_receipt_after_cancellation(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE supplier_receipts SET created='2050-01-01 00:00:00' WHERE company=? AND id=?",
                       (self.a,self.a_receipts[1]))
        with self.assertRaisesRegex(ValueError,'outside the order lifetime'):
            sales.preflight(self.snapshot,include_purchase_orders=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class PurchaseOrderPostgreSQLTests(PurchaseOrderFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_purchase_orders_'+uuid4().hex
        self.seed_purchase_orders()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_purchase_orders=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_purchase_order_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_reconciles_each_order_once(self):
        self.assertEqual(12,self.pg.initialize_purchase_orders(self.dsn,self.schema))
        gate = Barrier(2)

        def run():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            results = [job.result(timeout=12) for job in jobs]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_purchase_orders=True)
        for result in results:
            self.assertEqual(expected['tables'],result['tables'])
            self.assertEqual(expected['companies'],result['verification']['companies'])

    def test_order_projection_difference_rolls_back_all_rows(self):
        from madar import postgres_migration
        self.pg.initialize_purchase_orders(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_purchase_order_check RENAME TO original_order_check')
            db.execute('CREATE VIEW sales_purchase_order_check AS SELECT company,id,supplier,product,qty,'
                       'received,remaining+1 AS remaining,receipts,document,line_no,expected_on,schedule_revision,status '
                       'FROM original_order_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.PURCHASE_ORDER_TABLES)
            self.assertTrue(all(item['rows']==0 for item in manifest['tables'].values()))

    def test_upgrade_from_011_preserves_rows_and_grants_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_supplier_refunds(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 12'):
            self.apply()
        original = sales.apply_snapshot(self.before_purchase_orders,self.dsn,self.schema,include_supplier_refunds=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(12,self.pg.initialize_purchase_orders(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_purchase_orders,self.dsn,self.schema,include_purchase_orders=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['supplier_refunds'],
                         replay['verification']['companies'][self.a]['supplier_refunds'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_purchase_order_check'))

    def test_roles_isolate_orders_grouped_documents_and_links(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_purchase_orders(self.dsn,self.schema)
        self.apply()
        for company,other,orders,documents,receipts in (
            (self.a,self.b,[self.first,self.second],[self.document],self.a_receipts+[self.extra_receipt]),
            (self.b,self.a,[self.standalone],[],[self.b_receipt]),
        ):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_purchase_order_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertCountEqual([{'id':oid} for oid in orders],self.pg.rows(db,'SELECT id FROM sales_purchase_order_check'))
                    self.assertCountEqual([{'id':doc} for doc in documents],self.pg.rows(db,'SELECT id FROM sales_purchase_document_check'))
                    self.assertCountEqual([{'receipt':r} for r in receipts],self.pg.rows(db,'SELECT receipt FROM purchase_order_receipts'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_purchase_order_check WHERE company=%s',other))
                for statement in ('SELECT note FROM purchase_documents','SELECT cancel_reason FROM purchase_orders',
                                  'UPDATE purchase_orders SET qty=1'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_012_aligns_with_purchase_workspace_and_stock_http(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_purchase_orders(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('purchase-orders-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(12,json.loads((bundle/'manifest.json').read_text())['schema_version'])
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
            amounts = sales.target_metrics(db,include_purchase_orders=True)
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

                    def fetch(path):
                        client.request('GET',f'/api/v1/companies/{self.a}/{path}',headers={'Cookie':cookie})
                        result = client.getresponse()
                        self.assertEqual(200,result.status)
                        return json.loads(result.read())

                    docs = fetch('purchase-documents')['items']
                    self.assertEqual(1,len(docs))
                    pg_document = amounts[self.a]['purchase_documents'][self.document]
                    self.assertEqual(pg_document['status'],docs[0]['status'])
                    self.assertEqual(pg_document['lines'],[line['id'] for line in docs[0]['lines']])
                    for line in docs[0]['lines']:
                        pg_line = amounts[self.a]['purchase_orders'][line['id']]
                        self.assertEqual(line['remaining'],pg_line['remaining'])
                    self.assertEqual(31,fetch(f'products/{self.product_a}/inventory-ledger')['current']['stock'])
            finally:
                http.shutdown()
                thread.join(timeout=5)
