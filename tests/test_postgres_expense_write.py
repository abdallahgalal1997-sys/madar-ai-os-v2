"""Treasury and assigned custody expense rehearsal on PostgreSQL."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import test_postgres_custody_write as custody
import test_postgres_cutover_rehearsal as cutover
from madar import core, expenses, operations, postgres_write
from madar import postgres_storage as pg, postgres_tenant as tenant


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class ExpenseWriteTests(cutover.CutoverFixture,unittest.TestCase):
    setUp = custody.CustodyWriteTests.setUp
    connect = custody.CustodyWriteTests.connect
    manifest = custody.CustodyWriteTests.manifest
    role = custody.CustodyWriteTests.role
    pg_state = custody.CustodyWriteTests.pg_state
    ledger = custody.CustodyWriteTests.ledger
    sqlite_ledger = custody.CustodyWriteTests.sqlite_ledger
    collect = custody.CustodyWriteTests.collect
    problem = custody.CustodyWriteTests.problem

    def create(self, amount=10, *, company=None, actor=None, category=None, note='Synthetic expense', key=None,
               target=None, data=None):
        if data is None:
            data = {'category':category or self.expense_ids[self.a][4],'amount':amount,'note':note}
        return postgres_write.create_expense(target or self.target,self.schema,self.bundle,company or self.a,
            actor or self.owner_a['id'],key or str(uuid4()),data)

    def review_expense(self, ref, decision='approved', *, company=None, actor=None, key=None):
        return postgres_write.review_expense(self.target,self.schema,self.bundle,company or self.a,
            actor or self.accountant['id'],ref,key or str(uuid4()),decision)

    def entries(self, ref):
        with closing(self.connect(self.target)) as db,pg.read(db):
            row = pg.one(db,"""SELECT source,status,actor,note,reviewed_by,reviewed_at IS NOT NULL AS reviewed
                                FROM expenses WHERE company=%s AND id=%s""",self.a,ref)
            journal = pg.one(db,"""SELECT debit,credit,amount FROM journal
                                    WHERE company=%s AND kind='expense' AND ref=%s""",self.a,ref)
            history = pg.rows(db,"""SELECT a.action,o.event,o.payload FROM audit a JOIN outbox o ON o.id=a.id
                                    WHERE a.company=%s AND a.subject=%s ORDER BY a.id""",self.a,ref)
        self.assertTrue(all(item['action']==item['event'] and json.loads(item['payload'])==
                            {'company':self.a,'expense':ref} for item in history))
        return row,journal,[item['action'] for item in history]

    def test_cash_and_custody_approval_rejection_match_sqlite(self):
        opening = self.ledger()
        other = self.ledger(self.b)
        before = self.manifest()['tables']
        reference = self.snapshot.with_name('expense-sqlite-reference.sqlite3')
        operations.snapshot(self.snapshot,reference)
        with closing(core.connect(reference)) as db,core.write(db):
            category = self.expense_ids[self.a][4]
            for actor,role,amount,decision,delta in (
                (self.owner_a,'owner',12,None,(-12,0,0,0)),
                ({'id':self.reps[self.a]},'rep',13,'approved',(0,0,-13,0)),
                ({'id':self.reps[self.a]},'rep',14,'rejected',(0,0,0,0)),
            ):
                state = self.ledger()
                data = {'category':category,'amount':amount,'note':' مصروف انتقال '}
                result = self.create(actor=actor['id'],data=data)
                ref = result['id']
                with patch('madar.core.identifier',return_value=ref):
                    self.assertEqual(result,expenses.create(db,self.a,actor,role,data))
                self.assertEqual(self.sqlite_ledger(db),self.ledger())
                row,journal,events = self.entries(ref)
                self.assertEqual('مصروف انتقال',row['note'])
                self.assertEqual(actor['id'],row['actor'])
                if decision:
                    self.assertEqual(('custody','pending',None,False),
                                     (row['source'],row['status'],row['reviewed_by'],row['reviewed']))
                    self.assertIsNone(journal)
                    self.assertEqual((state[0],state[1],state[2],state[3]+amount),self.ledger())
                    self.assertEqual(expenses.review(db,self.a,self.accountant,ref,decision),
                                     self.review_expense(ref,decision))
                    row,journal,events = self.entries(ref)
                    self.assertEqual((decision,self.accountant['id'],True),
                                     (row['status'],row['reviewed_by'],row['reviewed']))
                    self.assertEqual(['expense.pending','expense.'+decision],events)
                    expected = None if decision=='rejected' else {
                        'debit':'OPERATING_EXPENSE','credit':'REP_CUSTODY','amount':amount}
                else:
                    self.assertEqual(('cash','approved',actor['id'],True),
                                     (row['source'],row['status'],row['reviewed_by'],row['reviewed']))
                    self.assertEqual(['expense.approved'],events)
                    expected = {'debit':'OPERATING_EXPENSE','credit':'CASH','amount':amount}
                self.assertEqual(expected,journal)
                self.assertEqual(tuple(old+change for old,change in zip(state,delta,strict=True)),self.ledger())
                self.assertEqual(self.sqlite_ledger(db),self.ledger())
        self.assertEqual((opening[0]-12,opening[1],opening[2]-13,opening[3]),self.ledger())
        self.assertEqual(other,self.ledger(self.b))
        after = self.manifest()['tables']
        self.assertEqual({'expenses','journal','audit','outbox','commands'},
                         {table for table in before if before[table]!=after[table]})
        self.assertEqual(self.before_source,self.digest())

    def test_custody_expense_and_handover_compete_for_the_same_available_balance(self):
        self.collect()
        opening = self.ledger()
        available = opening[2]-opening[3]
        amount = available//2+1
        rep = self.reps[self.a]
        gate = Barrier(2)

        def attempt(operation):
            gate.wait(timeout=5)
            try:
                return operation()
            except core.Problem as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            expense = pool.submit(attempt,lambda: self.create(amount,actor=rep))
            handover = pool.submit(attempt,lambda: postgres_write.request_handover(
                self.target,self.schema,self.bundle,self.a,rep,str(uuid4()),{'amount':amount}))
            outcomes = (expense.result(timeout=15),handover.result(timeout=15))
        pending, = (result for result in outcomes if isinstance(result,dict))
        self.assertEqual('pending',pending['status'])
        self.assertIn('insufficient_custody',outcomes)
        self.assertEqual((*opening[:3],opening[3]+amount),self.ledger())

    def test_office_expenses_cannot_overdraw_cash_and_replay_keeps_one_posting(self):
        opening = self.ledger()
        self.assertGreater(opening[0],1)
        amount = opening[0]//2+1
        before = self.manifest()['tables']
        gate = Barrier(2)

        def attempt(key):
            gate.wait(timeout=5)
            try:
                return key,self.create(amount,actor=self.accountant['id'],key=key)
            except core.Problem as error:
                return key,error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            left,right = pool.submit(attempt,str(uuid4())),pool.submit(attempt,str(uuid4()))
            outcomes = (left.result(timeout=15),right.result(timeout=15))
        (key,result), = ((key,result) for key,result in outcomes if isinstance(result,dict))
        self.assertIn('insufficient_cash',[result for _,result in outcomes])
        self.assertEqual(result,self.create(amount,actor=self.accountant['id'],key=key))
        self.problem('idempotency_conflict',self.create,amount,note='Changed',actor=self.accountant['id'],key=key)
        after = self.manifest()['tables']
        for table in ('expenses','journal','audit','outbox','commands'):
            self.assertEqual(before[table]['rows']+1,after[table]['rows'])
        self.assertEqual((opening[0]-amount,*opening[1:]),self.ledger())

    def test_input_category_review_and_destination_scope(self):
        before = self.manifest()
        self.problem('expense_category_not_found',self.create,category=self.expense_ids[self.b][4])
        self.problem('company_not_found',self.create,company=self.b)
        self.problem('invalid_expense_fields',self.create,data={'category':self.expense_ids[self.a][4],'amount':1})
        self.problem('invalid_note',self.create,note=' ')
        self.problem('invalid_amount',self.create,True)
        self.assertEqual(before,self.manifest())
        ref = self.create(actor=self.reps[self.a])['id']
        before = self.manifest()
        self.problem('forbidden',self.review_expense,ref,actor=self.reps[self.a])
        self.problem('expense_not_found',self.review_expense,ref,company=self.b,actor=self.owner_b['id'])
        self.problem('invalid_expense_decision',self.review_expense,ref,'manual')
        self.assertEqual(before,self.manifest())
        self.assertEqual('rejected',self.review_expense(ref,'rejected')['status'])
        self.problem('expense_reviewed',self.review_expense,ref)
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            self.create(target=self.dsn)
        principal,_ = self.role(self.target)
        tenant.bind_role(self.target,self.schema,principal,self.a)
        with self.assertRaisesRegex(ValueError,'already shared or has bindings'):
            self.create()

    def test_period_close_and_late_failure_revert_posting_then_review_replays(self):
        ref = self.create(actor=self.reps[self.a])['id']
        cash_key,review_key = str(uuid4()),str(uuid4())
        before = self.manifest()
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute("""CREATE FUNCTION refuse_expense_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
                          BEGIN RAISE EXCEPTION 'synthetic failure' USING ERRCODE='P0001'; END $$""")
            db.execute("""CREATE TRIGGER fixture_expense_failure BEFORE INSERT ON outbox FOR EACH ROW
                          EXECUTE FUNCTION refuse_expense_fixture()""")
        for operation in (lambda: self.create(key=cash_key),lambda: self.review_expense(ref,key=review_key)):
            with self.assertRaises(pg.DatabaseError) as failed:
                operation()
            self.assertEqual('P0001',failed.exception.sqlstate)
            self.assertEqual(before,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('DROP TRIGGER fixture_expense_failure ON outbox')
            changed = db.execute("""UPDATE posting_period_locks
                                    SET closed_through=(clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date,
                                        cutoff_utc=(((clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date+1)::timestamp
                                                    AT TIME ZONE 'Africa/Cairo')
                                    WHERE company=%s""",(self.a,)).rowcount
            self.assertEqual(1,changed)
        locked = self.manifest()
        self.problem('posting_period_closed',self.review_expense,ref,key=review_key)
        self.problem('posting_period_closed',self.create,key=cash_key)
        self.assertEqual(locked,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('UPDATE posting_period_locks SET closed_through=NULL,cutoff_utc=NULL WHERE company=%s',(self.a,))
        approved = self.review_expense(ref,key=review_key)
        self.assertEqual('approved',approved['status'])
        self.assertEqual(approved,self.review_expense(ref,key=review_key))
        self.assertEqual('approved',self.create(key=cash_key)['status'])
