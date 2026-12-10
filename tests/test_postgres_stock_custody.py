import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from uuid import uuid4

from madar import core, inventory_counts, operations, postgres_sales_migration as sales, stock_custody
from test_postgres_cash_periods import CashPeriodFixture


class StockCustodyFixture(CashPeriodFixture):
    def seed_stock_custody(self):
        self.seed_cash_periods()
        self.before_stock_custody = self.snapshot
        self.snapshot = self.snapshot.with_name('stock-custody.sqlite3')
        self.issues = {}
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,owner,product,amount in ((self.a,self.owner_a,self.product_a,9),
                                                  (self.b,self.owner_b,self.product_b,4)):
                rep = self.reps[company]
                # An issue already handed over under SQLite 039 has no dispatch row under schema 47.
                reference = str(uuid4())
                db.execute("""INSERT INTO stock_transfers
                            (company,id,product,rep,direction,qty,status,actor,reviewer,reviewed_at)
                            VALUES (?,?,?,?,'issue',?,'posted',?,?,CURRENT_TIMESTAMP)""",
                           (company,reference,product,rep,amount,owner['id'],owner['id']))
                core.audit(db,company,owner['id'],'stock_transfer.requested',reference)
                stock_custody.receive(db,company,product,rep,amount)
                core.audit(db,company,owner['id'],'stock_transfer.posted',reference)
                self.issues[company] = reference

            stock_custody.configure(db,self.a,self.owner_a,'owner',{'approval':False})
            fields = {'product':self.product_a,'rep':self.reps[self.a],'direction':'return','qty':2}

            def return_stock():
                return stock_custody.create(db,self.a,self.owner_a,'owner',fields)

            key = str(uuid4())
            result = core.command(db,self.a,self.owner_a,key,'stock-return',fields,return_stock)
            self.assertEqual(result,core.command(db,self.a,self.owner_a,key,'stock-return',fields,return_stock))
            self.direct_return = result['id']
            self.assertEqual('posted',result['status'])
            actor = {'id':self.reps[self.b],'master':0}
            request = {'product':self.product_b,'rep':actor['id'],'direction':'return','qty':1}
            self.rejected = stock_custody.create(db,self.b,actor,'rep',request)['id']
            stock_custody.review(db,self.b,self.owner_b,'owner',self.rejected,'reject',{})
            self.waiting = stock_custody.create(db,self.b,actor,'rep',request)['id']
            position = inventory_counts.position(db,self.a,self.product_a)
            position.pop('reserved')
            position.update(counted=21,note='Synthetic main recount after transfers')
            self.recount = inventory_counts.record(db,self.a,self.owner_a,self.product_a,position)['id']
        operations.snapshot(self.live,self.snapshot)


