import json
import os
import unittest
from contextlib import closing
from uuid import uuid4

import test_postgres_notification_reads as notification_fixture
from madar import appearance, core, operations, postgres_migration
from madar import postgres_recovery as recovery, postgres_sales_migration as sales
from madar import postgres_storage as pg, postgres_tenant as tenant


class AppearanceFixture(notification_fixture.NotificationFixture):
    def seed_appearance(self):
        self.seed_notifications()
        self.before_appearance = self.snapshot
        self.snapshot = self.snapshot.with_name('appearance.sqlite3')
        self.live_sessions = self.snapshot.with_name('appearance-with-sessions.sqlite3')
        self.accounts = (self.owner_a, self.owner_b, self.accountant, self.master)
        with closing(core.connect(self.live)) as db,core.write(db):
            appearance.update(db,self.owner_a,{**appearance.DEFAULT,'mode':'dark','dark_theme':'graphite'})
            appearance.update(db,self.owner_a,{'mode':'light','light_theme':'cloud','dark_theme':'graphite',
                                               'font_size':'large','revision':1})
            appearance.update(db,self.owner_b,{**appearance.DEFAULT,'mode':'dark','font_size':'large'})
            appearance.update(db,self.master,{**appearance.DEFAULT,'light_theme':'cloud'})
        operations.snapshot(self.live,self.snapshot)
        with closing(core.connect(self.live)) as db:
            self.old_token = self.login(db,'a@example.test')
            self.other_token = self.login(db,'b@example.test')
        operations.snapshot(self.live,self.live_sessions)

    @staticmethod
    def login(db, email):
        return core.login(db,{'email':email,'password':'synthetic-fixture-only'})


