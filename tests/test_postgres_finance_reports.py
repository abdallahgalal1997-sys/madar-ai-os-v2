import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import account_ledger, chart_accounts, core, operations, postgres_sales_migration as sales, server, trial_balance
from test_postgres_custody_sales import CustodySaleFixture


class FinanceReportFixture(CustodySaleFixture):
    def seed_finance_reports(self):
        self.seed_custody_sales()
        self.before_finance = self.snapshot
        self.snapshot = self.snapshot.with_name('finance-reports.sqlite3')
        with closing(core.connect(self.live)) as db,core.write(db):
            chart_accounts.rename(db,self.a,self.owner_a,'owner','CASH',{'display_name':'خزينة الشركة أ','revision':0})
            chart_accounts.rename(db,self.b,self.owner_b,'owner','CASH',{'display_name':'صندوق الشركة ب','revision':0})
            chart_accounts.rename(db,self.a,self.owner_a,'owner','AR',{'display_name':'اسم تجريبي للعملاء','revision':0})
            chart_accounts.rename(db,self.a,self.owner_a,'owner','AR',{'display_name':'','revision':1})
            # Use canonical UTC for the period-boundary example while retaining the original journal ID and amount.
            db.execute("UPDATE journal SET posted_at='2026-12-01 21:45:00' WHERE company=? AND ref=?",
                       (self.a,self.receipt))
        operations.snapshot(self.live,self.snapshot)


