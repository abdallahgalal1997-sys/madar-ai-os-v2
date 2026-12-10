import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

import test_postgres_quotations as quotation_fixture
from madar import core, notifications, operations, postgres_migration, postgres_notification_reads
from madar import postgres_recovery as recovery, postgres_sales_migration as sales
from madar import postgres_storage as pg, postgres_tenant as tenant, server


class NotificationFixture(quotation_fixture.QuotationFixture):
    def seed_notifications(self):
        self.seed_quotations()
        self.before_reads = self.snapshot.with_name('before-reads.sqlite3')
        self.snapshot = self.snapshot.with_name('with-reads.sqlite3')
        self.events = {}
        with closing(core.connect(self.live)) as db,core.write(db):
            self.accountant = core.one(db,'SELECT id FROM users WHERE email=?','team-accountant@example.test')
            for company,owner,count in ((self.a,self.owner_a,33),(self.b,self.owner_b,2)):
                workflow = core.workflow_state(db,company)
                draft = core.save_draft(db,company,self.master,{
                    'expected_version':workflow['active']['version'],
                    'expected_draft':workflow['draft']['id'],'approval':True,'fulfillment':False,
                })['draft']
                core.publish(db,company,self.master,{'draft_id':draft['id']})
                rep = {'id':self.reps[company]}
                for _ in range(count):
                    core.create_order(db,company,rep,'rep',{'customer':self.customers[company]['own'],
                                                            'product':self.quote_products[company],'qty':1})
                self.events[company] = [row['id'] for row in notifications.workspace(
                    db,company,owner,'owner','')['items'] if row['kind']=='order.created']
        operations.snapshot(self.live,self.before_reads)
        with closing(core.connect(self.live)) as db,core.write(db):
            notifications.mark(db,self.a,self.owner_a,'owner',self.events[self.a][0])
            notifications.mark(db,self.a,self.accountant,'accountant',self.events[self.a][1])
            notifications.mark(db,self.b,self.owner_b,'owner',self.events[self.b][0])
        operations.snapshot(self.live,self.snapshot)


