import json
import os
import unittest
from contextlib import closing
from time import time
from unittest.mock import patch
from uuid import uuid4

import test_postgres_appearance_preferences as appearance_fixture
from madar import core, operations, postgres_migration, postgres_push_history, web_push
from madar import postgres_recovery as recovery, postgres_sales_migration as sales
from madar import postgres_storage as pg, postgres_tenant as tenant


class PushFixture(appearance_fixture.AppearanceFixture):
    def seed_push(self):
        self.seed_appearance()
        self.before_push = self.snapshot
        self.snapshot = self.snapshot.with_name('push-history.sqlite3')
        self.now = int(time())
        self.endpoint_a = 'https://fcm.googleapis.com/fcm/send/synthetic-a'
        self.endpoint_b = 'https://fcm.googleapis.com/fcm/send/synthetic-b'
        self.keys = {'p256dh':web_push.b64(bytes([4])*65),'auth':web_push.b64(bytes([5])*16)}
        with closing(core.connect(self.live)) as db,core.write(db):
            self.register(db,self.a,self.owner_a,self.old_token,self.endpoint_a)
            self.devices = {row['company']:row['id'] for row in core.rows(db,'SELECT company,id FROM web_push_subscriptions')}
            self.sent,self.failed,self.pending = (self.order_event(db) for _ in range(3))
            self.order_event(db,company=self.b)
            self.register(db,self.b,self.owner_b,self.other_token,self.endpoint_b)
            for event,state,attempts in ((self.sent,'sent',1),(self.failed,'failed',5),(self.pending,'pending',2)):
                db.execute('INSERT INTO web_push_deliveries VALUES (?,?,?,?,?)',
                           (self.devices[self.a],event,attempts,self.now,state))
            db.execute("""INSERT INTO web_push_tests VALUES (?,?,?,?,?,?,?,?)""",
                       (self.devices[self.a],'test-a','synthetic-ack-a',self.now-20,self.now-10,1,'accepted',self.now-9))
            db.execute("""INSERT INTO web_push_worker VALUES (1,?,?)""",('synthetic-heartbeat-key',self.now))
        operations.snapshot(self.live,self.snapshot)

    def register(self, db, company, actor, token, endpoint):
        with patch('madar.web_push.public_key',return_value=self.keys['p256dh']):
            web_push.subscribe(db,company,actor,token,{'endpoint':endpoint,'keys':self.keys},True)

    def order_event(self, db, *, company=None):
        company = self.a if company is None else company
        rep = {'id':self.reps[company]}
        order = core.create_order(db,company,rep,'rep',{'customer':self.customers[company]['own'],
                                                       'product':self.quote_products[company],'qty':1})
        return core.one(db,"SELECT id FROM audit WHERE company=? AND subject=? AND action='order.created'",
                        company,order['id'])['id']


