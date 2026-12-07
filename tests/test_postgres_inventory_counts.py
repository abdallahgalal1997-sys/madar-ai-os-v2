import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, inventory_counts, operations, postgres_sales_migration as sales, server
from test_postgres_purchase_orders import PurchaseOrderFixture


class InventoryCountFixture(PurchaseOrderFixture):
    def seed_inventory_counts(self):
        self.seed_purchase_orders()
        self.before_counts = self.snapshot
        self.snapshot = self.snapshot.with_name('inventory-counts.sqlite3')
        with closing(core.connect(self.live)) as db,core.write(db):
            owner_a = core.one(db,"SELECT id,master FROM users WHERE email='a@example.test'")
            owner_b = core.one(db,"SELECT id,master FROM users WHERE email='b@example.test'")

            def count(company,owner,product,quantity):
                data = inventory_counts.position(db,company,product)
                data.pop('reserved')
                data.update(counted=quantity,note='Synthetic count note')
                return inventory_counts.record(db,company,owner,product,data)['id']

            self.adjusted = count(self.a,owner_a,self.product_a,28)
            extra_hold = core.create_order(db,self.a,owner_a,'owner',{
                'customer':self.customer_a,'product':self.product_a,'qty':4,
            })['id']
            review_data = {'reason':'Synthetic review reason'}
            key = str(uuid4())

            def adjust():
                return inventory_counts.review(db,self.a,owner_a,self.product_a,self.adjusted,'adjust',review_data)

            result = core.command(db,self.a,owner_a,key,'inventory-adjust',review_data,adjust)
            self.assertEqual(result,core.command(db,self.a,owner_a,key,'inventory-adjust',review_data,adjust))
            core.advance_order(db,self.a,owner_a,'owner',extra_hold,'cancel')
            self.matched = count(self.a,owner_a,self.extra_product,8)
            self.closed = count(self.b,owner_b,self.product_b,18)
            inventory_counts.review(db,self.b,owner_b,self.product_b,self.closed,'close',review_data)
            self.pending_count = count(self.b,owner_b,self.product_b,12)
        operations.snapshot(self.live,self.snapshot)