class NotificationSourceTests(NotificationFixture,unittest.TestCase):
    def setUp(self):
        self.seed_notifications()

    def test_read_only_plan_preserves_three_exact_markers_and_rejects_old_scope(self):
        digest = self.digest()
        result = sales.preflight(self.snapshot,include_notification_reads=True)
        self.assertEqual(3,result['tables']['notification_reads']['rows'])
        self.assertEqual(66,len(result['tables']))
        self.assertEqual(digest,self.digest())
        with self.assertRaisesRegex(ValueError,'populated tables: notification_reads'):
            sales.preflight(self.snapshot,include_quotations=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class NotificationPostgreSQLTests(NotificationFixture,unittest.TestCase):
    connect = quotation_fixture.QuotationPostgreSQLTests.connect
    role = quotation_fixture.QuotationPostgreSQLTests.role

    def setUp(self):
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_notify_'+uuid4().hex
        self.seed_notifications()

    def initialize(self):
        self.assertEqual(27,pg.initialize_notification_reads(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_notification_reads=True)

    def test_concurrent_repeat_import_and_exact_read_timestamps(self):
        self.initialize()
        gate = Barrier(2)

        def run():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(run) for _ in range(2)]
            self.assertCountEqual(['imported','already_imported'],
                                  [job.result(timeout=25)['status'] for job in jobs])
        with closing(self.connect()) as target, closing(core.connect(self.snapshot)) as source:
            for company,user in ((self.a,self.owner_a),(self.a,self.accountant),(self.b,self.owner_b)):
                expected = postgres_notification_reads.markers(source,company,user['id'])
                self.assertEqual(1,len(expected))
                self.assertEqual(expected,postgres_notification_reads.markers(target,company,user['id'],postgres=True))

    def test_modified_target_marker_rolls_back_all_imported_tables(self):
        self.initialize()
        with closing(self.connect()) as db,pg.write(db):
            db.execute("""
                CREATE FUNCTION change_marker() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN NEW.read_at := 'changed by test'; RETURN NEW; END $$;
                CREATE TRIGGER change_marker BEFORE INSERT ON notification_reads
                FOR EACH ROW EXECUTE FUNCTION change_marker();
            """)
        with self.assertRaisesRegex(ValueError,'Post-import verification found differences'):
            self.apply()
        with closing(self.connect()) as db,pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.NOTIFICATION_TABLES)
            self.assertTrue(all(not entry['rows'] for entry in state['tables'].values()))

    def test_upgrade_keeps_bound_role_and_refuses_to_merge(self):
        pg.initialize_quotations(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 27'):
            self.apply()
        sales.apply_snapshot(self.before_reads,self.dsn,self.schema,include_quotations=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_reads)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],pg.rows(db,'SELECT event_id FROM notification_reads'))

    def test_scope_by_company_and_actor_and_recycled_context(self):
        self.initialize()
        self.apply()
        for company,owner,other in ((self.a,self.owner_a,self.b),(self.b,self.owner_b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                db.execute("SELECT set_config('madar.notification_user',%s,false)",(owner['id'],))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([],pg.rows(db,'SELECT event_id FROM notification_reads'))
                    db.execute("SELECT set_config('madar.notification_user',%s,true)",(owner['id'],))
                    self.assertEqual([{'event_id': self.events[company][0]}],
                                     pg.rows(db,'SELECT event_id FROM notification_reads'))
                    self.assertEqual([],pg.rows(db,'SELECT event_id FROM notification_reads WHERE company=%s',other))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([],pg.rows(db,'SELECT event_id FROM notification_reads'))
                with self.assertRaises(pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute('UPDATE notification_reads SET read_at=read_at')
                self.assertEqual('42501',denied.exception.sqlstate)
        with closing(self.connect()) as db:
            for user,event in ((self.owner_a['id'],self.events[self.b][0]),
                               (self.owner_b['id'],self.events[self.a][0])):
                with self.assertRaises(pg.DatabaseError) as denied,pg.write(db):
                    db.execute("INSERT INTO notification_reads VALUES (%s,%s,%s,'fixture')",(self.a,user,event))
                self.assertEqual('23503',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_http_pages_unread_counts_and_marking_are_user_scoped(self):
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('notification-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(27,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles = {c:self.role(target) for c in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,{c:p[0] for c,p in roles.items()})['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:p[1] for c,p in roles.items()}}))
        restored = self.snapshot.with_name('restored.sqlite3')
        operations.snapshot(self.snapshot,restored,restore=True)
        with server.make_server(restored,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_http(client,restored)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_http(self, client, restored):
        def request(path, cookie='', data=None):
            headers = {'Cookie':cookie}
            if data is not None:
                headers['Content-Type'] = 'application/json'
            client.request('GET' if data is None else 'POST',path,
                           None if data is None else json.dumps(data),headers)
            reply = client.getresponse()
            return reply.status,json.loads(reply.read()),reply.getheader('Set-Cookie')

        cookies = {}
        with closing(core.connect(restored)) as db:
            for company,role,email in ((self.a,'owner','a@example.test'),(self.b,'owner','b@example.test'),
                                       (self.a,'accountant','team-accountant@example.test'),
                                       (self.a,'rep','rep-a@example.test'),(self.b,'rep','rep-b@example.test')):
                status,_,cookie = request('/api/v1/login',data={'email':email,'password':'synthetic-fixture-only'})
                self.assertEqual(200,status)
                cookies[email] = cookie.split(';',1)[0]
                user = core.one(db,'SELECT id FROM users WHERE email=?',email)
                url = f'/api/v1/companies/{company}/notifications'
                for query in ('','page=2','status=unread','status=unread&page=2'):
                    expected = notifications.workspace(db,company,user,role,query)
                    if company==self.a and role=='owner' and query=='page=2':
                        self.assertGreaterEqual(expected['count'],33)
                        self.assertEqual(expected['count']-1,expected['unread'])
                        self.assertGreaterEqual(len(expected['items']),3)
                    self.assertEqual((200,expected),request(url+'?'+query,cookies[email])[:2])

            url = f'/api/v1/companies/{self.a}/notifications'
            item = f'{url}/{self.events[self.a][0]}'
            owner = cookies['a@example.test']
            accountant = cookies['team-accountant@example.test']
            self.assertEqual(404,request(item,cookies['b@example.test'])[0])
            self.assertEqual(404,request(item+'/read',cookies['rep-a@example.test'],{})[0])
            self.assertIsNotNone(request(item,owner)[1]['read_at'])
            self.assertIsNone(request(item,accountant)[1]['read_at'])
            audit_before = core.one(db,'SELECT COUNT(*) AS total FROM outbox')
            for _ in range(2):
                self.assertEqual((200,{'ok':True}),request(item+'/read',accountant,{})[:2])
            rows = postgres_notification_reads.markers(db,self.a,self.accountant['id'])
            self.assertEqual(2,len(rows))
            self.assertEqual(audit_before,core.one(db,'SELECT COUNT(*) AS total FROM outbox'))
            self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),request(url,accountant)[:2])
            self.assertEqual(200,request(item,owner)[0])
