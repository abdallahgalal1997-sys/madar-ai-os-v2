import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, operations, postgres_sales_migration as sales, server, treasury
from test_postgres_customer_refunds import RefundFixture


class CustodyFixture(RefundFixture):
    def seed_custody(self):
        self.seed_refunds()
        self.previous = self.snapshot
        self.snapshot = self.previous.with_name('custody.sqlite3')
        self.reps, self.handover_ids, self.receipt_ids = {}, {}, {}
        self.before, self.after = {}, {}
        with closing(core.connect(self.live)) as db, core.write(db):
            for company, customer, suffix, collected, delivered, pending in (
                (self.a,self.customer_a,'a',300,200,25),(self.b,self.customer_b,'b',90,40,10)
            ):
                owner = core.one(db,'SELECT id,master FROM users WHERE email=?',suffix+'@example.test')
                rep = core.add_member(db,company,owner,{'email':'rep-'+suffix+'@example.test',
                                      'password':'synthetic-fixture-only','role':'rep'})
                self.reps[company] = rep['id']
                db.execute('UPDATE customers SET rep=? WHERE company=? AND id=?',(rep['id'],company,customer))
                receipt = core.receive(db,company,rep,'rep',customer,{'amount':collected})
                self.receipt_ids[company] = receipt['id']
                self.before[company] = core.customer_statement(db,company,owner,'owner',customer)
                approved = treasury.request_handover(db,company,rep,{'amount':delivered})['id']
                key = str(uuid4())
                for _ in range(2):
                    result = core.command(db,company,owner,key,'approve-handover',{},
                                          lambda:treasury.review_handover(db,company,owner,approved,'approved'))
                    self.assertEqual('approved',result['status'])
                waiting = treasury.request_handover(db,company,rep,{'amount':pending})['id']
                rejected = treasury.request_handover(db,company,rep,{'amount':10})['id']
                treasury.review_handover(db,company,owner,rejected,'rejected')
                self.handover_ids[company] = approved,waiting,rejected
                self.after[company] = core.customer_statement(db,company,owner,'owner',customer)
        operations.snapshot(self.live,self.snapshot)


