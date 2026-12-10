"""Integrated P0-DB-007-B rehearsal on one synthetic two-company snapshot."""

import json
import os
import unittest
from contextlib import closing
from http.client import HTTPConnection
from uuid import uuid4

import test_postgres_http_read as http_fixture
import test_postgres_push_history as push_fixture
from madar import core, inventory_valuation, operations, postgres_migration, procurement, supplier_accounts
from madar import postgres_recovery as recovery, postgres_sales_migration as sales
from madar import postgres_storage as pg, postgres_tenant as tenant


class CutoverFixture(push_fixture.PushFixture):
    def seed_cutover(self):
        self.seed_push()
        self.snapshot = self.snapshot.with_name('integrated-cutover.sqlite3')
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,owner in ((self.a,self.owner_a),(self.b,self.owner_b)):
                product = self.quote_products[company]
                inventory_valuation.set_cost(db,company,owner,product,{'unit_cost':200,'revision':0})
                rep = {'id':self.reps[company]}
                data = {'customer':self.customers[company]['own'],'product':product,'qty':1}
                order = core.create_order(db,company,rep,'rep',data)['id']
                core.approve_order(db,company,owner,'owner',order)
                if company==self.b:
                    self.publish(db,company,core.current_flow(db,company)['version'],
                                 approval=True,fulfillment=True)
                    hold = core.create_order(db,company,rep,'rep',data)['id']
                    core.approve_order(db,company,owner,'owner',hold)
                core.save_draft(db,company,self.master,{
                    'expected_version':core.current_flow(db,company)['version'],
                    'approval':True,'fulfillment':False,
                })
            received = procurement.receive(db,self.b,self.owner_b,{
                'supplier':self.suppliers[self.b],'product':self.quote_products[self.b],'qty':3,'unit_cost':100,
            })['id']
            supplier_accounts.invoice(db,self.b,self.owner_b,received,{'invoice_ref':'synthetic-cutover-b','amount':300})
        operations.snapshot(self.live,self.snapshot)

    def cutover_plan(self):
        return sales.preflight(self.snapshot,include_push_history=True,fresh_sessions=True)


