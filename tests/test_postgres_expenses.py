import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, expenses, operations, postgres_sales_migration as sales, server
from test_postgres_cash_custody import CustodyFixture


class ExpenseFixture(CustodyFixture):
    def seed_expenses(self):
        self.seed_custody()
        self.before_expenses = self.snapshot
        self.snapshot = self.before_expenses.with_name('expenses.sqlite3')
        self.expense_ids = {}
        with closing(core.connect(self.live)) as db, core.write(db):
            for company, suffix, cash, custody, pending in (
                (self.a,'a',70,30,12),(self.b,'b',20,15,5)
            ):
                owner = core.one(db,'SELECT id,master FROM users WHERE email=?',suffix+'@example.test')
                rep = {'id':self.reps[company]}
                parent = expenses.add_category(db,company,owner,{'name':'Operating'})['id']
                root = 'ffffffff-ffff-4fff-8fff-ffffffffffff'
                db.execute('UPDATE expense_categories SET id=? WHERE company=? AND id=?',(root,company,parent))
                category = expenses.add_category(db,company,owner,{'name':'Transport','parent':root})['id']
                data = {'category':category,'amount':cash,'note':'synthetic travel'}
                key = str(uuid4())
                again = [core.command(db,company,owner,key,'expense',data,
                                      lambda:expenses.create(db,company,owner,'owner',data)) for _ in range(2)]
                self.assertEqual(again[0],again[1])
                custody_id = expenses.create(db,company,rep,'rep',{**data,'amount':custody})['id']
                review_key = str(uuid4())
                for _ in range(2):
                    row = core.command(db,company,owner,review_key,'expense-approve',{},
                                       lambda:expenses.review(db,company,owner,custody_id,'approved'))
                    self.assertEqual('approved',row['status'])
                waiting = expenses.create(db,company,rep,'rep',{**data,'amount':pending})['id']
                rejected = expenses.create(db,company,rep,'rep',{**data,'amount':2})['id']
                expenses.review(db,company,owner,rejected,'rejected')
                self.expense_ids[company] = (again[0]['id'],custody_id,waiting,rejected,category,root)
        operations.snapshot(self.live,self.snapshot)


