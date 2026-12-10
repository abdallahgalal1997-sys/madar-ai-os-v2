import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from uuid import uuid4

from madar import core, inventory_counts, operations, postgres_sales_migration as sales, posting_periods, sales_returns
from test_postgres_stock_dispatch import StockDispatchFixture


class CustodySaleFixture(StockDispatchFixture):
    def seed_custody_sales(self):
        self.seed_stock_dispatch()
        self.before_custody_sales = self.snapshot
        self.snapshot = self.snapshot.with_name('custody-sales.sqlite3')
        with closing(core.connect(self.live)) as db,core.write(db):
            posting_periods.change(db,self.a,self.owner_a,'owner','reopen',
                                   {'revision':3,'reason':'Synthetic reopen for custody sales'})
            def order(company,user,product,customer,qty):
                return core.create_order(db,company,user,'owner',{
                    'customer':customer,'product':product,'qty':qty,'stock_source':self.reps[company],
                })['id']

            def request(company,user,identifier,qty):
                saved = core.permitted_order(db,company,user,'owner',identifier)
                return sales_returns.request_return(db,company,user,saved,{'qty':qty})['id']

            def receive(company,user,identifier,qty,destination):
                sales_returns.advance(db,company,user,identifier,'approve',{})
                data = {'sellable_qty':qty,'stock_destination':destination}
                key = str(uuid4())

                def execute():
                    return sales_returns.advance(db,company,user,identifier,'receive',data)

                result = core.command(db,company,user,key,'custody-return',data,execute)
                self.assertEqual(result,core.command(db,company,user,key,'custody-return',data,execute))

            self.custody_order = order(self.a,self.owner_a,self.product_a,self.customer_a,4)
            for step in ('ready','ship','deliver'):
                core.advance_order(db,self.a,self.owner_a,'owner',self.custody_order,step)
            self.custody_return = request(self.a,self.owner_a,self.custody_order,2)
            receive(self.a,self.owner_a,self.custody_return,1,self.reps[self.a])
            self.unreceived = request(self.a,self.owner_a,self.custody_order,1)
            self.rejected_return = request(self.a,self.owner_a,self.custody_order,1)
            sales_returns.advance(db,self.a,self.owner_a,self.rejected_return,'reject',{})
            self.custody_pending = order(self.a,self.owner_a,self.product_a,self.customer_a,2)
            extra = order(self.a,self.owner_a,self.product_a,self.customer_a,1)
            core.advance_order(db,self.a,self.owner_a,'owner',extra,'cancel')
            pos = inventory_counts.position(db,self.a,self.product_a,self.reps[self.a])
            pos.pop('reserved')
            pos.update(counted=8,note='Synthetic field count')
            self.custody_count = inventory_counts.record(db,self.a,{'id':self.reps[self.a]},
                                                       self.product_a,pos,self.reps[self.a])['id']
            inventory_counts.review(db,self.a,self.owner_a,self.product_a,self.custody_count,'adjust',
                                    {'reason':'Synthetic custody correction'},self.reps[self.a])
            pos = inventory_counts.position(db,self.a,self.product_a)
            pos.pop('reserved')
            pos.update(counted=12,note='Synthetic main count after custody operations')
            self.main_count = inventory_counts.record(db,self.a,self.owner_a,self.product_a,pos)['id']

            self.direct_order_b = order(self.b,self.owner_b,self.product_b,self.customer_b,1)
            self.main_return_b = request(self.b,self.owner_b,self.direct_order_b,1)
            receive(self.b,self.owner_b,self.main_return_b,1,'main')
        operations.snapshot(self.live,self.snapshot)


