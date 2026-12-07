import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import Barrier
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, procurement, storage
from madar.migration_readiness import identifier


class SalesFixture:
    def seed(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.live = Path(workspace.name)/'live.sqlite3'
        self.snapshot = Path(workspace.name)/'backup.sqlite3'
        core.initialize(self.live)
        with closing(core.connect(self.live)) as db, core.write(db):
            master = core.new_user(db,{'email':'master@example.test','password':'synthetic-fixture-only'},master=True)
            self.a, owner = self.company(db,master,'a',True)
            self.b, other_owner = self.company(db,master,'b',False)
            self.customer_a = core.add_customer(db,self.a,owner,{'name':'عميل أول'})['id']
            self.customer_b = core.add_customer(db,self.b,other_owner,{'name':'عميل آخر'})['id']
            self.product_a = core.add_product(db,self.a,owner,{'name':'اختبار مخزون','price':950,'stock':20})['id']
            self.product_b = core.add_product(db,self.b,other_owner,{'name':'اختبار آخر','price':300,'stock':12})['id']
            data = {'customer':self.customer_a,'product':self.product_a,'qty':2,'expected_delivery_on':'2026-12-05'}
            self.order = core.command(db,self.a,owner,str(uuid4()),'/orders',data,
                                      lambda:core.create_order(db,self.a,owner,'owner',data))['id']
            for step in ('ready','ship'):
                core.advance_order(db,self.a,owner,'owner',self.order,step)
            order = core.permitted_order(db,self.a,owner,'owner',self.order)
            delivered = core.deliver_order(db,self.a,owner,'owner',order,
                                          {'receipt_amount':600,'recipient':'مستلم تجربة'})
            self.receipt = delivered['receipt']['id']
            self.pending = core.create_order(db,self.a,owner,'owner',{**data,'qty':3})['id']
            core.create_order(db,self.b,other_owner,'owner',
                              {'customer':self.customer_b,'product':self.product_b,'qty':1})
            db.execute("""UPDATE journal SET rowid=150,posted_at='2026-12-01T23:45:00+02:00'
                          WHERE company=? AND ref=? AND kind='receipt'""", (self.a,self.receipt))
        self.capture_legacy_snapshot(self.snapshot)

    def capture_legacy_snapshot(self, destination):
        # The current business engine seeds the fixture; the legacy pilot
        # consumes a real schema-47 backup with the original row ordering.
        legacy = destination.with_suffix('.working.sqlite3')
        storage.migrate(legacy, tuple(Path(core.__file__).with_name(name)
                                      for name in core.MIGRATIONS[:47]))
        with (closing(storage.open_readonly(self.live)) as source, storage.read(source),
              closing(storage.connect(legacy)) as copy, storage.write(copy)):
            copy.execute('PRAGMA defer_foreign_keys=ON')
            tables_query = "SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            tables = {row[0] for row in copy.execute(tables_query)}
            for (name,) in source.execute(tables_query):
                table = identifier(name)
                if name not in tables:
                    self.assertIsNone(source.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone(), name)
                    continue
                columns = [row[1] for row in copy.execute(f'PRAGMA table_info({table})')]
                source_columns = {row[1] for row in source.execute(f'PRAGMA table_info({table})')}
                for extra in source_columns.difference(columns):
                    self.assertIsNone(source.execute(
                        f'SELECT 1 FROM {table} WHERE {identifier(extra)} IS NOT NULL LIMIT 1'
                    ).fetchone(), (name, extra))
                fields = ','.join(['rowid', *(identifier(column) for column in columns)])
                placeholders = ','.join(['?'] * (len(columns) + 1))
                copy.execute(f'DELETE FROM {table}')
                copy.executemany(f'INSERT INTO {table} ({fields}) VALUES ({placeholders})',
                                 source.execute(f'SELECT {fields} FROM {table}'))
        operations.snapshot(legacy, destination)

    def copy_for_runtime(self, destination, *, restore=False):
        operations.snapshot(self.snapshot, destination, restore=restore)
        core.initialize(destination)

    def company(self, db, master, suffix, fulfillment):
        email = suffix+'@example.test'
        company = core.provision(db,{'id':master,'master':1},{'name':'synthetic-'+suffix,'email':email,
                                 'password':'synthetic-fixture-only','approval':False,'fulfillment':fulfillment})['id']
        return company,core.one(db,'SELECT id,master FROM users WHERE email=?',email)

    def digest(self):
        return sha256(self.snapshot.read_bytes()).hexdigest()


class SalesSourceTests(SalesFixture, unittest.TestCase):
    def setUp(self):
        self.seed()

    def test_dry_run_has_independent_customer_receipt_and_stock_holds(self):
        before = self.digest()
        plan = sales.preflight(self.snapshot)
        self.assertEqual('dry_run',plan['status'])
        self.assertEqual(3,plan['tables']['orders']['rows'])
        self.assertEqual(1,plan['tables']['receipts']['rows'])
        self.assertEqual({self.customer_a:1300},plan['companies'][self.a]['customers'])
        self.assertEqual(600,plan['companies'][self.a]['cash'])
        self.assertEqual({self.product_a:{'stock':18,'reserved':3}},plan['companies'][self.a]['products'])
        self.assertEqual({self.product_b:{'stock':11,'reserved':0}},plan['companies'][self.b]['products'])
        self.assertEqual(before,self.digest())

    def test_a_different_operational_slice_is_rejected(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            owner = core.one(db,"SELECT id FROM users WHERE email='a@example.test'")
            procurement.add_supplier(db,self.a,owner,{'name':'fixture-outside-scope'})
        with self.assertRaisesRegex(ValueError,'populated tables: suppliers'):
            sales.preflight(self.snapshot)

    def test_unresolved_dry_run_is_rejected_before_connection(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("UPDATE journal SET amount=amount+1 WHERE company=? AND kind='invoice'",(self.a,))
        with self.assertRaisesRegex(ValueError,'dry run requires review'):
            sales.apply_snapshot(self.snapshot,None,'not_a_pilot')


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'Isolated PostgreSQL test DSN is not configured')
class PostgreSQLSalesTests(SalesFixture, unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage

        self.backend = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_sales_'+uuid4().hex
        self.backend.initialize(self.dsn,self.schema)
        self.assertEqual(2,self.backend.initialize_sales(self.dsn,self.schema))
        self.seed()

    def connect(self):
        return self.backend.connect(self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema)

    def test_exact_import_replay_and_utc_provenance(self):
        self.assertEqual(2,self.backend.initialize_sales(self.dsn,self.schema))
        before = self.digest()
        plan = sales.preflight(self.snapshot)
        imported = self.apply()
        self.assertEqual('imported',imported['status'])
        self.assertEqual(plan['tables'],imported['tables'])
        self.assertEqual(plan['companies'],imported['verification']['companies'])
        self.assertEqual('already_imported',self.apply()['status'])
        with closing(self.connect()) as db,self.backend.read(db):
            receipt = self.backend.one(db,"SELECT * FROM sales_account_entries WHERE kind='receipt'")
            self.assertEqual((self.customer_a,self.receipt,150,600),
                             tuple(receipt[key] for key in ('customer','ref','source_sequence','credit')))
            self.assertEqual(datetime(2026,12,1,21,45,tzinfo=timezone.utc),receipt['posted_at'])
            self.assertEqual(date(2026,12,5),self.backend.one(
                db,'SELECT expected_delivery_on FROM orders WHERE id=%s',self.pending)['expected_delivery_on'])
            self.assertEqual('مستلم تجربة',self.backend.one(
                db,'SELECT recipient FROM order_delivery_details WHERE order_id=%s',self.order)['recipient'])
        self.assertEqual(before,self.digest())

    def test_wrong_target_stock_view_rolls_back_even_when_table_hashes_match(self):
        with closing(self.connect()) as db,self.backend.write(db):
            db.execute("""CREATE OR REPLACE VIEW sales_stock_check AS
                          SELECT company,id,(stock+1)::numeric AS stock,reserved::numeric AS reserved FROM products""")
        with self.assertRaisesRegex(ValueError,'sales metrics differ'):
            self.apply()
        with closing(self.connect()) as db,self.backend.read(db):
            from madar.postgres_migration import manifest

            counts = manifest(db,postgres=True,tables=sales.SALES_TABLES)['tables']
            self.assertTrue(all(row['rows']==0 for row in counts.values()))
            self.assertEqual({'last_value':1,'is_called':False},
                             self.backend.one(db,'SELECT last_value,is_called FROM audit_id_seq'))

    def test_concurrent_imports_commit_only_one_copy(self):
        ready = Barrier(2)

        def start():
            ready.wait(timeout=5)
            return self.apply()['status']

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(start) for _ in range(2)]
            self.assertCountEqual(['imported','already_imported'],[job.result(timeout=10) for job in futures])

    def test_different_target_is_untouched(self):
        self.apply()
        with closing(self.connect()) as db,self.backend.write(db):
            db.execute('UPDATE products SET price=price+1 WHERE company=%s AND id=%s',(self.a,self.product_a))
        with self.assertRaisesRegex(ValueError,'different data in: products'):
            self.apply()
        with closing(self.connect()) as db,self.backend.read(db):
            self.assertEqual(951,self.backend.one(db,'SELECT price FROM products WHERE id=%s',self.product_a)['price'])

    def test_composite_reference_rejects_a_customer_from_another_company(self):
        self.apply()
        with closing(self.connect()) as db:
            with self.assertRaises(self.backend.DatabaseError) as rejected,self.backend.write(db):
                db.execute('UPDATE orders SET customer=%s WHERE company=%s AND id=%s',
                           (self.customer_b,self.a,self.order))
            self.assertEqual('constraint',self.backend.error_kind(rejected.exception))
            self.assertEqual(self.customer_a,self.backend.one(
                db,'SELECT customer FROM orders WHERE company=%s AND id=%s',self.a,self.order)['customer'])
