"""Reconcile new PostgreSQL custody-sale returns against SQLite."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import test_postgres_cutover_rehearsal as cutover
import test_postgres_return_write as main
import test_postgres_write as atomic
from madar import catalog, core, operations, postgres_write, sales_returns, stock_custody, treasury
from madar import postgres_recovery as recovery, postgres_sales_migration as migration
from madar import postgres_storage as pg, postgres_tenant as tenant


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class CustodyReturnTests(cutover.CutoverFixture,unittest.TestCase):
    connect = atomic.AtomicWriteTests.connect
    role = atomic.AtomicWriteTests.role
    manifest = atomic.AtomicWriteTests.manifest
    problem = main.MainReturnTests.problem

    def setUp(self):
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.schema = 'madar_pilot_custody_return_'+uuid4().hex
        self.seed_cutover()
        self.snapshot = self.snapshot.with_name('new-custody-return.sqlite3')
        self.bundle = self.snapshot.with_name('custody-return-backup')
        self.source_rep = self.reps[self.a]
        self.product = self.product_a
        self.customer = self.customer_a
        with closing(core.connect(self.live)) as db,core.write(db):
            self.destination = core.one(db,"SELECT user_id FROM members WHERE company=? AND role='rep' AND user_id<>?",
                                        self.a,self.source_rep)['user_id']
            settings = core.one(db,'''SELECT p.price,s.revision,s.category FROM products p JOIN product_settings s
                                  ON s.company=p.company AND s.product=p.id WHERE p.company=? AND p.id=?''',
                                self.a,self.product)
            catalog.update_product(db,self.a,self.owner_a,self.product,{**dict(settings),'active':True})
            self.order = core.create_order(db,self.a,self.owner_a,'owner',{
                'customer':self.customer,'product':self.product,'qty':4,'stock_source':self.source_rep,
            })['id']
            core.approve_order(db,self.a,self.owner_a,'owner',self.order)
            self.assertEqual('invoiced',core.permitted_order(db,self.a,self.owner_a,'owner',self.order)['status'])
        operations.snapshot(self.live,self.snapshot)
        self.before_source = self.digest()
        self.assertEqual(29,pg.initialize_push_history(self.dsn,self.schema))
        self.assertEqual('imported',migration.apply_snapshot(self.snapshot,self.dsn,self.schema,
                         include_push_history=True,fresh_sessions=True)['status'])
        self.assertEqual('backed_up',recovery.backup(self.dsn,self.schema,self.bundle)['status'])
        self.assertEqual('restored',recovery.restore(self.target,self.schema,self.bundle)['status'])

    def request(self, qty=2, *, actor=None, company=None, key=None, target=None):
        return postgres_write.request_custody_return(target or self.target,self.schema,self.bundle,company or self.a,
            actor or self.source_rep,self.order,key or str(uuid4()),{'qty':qty})

    def advance(self, ref, action, data=None, *, actor=None, company=None, key=None):
        return postgres_write.advance_custody_return(self.target,self.schema,self.bundle,company or self.a,
            actor or self.accountant['id'],ref,key or str(uuid4()),action,{} if data is None else data)

    def state(self):
        with closing(self.connect(self.target)) as db,pg.read(db):
            total = pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                           self.a,self.product)
            main_stock = pg.one(db,'SELECT stock,reserved FROM sales_main_stock_check WHERE company=%s AND id=%s',
                                self.a,self.product)
            positions = []
            for rep in (self.source_rep,self.destination):
                actual = pg.one(db,'SELECT stock,reserved FROM stock_custody WHERE company=%s AND product=%s AND rep=%s',
                                self.a,self.product,rep)
                projected = pg.one(db,"""SELECT stock,reserved FROM sales_stock_custody_check
                                         WHERE company=%s AND product=%s AND rep=%s""",self.a,self.product,rep)
                self.assertEqual(actual,projected)
                positions.append(tuple(actual.values()) if actual else (0,0))
            damaged = pg.one(db,"""SELECT COALESCE(SUM(damaged_qty),0) AS qty FROM sales_return_check
                                    WHERE company=%s AND product=%s AND status='received'""",self.a,self.product)['qty']
            balance = pg.one(db,"""SELECT COALESCE(SUM(debit-credit),0) AS balance FROM sales_account_entries
                                    WHERE company=%s AND customer=%s""",self.a,self.customer)['balance']
            cash = postgres_write._cash_balance(db,self.a)
            return tuple(total.values()),tuple(main_stock.values()),*positions,damaged,balance,cash

    def sqlite_state(self, db):
        product = core.one(db,'SELECT stock,reserved FROM products WHERE company=? AND id=?',self.a,self.product)
        positions = [tuple(stock_custody.position(db,self.a,self.product,rep).values())
                     for rep in (None,self.source_rep,self.destination)]
        damaged = core.one(db,"""SELECT COALESCE(SUM(r.qty-r.sellable_qty),0) AS qty FROM sales_returns r
                                  JOIN orders o ON o.company=r.company AND o.id=r.order_id
                                  WHERE r.company=? AND o.product=? AND r.status='received'""",self.a,self.product)['qty']
        return tuple(product),*positions,damaged,core.customer_balance(db,self.a,self.customer),treasury.cash_balance(db,self.a)

    def test_default_main_alternate_rep_and_all_damaged_match_sqlite(self):
        opening = self.state()
        path = self.snapshot.with_name('custody-return-reference.sqlite3')
        operations.snapshot(self.snapshot,path)
        with closing(core.connect(path)) as db,core.write(db):
            self.assertEqual(opening,self.sqlite_state(db))
            db.execute('UPDATE products SET price=price+123 WHERE company=? AND id=?',(self.a,self.product))
            with closing(self.connect(self.target)) as target,pg.write(target):
                target.execute('UPDATE products SET price=price+123 WHERE company=%s AND id=%s',(self.a,self.product))
            rep = {'id':self.source_rep}
            order = core.permitted_order(db,self.a,rep,'rep',self.order)
            for body,destination in (({},self.source_rep),({'stock_destination':'main'},None),
                    ({'stock_destination':self.destination},self.destination),({'sellable_qty':0},self.source_rep)):
                created = self.request(1)
                ref = created['id']
                with patch('madar.core.identifier',return_value=ref):
                    self.assertEqual(created,sales_returns.request_return(db,self.a,rep,order,{'qty':1}))
                self.assertEqual(order['total']//4,created['amount'])
                for action,data in (('approve',{}),('receive',body)):
                    self.assertEqual(sales_returns.advance(db,self.a,self.accountant,ref,action,data),
                                     self.advance(ref,action,data))
                    self.assertEqual(self.sqlite_state(db),self.state())
                with closing(self.connect(self.target)) as target,pg.read(target):
                    record = pg.one(target,"""SELECT stock_rep,sellable_qty,damaged_qty,journal_amount
                                               FROM sales_return_check WHERE company=%s AND id=%s""",self.a,ref)
                    sellable = body.get('sellable_qty',1)
                    self.assertEqual((destination,sellable,1-sellable,created['amount']),tuple(record.values()))
                    events = pg.rows(target,"""SELECT o.event,o.payload FROM audit a JOIN outbox o ON o.id=a.id
                                               WHERE a.company=%s AND a.subject=%s ORDER BY a.id""",self.a,ref)
                    self.assertEqual(['sale_return.requested','sale_return.approved','sale_return.received'],
                                     [event['event'] for event in events])
                    self.assertTrue(all(json.loads(event['payload'])==
                        {'company':self.a,'return_id':ref,'order':self.order} for event in events))
        total,main_stock,source,destination,damaged,balance,cash = opening
        self.assertEqual(((total[0]+3,total[1]),(main_stock[0]+1,main_stock[1]),(source[0]+1,source[1]),
                          (destination[0]+1,destination[1]),damaged+1,balance-4*(order['total']//4),cash),self.state())
        self.assertEqual(self.before_source,self.digest())

    def test_rejection_and_concurrent_requests_reserve_at_most_invoice_quantity(self):
        opening = self.state()
        first = self.request(4)
        self.problem('return_quantity_exceeded',self.request,1)
        self.advance(first['id'],'approve')
        self.advance(first['id'],'reject')
        self.assertEqual(opening,self.state())
        gate = Barrier(2)

        def request():
            gate.wait(timeout=5)
            try:
                return self.request(3)
            except core.Problem as error:
                return error.code

        before = self.manifest()['tables']
        with ThreadPoolExecutor(max_workers=2) as pool:
            left,right = pool.submit(request),pool.submit(request)
            results = left.result(timeout=15),right.result(timeout=15)
        self.assertIn('return_quantity_exceeded',results)
        created, = (item for item in results if isinstance(item,dict))
        ref = created['id']
        self.advance(ref,'approve')
        gate = Barrier(2)
        key = str(uuid4())

        def receive():
            gate.wait(timeout=5)
            return self.advance(ref,'receive',{'sellable_qty':2},key=key)

        with ThreadPoolExecutor(max_workers=2) as pool:
            left,right = pool.submit(receive),pool.submit(receive)
            self.assertEqual(left.result(timeout=15),right.result(timeout=15))
        self.problem('idempotency_conflict',self.advance,ref,'receive',{'sellable_qty':1},key=key)
        self.problem('invalid_return_stage',self.advance,ref,'receive')
        self.assertEqual(before['journal']['rows']+1,self.manifest()['tables']['journal']['rows'])
        self.assertEqual(opening[2][0]+2,self.state()[2][0])

    def test_roles_destinations_stock_source_and_isolated_target(self):
        before = self.manifest()
        self.problem('order_not_found',self.request,actor=self.destination)
        self.problem('order_not_found',self.request,company=self.b,actor=self.reps[self.b])
        self.problem('postgres_write_scope',postgres_write.request_main_return,self.target,self.schema,
                     self.bundle,self.a,self.source_rep,self.order,str(uuid4()),{'qty':1})
        self.assertEqual(before,self.manifest())
        ref = self.request()['id']
        self.problem('forbidden',self.advance,ref,'approve',actor=self.source_rep)
        self.problem('return_not_found',self.advance,ref,'approve',company=self.b,actor=self.owner_b['id'])
        self.advance(ref,'approve')
        before = self.manifest()
        for destination in (self.reps[self.b],self.accountant['id'],None,2):
            self.problem('stock_location_not_found',self.advance,ref,'receive',{'stock_destination':destination})
        self.problem('invalid_sellable_qty',self.advance,ref,'receive',{'sellable_qty':True})
        self.assertEqual(before,self.manifest())
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            self.request(target=self.dsn)
        principal,_ = self.role(self.target)
        tenant.bind_role(self.target,self.schema,principal,self.a)
        with self.assertRaisesRegex(ValueError,'already shared or has bindings'):
            self.advance(ref,'receive')

    def test_rollback_inventory_and_journal_after_outbox_failure_then_retry(self):
        ref = self.request()['id']
        self.advance(ref,'approve')
        before = self.manifest()
        key = str(uuid4())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute("""CREATE FUNCTION fail_custody_return_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
                          BEGIN RAISE EXCEPTION 'synthetic failure' USING ERRCODE='P0001'; END $$""")
            db.execute("""CREATE TRIGGER fixture_custody_return_failure BEFORE INSERT ON outbox
                          FOR EACH ROW EXECUTE FUNCTION fail_custody_return_fixture()""")
        data = {'stock_destination':self.destination,'sellable_qty':1}
        with self.assertRaises(pg.DatabaseError) as failed:
            self.advance(ref,'receive',data,key=key)
        self.assertEqual('P0001',failed.exception.sqlstate)
        self.assertEqual(before,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('DROP TRIGGER fixture_custody_return_failure ON outbox')
            changed = db.execute("""UPDATE posting_period_locks
                                      SET closed_through=(clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date,
                                          cutoff_utc=(((clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date+1)::timestamp
                                                        AT TIME ZONE 'Africa/Cairo') WHERE company=%s""",
                                 (self.a,)).rowcount
            self.assertEqual(1,changed)
        locked = self.manifest()
        self.problem('posting_period_closed',self.advance,ref,'receive',data,key=key)
        self.assertEqual(locked,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('UPDATE posting_period_locks SET closed_through=NULL,cutoff_utc=NULL WHERE company=%s',(self.a,))
        result = self.advance(ref,'receive',data,key=key)
        self.assertEqual('received',result['status'])
        self.assertEqual(result,self.advance(ref,'receive',data,key=key))
        self.assertEqual(self.before_source,self.digest())