class CustodySaleSourceTests(CustodySaleFixture,unittest.TestCase):
    def setUp(self):
        self.seed_custody_sales()

    def test_sales_returns_and_count_reconcile_by_location_and_customer(self):
        before = sales.preflight(self.before_custody_sales,include_stock_dispatch=True)['companies']
        digest = self.digest()
        result = sales.preflight(self.snapshot,include_custody_sales=True)
        a,b = (result['companies'][company] for company in (self.a,self.b))
        self.assertEqual({'stock':22,'reserved':5},a['products'][self.product_a])
        self.assertEqual({'stock':12,'reserved':3},a['main_stock'][self.product_a])
        self.assertEqual([{'product':self.product_a,'rep':self.reps[self.a],'stock':8,'reserved':2}],a['stock_custody'])
        self.assertEqual(2,a['dispatches'][self.ship_a]['remaining'])
        doc = a['returns'][self.custody_return]
        self.assertEqual((1,1,1900,self.reps[self.a]),tuple(doc[key] for key in
                         ('sellable_qty','damaged_qty','journal_amount','stock_rep')))
        self.assertEqual(('pending',None),tuple(a['returns'][self.unreceived][key] for key in ('status','journal_amount')))
        self.assertEqual(('rejected',None),tuple(a['returns'][self.rejected_return][key] for key in ('status','journal_amount')))
        self.assertEqual(1900,a['customers'][self.customer_a]-before[self.a]['customers'][self.customer_a])
        self.assertEqual((10,8,2,-2),tuple(a['inventory_counts'][self.custody_count][key] for key in
                         ('expected','counted','reserved_at_review','adjustment')))
        self.assertEqual(12,a['inventory_counts'][self.main_count]['expected'])
        self.assertEqual({'stock':8,'reserved':0},b['main_stock'][self.product_b])
        self.assertIsNone(b['returns'][self.main_return_b]['stock_rep'])
        self.assertEqual(before[self.b]['customers'],b['customers'])
        self.assertEqual(before[self.a]['cash'],a['cash'])
        self.assertEqual(digest,self.digest())

    def test_rejects_invalid_customer_credit_and_older_scope(self):
        with self.assertRaisesRegex(ValueError,'main warehouse'):
            sales.preflight(self.snapshot,include_stock_dispatch=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE sales_returns SET amount=amount+1 WHERE id=?',(self.unreceived,))
        with self.assertRaisesRegex(ValueError,'Return amount'):
            sales.preflight(self.snapshot,include_custody_sales=True)

    def test_rejects_historical_custody_revision(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE inventory_counts SET movement_revision=movement_revision+1 WHERE id=?',
                       (self.custody_count,))
        with self.assertRaisesRegex(ValueError,'position or movement revision'):
            sales.preflight(self.snapshot,include_custody_sales=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class CustodySalePostgreSQLTests(CustodySaleFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_custody_sales_'+uuid4().hex
        self.seed_custody_sales()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_custody_sales=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_custody_sales_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_keeps_one_credit_and_matching_positions(self):
        self.assertEqual(17,self.pg.initialize_custody_sales(self.dsn,self.schema))
        gate = Barrier(2)

        def execute():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(execute) for _ in range(2)]
            results = [task.result(timeout=14) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[result['status'] for result in results])
        expected = sales.preflight(self.snapshot,include_custody_sales=True)
        for result in results:
            self.assertEqual(expected['companies'],result['verification']['companies'])
            self.assertEqual(expected['tables'],result['tables'])

    def test_wrong_postgres_custody_view_rolls_back_all_rows(self):
        from madar import postgres_migration
        self.pg.initialize_custody_sales(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_stock_custody_check RENAME TO original_custody_check')
            db.execute('CREATE VIEW sales_stock_custody_check AS SELECT company,product,rep,stock,reserved+1 AS reserved'
                       ' FROM original_custody_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.CUSTODY_SALE_TABLES)
            self.assertTrue(all(row['rows']==0 for row in manifest['tables'].values()))

    def test_upgrade_016_keeps_roles_and_refuses_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_stock_dispatch(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 17'):
            self.apply()
        sales.apply_snapshot(self.before_custody_sales,self.dsn,self.schema,include_stock_dispatch=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(17,self.pg.initialize_custody_sales(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_custody_sales,self.dsn,self.schema,include_custody_sales=True)
        self.assertEqual('already_imported',replay['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertTrue(self.pg.rows(db,'SELECT stock FROM sales_stock_custody_check'))

    def test_tenant_custody_reports_are_scoped_and_cannot_write(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_custody_sales(self.dsn,self.schema)
        self.apply()
        for company,other,quantity in ((self.a,self.b,8),(self.b,self.a,3)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT stock FROM sales_stock_custody_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'stock':quantity}],self.pg.rows(db,'SELECT stock FROM sales_stock_custody_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_return_check WHERE company=%s',other))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute('UPDATE stock_custody SET stock=0')
                self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restore_matches_custody_reserved_and_customer_balance(self):
        from madar import postgres_recovery as recovery,postgres_tenant as tenant
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_custody_sales(self.dsn,self.schema)
        imported = self.apply()
        bundle = self.snapshot.with_name('custody-sales-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(17,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        users = {company:self.role(target) for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,
                         {company:pair[0] for company,pair in users.items()})['status'])
        with closing(self.connect(target)) as db,self.pg.read(db):
            self.assertEqual(imported['verification']['companies'],sales.target_metrics(db,include_custody_sales=True))
        with closing(self.connect(users[self.a][1])) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([{'stock':8,'reserved':2}],
                             self.pg.rows(db,'SELECT stock,reserved FROM sales_stock_custody_check'))
            self.assertEqual([{'credit':1900}],self.pg.rows(db,"SELECT credit FROM sales_account_entries WHERE ref=%s",
                                                          self.custody_return))
