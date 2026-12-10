"""Main-warehouse return rehearsal matched to the SQLite reference."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import test_postgres_cutover_rehearsal as cutover
import test_postgres_write as atomic
from madar import core, postgres_write, sales_returns, stock_custody, treasury
from madar import postgres_storage as pg, postgres_tenant as tenant


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class MainReturnTests(cutover.CutoverFixture,unittest.TestCase):
    setUp = atomic.AtomicWriteTests.setUp
    connect = atomic.AtomicWriteTests.connect
    role = atomic.AtomicWriteTests.role
    approve = atomic.AtomicWriteTests.approve
    manifest = atomic.AtomicWriteTests.manifest
    sqlite_reference = atomic.AtomicWriteTests.sqlite_reference

    def request_return(self, qty=2, *, company=None, actor=None, order=None, key=None, target=None):
        return postgres_write.request_main_return(target or self.target,self.schema,self.bundle,company or self.a,
            actor or self.reps[self.a],order or self.order,key or str(uuid4()),{'qty':qty})

    def advance(self, return_id, action, data=None, *, actor=None, company=None, key=None):
        return postgres_write.advance_main_return(self.target,self.schema,self.bundle,company or self.a,
            actor or self.accountant['id'],return_id,key or str(uuid4()),action,{} if data is None else data)

    def problem(self, code, action, *args, **kwargs):
        with self.assertRaises(core.Problem) as denied:
            action(*args,**kwargs)
        self.assertEqual(code,denied.exception.code)

    def state(self, company=None):
        company = company or self.a
        product = self.quote_products[company]
        customer = self.customers[company]['own']
        with closing(self.connect(self.target)) as db,pg.read(db):
            totals = pg.one(db,"""SELECT stock::bigint,reserved::bigint FROM sales_main_stock_check
                                    WHERE company=%s AND id=%s""",company,product)
            damaged = pg.one(db,"""SELECT COALESCE(SUM(damaged_qty),0)::bigint AS units FROM sales_return_check
                                     WHERE company=%s AND product=%s AND status='received'""",
                             company,product)['units']
            balance = pg.one(db,"""SELECT COALESCE(SUM(debit-credit),0)::bigint AS amount FROM sales_account_entries
                                     WHERE company=%s AND customer=%s""",company,customer)['amount']
            cash = pg.one(db,"""SELECT COALESCE(SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END),0)::bigint
                                         AS amount FROM journal WHERE company=%s AND (debit='CASH' OR credit='CASH')""",
                          company)['amount']
        return totals['stock'],totals['reserved'],damaged,balance,cash

    def sqlite_state(self, db):
        position = stock_custody.position(db,self.a,self.product)
        damaged = core.one(db,"""SELECT COALESCE(SUM(r.qty-r.sellable_qty),0) AS units FROM sales_returns r
                                  JOIN orders o ON o.company=r.company AND o.id=r.order_id
                                  WHERE r.company=? AND o.product=? AND r.status='received'""",
                           self.a,self.product)['units']
        return (position['stock'],position['reserved'],damaged,core.customer_balance(db,self.a,self.customer),
                treasury.cash_balance(db,self.a))

    def test_mixed_return_matches_sqlite_and_uses_original_price_without_cash_change(self):
        self.approve()
        self.sqlite_reference()
        reference = self.snapshot.with_name('atomic-sqlite-reference.sqlite3')
        opening = self.state()
        other = self.state(self.b)
        before = self.manifest()['tables']
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('UPDATE products SET price=price+123 WHERE company=%s AND id=%s',(self.a,self.product))
        rep = {'id':self.reps[self.a]}
        with closing(core.connect(reference)) as db,core.write(db):
            db.execute('UPDATE products SET price=price+123 WHERE company=? AND id=?',(self.a,self.product))
            original = core.permitted_order(db,self.a,rep,'rep',self.order)
            self.assertEqual(opening,self.sqlite_state(db))
            requested = self.request_return()
            ret = requested['id']
            with patch('madar.core.identifier',return_value=ret):
                self.assertEqual(requested,sales_returns.request_return(db,self.a,rep,original,{'qty':2}))
            self.assertEqual(original['total'],requested['amount'])
            self.assertEqual(opening,self.state())
            for action,data in (('approve',{}),('receive',{'sellable_qty':1,'stock_destination':'main'})):
                self.assertEqual(sales_returns.advance(db,self.a,self.accountant,ret,action,data),
                                 self.advance(ret,action,data))
                self.assertEqual(self.sqlite_state(db),self.state())
        self.assertEqual((opening[0]+1,opening[1],opening[2]+1,opening[3]-requested['amount'],opening[4]),self.state())
        self.assertEqual(other,self.state(self.b))
        with closing(self.connect(self.target)) as db,pg.read(db):
            self.assertEqual({'debit':'SALES_RETURNS','credit':'AR','amount':requested['amount']},
                pg.one(db,"SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='sale_return' AND ref=%s",
                       self.a,ret))
            self.assertEqual([{'action':'sale_return.requested'},{'action':'sale_return.approved'},
                              {'action':'sale_return.received'}],
                             pg.rows(db,'SELECT action FROM audit WHERE company=%s AND subject=%s ORDER BY id',self.a,ret))
        after = self.manifest()['tables']
        self.assertEqual({'sales_returns','products','journal','audit','outbox','commands'},
                         {name for name in before if after[name]!=before[name]})
        self.assertEqual(self.before_source,self.digest())

    def test_lifecycle_and_rejection_release_quantity_without_posting(self):
        self.problem('return_requires_invoice',self.request_return)
        self.approve()
        opening = self.state()
        ret = self.request_return()['id']
        self.problem('return_quantity_exceeded',self.request_return,1)
        self.problem('invalid_return_stage',self.advance,ret,'receive')
        self.advance(ret,'approve')
        for data in ({'sellable_qty':3},{'sellable_qty':-1},{'sellable_qty':True}):
            self.problem('invalid_sellable_qty',self.advance,ret,'receive',data)
        self.problem('postgres_write_scope',self.advance,ret,'receive',{'stock_destination':self.reps[self.a]})
        self.problem('invalid_return_fields',self.advance,ret,'reject',{'amount':1})
        self.assertEqual('rejected',self.advance(ret,'reject')['status'])
        self.problem('invalid_return_stage',self.advance,ret,'approve')
        self.assertEqual(opening,self.state())
        fresh = self.request_return()['id']
        self.advance(fresh,'approve')
        result = self.advance(fresh,'receive',{'sellable_qty':0})
        self.assertEqual(0,result['sellable_qty'])
        self.assertEqual((opening[0],opening[1],opening[2]+2,opening[3]-result['amount'],opening[4]),self.state())

    def test_concurrent_reservations_and_receipt_replays_record_one_effect(self):
        self.approve()
        opening = self.state()
        gate = Barrier(2)

        def request():
            gate.wait(timeout=5)
            try:
                return self.request_return()
            except core.Problem as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            first,second = pool.submit(request),pool.submit(request)
            results = (first.result(timeout=15),second.result(timeout=15))
        item, = (row for row in results if isinstance(row,dict))
        self.assertIn('return_quantity_exceeded',results)
        ret = item['id']
        self.advance(ret,'approve')
        key = str(uuid4())
        gate = Barrier(2)

        def receive():
            gate.wait(timeout=5)
            return self.advance(ret,'receive',key=key)

        before = self.manifest()['tables']
        with ThreadPoolExecutor(max_workers=2) as pool:
            first,second = pool.submit(receive),pool.submit(receive)
            self.assertEqual(first.result(timeout=15),second.result(timeout=15))
        after = self.manifest()['tables']
        for name in ('journal','audit','outbox','commands'):
            self.assertEqual(before[name]['rows']+1,after[name]['rows'])
        self.assertEqual((opening[0]+2,opening[1],opening[2],opening[3]-item['amount'],opening[4]),self.state())
        self.problem('idempotency_conflict',self.advance,ret,'receive',{'sellable_qty':0},key=key)

    def test_tenant_rep_scope_and_unpublished_target_guard(self):
        self.approve()
        with closing(self.connect(self.target)) as db,pg.read(db):
            different = pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='rep' AND user_id<>%s",
                               self.a,self.reps[self.a])['user_id']
            custody_sale = pg.one(db,"SELECT id FROM orders WHERE company=%s AND status='invoiced' AND stock_rep IS NOT NULL LIMIT 1",
                                  self.a)['id']
        before = self.manifest()
        self.problem('order_not_found',self.request_return,actor=different)
        self.problem('order_not_found',self.request_return,company=self.b,actor=self.reps[self.b])
        self.problem('company_not_found',self.request_return,company=self.b)
        self.problem('postgres_write_scope',self.request_return,actor=self.owner_a['id'],order=custody_sale)
        self.assertEqual(before,self.manifest())
        ret = self.request_return()['id']
        before = self.manifest()
        self.problem('forbidden',self.advance,ret,'approve',actor=self.reps[self.a])
        self.problem('return_not_found',self.advance,ret,'approve',company=self.b,actor=self.owner_b['id'])
        self.assertEqual(before,self.manifest())
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            self.request_return(target=self.dsn)
        principal,_ = self.role(self.target)
        tenant.bind_role(self.target,self.schema,principal,self.a)
        with self.assertRaisesRegex(ValueError,'already shared or has bindings'):
            self.advance(ret,'approve')

    def test_closed_period_and_late_outbox_failure_rollback_approved_return(self):
        self.approve()
        ret = self.request_return()['id']
        self.advance(ret,'approve')
        before = self.manifest()
        key = str(uuid4())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute("""CREATE FUNCTION refuse_return_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
                          BEGIN RAISE EXCEPTION 'synthetic failure' USING ERRCODE='P0001'; END $$""")
            db.execute("""CREATE TRIGGER fixture_return_failure BEFORE INSERT ON outbox FOR EACH ROW
                          EXECUTE FUNCTION refuse_return_fixture()""")
        with self.assertRaises(pg.DatabaseError) as failed:
            self.advance(ret,'receive',key=key)
        self.assertEqual('P0001',failed.exception.sqlstate)
        self.assertEqual(before,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('DROP TRIGGER fixture_return_failure ON outbox')
            changed = db.execute("""UPDATE posting_period_locks
                                        SET closed_through=(clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date,
                                            cutoff_utc=(((clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date+1)::timestamp
                                                        AT TIME ZONE 'Africa/Cairo')
                                        WHERE company=%s""",(self.a,)).rowcount
            self.assertEqual(1,changed)
        locked = self.manifest()
        self.problem('posting_period_closed',self.advance,ret,'receive',key=key)
        self.assertEqual(locked,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('UPDATE posting_period_locks SET closed_through=NULL,cutoff_utc=NULL WHERE company=%s',(self.a,))
        self.assertEqual('received',self.advance(ret,'receive',key=key)['status'])