class ExpenseSourceTests(ExpenseFixture,unittest.TestCase):
    def setUp(self):
        self.seed_expenses()

    def test_cash_and_custody_expenses_respect_all_statuses(self):
        original = self.digest()
        baseline = sales.preflight(self.before_expenses,include_custody=True)
        result = sales.preflight(self.snapshot,include_expenses=True)
        self.assertEqual(8,result['tables']['expenses']['rows'])
        self.assertEqual(4,result['tables']['expense_categories']['rows'])
        self.assertEqual(baseline['tables']['moves'],result['tables']['moves'])
        for company,cash,custody,pending,spent_cash,spent_custody in (
            (self.a,530,70,37,70,30),(self.b,90,35,15,20,15)
        ):
            after = result['companies'][company]
            before = baseline['companies'][company]
            self.assertEqual(before['customers'],after['customers'])
            self.assertEqual(before['products'],after['products'])
            self.assertEqual(cash,after['cash'])
            self.assertEqual([{'rep':self.reps[company],'custody':custody,'pending':pending}],after['custody'])
            ids = self.expense_ids[company][:4]
            docs = [after['expenses'][item] for item in ids]
            self.assertEqual([spent_cash,spent_custody,None,None],[item['posted_amount'] for item in docs])
            self.assertEqual(['CASH','REP_CUSTODY',None,None],[item['posted_credit'] for item in docs])
            self.assertEqual({'debit':spent_cash+spent_custody,'credit':0},after['accounts']['OPERATING_EXPENSE'])
        self.assertEqual(original,self.digest())
        with self.assertRaisesRegex(ValueError,'populated tables: expense_categories, expenses'):
            sales.preflight(self.snapshot,include_custody=True)

    def test_rejects_expenses_before_available_cash_or_custody(self):
        for reference,pattern in zip(self.expense_ids[self.a][:2],('main cash','representative custody'),strict=True):
            with self.subTest(source=pattern):
                with closing(core.connect(self.snapshot)) as db,core.write(db):
                    sequence = core.one(db,"SELECT rowid AS seq FROM journal WHERE kind='expense' AND ref=?",reference)['seq']
                    db.execute('UPDATE journal SET rowid=-1 WHERE rowid=?',(sequence,))
                try:
                    with self.assertRaisesRegex(ValueError,pattern):
                        sales.preflight(self.snapshot,include_expenses=True)
                finally:
                    with closing(core.connect(self.snapshot)) as db,core.write(db):
                        db.execute('UPDATE journal SET rowid=? WHERE rowid=-1',(sequence,))

    def test_rejects_category_cycles_and_combined_pending_overcommit(self):
        _,_,waiting,_,category,root = self.expense_ids[self.a]
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE expense_categories SET parent=? WHERE company=? AND id=?',(category,self.a,root))
        with self.assertRaisesRegex(ValueError,'contains a cycle'):
            sales.preflight(self.snapshot,include_expenses=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE expense_categories SET parent=NULL WHERE company=? AND id=?',(self.a,root))
            db.execute('UPDATE expenses SET amount=46 WHERE company=? AND id=?',(self.a,waiting))
        with self.assertRaisesRegex(ValueError,'Pending handovers exceed'):
            sales.preflight(self.snapshot,include_expenses=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class ExpensePostgreSQLTests(ExpenseFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_expenses_'+uuid4().hex
        self.seed_expenses()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_expenses=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_expenses_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_reconciles_expenses_and_child_before_parent(self):
        self.assertEqual(7,self.pg.initialize_sales_expenses(self.dsn,self.schema))
        ready = Barrier(2)

        def run():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            results = [item.result(timeout=12) for item in jobs]
        self.assertCountEqual(['imported','already_imported'],[item['status'] for item in results])
        expected = sales.preflight(self.snapshot,include_expenses=True)
        for item in results:
            self.assertEqual(expected['companies'],item['verification']['companies'])
            self.assertEqual(expected['tables'],item['tables'])
        with closing(self.connect()) as db,self.pg.read(db):
            child,root = self.expense_ids[self.a][-2:]
            self.assertLess(child,root)
            self.assertEqual(root,self.pg.one(db,'SELECT parent FROM expense_categories WHERE company=%s AND id=%s',
                                             self.a,child)['parent'])
            self.assertEqual([],self.pg.rows(db,"SELECT ref FROM sales_account_entries WHERE kind='expense'"))

    def test_wrong_custody_projection_rolls_back_import(self):
        from madar import postgres_migration
        self.pg.initialize_sales_expenses(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_custody_check RENAME TO original_custody_check')
            db.execute('CREATE VIEW sales_custody_check AS SELECT company,rep,custody,pending+1 AS pending '
                       'FROM original_custody_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.SALES_EXPENSE_TABLES)
            self.assertTrue(all(row['rows']==0 for row in manifest['tables'].values()))

    def test_006_upgrade_preserves_data_and_grants_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_custody(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 7'):
            self.apply()
        original = sales.apply_snapshot(self.before_expenses,self.dsn,self.schema,include_custody=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(7,self.pg.initialize_sales_expenses(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_expenses,self.dsn,self.schema,include_expenses=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['custody'],
                         replay['verification']['companies'][self.a]['custody'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM expenses'))
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM expense_categories'))

    def test_company_roles_cannot_access_other_expenses_or_protected_notes(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_expenses(self.dsn,self.schema)
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM expenses'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertCountEqual([{'id':item} for item in self.expense_ids[company][:4]],
                                          self.pg.rows(db,'SELECT id FROM expenses'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM expenses WHERE company=%s',other))
                    self.assertEqual(2,len(self.pg.rows(db,'SELECT id FROM expense_categories')))
                for statement in ('SELECT note FROM expenses','UPDATE expenses SET amount=1'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_007_matches_http_statement_without_expenses(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_sales_expenses(self.dsn,self.schema)
        self.apply()
        bundle = self.snapshot.with_name('expense-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(7,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles,logins = {},{}
        for company in (self.a,self.b):
            roles[company],logins[company] = self.role(target)
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,roles)['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':logins}))
        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    payload = json.dumps({'email':'rep-a@example.test','password':'synthetic-fixture-only'})
                    client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    cookie = response.getheader('Set-Cookie').split(';',1)[0]
                    response.read()
                    path = f'/api/v1/companies/{self.a}/customers/{self.customer_a}/statement'
                    client.request('GET',path,headers={'Cookie':cookie})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    self.assertEqual(self.after[self.a],json.loads(response.read()))
            finally:
                http.shutdown()
                thread.join(timeout=5)