class AppearanceSourceTests(AppearanceFixture,unittest.TestCase):
    def setUp(self):
        self.seed_appearance()

    def test_plan_preserves_all_preferences_without_creating_default_rows(self):
        digest = self.digest()
        plan = sales.preflight(self.snapshot,include_appearance_preferences=True)
        self.assertEqual(67,len(plan['tables']))
        self.assertEqual(3,plan['tables']['appearance_preferences']['rows'])
        self.assertEqual(digest,self.digest())
        with self.assertRaisesRegex(ValueError,'populated tables: appearance_preferences'):
            sales.preflight(self.snapshot,include_notification_reads=True)

    def test_fresh_login_is_explicit_and_reports_count_without_copying_credentials(self):
        source = self.live_sessions.read_bytes()
        with self.assertRaisesRegex(ValueError,'populated tables: sessions'):
            sales.preflight(self.live_sessions,include_appearance_preferences=True)
        with self.assertRaisesRegex(ValueError,'requires the appearance preferences scope'):
            sales.preflight(self.before_appearance,include_notification_reads=True,fresh_sessions=True)
        plan = sales.preflight(self.live_sessions,include_appearance_preferences=True,fresh_sessions=True)
        self.assertEqual({'mode':'fresh_login','source_rows_excluded':2},plan['session_policy'])
        self.assertEqual(sales.preflight(self.snapshot,include_appearance_preferences=True)['tables'],plan['tables'])
        self.assertNotIn(core.digest(self.old_token),json.dumps(plan))
        self.assertEqual(source,self.live_sessions.read_bytes())

    def test_populated_push_stays_blocked_with_fresh_sessions(self):
        with closing(core.connect(self.live_sessions)) as db,core.write(db):
            db.execute("""INSERT INTO web_push_subscriptions VALUES (?,?,?,?,?,?,?,?)""",
                       ('test-push',self.a,self.owner_a['id'],core.digest(self.old_token),
                        'https://push.example.test/fixture','test-key','test-auth',0))
        with self.assertRaisesRegex(ValueError,'populated tables: web_push_subscriptions'):
            sales.preflight(self.live_sessions,include_appearance_preferences=True,fresh_sessions=True)

    def test_new_sqlite_runtime_accepts_fresh_login_and_preserves_membership(self):
        target = self.live_sessions.with_name('isolated-restore.sqlite3')
        source = self.live_sessions.read_bytes()
        operations.snapshot(self.live_sessions,target,restore=True)
        with closing(core.connect(target)) as db:
            for token in (self.old_token,self.other_token):
                with self.assertRaises(core.Problem) as denied:
                    core.identity(db,token)
                self.assertEqual(401,denied.exception.status)
            for email,company,other,expected in (('a@example.test',self.a,self.b,self.owner_a),
                                                  ('b@example.test',self.b,self.a,self.owner_b)):
                new_token = self.login(db,email)
                actor = core.identity(db,new_token)
                self.assertEqual(expected['id'],actor['id'])
                self.assertEqual('owner',core.role_for(db,company,actor))
                with self.assertRaises(core.Problem) as denied:
                    core.role_for(db,other,actor)
                self.assertEqual(404,denied.exception.status)
        with closing(core.connect(self.live_sessions)) as db:
            self.assertEqual(self.owner_a['id'],core.identity(db,self.old_token)['id'])
        self.assertEqual(source,self.live_sessions.read_bytes())


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class AppearancePostgreSQLTests(AppearanceFixture,unittest.TestCase):
    connect = notification_fixture.NotificationPostgreSQLTests.connect
    role = notification_fixture.NotificationPostgreSQLTests.role

    def setUp(self):
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_appearance_'+uuid4().hex
        self.seed_appearance()

    def initialize(self):
        self.assertEqual(28,pg.initialize_appearance_preferences(self.dsn,self.schema))

    def apply(self,path=None, *, fresh_sessions=False):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,
                                    include_appearance_preferences=True,fresh_sessions=fresh_sessions)

    def test_fresh_sessions_import_and_repeat_verify_exact_fingerprints(self):
        self.initialize()
        source = self.live_sessions.read_bytes()
        plan = sales.preflight(self.live_sessions,include_appearance_preferences=True,fresh_sessions=True)
        for status in ('imported','already_imported'):
            result = self.apply(self.live_sessions,fresh_sessions=True)
            self.assertEqual(status,result['status'])
            self.assertEqual(plan['session_policy'],result['session_policy'])
            self.assertEqual(plan['tables'],result['tables'])
        self.assertEqual(source,self.live_sessions.read_bytes())
        with closing(self.connect()) as db:
            self.assertIsNone(pg.one(db,"SELECT to_regclass('sessions') AS name")['name'])

    def test_altered_target_preference_rolls_back_all_rows(self):
        self.initialize()
        with closing(self.connect()) as db,pg.write(db):
            db.execute("""
                CREATE FUNCTION alter_display_revision() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN NEW.revision := NEW.revision+1; RETURN NEW; END $$;
                CREATE TRIGGER alter_display_revision BEFORE INSERT ON appearance_preferences
                FOR EACH ROW EXECUTE FUNCTION alter_display_revision();
            """)
        with self.assertRaisesRegex(ValueError,'Post-import verification found differences'):
            self.apply()
        with closing(self.connect()) as db,pg.read(db):
            data = postgres_migration.manifest(db,postgres=True,tables=sales.APPEARANCE_TABLES)
            self.assertTrue(all(not table['rows'] for table in data['tables'].values()))

    def test_upgrade_027_refuses_merge_and_keeps_read_bindings(self):
        pg.initialize_notification_reads(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 28'):
            self.apply()
        sales.apply_snapshot(self.before_appearance,self.dsn,self.schema,include_notification_reads=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_appearance)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([{'company':self.a}],pg.rows(db,'SELECT id AS company FROM companies'))

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_preferences_default_and_owner_only_access(self):
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('appearance-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        record = json.loads((bundle/'manifest.json').read_text())
        self.assertEqual(28,record['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles = {company:self.role(target) for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,
                                                       {company:pair[0] for company,pair in roles.items()})['status'])
        with closing(self.connect(target)) as db,closing(core.connect(self.snapshot)) as source:
            for actor in self.accounts:
                saved = pg.one(db,"""SELECT mode,light_theme,dark_theme,font_size,revision
                                      FROM appearance_preferences WHERE user_id=%s""",actor['id'])
                self.assertEqual(appearance.settings(source,actor),saved or appearance.DEFAULT)
                if actor is self.accountant:
                    self.assertIsNone(saved)
                    self.assertEqual(appearance.DEFAULT,appearance.settings(source,actor))
            self.assertEqual(2,appearance.settings(source,self.owner_a)['revision'])
            self.assertEqual(1,appearance.settings(source,self.owner_b)['revision'])
        for company,(_,login) in roles.items():
            with closing(self.connect(login)) as db:
                with self.assertRaises(pg.DatabaseError) as denied,tenant.tenant_transaction(db,self.schema,company):
                    db.execute('SELECT * FROM appearance_preferences')
                self.assertEqual('42501',denied.exception.sqlstate)
