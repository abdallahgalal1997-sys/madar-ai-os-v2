"""Independent CASH/AR collection rehearsals on isolated PostgreSQL."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from psycopg import sql

import test_postgres_cutover_rehearsal as cutover
import test_postgres_write as atomic
from madar import core, operations, postgres_write, treasury
from madar import postgres_recovery as recovery, postgres_sales_migration as sales
from madar import postgres_storage as pg, postgres_tenant as tenant


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class CashReceiptTests(cutover.CutoverFixture,unittest.TestCase):
    connect = atomic.AtomicWriteTests.connect
    manifest = atomic.AtomicWriteTests.manifest
    role = atomic.AtomicWriteTests.role

    def setUp(self):
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.schema = 'madar_pilot_cash_receipt_'+uuid4().hex
        self.seed_cutover()
        self.before_source = self.digest()
        self.customer = self.customers[self.a]['own']
        self.foreign_customer = self.customers[self.b]['own']
        self.bundle = self.snapshot.with_name('cash-receipt-bundle')
        self.assertEqual(29,pg.initialize_push_history(self.dsn,self.schema))
        result = sales.apply_snapshot(self.snapshot,self.dsn,self.schema,
                                      include_push_history=True,fresh_sessions=True)
        self.assertEqual('imported',result['status'])
        self.assertEqual('backed_up',recovery.backup(self.dsn,self.schema,self.bundle)['status'])
        self.assertEqual('restored',recovery.restore(self.target,self.schema,self.bundle)['status'])
        self.key = str(uuid4())

    def receive(self, data=None, *, company=None, actor=None, customer=None, key=None, target=None):
        return postgres_write.receive_cash(target or self.target,self.schema,self.bundle,company or self.a,
            actor or self.owner_a['id'],customer or self.customer,key or self.key,
            {'amount':123} if data is None else data)

    def assert_problem(self, code, data=None, **options):
        with self.assertRaises(core.Problem) as denied:
            self.receive(data,**options)
        self.assertEqual(code,denied.exception.code)

    def pg_state(self, company, customer):
        with closing(self.connect(self.target)) as db,pg.read(db):
            cash = pg.one(db,"""SELECT COALESCE(SUM(CASE WHEN debit='CASH' THEN amount ELSE -amount END),0)
                                     ::bigint AS amount FROM journal
                                  WHERE company=%s AND (debit='CASH' OR credit='CASH')""",company)['amount']
            balance = pg.one(db,"""SELECT COALESCE(SUM(debit-credit),0)::bigint AS balance
                                  FROM sales_account_entries WHERE company=%s AND customer=%s""",
                             company,customer)['balance']
            return cash,balance

    def pg_receipt(self, company, receipt):
        with closing(self.connect(self.target)) as db,pg.read(db):
            return pg.one(db,"""SELECT r.customer,r.actor,r.amount,j.debit,j.credit,j.amount AS posted,
                                       a.action,o.event,o.payload
                                FROM receipts r
                                JOIN journal j ON j.company=r.company AND j.kind='receipt' AND j.ref=r.id
                                JOIN audit a ON a.company=r.company AND a.action='receipt.posted' AND a.subject=r.id
                                JOIN outbox o ON o.id=a.id WHERE r.company=%s AND r.id=%s""",company,receipt)

    def test_owner_partial_and_accountant_overpayment_match_sqlite_without_invoice_allocation(self):
        before_tables = self.manifest()['tables']
        other_before = self.pg_state(self.b,self.foreign_customer)
        reference = self.snapshot.with_name('cash-sqlite-reference.sqlite3')
        operations.snapshot(self.snapshot,reference)
        with closing(core.connect(reference)) as db,core.write(db):
            initial = core.customer_balance(db,self.a,self.customer)
            self.assertGreater(initial,1)
            partial = initial//2
            for actor,role,amount,expected_balance in (
                (self.owner_a,'owner',partial,initial-partial),
                (self.accountant,'accountant',initial-partial+19,-19),
            ):
                key = str(uuid4())
                body = {'amount':amount}
                pg_before = self.pg_state(self.a,self.customer)
                result = self.receive(body,actor=actor['id'],key=key)
                receipt = result['id']
                with patch('madar.core.identifier',return_value=receipt):
                    expected = core.command(db,self.a,actor,key,f'/customers/{self.customer}/receipts',body,
                                            lambda:core.receive(db,self.a,actor,role,self.customer,body))
                self.assertEqual(expected,result)
                self.assertEqual(expected_balance,result['balance'])
                self.assertEqual((treasury.cash_balance(db,self.a),expected_balance),self.pg_state(self.a,self.customer))
                self.assertEqual(pg_before[0]+amount,treasury.cash_balance(db,self.a))
                row = self.pg_receipt(self.a,receipt)
                self.assertEqual((self.customer,actor['id'],amount,'CASH','AR',amount,'receipt.posted','receipt.posted'),
                                 tuple(row[field] for field in ('customer','actor','amount','debit','credit','posted','action','event')))
                self.assertEqual({'company':self.a,'customer':self.customer,'receipt':receipt},json.loads(row['payload']))
        self.assertEqual(other_before,self.pg_state(self.b,self.foreign_customer))
        after_tables = self.manifest()['tables']
        self.assertEqual({'receipts','journal','audit','outbox','commands'},
                         {table for table in before_tables if before_tables[table]!=after_tables[table]})
        self.assertEqual(self.before_source,self.digest())

    def test_parallel_replay_one_receipt_and_conflicting_intent_is_rejected(self):
        cash,balance = self.pg_state(self.a,self.customer)
        before = self.manifest()['tables']
        gate = Barrier(2)

        def worker():
            gate.wait(timeout=5)
            return self.receive()

        with ThreadPoolExecutor(max_workers=2) as pool:
            left = pool.submit(worker)
            right = pool.submit(worker)
            result = left.result(timeout=15)
            self.assertEqual(result,right.result(timeout=15))
        after = self.manifest()['tables']
        for name in ('receipts','journal','audit','outbox','commands'):
            self.assertEqual(before[name]['rows']+1,after[name]['rows'])
        self.assertEqual((cash+123,balance-123),self.pg_state(self.a,self.customer))
        self.assert_problem('idempotency_conflict',{'amount':124})
        self.assert_problem('idempotency_conflict',actor=self.accountant['id'])

    def test_journal_and_outbox_failures_revert_inserted_receipt_and_allow_retry(self):
        before = self.manifest()
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute("""CREATE FUNCTION refuse_receipt_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
                          BEGIN RAISE EXCEPTION 'synthetic failure' USING ERRCODE='P0001'; END $$""")
        for table in ('journal','outbox'):
            with closing(self.connect(self.target)) as db,pg.write(db):
                db.execute(sql.SQL('CREATE TRIGGER fixture_receipt_failure BEFORE INSERT ON {} FOR EACH ROW '
                                   'EXECUTE FUNCTION refuse_receipt_fixture()').format(sql.Identifier(table)))
            with self.assertRaises(pg.DatabaseError) as failed:
                self.receive()
            self.assertEqual('P0001',failed.exception.sqlstate)
            self.assertEqual(before,self.manifest())
            with closing(self.connect(self.target)) as db,pg.write(db):
                db.execute(sql.SQL('DROP TRIGGER fixture_receipt_failure ON {}').format(sql.Identifier(table)))
        result = self.receive()
        self.assertEqual(result,self.receive())
        self.assertEqual(123,self.pg_receipt(self.a,result['id'])['amount'])

    def test_invalid_amount_customer_and_role_leave_snapshot_intact(self):
        before = self.manifest()
        for value in (0,-1,True,1.5,'100',10**13+1):
            self.assert_problem('invalid_amount',{'amount':value})
        self.assert_problem('invalid_receipt_fields',{'amount':1,'invoice_id':'fixture'})
        self.assert_problem('company_not_found',company=self.b,customer=self.foreign_customer)
        self.assert_problem('customer_not_found',customer=self.foreign_customer)
        self.assert_problem('forbidden',actor=self.reps[self.a])
        self.assertEqual(before,self.manifest())
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            self.receive(target=self.dsn)
        principal,_ = self.role(self.target)
        tenant.bind_role(self.target,self.schema,principal,self.a)
        with self.assertRaisesRegex(ValueError,'already shared or has bindings'):
            self.receive()

    def test_closed_period_reverts_receipt_and_other_company_can_collect(self):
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
        a = self.pg_state(self.a,self.customer)
        cash,balance = self.pg_state(self.b,self.foreign_customer)
        result = self.receive(company=self.b,actor=self.owner_b['id'],customer=self.foreign_customer)
        self.assertEqual((cash+123,balance-123),self.pg_state(self.b,self.foreign_customer))
        self.assertEqual(balance-123,result['balance'])
        self.assertEqual(a,self.pg_state(self.a,self.customer))
