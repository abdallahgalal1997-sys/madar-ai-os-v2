"""PostgreSQL custody writing matched against the current SQLite workflow."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from psycopg import sql

import test_postgres_cash_receipt as cash
import test_postgres_cutover_rehearsal as cutover
from madar import core, operations, postgres_write, treasury
from madar import postgres_storage as pg, postgres_tenant as tenant


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class CustodyWriteTests(cutover.CutoverFixture,unittest.TestCase):
    setUp = cash.CashReceiptTests.setUp
    connect = cash.CashReceiptTests.connect
    role = cash.CashReceiptTests.role
    manifest = cash.CashReceiptTests.manifest
    pg_state = cash.CashReceiptTests.pg_state
    pg_receipt = cash.CashReceiptTests.pg_receipt

    def collect(self, amount=1000, *, company=None, actor=None, customer=None, key=None, target=None):
        return postgres_write.receive_custody(target or self.target,self.schema,self.bundle,company or self.a,
            actor or self.reps[self.a],customer or self.customer,key or str(uuid4()),{'amount':amount})

    def request(self, amount, *, actor=None, key=None):
        return postgres_write.request_handover(self.target,self.schema,self.bundle,self.a,
            actor or self.reps[self.a],key or str(uuid4()),{'amount':amount})

    def review(self, handover, decision='approved', *, company=None, actor=None, key=None):
        return postgres_write.review_handover(self.target,self.schema,self.bundle,company or self.a,
            actor or self.accountant['id'],handover,key or str(uuid4()),decision)

    def ledger(self, company=None):
        company = company or self.a
        customer = self.customers[company]['own']
        cash_balance,balance = self.pg_state(company,customer)
        with closing(self.connect(self.target)) as db,pg.read(db):
            values = pg.one(db,"""SELECT custody::bigint,pending::bigint FROM sales_custody_check
                                     WHERE company=%s AND rep=%s""",company,self.reps[company])
        return cash_balance,balance,values['custody'],values['pending']

    def sqlite_ledger(self, db):
        account, = treasury.balances(db,self.a,self.reps[self.a])
        return (treasury.cash_balance(db,self.a),core.customer_balance(db,self.a,self.customer),
                account['custody'],account['pending'])

    def problem(self, code, action, *args, **kwargs):
        with self.assertRaises(core.Problem) as denied:
            action(*args,**kwargs)
        self.assertEqual(code,denied.exception.code)

    def test_collection_request_and_approval_match_sqlite_and_leave_other_company_intact(self):
        reference = self.snapshot.with_name('custody-sqlite-reference.sqlite3')
        operations.snapshot(self.snapshot,reference)
        other = self.ledger(self.b)
        opening = self.ledger()
        tables_before = self.manifest()['tables']
        with closing(core.connect(reference)) as db,core.write(db):
            rep = {'id':self.reps[self.a]}
            self.assertEqual(opening,self.sqlite_ledger(db))
            received = self.collect()
            with patch('madar.core.identifier',return_value=received['id']):
                self.assertEqual(received,core.receive(db,self.a,rep,'rep',self.customer,{'amount':1000}))
            self.assertEqual(self.sqlite_ledger(db),self.ledger())
            self.assertEqual((opening[0],opening[1]-1000,opening[2]+1000,opening[3]),self.ledger())
            self.assertEqual('REP_CUSTODY',self.pg_receipt(self.a,received['id'])['debit'])
            requested = self.request(500)
            handover = requested['id']
            with patch('madar.core.identifier',return_value=handover):
                self.assertEqual(requested,treasury.request_handover(db,self.a,rep,{'amount':500}))
            self.assertEqual(self.sqlite_ledger(db),self.ledger())
            self.assertEqual(opening[3]+500,self.ledger()[3])
            approved = self.review(handover)
            self.assertEqual(approved,treasury.review_handover(db,self.a,self.accountant,handover,'approved'))
            self.assertEqual(self.sqlite_ledger(db),self.ledger())
        self.assertEqual((opening[0]+500,opening[1]-1000,opening[2]+500,opening[3]),self.ledger())
        self.assertEqual(other,self.ledger(self.b))
        with closing(self.connect(self.target)) as db,pg.read(db):
            self.assertEqual({'debit':'CASH','credit':'REP_CUSTODY','amount':500},
                pg.one(db,"SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='handover' AND ref=%s",
                       self.a,handover))
            self.assertEqual([{'action':'handover.requested'},{'action':'handover.approved'}],
                pg.rows(db,'SELECT action FROM audit WHERE company=%s AND subject=%s ORDER BY id',self.a,handover))
        after = self.manifest()['tables']
        self.assertEqual({'receipts','journal','cash_handovers','audit','outbox','commands'},
                         {name for name in tables_before if after[name]!=tables_before[name]})
        self.assertEqual(self.before_source,self.digest())

    def test_overcommit_includes_pending_expenses_and_rejection_releases_only_its_request(self):
        self.collect()
        opening = self.ledger()
        available = opening[2]-opening[3]
        self.assertGreater(opening[3],0)
        self.problem('insufficient_custody',self.request,available+1)
        result = self.request(available)
        self.problem('insufficient_custody',self.request,1)
        self.assertEqual((*opening[:3],opening[2]),self.ledger())
        review_key = str(uuid4())
        before_journal = self.manifest()['tables']['journal']
        verdict = self.review(result['id'],'rejected',key=review_key)
        self.assertEqual(verdict,self.review(result['id'],'rejected',key=review_key))
        self.assertEqual('rejected',verdict['status'])
        self.assertEqual(opening,self.ledger())
        self.assertEqual(before_journal,self.manifest()['tables']['journal'])
        self.problem('handover_reviewed',self.review,result['id'])

    def test_concurrent_requests_cannot_overbook_and_approval_replays_once(self):
        self.collect()
        opening = self.ledger()
        amount = (opening[2]-opening[3])//2+1
        gate = Barrier(2)

        def submit():
            gate.wait(timeout=5)
            try:
                return self.request(amount)
            except core.Problem as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(submit)
            second = pool.submit(submit)
            both = (first.result(timeout=15),second.result(timeout=15))
        result, = (row for row in both if isinstance(row,dict))
        self.assertIn('insufficient_custody',both)
        handover = result['id']
        gate = Barrier(2)
        key = str(uuid4())

        def approve():
            gate.wait(timeout=5)
            return self.review(handover,key=key)

        before = self.manifest()['tables']
        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(approve)
            second = pool.submit(approve)
            self.assertEqual(first.result(timeout=15),second.result(timeout=15))
        after = self.manifest()['tables']
        for name in ('journal','audit','outbox','commands'):
            self.assertEqual(before[name]['rows']+1,after[name]['rows'])
        self.assertEqual((opening[0]+amount,opening[1],opening[2]-amount,opening[3]),self.ledger())

    def test_custody_requires_assigned_customer_and_reviews_are_tenant_bound(self):
        before = self.manifest()
        self.problem('customer_not_found',self.collect,customer=self.other_customer)
        self.problem('customer_not_found',self.collect,customer=self.foreign_customer)
        self.problem('company_not_found',self.collect,company=self.b,customer=self.foreign_customer)
        self.problem('forbidden',self.collect,actor=self.owner_a['id'])
        self.problem('forbidden',self.request,1,actor=self.owner_a['id'])
        self.assertEqual(before,self.manifest())
        self.collect()
        handover = self.request(50)['id']
        before = self.manifest()
        self.problem('forbidden',self.review,handover,actor=self.reps[self.a])
        self.problem('handover_not_found',self.review,handover,company=self.b,actor=self.owner_b['id'])
        self.problem('invalid_handover_decision',self.review,handover,'manual')
        self.assertEqual(before,self.manifest())
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            self.collect(target=self.dsn)
        principal,_ = self.role(self.target)
        tenant.bind_role(self.target,self.schema,principal,self.a)
        with self.assertRaisesRegex(ValueError,'already shared or has bindings'):
            self.collect()

    def test_late_failure_rolls_back_approval_and_period_close_retains_pending_request(self):
        self.collect()
        handover = self.request(50)['id']
        before = self.manifest()
        key = str(uuid4())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute("""CREATE FUNCTION refuse_custody_fixture() RETURNS trigger LANGUAGE plpgsql AS $$
                          BEGIN RAISE EXCEPTION 'synthetic failure' USING ERRCODE='P0001'; END $$""")
            db.execute(sql.SQL('CREATE TRIGGER fixture_custody_failure BEFORE INSERT ON {} FOR EACH ROW '
                               'EXECUTE FUNCTION refuse_custody_fixture()').format(sql.Identifier('outbox')))
        with self.assertRaises(pg.DatabaseError) as failure:
            self.review(handover,key=key)
        self.assertEqual('P0001',failure.exception.sqlstate)
        self.assertEqual(before,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('DROP TRIGGER fixture_custody_failure ON outbox')
            changed = db.execute("""UPDATE posting_period_locks
                                     SET closed_through=(clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date,
                                         cutoff_utc=(((clock_timestamp() AT TIME ZONE 'Africa/Cairo')::date+1)::timestamp
                                                     AT TIME ZONE 'Africa/Cairo')
                                     WHERE company=%s""",(self.a,)).rowcount
            self.assertEqual(1,changed)
        locked = self.manifest()
        self.problem('posting_period_closed',self.review,handover,key=key)
        self.assertEqual(locked,self.manifest())
        with closing(self.connect(self.target)) as db,pg.write(db):
            db.execute('UPDATE posting_period_locks SET closed_through=NULL,cutoff_utc=NULL WHERE company=%s',(self.a,))
        self.assertEqual('approved',self.review(handover,key=key)['status'])
