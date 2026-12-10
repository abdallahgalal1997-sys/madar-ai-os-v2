"""Cash-refund write rehearsal compared to SQLite and the historical refund view."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import test_postgres_cash_receipt as cash
import test_postgres_cutover_rehearsal as cutover
from madar import core, operations, postgres_write, treasury
from madar import postgres_storage as pg, postgres_tenant as tenant


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class CashRefundTests(cutover.CutoverFixture,unittest.TestCase):
    setUp = cash.CashReceiptTests.setUp
    connect = cash.CashReceiptTests.connect
    manifest = cash.CashReceiptTests.manifest
    role = cash.CashReceiptTests.role
    pg_state = cash.CashReceiptTests.pg_state

    def state(self):
        return self.pg_state(self.a,self.customer)

    def fund(self, credit=1000, *, custody=False):
        balance = self.state()[1]
        amount = max(1,balance+credit)
        action = postgres_write.receive_custody if custody else postgres_write.receive_cash
        actor = self.reps[self.a] if custody else self.owner_a['id']
        result = action(self.target,self.schema,self.bundle,self.a,actor,self.customer,str(uuid4()),{'amount':amount})
        self.assertGreaterEqual(-result['balance'],credit)
        return amount

    def refund(self, amount=100, *, reason='Synthetic payment reversal', actor=None, company=None, customer=None,
               key=None, target=None, data=None):
        if data is None:
            data = {'amount':amount,'reason':reason}
        return postgres_write.refund_customer(target or self.target,self.schema,self.bundle,company or self.a,
            actor or self.owner_a['id'],customer or self.customer,key or str(uuid4()),data)

    def problem(self, code, *args, **options):
        with self.assertRaises(core.Problem) as denied:
            self.refund(*args,**options)
        self.assertEqual(code,denied.exception.code)

    def test_partial_and_exact_refunds_match_sqlite_and_preserve_documents_and_stock(self):
        reference = self.snapshot.with_name('refund-sqlite-reference.sqlite3')
        operations.snapshot(self.snapshot,reference)
        other = self.pg_state(self.b,self.foreign_customer)
        paid = self.fund()
        before = self.manifest()['tables']
        with closing(core.connect(reference)) as db,core.write(db):
            core.receive(db,self.a,self.owner_a,'owner',self.customer,{'amount':paid})
            opening = self.state()
            self.assertEqual(opening,(treasury.cash_balance(db,self.a),core.customer_balance(db,self.a,self.customer)))
            for actor,amount in ((self.owner_a,125),(self.accountant,-opening[1]-125)):
                previous = self.state()
                data = {'amount':amount,'reason':' رد رصيد دائن '}
                result = self.refund(actor=actor['id'],data=data)
                ref = result['id']
                with patch('madar.core.identifier',return_value=ref):
                    self.assertEqual(result,treasury.refund_customer(db,self.a,actor,self.customer,data))
                ending = (previous[0]-amount,previous[1]+amount)
                self.assertEqual(ending,self.state())
                self.assertEqual(ending,(treasury.cash_balance(db,self.a),core.customer_balance(db,self.a,self.customer)))
                with closing(self.connect(self.target)) as target,pg.read(target):
                    recorded = pg.one(target,"""SELECT r.reason,r.actor,j.debit,j.credit,j.amount,o.event,o.payload
                                                 FROM customer_refunds r
                                                 JOIN journal j ON j.company=r.company AND j.kind='customer_refund' AND j.ref=r.id
                                                 JOIN audit a ON a.company=r.company AND a.subject=r.id AND a.action='customer_refund.posted'
                                                 JOIN outbox o ON o.id=a.id WHERE r.company=%s AND r.id=%s""",self.a,ref)
                    self.assertEqual(('رد رصيد دائن',actor['id'],'AR','CASH',amount,'customer_refund.posted'),
                                     tuple(recorded[field] for field in ('reason','actor','debit','credit','amount','event')))
                    self.assertEqual({'company':self.a,'customer':self.customer,'refund':ref},json.loads(recorded['payload']))
                    self.assertEqual(dict(zip(('cash_before','cash_after','customer_before','customer_after'),
                                              (previous[0],ending[0],previous[1],ending[1]),strict=True)),
                                     pg.one(target,"""SELECT cash_before,cash_after,customer_before,customer_after
                                                       FROM sales_refund_check WHERE company=%s AND id=%s""",self.a,ref))
        self.assertEqual(0,self.state()[1])
        self.assertEqual(other,self.pg_state(self.b,self.foreign_customer))
        after = self.manifest()['tables']
        self.assertEqual({'customer_refunds','journal','audit','outbox','commands'},
                         {table for table in before if before[table]!=after[table]})
        self.assertEqual(self.before_source,self.digest())

    def test_credit_and_cash_are_independent_limits_and_inputs_are_validated(self):
        before = self.manifest()
        self.problem('insufficient_customer_credit',1)
        for amount in (0,-1,True,1.5,10**13+1):
            self.problem('invalid_amount',amount)
        for reason in (' ', 'x'*251, 1):
            self.problem('invalid_reason',reason=reason)
        self.problem('invalid_refund_fields',data={'amount':1,'reason':'fixture','invoice_id':'extra'})
        self.assertEqual(before,self.manifest())
        cash_balance = self.state()[0]
        self.assertGreater(cash_balance,0)
        self.fund(credit=cash_balance+1000,custody=True)
        self.assertEqual(cash_balance,self.state()[0])
        before = self.manifest()
        self.problem('insufficient_cash',cash_balance+1)
        self.problem('insufficient_customer_credit',-self.state()[1]+1)
        self.assertEqual(before,self.manifest())
        closing = self.refund(cash_balance)
        self.assertEqual((0,closing['balance']),self.state())
        self.assertLess(closing['balance'],0)

    def test_concurrent_refunds_cannot_exceed_credit_and_replay_keeps_one_posting(self):
        self.fund()
        opening = self.state()
        amount = (-opening[1])//2+1
        self.assertGreaterEqual(opening[0],amount)
        before = self.manifest()['tables']
        gate = Barrier(2)

        def attempt(key):
            gate.wait(timeout=5)
            try:
                return key,self.refund(amount,key=key)
            except core.Problem as error:
                return key,error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            left,right = pool.submit(attempt,str(uuid4())),pool.submit(attempt,str(uuid4()))
            outcomes = [left.result(timeout=15),right.result(timeout=15)]
        (key,result), = ((key,result) for key,result in outcomes if isinstance(result,dict))
        self.assertIn('insufficient_customer_credit',[result for _,result in outcomes])
        self.assertEqual(result,self.refund(amount,key=key))
        self.problem('idempotency_conflict',amount,reason='Different reason',key=key)
        after = self.manifest()['tables']
        for table in ('customer_refunds','journal','audit','outbox','commands'):
            self.assertEqual(before[table]['rows']+1,after[table]['rows'])
        self.assertEqual((opening[0]-amount,opening[1]+amount),self.state())

    def test_concurrent_refunds_for_different_customers_cannot_overdraw_cash(self):
        customers = (self.customer,self.customers[self.a]['missing'])
        available = self.state()[0]
        self.assertGreater(available,1)
        amount = available//2+1
        for customer in customers:
            _,balance = self.pg_state(self.a,customer)
            funding = max(1,balance+available+1000)
            postgres_write.receive_custody(self.target,self.schema,self.bundle,self.a,self.reps[self.a],
                                          customer,str(uuid4()),{'amount':funding})
        gate = Barrier(2)

        def attempt(customer):
            gate.wait(timeout=5)
            try:
                return self.refund(amount,customer=customer)
            except core.Problem as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            left,right = (pool.submit(attempt,customer) for customer in customers)
            results = (left.result(timeout=15),right.result(timeout=15))
        success, = (result for result in results if isinstance(result,dict))
        self.assertIn('insufficient_cash',results)
        self.assertLess(success['balance'],0)
        self.assertEqual(available-amount,self.state()[0])

    def test_late_failure_and_closed_period_leave_no_refund_and_allow_retry(self):
        self.fund()
        opening = self.state()
        before = self.manifest()
        key = str(uuid4())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute("""CREATE FUNCTION refuse_refund_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
                          BEGIN RAISE EXCEPTION 'synthetic failure' USING ERRCODE='P0001'; END $$""")
            db.execute("""CREATE TRIGGER fixture_refund_failure BEFORE INSERT ON outbox FOR EACH ROW
                          EXECUTE FUNCTION refuse_refund_fixture()""")
        with self.assertRaises(pg.DatabaseError) as failed:
            self.refund(key=key)
        self.assertEqual('P0001',failed.exception.sqlstate)
        self.assertEqual(before,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('DROP TRIGGER fixture_refund_failure ON outbox')
            changed = db.execute("""UPDATE posting_period_locks
                                        SET closed_through=(clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date,
                                            cutoff_utc=(((clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date+1)::timestamp
                                                        AT TIME ZONE 'Africa/Cairo')
                                        WHERE company=%s""",(self.a,)).rowcount
            self.assertEqual(1,changed)
        locked = self.manifest()
        self.problem('posting_period_closed',key=key)
        self.assertEqual(locked,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('UPDATE posting_period_locks SET closed_through=NULL,cutoff_utc=NULL WHERE company=%s',(self.a,))
        result = self.refund(key=key)
        self.assertEqual((opening[0]-100,opening[1]+100),self.state())
        self.assertEqual(result,self.refund(key=key))

    def test_refund_scope_requires_company_office_role_and_unpublished_destination(self):
        self.fund()
        before = self.manifest()
        self.problem('forbidden',actor=self.reps[self.a])
        self.problem('customer_not_found',customer=self.foreign_customer)
        self.problem('company_not_found',company=self.b,customer=self.foreign_customer)
        self.problem('customer_not_found',company=self.b,actor=self.owner_b['id'])
        self.assertEqual(before,self.manifest())
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            self.refund(target=self.dsn)
        principal,_ = self.role(self.target)
        tenant.bind_role(self.target,self.schema,principal,self.a)
        with self.assertRaisesRegex(ValueError,'already shared or has bindings'):
            self.refund()