class CustodySourceTests(CustodyFixture, unittest.TestCase):
    def setUp(self):
        self.seed_custody()

    def test_custody_delivery_never_changes_customer_or_stock(self):
        original = self.digest()
        report = sales.preflight(self.snapshot,include_custody=True)
        previous = sales.preflight(self.previous,include_refunds=True)
        self.assertEqual(6,report['tables']['cash_handovers']['rows'])
        self.assertEqual(previous['tables']['moves'],report['tables']['moves'])
        for company,customer,cash,held,pending,approved in (
            (self.a,self.customer_a,600,100,25,200),(self.b,self.customer_b,110,50,10,40)
        ):
            result=report['companies'][company]
            self.assertEqual(self.before[company],self.after[company])
            self.assertEqual(self.after[company]['balance'],result['customers'][customer])
            self.assertEqual(cash,result['cash'])
            self.assertEqual(previous['companies'][company]['products'],result['products'])
            self.assertEqual([{'rep':self.reps[company],'custody':held,'pending':pending}],result['custody'])
            a,b,c=self.handover_ids[company]
            self.assertEqual([approved,None,None],[result['handovers'][i]['posted_amount'] for i in (a,b,c)])
            self.assertEqual(['approved','pending','rejected'],[result['handovers'][i]['status'] for i in (a,b,c)])
            self.assertIn(self.receipt_ids[company],result['custody_receipts'])
        self.assertEqual(original,self.digest())
        with self.assertRaisesRegex(ValueError,'populated tables: cash_handovers'):
            sales.preflight(self.snapshot,include_refunds=True)

    def test_premature_handover_and_excess_pending_are_rejected(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            sequence=core.one(db,"SELECT rowid AS id FROM journal WHERE company=? AND kind='handover'",self.a)['id']
            db.execute('UPDATE journal SET rowid=-1 WHERE rowid=?',(sequence,))
        with self.assertRaisesRegex(ValueError,'exceeds the representative custody at posting'):
            sales.preflight(self.snapshot,include_custody=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE journal SET rowid=? WHERE rowid=-1',(sequence,))
            db.execute("UPDATE cash_handovers SET amount=101 WHERE company=? AND status='pending'",(self.a,))
        with self.assertRaisesRegex(ValueError,'Pending handovers exceed'):
            sales.preflight(self.snapshot,include_custody=True)

    def test_cross_company_review_and_incorrect_posting_are_rejected(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            own=core.one(db,"SELECT id FROM users WHERE email='a@example.test'")['id']
            other=core.one(db,"SELECT id FROM users WHERE email='b@example.test'")['id']
            db.execute("UPDATE cash_handovers SET reviewed_by=? WHERE company=? AND status='approved'",(other,self.a))
        with self.assertRaisesRegex(ValueError,'invalid company representative or reviewer'):
            sales.preflight(self.snapshot,include_custody=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE cash_handovers SET reviewed_by=? WHERE company=? AND status='approved'",(own,self.a))
            db.execute("UPDATE journal SET amount=10 WHERE company=? AND kind='handover'",(self.a,))
        with self.assertRaisesRegex(ValueError,'dry run requires review'):
            sales.preflight(self.snapshot,include_custody=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class CustodyPostgreSQLTests(CustodyFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg=postgres_storage
        self.dsn=os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema='madar_pilot_custody_'+uuid4().hex
        self.seed_custody()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_custody=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password='madar_custody_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_posts_one_custody_transfer_and_one_customer_receipt(self):
        self.assertEqual(6,self.pg.initialize_sales_custody(self.dsn,self.schema))
        ready=Barrier(2)

        def run():
            ready.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(run) for _ in range(2)]
            results=[job.result(timeout=10) for job in jobs]
        self.assertCountEqual(['imported','already_imported'],[result['status'] for result in results])
        expected=sales.preflight(self.snapshot,include_custody=True)
        for result in results:
            self.assertEqual(expected['companies'],result['verification']['companies'])
            self.assertEqual(expected['tables'],result['tables'])
        with closing(self.connect()) as db,self.pg.read(db):
            self.assertEqual([{'debit':'CASH','credit':'REP_CUSTODY','amount':200}],self.pg.rows(db,
                             "SELECT debit,credit,amount FROM journal WHERE company=%s AND kind='handover'",self.a))
            self.assertEqual([],self.pg.rows(db,"SELECT ref FROM sales_account_entries WHERE kind='handover'"))
            self.assertEqual([{'credit':300}],self.pg.rows(db,'SELECT credit FROM sales_account_entries WHERE ref=%s',
                                                        self.receipt_ids[self.a]))

    def test_wrong_position_rolls_back_all_inserted_rows(self):
        from madar import postgres_migration
        self.pg.initialize_sales_custody(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_custody_check RENAME TO original_custody_check')
            db.execute('CREATE VIEW sales_custody_check AS SELECT company,rep,custody+1 AS custody,pending '
                       'FROM original_custody_check')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            state=postgres_migration.manifest(db,postgres=True,tables=sales.SALES_CUSTODY_TABLES)
            self.assertTrue(all(row['rows']==0 for row in state['tables'].values()))

    def test_005_upgrade_preserves_data_and_roles_and_refuses_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_refunds(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 6'):
            self.apply()
        original=sales.apply_snapshot(self.previous,self.dsn,self.schema,include_refunds=True)
        name,login=self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(6,self.pg.initialize_sales_custody(self.dsn,self.schema))
        replay=sales.apply_snapshot(self.previous,self.dsn,self.schema,include_custody=True)
        self.assertEqual('already_imported',replay['status'])
        self.assertEqual(original['verification']['companies'][self.a]['cash'],replay['verification']['companies'][self.a]['cash'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM cash_handovers'))

    def test_company_roles_cannot_read_or_write_other_company_custody(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_custody(self.dsn,self.schema)
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            name,login=self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT rep FROM sales_custody_check'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'rep':self.reps[company]}],self.pg.rows(db,'SELECT rep FROM sales_custody_check'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM cash_handovers WHERE company=%s',other))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute('UPDATE cash_handovers SET amount=1 WHERE company=%s',(other,))
                self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_006_serves_one_receipt_and_no_handover_in_customer_statement(self):
        from madar import postgres_recovery as recovery
        target=os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_sales_custody(self.dsn,self.schema)
        self.apply()
        bundle=self.snapshot.with_name('custody-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(6,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles,logins={},{}
        for company in (self.a,self.b):
            roles[company],logins[company]=self.role(target)
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,roles)['status'])
        config=self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':logins}))
        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread=Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    payload=json.dumps({'email':'rep-a@example.test','password':'synthetic-fixture-only'})
                    client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
                    response=client.getresponse()
                    self.assertEqual(200,response.status)
                    cookie=response.getheader('Set-Cookie').split(';',1)[0]
                    response.read()
                    path=f'/api/v1/companies/{self.a}/customers/{self.customer_a}/statement'
                    client.request('GET',path,headers={'Cookie':cookie})
                    response=client.getresponse()
                    self.assertEqual(200,response.status)
                    statement=json.loads(response.read())
                    self.assertEqual(self.after[self.a],statement)
                    self.assertEqual(1,sum(row['ref']==self.receipt_ids[self.a] for row in statement['entries']))
                    path=f'/api/v1/companies/{self.b}/customers/{self.customer_b}/statement'
                    client.request('GET',path,headers={'Cookie':cookie})
                    response=client.getresponse()
                    self.assertEqual(404,response.status)
                    response.read()
            finally:
                http.shutdown()
                thread.join(timeout=5)