class FinanceReportSourceTests(FinanceReportFixture,unittest.TestCase):
    def setUp(self):
        self.seed_finance_reports()

    def test_chart_names_and_reset_preserve_account_balances(self):
        digest = self.digest()
        previous = sales.preflight(self.before_finance,include_custody_sales=True)['companies']
        report = sales.preflight(self.snapshot,include_finance_reports=True)
        self.assertEqual(3,report['tables']['company_account_names']['rows'])
        for company,name in ((self.a,'خزينة الشركة أ'),(self.b,'صندوق الشركة ب')):
            metrics = report['companies'][company]
            lookup = {row['code']:row for row in metrics['account_chart']}
            self.assertEqual(name,lookup['CASH']['name'])
            self.assertEqual(lookup['AR']['standard_name'],lookup['AR']['name'])
            self.assertIsNone(lookup['AR']['display_name'])
            self.assertEqual(2 if company==self.a else 0,lookup['AR']['revision'])
            for key in ('accounts','cash','customers','suppliers','products','returns'):
                self.assertEqual(previous[company][key],metrics[key])
            self.assertGreater(metrics['account_ledger_rows'],0)
        self.assertEqual(digest,self.digest())

    def test_rejects_corrupted_rename_history_and_incomplete_slice(self):
        with self.assertRaisesRegex(ValueError,'company_account_names'):
            sales.preflight(self.snapshot,include_custody_sales=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE company_account_names SET revision=7 WHERE company=? AND account='AR'",(self.a,))
        with self.assertRaisesRegex(ValueError,'differs from audited history'):
            sales.preflight(self.snapshot,include_finance_reports=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class FinanceReportPostgreSQLTests(FinanceReportFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_finance_reports_'+uuid4().hex
        self.seed_finance_reports()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_finance_reports=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_finance_reports_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_import_repeat_keeps_full_ledger_fingerprint(self):
        self.assertEqual(18,self.pg.initialize_finance_reports(self.dsn,self.schema))
        gate = Barrier(2)

        def execute():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(execute) for _ in range(2)]
            results = [task.result(timeout=16) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[result['status'] for result in results])
        expected = sales.preflight(self.snapshot,include_finance_reports=True)
        for result in results:
            self.assertEqual(expected['companies'],result['verification']['companies'])
            self.assertEqual(expected['tables'],result['tables'])

    def test_ledger_projection_difference_rolls_back_all_tables(self):
        from madar import postgres_migration
        self.pg.initialize_finance_reports(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_ledger_journal RENAME TO original_ledger')
            db.execute('CREATE VIEW sales_ledger_journal AS SELECT company,seq,ref,kind,debit,credit,'
                       'amount+1 AS amount,posted_at,customer FROM original_ledger')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.FINANCE_REPORT_TABLES)
            self.assertTrue(all(row['rows']==0 for row in manifest['tables'].values()))

    def test_incremental_upgrade_preserves_grants_and_never_merges(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_custody_sales(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 18'):
            self.apply()
        previous = sales.apply_snapshot(self.before_finance,self.dsn,self.schema,include_custody_sales=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(18,self.pg.initialize_finance_reports(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_finance,self.dsn,self.schema,include_finance_reports=True)
        self.assertEqual('already_imported',replay['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertTrue(self.pg.rows(db,'SELECT ref FROM sales_ledger_journal'))
            self.assertEqual([],self.pg.rows(db,'SELECT account FROM company_account_names'))
        self.assertEqual(previous['verification']['companies'][self.a]['cash'],
                         replay['verification']['companies'][self.a]['cash'])

    def test_ledger_and_chart_tenant_isolation(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_finance_reports(self.dsn,self.schema)
        self.apply()
        for company,other,label in ((self.a,self.b,'خزينة الشركة أ'),(self.b,self.a,'صندوق الشركة ب')):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT ref FROM sales_ledger_journal'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'display_name':label}],self.pg.rows(db,
                                     "SELECT display_name FROM company_account_names WHERE account='CASH'"))
                    self.assertEqual([],self.pg.rows(db,'SELECT ref FROM sales_ledger_journal WHERE company=%s',other))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute("UPDATE company_account_names SET display_name='wrong'")
                self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restore_matches_http_chart_ledger_and_trial_balance(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_finance_reports(self.dsn,self.schema)
        imported = self.apply()
        bundle = self.snapshot.with_name('finance-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(18,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        principals = {company:self.role(target) for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,
                         {company:pair[0] for company,pair in principals.items()})['status'])
        with closing(self.connect(target)) as db,self.pg.read(db):
            self.assertEqual(imported['verification']['companies'],sales.target_metrics(db,include_finance_reports=True))
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:v[1] for c,v in principals.items()}}))
        wide = 'from=2025-01-01&to=2028-01-01'
        daily = 'from=2026-12-02&to=2026-12-02'
        with closing(core.connect(self.live)) as db:
            expected = {
                'chart-of-accounts':chart_accounts.report(db,self.a,'owner'),
                'trial-balance?'+wide:trial_balance.report(db,self.a,'owner',wide),
                'trial-balance?'+daily:trial_balance.report(db,self.a,'owner',daily),
                'account-ledger?account=AR&'+wide:account_ledger.report(db,self.a,'owner','account=AR&'+wide),
                'account-ledger?account=CASH&page=2&'+wide:account_ledger.report(db,self.a,'owner','account=CASH&page=2&'+wide),
            }
        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    payload = json.dumps({'email':'a@example.test','password':'synthetic-fixture-only'})
                    client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    cookie = response.getheader('Set-Cookie').split(';',1)[0]
                    response.read()
                    def request(company,path):
                        client.request('GET',f'/api/v1/companies/{company}/{path}',headers={'Cookie':cookie})
                        result = client.getresponse()
                        return result.status,json.loads(result.read())
                    for path,wanted in expected.items():
                        self.assertEqual((200,wanted),request(self.a,path))
                    self.assertEqual(404,request(self.b,'chart-of-accounts')[0])
                    with closing(self.connect(target)) as db,self.pg.write(db):
                        db.execute("UPDATE company_account_names SET display_name='Synthetic difference' "
                                   "WHERE company=%s AND account='CASH'",(self.a,))
                    status,result = request(self.a,'trial-balance?'+wide)
                    self.assertEqual((503,'postgres_pilot_mismatch'),(status,result['error']))
            finally:
                http.shutdown()
                thread.join(timeout=5)