class PushSourceTests(PushFixture,unittest.TestCase):
    def setUp(self):
        self.seed_push()

    def test_dry_run_archives_only_history_and_does_not_mutate_source(self):
        digest = self.digest()
        result = sales.preflight(self.snapshot,include_push_history=True,fresh_sessions=True)
        self.assertEqual(71,len(result['tables']))
        self.assertEqual([2,3,1,1],[result['tables'][table.name]['rows'] for table in postgres_push_history.TABLES])
        self.assertEqual(2,result['session_policy']['source_rows_excluded'])
        with self.assertRaisesRegex(ValueError,'populated tables: sessions'):
            sales.preflight(self.snapshot,include_push_history=True)
        with self.assertRaisesRegex(ValueError,'web_push_deliveries'):
            sales.preflight(self.snapshot,include_appearance_preferences=True,fresh_sessions=True)
        encoded = json.dumps(result)
        for secret in (self.endpoint_a,self.keys['auth'],'synthetic-ack-a','synthetic-heartbeat-key',
                       core.digest(self.old_token)):
            self.assertNotIn(secret,encoded)
        self.assertEqual(digest,self.digest())

    def test_cross_company_and_pre_registration_history_is_refused(self):
        with closing(core.connect(self.snapshot)) as db:
            foreign = core.one(db,'SELECT MAX(id) AS id FROM audit WHERE company=?',self.b)['id']
            old = core.one(db,'SELECT starts_after FROM web_push_subscriptions WHERE company=?',self.a)['starts_after']
        for event in (foreign,old):
            with closing(core.connect(self.snapshot)) as db,core.write(db):
                db.execute("""UPDATE web_push_deliveries SET event_id=?
                              WHERE subscription=? AND status='pending'""",(event,self.devices[self.a]))
            with self.assertRaisesRegex(ValueError,'outside its subscription company or event range'):
                sales.preflight(self.snapshot,include_push_history=True,fresh_sessions=True)

    def test_offline_worker_restart_only_sends_pending_history_once(self):
        target = self.snapshot.with_name('continuous.sqlite3')
        operations.snapshot(self.snapshot,target)
        observed = []

        def sender(device,event):
            observed.append((device['company'],event))
            return 201

        for expected in (1,0):
            with closing(core.connect(target)) as db:
                self.assertEqual(expected,web_push.deliver(db,sender,clock=lambda:self.now))
        self.assertEqual([(self.a,self.pending)],observed)
        with closing(core.connect(target)) as db:
            rows = core.rows(db,'SELECT status,attempts FROM web_push_deliveries ORDER BY event_id')
        self.assertEqual([{'status':'sent','attempts':1},{'status':'failed','attempts':5},
                          {'status':'sent','attempts':3}],rows)

    def test_fresh_subscription_after_sanitized_restore_sends_only_new_events(self):
        target = self.snapshot.with_name('fresh-subscriptions.sqlite3')
        operations.snapshot(self.snapshot,target,restore=True)
        with closing(core.connect(target)) as db:
            token = self.login(db,'a@example.test')
            with core.write(db):
                self.register(db,self.a,self.owner_a,token,self.endpoint_a)
            observed = []

            def sender(device,event):
                observed.append((device['company'],event))
                return 201

            self.assertEqual(0,web_push.deliver(db,sender,clock=lambda:self.now))
            with core.write(db):
                new_event = self.order_event(db)
            self.assertEqual(1,web_push.deliver(db,sender,clock=lambda:self.now))
            self.assertEqual(0,web_push.deliver(db,sender,clock=lambda:self.now))
        self.assertEqual([(self.a,new_event)],observed)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class PushPostgreSQLTests(PushFixture,unittest.TestCase):
    connect = appearance_fixture.AppearancePostgreSQLTests.connect
    role = appearance_fixture.AppearancePostgreSQLTests.role

    def setUp(self):
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_push_'+uuid4().hex
        self.seed_push()

    def initialize(self):
        self.assertEqual(29,pg.initialize_push_history(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,
                                    include_push_history=True,fresh_sessions=True)

    def test_archive_preserves_projected_rows_and_repeated_apply(self):
        self.initialize()
        plan = sales.preflight(self.snapshot,include_push_history=True,fresh_sessions=True)
        for status in ('imported','already_imported'):
            result = self.apply()
            self.assertEqual(status,result['status'])
            self.assertEqual(plan['tables'],result['tables'])
        with closing(self.connect()) as db:
            for table in postgres_push_history.TABLES:
                columns = pg.rows(db,"""SELECT column_name FROM information_schema.columns
                                        WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position""",
                                  self.schema,table.name)
                self.assertEqual(table.columns,tuple(column['column_name'] for column in columns))
            rows = pg.rows(db,'SELECT event_id,status FROM web_push_deliveries ORDER BY event_id')
            self.assertEqual([(self.sent,'sent'),(self.failed,'failed'),(self.pending,'pending')],
                             [(row['event_id'],row['status']) for row in rows])

    def test_destination_change_rolls_back_whole_import(self):
        self.initialize()
        with closing(self.connect()) as db,pg.write(db):
            db.execute("""
                CREATE FUNCTION change_push_status() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN NEW.status := 'failed'; RETURN NEW; END $$;
                CREATE TRIGGER change_push_status BEFORE INSERT ON web_push_deliveries
                FOR EACH ROW EXECUTE FUNCTION change_push_status();
            """)
        with self.assertRaisesRegex(ValueError,'Post-import verification found differences'):
            self.apply()
        with closing(self.connect()) as db,pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.PUSH_HISTORY_TABLES)
            self.assertTrue(all(not entry['rows'] for entry in state['tables'].values()))

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restore_preserves_archive_and_tenants_have_no_push_access(self):
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('push-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        record = json.loads((bundle/'manifest.json').read_text())
        self.assertEqual(29,record['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles = {company:self.role(target) for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,
                         {company:role[0] for company,role in roles.items()})['status'])
        with closing(self.connect(target)) as db:
            self.assertEqual([{'status':'failed'},{'status':'pending'},{'status':'sent'}],
                             pg.rows(db,'SELECT status FROM web_push_deliveries ORDER BY status'))
        for company,(_,login) in roles.items():
            with closing(self.connect(login)) as db:
                for table in postgres_push_history.TABLES:
                    with self.assertRaises(pg.DatabaseError) as denied,tenant.tenant_transaction(db,self.schema,company):
                        db.execute('SELECT * FROM '+table.name)
                    self.assertEqual('42501',denied.exception.sqlstate)

    def test_upgrade_preserves_prior_schema_and_does_not_merge(self):
        pg.initialize_appearance_preferences(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 29'):
            self.apply()
        sales.apply_snapshot(self.before_push,self.dsn,self.schema,include_appearance_preferences=True)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_push)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
