import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

import test_postgres_branding as branding_fixture
from madar import core, operations, postgres_sales_migration as sales, server


class WorkflowFixture(branding_fixture.BrandingFixture):
    def seed_workflow(self):
        self.seed_branding()
        self.before_workflow = self.snapshot
        self.snapshot = self.snapshot.with_name('workflow-drafts.sqlite3')
        self.pinned, self.drafts = {}, {}
        with closing(core.connect(self.live)) as db, core.write(db):
            self.master = dict(core.one(db,"SELECT id,master FROM users WHERE email='master@example.test'"))
            for company,owner,customer,product,physical in (
                    (self.a,self.owner_a,self.customer_a,self.legacy_product,True),
                    (self.b,self.owner_b,self.customer_b,self.product_b,False)):
                self.publish(db,company,1,approval=True,fulfillment=physical)
                self.pinned[company] = core.create_order(db,company,owner,'owner',{
                    'customer':customer,'product':product,'qty':1,
                })['id']
                self.publish(db,company,2,approval=False,fulfillment=not physical)
                first = core.save_draft(db,company,self.master,{'expected_version':3,'from_version':1})['draft']
                self.drafts[company] = core.save_draft(db,company,self.master,{
                    'expected_version':3,'expected_draft':first['id'],'from_version':2,
                })['draft']

        operations.snapshot(self.live,self.snapshot)

    def publish(self,db,company,version,**flags):
        draft = core.save_draft(db,company,self.master,{'expected_version':version,**flags})['draft']
        return core.publish(db,company,self.master,{'draft_id':draft['id']})


