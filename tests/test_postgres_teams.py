import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

import test_postgres_workflow as workflow_fixture
from madar import core, item_reports, operations, postgres_sales_migration as sales, reports, sales_returns, server, teams


class SalesTeamsFixture(workflow_fixture.WorkflowFixture):
    def seed_teams(self):
        self.seed_workflow()
        self.before_teams = self.snapshot
        self.snapshot = self.snapshot.with_name('sales-teams.sqlite3')
        self.groups, self.orders_by_team, self.team_products, self.customer_counts = {}, {}, {}, {}
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,owner in ((self.a,self.owner_a),(self.b,self.owner_b)):
                rep = self.reps[company]
                self.customer_counts[company] = 1+core.one(db,
                    'SELECT COUNT(*) AS total FROM customers WHERE company=? AND rep=?',company,rep)['total']
                customer = core.add_customer(db,company,owner,{'name':'عميل فريق تجريبي','rep':rep})['id']
                product = core.add_product(db,company,owner,{'name':'صنف الفريق','price':2700,'stock':10})['id']
                first = teams.create(db,company,owner,{'name':'Route'})['id']
                second = teams.create(db,company,owner,{'name':'المنطقة الجديدة'})['id']
                self.groups[company] = (first,second)
                self.team_products[company] = product

                def checkout(qty):
                    order = core.create_order(db,company,owner,'owner',{'customer':customer,'product':product,'qty':qty})
                    if order['stage']=='preparing':
                        for action in ('ready','ship','deliver'):
                            core.advance_order(db,company,owner,'owner',order['id'],action)
                    return order['id']

                unassigned = checkout(1)
                teams.assign(db,company,owner,{'rep':rep,'team':first})
                original = checkout(2)
                teams.assign(db,company,owner,{'rep':rep,'team':second})
                later = checkout(3)
                self.orders_by_team[company] = (unassigned,original,later)
                order = core.permitted_order(db,company,owner,'owner',original)
                returned = sales_returns.request_return(db,company,owner,order,{'qty':2})['id']
                sales_returns.advance(db,company,owner,returned,'approve',{})
                sales_returns.advance(db,company,owner,returned,'receive',{'sellable_qty':1})
            core.add_member(db,self.a,self.owner_a,{
                'email':'team-accountant@example.test','password':'synthetic-fixture-only','role':'accountant',
            })
        operations.snapshot(self.live,self.snapshot)

    def period(self,company,*,selected=True):
        day = datetime.now(reports.CAIRO).date()
        query = f'from={day-timedelta(days=1)}&to={day+timedelta(days=1)}'
        if selected:
            first,second = self.groups[company]
            query += f'&first={first}&second={second}'
        return query

    def assert_movement(self,report,company,*,selected):
        item = next(p for p in report['products'] if p['id']==self.team_products[company])
        expected = ([{'sold':2,'returned':2,'sellable':1,'damaged':1},
                     {'sold':3,'returned':0,'sellable':0,'damaged':0}] if selected else
                    [{'sold':6,'returned':2,'sellable':1,'damaged':1}])
        self.assertEqual(expected,item['quantities'])


