import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime,timedelta
from queue import Queue
from threading import Barrier, Event
from time import monotonic
from uuid import uuid4

from madar import cash_counts, core, operations, postgres_sales_migration as sales, posting_periods, reports, treasury
from test_postgres_inventory_counts import InventoryCountFixture


class CashPeriodFixture(InventoryCountFixture):
    def seed_cash_periods(self):
        self.seed_inventory_counts()
        self.before_cash_periods = self.snapshot
        self.snapshot = self.snapshot.with_name('cash-periods.sqlite3')
        with closing(core.connect(self.live)) as db,core.write(db):
            self.owner_a = core.one(db,"SELECT id,master FROM users WHERE email='a@example.test'")
            self.owner_b = core.one(db,"SELECT id,master FROM users WHERE email='b@example.test'")

            def count(company,owner,quantity):
                pos = treasury.cash_position(db,company)
                return cash_counts.record(db,company,owner,'owner',{
                    'counted':quantity,'journal_revision':pos['journal_revision'],'note':'Synthetic cash count',
                })['id']

            review = {'reason':'Synthetic treasury review'}
            self.closed_count = count(self.a,self.owner_a,250)
            self.shortage = count(self.a,self.owner_a,230)
            key = str(uuid4())

            def settle():
                return cash_counts.review(db,self.a,self.owner_a,self.shortage,'adjust',review)

            result = core.command(db,self.a,self.owner_a,key,'cash-adjust',review,settle)
            self.assertEqual(result,core.command(db,self.a,self.owner_a,key,'cash-adjust',review,settle))
            cash_counts.review(db,self.a,self.owner_a,self.closed_count,'close',review)
            self.surplus = count(self.b,self.owner_b,45)
            cash_counts.review(db,self.b,self.owner_b,self.surplus,'adjust',review)
            self.pending_cash = count(self.b,self.owner_b,44)
            today = datetime.now(reports.CAIRO).date()
            self.previous_day = (today-timedelta(days=1)).isoformat()
            self.today = today.isoformat()
            posting_periods.change(db,self.a,self.owner_a,'owner','close',
                                   {'revision':0,'through':self.previous_day,'reason':'Synthetic close'})
            posting_periods.change(db,self.a,self.owner_a,'owner','reopen',
                                   {'revision':1,'reason':'Synthetic reopen'})
            posting_periods.change(db,self.a,self.owner_a,'owner','close',
                                   {'revision':2,'through':self.today,'reason':'Synthetic final close'})
            self.cutoff = reports.cairo_period({'from':self.today,'to':self.today})[3]
            with self.assertRaises(core.Problem) as blocked:
                core.post_journal(db,self.a,'cash_surplus',str(uuid4()),'CASH','CASH_SURPLUS',1)
            self.assertEqual('posting_period_closed',blocked.exception.code)
        operations.snapshot(self.live,self.snapshot)