class CutoverSourceTests(CutoverFixture,unittest.TestCase):
    def setUp(self):
        self.seed_cutover()

    def test_one_snapshot_populates_all_mapped_tables_and_both_company_balances(self):
        before = self.digest()
        plan = self.cutover_plan()
        self.assertEqual(71,len(plan['tables']))
        self.assertTrue(all(table['rows']>0 for table in plan['tables'].values()),plan['tables'])
        self.assertEqual({self.a,self.b},set(plan['companies']))
        self.assertEqual(2,plan['session_policy']['source_rows_excluded'])
        for figures in plan['companies'].values():
            self.assertNotEqual(0,figures['cash'])
            self.assertTrue(any(figures['customers'].values()))
            self.assertTrue(any(figures['suppliers'].values()))
            self.assertTrue(any(row['custody'] and row['pending'] for row in figures['custody']))
            self.assertTrue(any(row['reserved'] for row in figures['products'].values()))
            self.assertEqual(sum(row['debit'] for row in figures['accounts'].values()),
                             sum(row['credit'] for row in figures['accounts'].values()))
        self.assertEqual(before,self.digest())


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required')
class CutoverPostgreSQLTests(CutoverFixture,unittest.TestCase):
    connect = push_fixture.PushPostgreSQLTests.connect
    role = push_fixture.PushPostgreSQLTests.role
    configure = http_fixture.PostgreSQLHTTPReadTests.configure
    serve = http_fixture.PostgreSQLHTTPReadTests.serve
    http_login = http_fixture.PostgreSQLHTTPReadTests.login

    def setUp(self):
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.schema = 'madar_pilot_cutover_'+uuid4().hex
        self.seed_cutover()
        self.bundle = self.snapshot.with_name('integrated-pg-bundle')
        self.config = self.snapshot.with_name('integration-read.json')

    def capture(self):
        before = self.digest()
        self.assertEqual(29,pg.initialize_push_history(self.dsn,self.schema))
        plan = self.cutover_plan()
        for status in ('imported','already_imported'):
            result = sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_push_history=True,fresh_sessions=True)
            self.assertEqual(status,result['status'])
            self.assertEqual(plan['tables'],result['tables'])
            self.assertEqual(plan['companies'],result['verification']['companies'])
            self.assertEqual(plan['session_policy'],result['session_policy'])
        archive = recovery.backup(self.dsn,self.schema,self.bundle)
        self.assertEqual('backed_up',archive['status'])
        for status in ('restored','already_restored'):
            self.assertEqual(status,recovery.restore(self.target,self.schema,self.bundle)['status'])
        self.assertEqual(before,self.digest())
        return plan,archive['archive_sha256']

    def test_integrated_migrate_repeat_restore_verify_and_application_scope(self):
        plan,checksum = self.capture()
        verified = recovery.verify(self.target,self.schema,self.bundle)
        row_total = sum(table['rows'] for table in plan['tables'].values())
        self.assertEqual({'status':'verified','schema_version':29,'archive_sha256':checksum,
                          'companies':2,'tables':71,'rows':row_total},verified)
        with closing(self.connect(self.target)) as db,pg.read(db):
            recovered = postgres_migration.manifest(db,postgres=True,tables=sales.PUSH_HISTORY_TABLES)
            self.assertEqual(plan['tables'],recovered['tables'])
            self.assertEqual(plan['max_audit_id'],recovered['max_audit_id'])
            self.assertEqual(plan['companies'],sales.target_metrics(db,include_push_history=True))
            self.assertFalse(pg.rows(db,'SELECT company FROM tenant_bindings'))
        roles = {company:self.role(self.target) for company in (self.a,self.b)}
        bindings = {company:role[0] for company,role in roles.items()}
        for status in ('activated','already_activated'):
            self.assertEqual(status,recovery.activate(self.target,self.schema,self.bundle,bindings)['status'])
        self.assertEqual(verified,recovery.verify(self.target,self.schema,self.bundle))
        for company,(_,dsn) in roles.items():
            with closing(self.connect(dsn)) as db,tenant.tenant_transaction(db,self.schema,company):
                for table in ('orders','journal','products','supplier_invoices','notification_reads'):
                    scopes = pg.rows(db,f'SELECT DISTINCT company FROM {table}')
                    self.assertTrue(all(row['company']==company for row in scopes))
                    if table!='notification_reads':
                        self.assertEqual([{'company':company}],scopes)
        restored = self.snapshot.with_name('integrated-runtime.sqlite3')
        operations.snapshot(self.snapshot,restored,restore=True)
        self.live = restored
        self.configure({company:role[1] for company,role in roles.items()})
        self.check_application()
        print('CUTOVER_REHEARSAL '+json.dumps({
            'companies':2,'tables':71,'populated_tables':sum(bool(t['rows']) for t in plan['tables'].values()),
            'rows':row_total,'matched_metric_groups_each':len(plan['companies'][self.a]),
            'matched_http_responses':12,'excluded_sessions':plan['session_policy']['source_rows_excluded'],
        },sort_keys=True),flush=True)

    def test_read_only_verify_rejects_origin_and_drift(self):
        self.capture()
        with self.assertRaisesRegex(ValueError,'separate PostgreSQL cluster'):
            recovery.verify(self.dsn,self.schema,self.bundle)
        with closing(self.connect(self.target)) as db,pg.write(db):
            updated = pg.one(db,"UPDATE appearance_preferences SET revision=revision+1 WHERE user_id=%s RETURNING revision",
                             self.owner_a['id'])['revision']
        with self.assertRaisesRegex(ValueError,'differs from the capture'):
            recovery.verify(self.target,self.schema,self.bundle)
        with closing(self.connect(self.target)) as db,pg.read(db):
            self.assertEqual(updated,pg.one(db,'SELECT revision FROM appearance_preferences WHERE user_id=%s',
                                            self.owner_a['id'])['revision'])
            self.assertFalse(pg.rows(db,'SELECT company FROM tenant_bindings'))

    def request(self, port, path, cookie=None, payload=None):
        headers = {'Cookie':cookie} if cookie else {}
        if payload is not None:
            headers['Content-Type'] = 'application/json'
        with closing(HTTPConnection('127.0.0.1',port,timeout=5)) as connection:
            connection.request('GET' if payload is None else 'POST',path,
                               None if payload is None else json.dumps(payload),headers)
            response = connection.getresponse()
            body = response.read()
            if response.getheader('Content-Type','').startswith('application/json'):
                body = json.loads(body)
            return response.status,body,response.getheader('Set-Cookie')

    def check_application(self):
        period = '?from=2020-01-01&to=2035-12-31'

        def paths(company):
            base = f'/api/v1/companies/{company}'
            customer = self.customers[company]['own']
            product = self.quote_products[company]
            return (f'{base}/customers/{customer}/statement',f'{base}/products/{product}/inventory-ledger{period}',
                    f'{base}/trial-balance{period}',f'{base}/suppliers/{self.suppliers[company]}/statement',
                    f'{base}/notifications?status=unread',f'{base}/stock-dispatch-incident-report.csv{period}')

        expected = {}
        accounts = ((self.a,'a@example.test',self.b),(self.b,'b@example.test',self.a))
        with self.serve(False) as port:
            for company,email,_ in accounts:
                cookie = self.http_login(port,email)
                expected[company] = [self.request(port,path,cookie)[:2] for path in paths(company)]
                self.assertTrue(all(status==200 for status,_ in expected[company]),expected[company])
                totals = expected[company][2][1]['totals']
                self.assertEqual(totals['debit'],totals['credit'])
        with self.serve() as port:
            for company,email,other in accounts:
                cookie = self.http_login(port,email)
                self.assertEqual(expected[company],[self.request(port,path,cookie)[:2] for path in paths(company)])
                for path in paths(other):
                    self.assertEqual(404,self.request(port,path,cookie)[0])
            rep = self.http_login(port,'rep-a@example.test')
            self.assertEqual(200,self.request(port,paths(self.a)[0],rep)[0])
            self.assertEqual(403,self.request(port,paths(self.a)[2],rep)[0])
            self.assertEqual(403,self.request(port,paths(self.a)[5],rep)[0])
            self.assertEqual(404,self.request(port,paths(self.b)[0],rep)[0])