class InventoryCountSourceTests(InventoryCountFixture,unittest.TestCase):
    def setUp(self):
        self.seed_inventory_counts()

    def test_historical_stock_and_reservation_match_with_only_approved_delta(self):
        digest = self.digest()
        original = sales.preflight(self.before_counts,include_purchase_orders=True)
        report = sales.preflight(self.snapshot,include_inventory_counts=True)
        self.assertEqual(4,report['tables']['inventory_counts']['rows'])
        self.assertEqual(2,report['tables']['inventory_count_reviews']['rows'])
        a,b = (report['companies'][company] for company in (self.a,self.b))
        adjustment = a['inventory_counts'][self.adjusted]
        self.assertEqual((31,28,-3,'adjusted',3,7,31,28),
                         tuple(adjustment[k] for k in ('expected','counted','adjustment','status',
                              'reserved_at_count','reserved_at_review','stock_before_review','stock_after_review')))
        self.assertEqual(adjustment['movement_revision'],adjustment['movement_revision_at_review'])
        self.assertEqual('matched',a['inventory_counts'][self.matched]['status'])
        closed = b['inventory_counts'][self.closed]
        self.assertEqual((3,0,'closed',15,15),
                         tuple(closed[k] for k in ('difference','adjustment','status','stock_before_review','stock_after_review')))
        pending = b['inventory_counts'][self.pending_count]
        self.assertEqual((-3,'pending',None),
                         tuple(pending[k] for k in ('difference','status','stock_after_review')))
        self.assertEqual({'stock':28,'reserved':3},a['products'][self.product_a])
        self.assertEqual({'stock':15,'reserved':0},b['products'][self.product_b])
        for company,result in ((self.a,a),(self.b,b)):
            for field in ('accounts','cash','suppliers','customers','purchase_orders'):
                self.assertEqual(original['companies'][company][field],result[field])
        self.assertEqual(digest,self.digest())

    def test_rejects_invalid_historical_reservations_and_wrong_revision(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE inventory_counts SET counted=6 WHERE id=?',(self.adjusted,))
            db.execute('UPDATE products SET stock=6 WHERE id=?',(self.product_a,))
        with self.assertRaisesRegex(ValueError,'historical reservations'):
            sales.preflight(self.snapshot,include_inventory_counts=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE inventory_counts SET counted=28,movement_revision=movement_revision+1 WHERE id=?',
                       (self.adjusted,))
            db.execute('UPDATE products SET stock=28 WHERE id=?',(self.product_a,))
        with self.assertRaisesRegex(ValueError,'position or movement revision'):
            sales.preflight(self.snapshot,include_inventory_counts=True)

    def test_rejects_missing_audit_and_previous_scope(self):
        with self.assertRaisesRegex(ValueError,'populated tables: inventory_count'):
            sales.preflight(self.snapshot,include_purchase_orders=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE audit SET action='synthetic.other' WHERE subject=? AND action='inventory_count.recorded'",
                       (self.pending_count,))
        with self.assertRaisesRegex(ValueError,'requires one audit event'):
            sales.preflight(self.snapshot,include_inventory_counts=True)

    def test_rejects_a_count_at_a_representative_location(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE inventory_counts SET stock_rep=actor WHERE id=?',(self.pending_count,))
        with self.assertRaisesRegex(ValueError,'only supports the main warehouse'):
            sales.preflight(self.snapshot,include_inventory_counts=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class InventoryCountPostgreSQLTests(InventoryCountFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_counts_'+uuid4().hex
        self.seed_inventory_counts()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_inventory_counts=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_counts_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as db,self.pg.write(db):
            db.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_reconciles_once(self):
        self.assertEqual(13,self.pg.initialize_inventory_counts(self.dsn,self.schema))
        gate = Barrier(2)

        def run():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run) for _ in range(2)]
            results = [future.result(timeout=12) for future in futures]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_inventory_counts=True)
        for result in results:
            self.assertEqual(expected['companies'],result['verification']['companies'])
            self.assertEqual(expected['tables'],result['tables'])

    def test_wrong_review_projection_rolls_back_all_data(self):
        from madar import postgres_migration
        self.pg.initialize_inventory_counts(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_inventory_count_check RENAME TO original_count_check')
            db.execute('CREATE VIEW sales_inventory_count_check AS SELECT company,id,product,expected,counted,'
                       'movement_revision,difference,decision,adjustment+1 AS adjustment,status FROM original_count_check')
        with self.assertRaisesRegex(ValueError,'differ from their audited history'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.INVENTORY_COUNT_TABLES)
            self.assertTrue(all(item['rows']==0 for item in manifest['tables'].values()))

    def test_012_upgrade_preserves_grants_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_purchase_orders(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 13'):
            self.apply()
        result = sales.apply_snapshot(self.before_counts,self.dsn,self.schema,include_purchase_orders=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.pg.initialize_inventory_counts(self.dsn,self.schema)
        replay = sales.apply_snapshot(self.before_counts,self.dsn,self.schema,include_inventory_counts=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(result['verification']['companies'][self.a]['purchase_orders'],
                         replay['verification']['companies'][self.a]['purchase_orders'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_inventory_count_check'))

    def test_count_roles_isolate_rows_and_protect_review_notes(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_inventory_counts(self.dsn,self.schema)
        self.apply()
        for company,other,identifiers in ((self.a,self.b,[self.adjusted,self.matched]),
                                         (self.b,self.a,[self.closed,self.pending_count])):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_inventory_count_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertCountEqual([{'id':item} for item in identifiers],
                                          self.pg.rows(db,'SELECT id FROM sales_inventory_count_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_inventory_count_check WHERE company=%s',other))
                for statement in ('SELECT note FROM inventory_counts','SELECT reason FROM inventory_count_reviews',
                                  'UPDATE inventory_counts SET counted=0'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restore_and_http_inventory_agree_after_adjustment(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_inventory_counts(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('inventory-counts-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(13,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles,logins = {},{}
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
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    payload = json.dumps({'email':'a@example.test','password':'synthetic-fixture-only'})
                    client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    cookie = response.getheader('Set-Cookie').split(';',1)[0]
                    response.read()
                    root = f'/api/v1/companies/{self.a}/products/{self.product_a}'
                    client.request('GET',root+'/inventory-ledger',headers={'Cookie':cookie})
                    result = client.getresponse()
                    self.assertEqual(200,result.status)
                    self.assertEqual({'stock':28,'reserved':3,'available':25},json.loads(result.read())['current'])
                    client.request('GET',root+'/inventory-counts',headers={'Cookie':cookie})
                    result = client.getresponse()
                    self.assertEqual(200,result.status)
                    count = json.loads(result.read())['items'][0]
                    self.assertEqual((self.adjusted,-3,'adjust'),(count['id'],count['difference'],count['decision']))
            finally:
                http.shutdown()
                thread.join(timeout=5)