class CashPeriodSourceTests(CashPeriodFixture,unittest.TestCase):
    def setUp(self):
        self.seed_cash_periods()

    def test_both_cash_directions_period_history_and_no_unreviewed_delta(self):
        digest = self.digest()
        original = sales.preflight(self.before_cash_periods,include_inventory_counts=True)
        report = sales.preflight(self.snapshot,include_cash_periods=True)
        self.assertEqual(4,report['tables']['cash_counts']['rows'])
        self.assertEqual(3,report['tables']['cash_count_reviews']['rows'])
        a,b = (report['companies'][company] for company in (self.a,self.b))
        for doc,amounts in ((a['cash_counts'][self.shortage],(240,230,-10,'cash_shortage','CASH_SHORTAGE','CASH',10)),
                            (b['cash_counts'][self.surplus],(40,45,5,'cash_surplus','CASH','CASH_SURPLUS',5))):
            self.assertEqual(amounts,tuple(doc[k] for k in ('balance_before_review','balance_after_review',
                                                           'difference','posted_kind','posted_debit','posted_credit','posted_amount')))
        self.assertEqual((230,230,None),tuple(a['cash_counts'][self.closed_count][k] for k in
                                              ('balance_before_review','balance_after_review','posted_kind')))
        self.assertIsNone(b['cash_counts'][self.pending_cash]['posted_amount'])
        self.assertEqual((230,45),(a['cash'],b['cash']))
        self.assertEqual((self.today,3,[self.previous_day,None,self.today]),
                         tuple(a['posting_period'][k] for k in ('closed_through','revision','transitions')))
        self.assertIsNone(b['posting_period'])
        for company,item in ((self.a,a),(self.b,b)):
            for key in ('customers','suppliers','products','inventory_counts'):
                self.assertEqual(original['companies'][company][key],item[key])
        self.assertEqual(digest,self.digest())

    def test_rejects_wrong_revision_or_unbalanced_cash_settlement(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE cash_counts SET journal_revision=journal_revision+1 WHERE id=?',(self.pending_cash,))
        with self.assertRaisesRegex(ValueError,'balance, journal revision'):
            sales.preflight(self.snapshot,include_cash_periods=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE cash_counts SET journal_revision=journal_revision-1 WHERE id=?',(self.pending_cash,))
            db.execute("UPDATE journal SET amount=11 WHERE kind='cash_shortage' AND ref=?",(self.shortage,))
        with self.assertRaisesRegex(ValueError,'dry run requires review'):
            sales.preflight(self.snapshot,include_cash_periods=True)

    def test_rejects_incorrect_cutoff_and_late_posting_in_closed_period(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE posting_period_locks SET cutoff_utc='2099-01-01 00:00:00' WHERE company=?",(self.a,))
        with self.assertRaisesRegex(ValueError,'Cairo cutoff'):
            sales.preflight(self.snapshot,include_cash_periods=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE posting_period_locks SET cutoff_utc=? WHERE company=?',(self.cutoff,self.a))
            # Put the existing settlement after the closing event while keeping its journal date.
            db.execute("UPDATE audit SET action='synthetic.moved' WHERE subject=? AND action='cash_count.reviewed'",(self.shortage,))
            core.audit(db,self.a,self.owner_a['id'],'cash_count.reviewed',self.shortage)
        with self.assertRaisesRegex(ValueError,'posting inside a closed period'):
            sales.preflight(self.snapshot,include_cash_periods=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class CashPeriodPostgreSQLTests(CashPeriodFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_cash_periods_'+uuid4().hex
        self.seed_cash_periods()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_cash_periods=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_cash_periods_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_of_historical_journals_and_locks(self):
        self.assertEqual(14,self.pg.initialize_cash_periods(self.dsn,self.schema))
        gate = Barrier(2)

        def run():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run) for _ in range(2)]
            results = [future.result(timeout=12) for future in futures]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        plan = sales.preflight(self.snapshot,include_cash_periods=True)
        for item in results:
            self.assertEqual(plan['companies'],item['verification']['companies'])
            self.assertEqual(plan['tables'],item['tables'])

    def test_cash_projection_diff_rolls_back_target(self):
        from madar import postgres_migration
        self.pg.initialize_cash_periods(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_cash_count_check RENAME TO original_cash_check')
            db.execute('CREATE VIEW sales_cash_count_check AS SELECT company,id,expected,counted,'
                       'journal_revision,difference+1 AS difference,decision,posted_kind,posted_amount,posted_debit,posted_credit'
                       ' FROM original_cash_check')
        with self.assertRaisesRegex(ValueError,'differ from their audited history'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.CASH_PERIOD_TABLES)
            self.assertTrue(all(row['rows']==0 for row in manifest['tables'].values()))

    def test_013_upgrade_and_existing_role(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_inventory_counts(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 14'):
            self.apply()
        original = sales.apply_snapshot(self.before_cash_periods,self.dsn,self.schema,include_inventory_counts=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(14,self.pg.initialize_cash_periods(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_cash_periods,self.dsn,self.schema,include_cash_periods=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['inventory_counts'],
                         replay['verification']['companies'][self.a]['inventory_counts'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_cash_count_check'))

    def test_company_isolation_and_no_access_to_notes(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_cash_periods(self.dsn,self.schema)
        self.apply()
        for company,other,cash_ids,locks in ((self.a,self.b,[self.shortage,self.closed_count],[{'revision':3}]),
                                             (self.b,self.a,[self.surplus,self.pending_cash],[])):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_cash_count_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertCountEqual([{'id':identifier} for identifier in cash_ids],
                                          self.pg.rows(db,'SELECT id FROM sales_cash_count_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_cash_count_check WHERE company=%s',other))
                    self.assertEqual(locks,self.pg.rows(db,'SELECT revision FROM posting_period_locks'))
                for statement in ('SELECT note FROM cash_counts','SELECT reason FROM cash_count_reviews',
                                  'SELECT reason FROM posting_period_locks','UPDATE posting_period_locks SET cutoff_utc=NULL'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    def assert_posting_guard(self,dsn):
        insert = """INSERT INTO journal(company,kind,ref,debit,credit,amount,posted_at,source_sequence)
                    VALUES (%s,'cash_surplus',%s,'CASH','CASH_SURPLUS',1,%s,(SELECT max(source_sequence)+1 FROM journal))"""
        closed_timestamp = (datetime.fromisoformat(self.cutoff)-timedelta(seconds=1)).isoformat()
        with self.assertRaisesRegex(self.pg.DatabaseError,'posting_period_closed'):
            with closing(self.connect(dsn)) as db,self.pg.write(db):
                db.execute(insert,(self.a,str(uuid4()),closed_timestamp))
        with closing(self.connect(dsn)) as db,self.pg.write(db):
            db.execute(insert,(self.b,str(uuid4()),closed_timestamp))
            db.execute(insert,(self.a,str(uuid4()),self.cutoff))
            db.execute("""UPDATE posting_period_locks SET closed_through=NULL,cutoff_utc=NULL,revision=revision+1
                          WHERE company=%s""",(self.a,))
            db.execute(insert,(self.a,str(uuid4()),closed_timestamp))

    def test_guard_rejects_closed_company_and_allows_cutoff_and_reopen(self):
        self.pg.initialize_cash_periods(self.dsn,self.schema)
        self.apply()
        self.assert_posting_guard(self.dsn)

    def test_posting_waits_for_concurrent_first_close(self):
        self.pg.initialize_cash_periods(self.dsn,self.schema)
        self.apply()
        writer_pid = Queue()

        def post():
            with closing(self.connect()) as db,self.pg.write(db):
                db.execute("SET LOCAL statement_timeout='8s'")
                writer_pid.put(db.info.backend_pid)
                db.execute("""INSERT INTO journal(company,kind,ref,debit,credit,amount,posted_at,source_sequence)
                              VALUES (%s,'cash_surplus',%s,'CASH','CASH_SURPLUS',1,%s,
                                      (SELECT max(source_sequence)+1 FROM journal))""",
                           (self.b,str(uuid4()),self.previous_day+' 12:00:00+00'))

        with ThreadPoolExecutor(max_workers=1) as pool:
            with closing(self.connect()) as closing_db,self.pg.write(closing_db):
                closing_db.execute("""INSERT INTO posting_period_locks
                                      (company,closed_through,cutoff_utc,revision,reason,changed_by,changed_at)
                                      VALUES (%s,%s,%s,1,'Synthetic close',%s,clock_timestamp())""",
                                   (self.b,self.today,self.cutoff,self.owner_b['id']))
                pending = pool.submit(post)
                pid = writer_pid.get(timeout=4)
                deadline = monotonic()+4
                while monotonic() < deadline:
                    if self.pg.one(closing_db,'SELECT cardinality(pg_blocking_pids(%s)) AS blockers',pid)['blockers']:
                        break
                    Event().wait(0.025)
                else:
                    self.fail('Journal insertion never waited for the in-progress close.')
            with self.assertRaisesRegex(self.pg.DatabaseError,'posting_period_closed'):
                pending.result(timeout=6)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_recovery_preserves_cash_and_posting_guard(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_cash_periods(self.dsn,self.schema)
        original = self.apply()
        bundle = self.snapshot.with_name('cash-periods-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(14,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles = {company:self.role(target)[0] for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,roles)['status'])
        with closing(self.connect(target)) as db,self.pg.read(db):
            self.assertEqual(original['verification']['companies'],sales.target_metrics(db,include_cash_periods=True))
        self.assert_posting_guard(target)