class StockCustodySourceTests(StockCustodyFixture,unittest.TestCase):
    def setUp(self):
        self.seed_stock_custody()

    def test_direct_issues_returns_and_unposted_requests_conserve_stock(self):
        baseline = sales.preflight(self.before_stock_custody,include_cash_periods=True)
        digest = self.digest()
        plan = sales.preflight(self.snapshot,include_stock_custody=True)
        self.assertEqual(5,plan['tables']['stock_transfers']['rows'])
        for company,product,main,custody,reserved in ((self.a,self.product_a,21,7,3),(self.b,self.product_b,11,4,0)):
            previous = baseline['companies'][company]
            current = plan['companies'][company]
            for field in ('products','customers','suppliers','cash','accounts','posting_period'):
                self.assertEqual(previous[field],current[field])
            self.assertEqual({'stock':main,'reserved':reserved},current['main_stock'][product])
            self.assertEqual([{'product':product,'rep':self.reps[company],'stock':custody,'reserved':0}],
                             current['stock_custody'])
        a,b = (plan['companies'][company] for company in (self.a,self.b))
        keys = ('main_before','main_after','custody_before','custody_after','main_reserved')
        self.assertEqual((28,19,0,9,3),tuple(a['stock_transfers'][self.issues[self.a]][key] for key in keys))
        self.assertEqual((19,21,9,7,3),tuple(a['stock_transfers'][self.direct_return][key] for key in keys))
        self.assertEqual('rejected',b['stock_transfers'][self.rejected]['status'])
        self.assertEqual('pending',b['stock_transfers'][self.waiting]['status'])
        self.assertNotIn('main_after',b['stock_transfers'][self.waiting])
        self.assertFalse(a['stock_transfer_approval'])
        self.assertTrue(b['stock_transfer_approval'])
        self.assertEqual(21,a['inventory_counts'][self.recount]['expected'])
        self.assertEqual(digest,self.digest())

    def test_rejects_shipment_and_outside_scope(self):
        with self.assertRaisesRegex(ValueError,'populated tables: stock_custody'):
            sales.preflight(self.snapshot,include_cash_periods=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            result = stock_custody.create(db,self.a,self.owner_a,'owner',{'product':self.product_a,'rep':self.reps[self.a],
                                                                        'direction':'issue','qty':1})
            self.assertEqual('in_transit',result['status'])
        with self.assertRaisesRegex(ValueError,'stock_dispatches'):
            sales.preflight(self.snapshot,include_stock_custody=True)

    def test_rejects_inconsistent_review_or_historical_available_stock(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE audit SET actor=? WHERE action='stock_transfer.posted' AND subject=?",
                       (self.reps[self.a],self.direct_return))
        with self.assertRaisesRegex(ValueError,'different reviewer'):
            sales.preflight(self.snapshot,include_stock_custody=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE audit SET actor=? WHERE action='stock_transfer.posted' AND subject=?",
                       (self.owner_a['id'],self.direct_return))
            db.execute('UPDATE stock_transfers SET qty=1000 WHERE id=?',(self.waiting,))
        with self.assertRaisesRegex(ValueError,'historical available stock'):
            sales.preflight(self.snapshot,include_stock_custody=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class StockCustodyPostgreSQLTests(StockCustodyFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_stock_custody_'+uuid4().hex
        self.seed_stock_custody()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_stock_custody=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_stock_custody_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_and_reconciled_location_views(self):
        self.assertEqual(15,self.pg.initialize_stock_custody(self.dsn,self.schema))
        gate = Barrier(2)

        def run():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run) for _ in range(2)]
            results = [future.result(timeout=12) for future in futures]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_stock_custody=True)
        for result in results:
            self.assertEqual(expected['companies'],result['verification']['companies'])
            self.assertEqual(expected['tables'],result['tables'])

    def test_mismatched_reconstructed_location_rolls_back(self):
        from madar import postgres_migration
        self.pg.initialize_stock_custody(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_main_stock_check RENAME TO original_main_stock_check')
            db.execute('CREATE VIEW sales_main_stock_check AS SELECT company,id,stock+1 AS stock,reserved'
                       ' FROM original_main_stock_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.STOCK_CUSTODY_TABLES)
            self.assertTrue(all(item['rows']==0 for item in manifest['tables'].values()))

    def test_014_upgrade_preserves_roles_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_cash_periods(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 15'):
            self.apply()
        original = sales.apply_snapshot(self.before_stock_custody,self.dsn,self.schema,include_cash_periods=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(15,self.pg.initialize_stock_custody(self.dsn,self.schema))
        result = sales.apply_snapshot(self.before_stock_custody,self.dsn,self.schema,include_stock_custody=True)
        self.assertEqual('already_imported',result['status'])
        self.assertEqual(original['verification']['companies'][self.a]['cash_counts'],
                         result['verification']['companies'][self.a]['cash_counts'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM stock_transfers'))

    def test_tenant_scope_and_read_only_custody(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_stock_custody(self.dsn,self.schema)
        self.apply()
        for company,other,amount in ((self.a,self.b,7),(self.b,self.a,4)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT rep FROM sales_stock_custody_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'rep':self.reps[company],'stock':amount}],
                                     self.pg.rows(db,'SELECT rep,stock::bigint FROM sales_stock_custody_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM stock_transfers WHERE company=%s',other))
                    self.assertTrue(self.pg.rows(db,'SELECT id FROM sales_main_stock_check'))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute('UPDATE stock_custody SET stock=0')
                self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restore_completes_and_preserves_custody_locations(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_stock_custody(self.dsn,self.schema)
        applied = self.apply()
        bundle = self.snapshot.with_name('custody-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(15,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles = {company:self.role(target)[0] for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,roles)['status'])
        with closing(self.connect(target)) as db,self.pg.read(db):
            self.assertEqual(applied['verification']['companies'],sales.target_metrics(db,include_stock_custody=True))
