"""Atomic PostgreSQL write rehearsals on an isolated synthetic recovery target."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from uuid import uuid4

from psycopg import sql
from psycopg.conninfo import make_conninfo

import test_postgres_cutover_rehearsal as cutover
from madar import core, operations, postgres_migration, postgres_write, stock_custody
from madar import postgres_recovery as recovery, postgres_sales_migration as sales
from madar import postgres_storage as pg, postgres_tenant as tenant


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class AtomicWriteTests(cutover.CutoverFixture,unittest.TestCase):
    connect = cutover.CutoverPostgreSQLTests.connect
    role = cutover.CutoverPostgreSQLTests.role

    def setUp(self):
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.schema = 'madar_pilot_atomic_'+uuid4().hex
        self.seed_cutover()
        self.snapshot = self.snapshot.with_name('atomic-write.sqlite3')
        self.product = self.quote_products[self.a]
        self.customer = self.customers[self.a]['own']
        with closing(core.connect(self.live)) as db,core.write(db):
            data = {'customer':self.customer,'product':self.product,'qty':2}
            self.order = core.create_order(db,self.a,{'id':self.reps[self.a]},'rep',data)['id']
            self.other_order = core.create_order(db,self.a,{'id':self.reps[self.a]},'rep',data)['id']
            data['qty'] = 10_000
            self.oversized = core.create_order(db,self.a,{'id':self.reps[self.a]},'rep',data)['id']
            data = {'customer':self.customers[self.b]['own'],'product':self.quote_products[self.b],'qty':1}
            self.physical = core.create_order(db,self.b,{'id':self.reps[self.b]},'rep',data)['id']
        operations.snapshot(self.live,self.snapshot)
        self.before_source = self.digest()
        self.bundle = self.snapshot.with_name('atomic-write-bundle')
        self.assertEqual(29,pg.initialize_push_history(self.dsn,self.schema))
        self.assertEqual('imported',sales.apply_snapshot(self.snapshot,self.dsn,self.schema,
                         include_push_history=True,fresh_sessions=True)['status'])
        recovery.backup(self.dsn,self.schema,self.bundle)
        recovery.restore(self.target,self.schema,self.bundle)
        self.key = str(uuid4())

    def approve(self, *, company=None, actor=None, order=None, key=None, target=None):
        return postgres_write.approve_main_order(target or self.target,self.schema,self.bundle,
            company or self.a,actor or self.owner_a['id'],order or self.order,key or self.key)

    def manifest(self, dsn=None):
        with closing(self.connect(dsn or self.target)) as db,pg.read(db):
            return postgres_migration.manifest(db,postgres=True,tables=sales.PUSH_HISTORY_TABLES)

    def state_pg(self):
        with closing(self.connect(self.target)) as db,pg.read(db):
            return {
                'position':pg.one(db,"SELECT stock::bigint,reserved::bigint FROM sales_main_stock_check "
                                     "WHERE company=%s AND id=%s",self.a,self.product),
                'balance':pg.one(db,"SELECT COALESCE(SUM(debit-credit),0)::bigint AS amount FROM sales_account_entries "
                                    "WHERE company=%s AND customer=%s",self.a,self.customer)['amount'],
                'journal':pg.one(db,"SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='invoice' AND ref=%s",
                                 self.a,self.order),
                'moves':pg.one(db,'SELECT qty FROM moves WHERE company=%s AND order_id=%s',self.a,self.order),
                'cost':pg.one(db,'SELECT unit_cost FROM order_reference_costs WHERE company=%s AND order_id=%s',
                              self.a,self.order),
                'events':pg.rows(db,"""SELECT a.action,o.event,o.payload FROM audit a LEFT JOIN outbox o ON o.id=a.id
                                         WHERE a.company=%s AND a.subject=%s AND a.action<>'order.created'
                                         ORDER BY a.id""",self.a,self.order),
            }

    def sqlite_reference(self):
        path = self.snapshot.with_name('atomic-sqlite-reference.sqlite3')
        operations.snapshot(self.snapshot,path)
        with closing(core.connect(path)) as db,core.write(db):
            expected = core.command(db,self.a,self.owner_a,self.key,f'/orders/{self.order}/approve',{},
                                    lambda:core.approve_order(db,self.a,self.owner_a,'owner',self.order))
            state = {
                'position':stock_custody.position(db,self.a,self.product),
                'balance':core.one(db,'SELECT COALESCE(SUM(debit-credit),0) AS amount FROM account_entries '
                                      'WHERE company=? AND customer=?',self.a,self.customer)['amount'],
                'journal':dict(core.one(db,"SELECT debit,credit,amount FROM journal WHERE company=? AND kind='invoice' AND ref=?",
                                         self.a,self.order)),
                'moves':dict(core.one(db,'SELECT qty FROM moves WHERE company=? AND order_id=?',self.a,self.order)),
                'cost':dict(core.one(db,'SELECT unit_cost FROM order_reference_costs WHERE company=? AND order_id=?',
                                      self.a,self.order)),
                'events':core.rows(db,"""SELECT a.action,o.event,o.payload FROM audit a LEFT JOIN outbox o ON o.id=a.id
                                          WHERE a.company=? AND a.subject=? AND a.action<>'order.created'
                                          ORDER BY a.id""",self.a,self.order),
            }
        return expected,state

    def assert_problem(self, code, **options):
        with self.assertRaises(core.Problem) as denied:
            self.approve(**options)
        self.assertEqual(code,denied.exception.code)

    def test_parallel_replay_posts_one_invoice_with_same_sqlite_effect(self):
        expected,state = self.sqlite_reference()
        before = self.state_pg()
        before_tables = self.manifest()['tables']
        with closing(self.connect(self.target)) as db,pg.read(db):
            other_company = sales.target_metrics(db,include_push_history=True)[self.b]
        gate = Barrier(2)

        def worker():
            gate.wait(timeout=5)
            return self.approve()

        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(worker)
            right = pool.submit(worker)
            self.assertEqual([expected,expected],[left.result(timeout=15),right.result(timeout=15)])
        actual = self.state_pg()
        self.assertEqual(state,actual)
        after_tables = self.manifest()['tables']
        self.assertEqual({'products','orders','moves','journal','order_reference_costs','audit','outbox','commands'},
                         {table for table in before_tables if before_tables[table]!=after_tables[table]})
        with closing(self.connect(self.target)) as db,pg.read(db):
            self.assertEqual(other_company,sales.target_metrics(db,include_push_history=True)[self.b])
        self.assertEqual(2,before['position']['stock']-actual['position']['stock'])
        self.assertEqual(before['position']['reserved'],actual['position']['reserved'])
        self.assertEqual(actual['journal']['amount'],actual['balance']-before['balance'])
        self.assert_problem('idempotency_conflict',order=self.other_order)
        self.assert_problem('order_not_waiting',key=str(uuid4()))
        self.assertEqual(self.before_source,self.digest())

    def test_journal_and_outbox_failures_roll_back_every_table_then_retry(self):
        before = self.manifest()
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute("""CREATE FUNCTION refuse_fixture_write() RETURNS trigger LANGUAGE plpgsql AS $$
                          BEGIN RAISE EXCEPTION 'synthetic failure' USING ERRCODE='P0001'; END $$""")
        for table in ('journal','outbox'):
            with closing(self.connect(self.target)) as db,pg.write(db):
                db.execute(sql.SQL('CREATE TRIGGER fixture_failure BEFORE INSERT ON {} FOR EACH ROW '
                                   'EXECUTE FUNCTION refuse_fixture_write()').format(sql.Identifier(table)))
            with self.assertRaises(pg.DatabaseError) as failed:
                self.approve()
            self.assertEqual('P0001',failed.exception.sqlstate)
            self.assertEqual(before,self.manifest())
            with closing(self.connect(self.target)) as db,pg.write(db):
                db.execute(sql.SQL('DROP TRIGGER fixture_failure ON {}').format(sql.Identifier(table)))
        self.assertEqual('invoiced',self.approve()['status'])
        self.assertEqual('invoiced',self.approve()['status'])

    def test_role_company_stock_and_fulfillment_rejections_leave_snapshot_intact(self):
        before = self.manifest()
        self.assert_problem('company_not_found',company=self.b)
        self.assert_problem('order_not_found',order=self.physical)
        self.assert_problem('forbidden',actor=self.reps[self.a])
        self.assert_problem('stock_short',order=self.oversized)
        self.assert_problem('postgres_write_scope',company=self.b,actor=self.owner_b['id'],order=self.physical)
        self.assertEqual(before,self.manifest())
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            self.approve(target=self.dsn)
        principal,_ = self.role(self.target)
        tenant.bind_role(self.target,self.schema,principal,self.a)
        with self.assertRaisesRegex(ValueError,'already shared or has bindings'):
            self.approve()

    def test_closed_period_refuses_the_invoice_and_reverses_stock(self):
        with closing(self.connect(self.target)) as db,pg.write(db):
            changed = db.execute("""UPDATE posting_period_locks
                                     SET closed_through=(clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date,
                                         cutoff_utc=(((clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date+1)::timestamp
                                                     AT TIME ZONE 'Africa/Cairo')
                                     WHERE company=%s""",(self.a,)).rowcount
            self.assertEqual(1,changed)
        before = self.manifest()
        self.assert_problem('posting_period_closed')
        self.assertEqual(before,self.manifest())

    def test_recovery_rollback_rebuilds_clean_target_without_rewriting_the_source(self):
        original = self.manifest(self.dsn)
        self.assertEqual('invoiced',self.approve()['status'])
        with self.assertRaisesRegex(ValueError,'differs from the capture'):
            recovery.verify(self.target,self.schema,self.bundle)
        database = 'madar_rollback_'+uuid4().hex
        with closing(self.connect(self.target)) as db:
            db.execute(sql.SQL('CREATE DATABASE {}').format(sql.Identifier(database)))
        clean = make_conninfo(self.target,dbname=database)
        self.assertEqual('restored',recovery.restore(clean,self.schema,self.bundle)['status'])
        self.assertEqual('verified',recovery.verify(clean,self.schema,self.bundle)['status'])
        self.assertEqual(original,self.manifest(clean))
        self.assertEqual(original,self.manifest(self.dsn))
        self.assertEqual(self.before_source,self.digest())