class SalesTeamsSourceTests(SalesTeamsFixture,unittest.TestCase):
    def setUp(self):
        self.seed_teams()

    def test_historical_attribution_and_late_return_preserve_unassigned_orders(self):
        digest = self.digest()
        report = sales.preflight(self.snapshot,include_sales_teams=True)
        self.assertEqual(4,report['tables']['sales_teams']['rows'])
        self.assertEqual(2,report['tables']['sales_team_members']['rows'])
        self.assertEqual(4,report['tables']['order_sales_teams']['rows'])
        with closing(core.connect(self.snapshot)) as db:
            for company,owner in ((self.a,self.owner_a),(self.b,self.owner_b)):
                first,second = self.groups[company]
                metrics = report['companies'][company]['sales_teams']
                directory = metrics['workspace']
                self.assertEqual({first:(0,0),second:(1,self.customer_counts[company])},
                                 {row['id']:(row['reps'],row['customers']) for row in directory['items']})
                current = item_reports.report(db,company,owner,'owner',self.period(company))
                self.assert_movement(current,company,selected=True)
                rep = {'id':self.reps[company]}
                total = item_reports.report(db,company,rep,'rep',self.period(company,selected=False))
                self.assert_movement(total,company,selected=False)
        self.assertEqual(digest,self.digest())

    def test_refuses_older_scope_and_invalid_membership(self):
        with self.assertRaisesRegex(ValueError,'order_sales_teams'):
            sales.preflight(self.snapshot,include_workflow=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE sales_team_members SET rep=? WHERE company=?',(self.owner_a['id'],self.a))
        with self.assertRaisesRegex(ValueError,'representative in the same company'):
            sales.preflight(self.snapshot,include_sales_teams=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class SalesTeamsPostgreSQLTests(SalesTeamsFixture,unittest.TestCase):
    connect = workflow_fixture.WorkflowPostgreSQLTests.connect
    role = workflow_fixture.WorkflowPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_teams_'+uuid4().hex
        self.seed_teams()

    def initialize(self):
        self.assertEqual(22,self.pg.initialize_sales_teams(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_sales_teams=True)

    def test_concurrent_import_keeps_manifest_reports_and_original_team(self):
        self.initialize()
        gate = Barrier(2)

        def run_import():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(run_import) for _ in range(2)]
            results = [task.result(timeout=20) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[r['status'] for r in results])
        expected = sales.preflight(self.snapshot,include_sales_teams=True)
        for result in results:
            self.assertEqual(expected['tables'],result['tables'])
            self.assertEqual(expected['companies'],result['verification']['companies'])
        with closing(self.connect()) as db,self.pg.read(db):
            for company in (self.a,self.b):
                unassigned,original,later = self.orders_by_team[company]
                first,second = self.groups[company]
                for order,team in ((unassigned,None),(original,first),(later,second)):
                    row = self.pg.one(db,'SELECT team FROM order_sales_teams WHERE company=%s AND order_id=%s',
                                      company,order)
                    self.assertEqual({'team':team} if team is not None else None,row)

    def test_changed_report_projection_rolls_back_all_rows(self):
        from madar import postgres_migration
        self.initialize()
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_item_movements RENAME TO original_team_movements')
            db.execute("""CREATE VIEW sales_item_movements AS
                          SELECT company,product,team,rep,moved_at,sold,returned,sellable,damaged+1 AS damaged
                          FROM original_team_movements""")
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.SALES_TEAM_TABLES)
            self.assertTrue(all(row['rows']==0 for row in state['tables'].values()))

    def test_upgrade_keeps_bound_role_and_rejects_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_workflow(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 22'):
            self.apply()
        sales.apply_snapshot(self.before_teams,self.dsn,self.schema,include_workflow=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_teams)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_teams'))
            self.assertTrue(self.pg.rows(db,'SELECT sold FROM sales_item_movements'))

    def test_isolation_preserves_company_links_and_case_insensitive_names(self):
        from madar import postgres_tenant as tenant
        self.initialize()
        self.apply()
        relations = ('sales_teams','sales_team_members','order_sales_teams','sales_item_movements')
        for company,other in ((self.a,self.b),(self.b,self.a)):
            principal,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,principal,company)
            with closing(self.connect(login)) as db:
                for relation in relations:
                    self.assertEqual([],self.pg.rows(db,'SELECT company FROM '+relation))
                with tenant.tenant_transaction(db,self.schema,company):
                    for relation in relations:
                        self.assertEqual([{'company':company}],self.pg.rows(db,'SELECT DISTINCT company FROM '+relation))
                        self.assertEqual([],self.pg.rows(db,'SELECT company FROM '+relation+' WHERE company=%s',other))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute("UPDATE sales_teams SET name='wrong'")
                self.assertEqual('42501',denied.exception.sqlstate)
        with closing(self.connect()) as db:
            with self.assertRaises(self.pg.DatabaseError) as duplicate,self.pg.write(db):
                db.execute('INSERT INTO sales_teams VALUES (%s,%s,%s)',(self.a,'duplicate','rOuTe'))
            self.assertEqual('23505',duplicate.exception.sqlstate)
            with self.assertRaises(self.pg.DatabaseError) as invalid,self.pg.write(db):
                db.execute('UPDATE order_sales_teams SET team=%s WHERE company=%s',
                           (self.groups[self.b][0],self.a))
            self.assertEqual('23503',invalid.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_after_restore_team_reports_match_and_rep_scope_is_enforced(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('teams-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(22,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        principals = {c:self.role(target) for c in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,
                         {c:p[0] for c,p in principals.items()})['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:p[1] for c,p in principals.items()}}))
        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_http(client,target)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_http(self,client,target):
        def get(path,cookie):
            client.request('GET',path,headers={'Cookie':cookie})
            response = client.getresponse()
            return response.status,json.loads(response.read())

        def login(email):
            fields = {'email':email,'password':'synthetic-fixture-only'}
            client.request('POST','/api/v1/login',json.dumps(fields),{'Content-Type':'application/json'})
            response = client.getresponse()
            self.assertEqual(200,response.status)
            cookie = response.getheader('Set-Cookie').split(';',1)[0]
            response.read()
            return cookie

        with closing(core.connect(self.live)) as db:
            for company,role,email in ((self.a,'owner','a@example.test'),(self.b,'owner','b@example.test'),
                                       (self.a,'accountant','team-accountant@example.test'),
                                       (self.a,'rep','rep-a@example.test')):
                user = core.one(db,'SELECT id FROM users WHERE email=?',email)
                cookie = login(email)
                base = f'/api/v1/companies/{company}'
                status,scope = get(base,cookie)
                self.assertEqual(200,status,scope)
                self.assertEqual(teams.workspace(db,company,role),scope['teams'])
                query = self.period(company,selected=role!='rep')
                status,report = get(base+'/item-report?'+query,cookie)
                self.assertEqual(200,status,report)
                self.assertEqual(item_reports.report(db,company,user,role,query),report)
                self.assert_movement(report,company,selected=role!='rep')
                empty = base+'/item-report?from=2000-01-01&to=2000-01-01'
                self.assertEqual([],get(empty,cookie)[1]['products'])
                other = self.b if company==self.a else self.a
                self.assertEqual(404,get(f'/api/v1/companies/{other}/item-report',cookie)[0])
                code = 403 if role=='rep' else 404
                self.assertEqual(code,get(base+'/item-report?'+self.period(other),cookie)[0])
        with closing(self.connect(target)) as db,self.pg.write(db):
            db.execute('UPDATE order_sales_teams SET team=%s WHERE company=%s AND order_id=%s',
                       (self.groups[self.a][1],self.a,self.orders_by_team[self.a][1]))
        owner = login('a@example.test')
        url = f'/api/v1/companies/{self.a}/item-report?'+self.period(self.a)
        self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),get(url,owner))