class WorkflowSourceTests(WorkflowFixture,unittest.TestCase):
    def setUp(self):
        self.seed_workflow()

    def test_draft_and_pinned_workflow_stay_independent(self):
        original = self.digest()
        report = sales.preflight(self.snapshot,include_workflow=True)
        self.assertEqual(2,report['tables']['workflow_drafts']['rows'])
        for company,physical in ((self.a,1),(self.b,0)):
            metrics = report['companies'][company]['workflow']
            self.assertEqual([3,2,1],[flow['version'] for flow in metrics['history']])
            self.assertEqual({'version':3,'approval':0,'fulfillment':1-physical},metrics['active'])
            self.assertEqual(self.drafts[company],metrics['draft'])
            self.assertEqual({'id':self.pinned[company],'version':2,'stage':None,'approval':1,'fulfillment':physical},
                             next(row for row in metrics['pinned_orders'] if row['id']==self.pinned[company]))
            self.assertEqual(len(metrics['pinned_orders']),metrics['open_orders'])
        self.assertEqual(original,self.digest())
        prior = sales.preflight(self.before_workflow,include_workflow=True)['companies'][self.a]['workflow']
        self.assertIsNone(prior['draft'])

    def test_older_scope_and_non_master_draft_rejected(self):
        with self.assertRaisesRegex(ValueError,'workflow_drafts'):
            sales.preflight(self.snapshot,include_company_branding=True)
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute('UPDATE workflow_drafts SET actor=? WHERE company=?',(self.owner_a['id'],self.a))
        with self.assertRaisesRegex(ValueError,'without master authority'):
            sales.preflight(self.snapshot,include_workflow=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class WorkflowPostgreSQLTests(WorkflowFixture,unittest.TestCase):
    connect = branding_fixture.BrandingPostgreSQLTests.connect
    role = branding_fixture.BrandingPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_workflow_'+uuid4().hex
        self.seed_workflow()

    def initialize(self):
        self.assertEqual(21,self.pg.initialize_workflow(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_workflow=True)

    def test_concurrent_import_matches_workflow_manifest_and_pins(self):
        self.initialize()
        gate = Barrier(2)

        def run():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(run) for _ in range(2)]
            results = [task.result(timeout=20) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[row['status'] for row in results])
        expected = sales.preflight(self.snapshot,include_workflow=True)
        for row in results:
            self.assertEqual(expected['tables'],row['tables'])
            self.assertEqual(expected['companies'],row['verification']['companies'])

    def test_pinned_flow_projection_difference_rolls_back_all_rows(self):
        from madar import postgres_migration
        self.initialize()
        with closing(self.connect()) as db, self.pg.write(db):
            db.execute('ALTER VIEW sales_order_workflow_check RENAME TO original_workflow')
            db.execute("""CREATE VIEW sales_order_workflow_check AS
                          SELECT company,id,version,stage,1-approval AS approval,fulfillment,source_sequence
                            FROM original_workflow""")
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db, self.pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.WORKFLOW_TABLES)
            self.assertTrue(all(row['rows']==0 for row in state['tables'].values()))

    def test_upgrade_keeps_bound_role_and_rejects_a_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_company_branding(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 21'):
            self.apply()
        sales.apply_snapshot(self.before_workflow,self.dsn,self.schema,include_company_branding=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_workflow)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db, tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM workflow_drafts'))
            self.assertTrue(self.pg.rows(db,'SELECT id FROM sales_order_workflow_check'))

    def test_draft_and_pins_are_scoped_and_draft_actor_is_private(self):
        from madar import postgres_tenant as tenant
        self.initialize()
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            principal,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,principal,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM workflow_drafts'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'id':self.drafts[company]['id']}],self.pg.rows(db,'SELECT id FROM workflow_drafts'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM workflow_drafts WHERE company=%s',other))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_order_workflow_check WHERE company=%s',other))
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_order_workflow_check'))
                for statement in ('SELECT actor FROM workflow_drafts','UPDATE workflow_drafts SET approval=0'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_master_view_and_order_continuation(self):
        from madar import postgres_recovery as recovery
        dsn = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        imported = self.apply()
        bundle = self.snapshot.with_name('workflow-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(21,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(dsn,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(dsn,self.schema,bundle)['status'])
        principals = {c:self.role(dsn) for c in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(dsn,self.schema,bundle,
                         {c:p[0] for c,p in principals.items()})['status'])
        with closing(self.connect(dsn)) as db,self.pg.read(db):
            self.assertEqual(imported['verification']['companies'],sales.target_metrics(db,include_workflow=True))

        live = self.live.with_name('restored.sqlite3')
        operations.snapshot(self.snapshot,live,restore=True)
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:p[1] for c,p in principals.items()}}))
        with server.make_server(live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_http(client,live,dsn)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_http(self,client,live,dsn):
        def get(path,cookie=''):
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

        master = login('master@example.test')
        rep = login('rep-a@example.test')
        saved = {}
        with closing(core.connect(live)) as db:
            for company,owner,other,email in ((self.a,self.owner_a,self.b,'a@example.test'),
                                               (self.b,self.owner_b,self.a,'b@example.test')):
                base = f'/api/v1/companies/{company}'
                endpoint = f'/api/v1/master/companies/{company}/workflow'
                cookie = login(email)
                reference = core.workflow_details(db,company,self.master)
                self.assertEqual((200,reference),get(endpoint,master))
                self.assertEqual(401,get(endpoint)[0])
                for denied in (cookie,rep):
                    self.assertEqual(403,get(endpoint,denied)[0])
                status,workspace = get(base,cookie)
                self.assertEqual(200,status)
                self.assertEqual(reference['active'],workspace['flow'])
                self.assertNotIn('draft',workspace)
                self.assertEqual(404,get(f'/api/v1/companies/{other}',cookie)[0])
                saved[company] = owner
        endpoint_a = f'/api/v1/master/companies/{self.a}/workflow'
        with closing(self.connect(dsn)) as db,self.pg.write(db):
            db.execute('UPDATE workflow_drafts SET approval=0 WHERE company=%s',(self.a,))
        self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),get(endpoint_a,master))
        with closing(core.connect(live)) as db,core.write(db):
            for company,owner in saved.items():
                order = core.approve_order(db,company,owner,'owner',self.pinned[company])
                self.assertEqual(2,order['version'])
                expected = ('waiting','preparing') if company==self.a else ('invoiced',None)
                self.assertEqual(expected,(order['status'],order['stage']))
            order = core.create_order(db,self.a,self.owner_a,'owner',{
                'customer':self.customer_a,'product':self.new_product,'qty':1,
            })
            self.assertEqual((3,'invoiced'),(order['version'],order['status']))
            self.assertEqual(self.drafts[self.a],core.workflow_details(db,self.a,self.master)['draft'])
