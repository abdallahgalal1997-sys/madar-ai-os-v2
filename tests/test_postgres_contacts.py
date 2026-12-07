import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

import test_postgres_teams as teams_fixture
from madar import core, customer_profiles, operations, postgres_sales_migration as sales, server


class ContactsFixture(teams_fixture.SalesTeamsFixture):
    def seed_contacts(self):
        self.seed_teams()
        self.before_contacts = self.snapshot
        self.snapshot = self.snapshot.with_name('customer-contacts.sqlite3')
        self.customers, self.addresses = {}, {}
        with closing(core.connect(self.live)) as db,core.write(db):
            self.other_rep = core.add_member(db,self.a,self.owner_a,{
                'email':'other-rep@example.test','password':'synthetic-fixture-only','role':'rep',
            })['id']
            for company,owner,number in ((self.a,self.owner_a,'1'),(self.b,self.owner_b,'2')):
                rep = self.reps[company]
                own = core.add_customer(db,company,owner,{'name':'عميل اتصال','rep':rep})['id']
                missing = core.add_customer(db,company,owner,{'name':'عميل بلا اتصال','rep':rep})['id']
                cleared = core.add_customer(db,company,owner,{'name':'عميل أزيل اتصاله','rep':rep})['id']
                self.customers[company] = {'own':own,'missing':missing,'cleared':cleared}
                self.addresses[company] = 'عنوان اصطناعي  '+number
                initial = {'phone':'+١ (٢٠٢) ٥٥٥-٠١٠'+number,'address':'رصد تجريبي','revision':0}
                self.assertEqual({'revision':1},customer_profiles.update_contact(db,company,owner,own,initial))
                self.assertEqual({'revision':2},customer_profiles.update_contact(db,company,owner,own,{
                    'phone':initial['phone'],'address':self.addresses[company],'revision':1,
                }))
                customer_profiles.update_contact(db,company,owner,cleared,initial)
                customer_profiles.update_contact(db,company,owner,cleared,{'phone':'','address':'','revision':1})
            self.other_customer = core.add_customer(db,self.a,self.owner_a,{'name':'عميل مندوب آخر','rep':self.other_rep})['id']
            customer_profiles.update_contact(db,self.a,self.owner_a,self.other_customer,{
                'phone':'0012025550133','address':'وسيلة اتصال المندوب الآخر','revision':0,
            })
            self.unassigned = core.add_customer(db,self.a,self.owner_a,{'name':'عميل بدون مندوب'})['id']
            customer_profiles.update_contact(db,self.a,self.owner_a,self.unassigned,{
                'phone':'0012025550144','address':'عنوان عميل غير معيّن','revision':0,
            })
        operations.snapshot(self.live,self.snapshot)


class ContactSourceTests(ContactsFixture,unittest.TestCase):
    def setUp(self):
        self.seed_contacts()

    def test_revision_defaults_and_clear_are_preserved_without_contact_data_in_report(self):
        original = self.digest()
        report = sales.preflight(self.snapshot,include_customer_contacts=True)
        self.assertEqual(6,report['tables']['customer_contacts']['rows'])
        report_text = json.dumps(report,ensure_ascii=False)
        for company,owner,count in ((self.a,self.owner_a,4),(self.b,self.owner_b,2)):
            metrics = report['companies'][company]['customer_contacts']
            self.assertEqual(count,metrics['saved'])
            self.assertEqual(64,len(metrics['sha256']))
            self.assertNotIn(self.addresses[company],report_text)
            self.assertNotIn('+1202555010',report_text)
            with closing(core.connect(self.snapshot)) as db:
                for kind,rev in (('missing',0),('cleared',2)):
                    profile = customer_profiles.workspace(db,company,owner,'owner',self.customers[company][kind])
                    self.assertEqual(('', '',rev),tuple(profile['contact'][key] for key in ('phone','address','revision')))
        self.assertEqual(original,self.digest())

    def test_rejects_older_scope_and_cross_company_customer_relation(self):
        with self.assertRaisesRegex(ValueError,'customer_contacts'):
            sales.preflight(self.snapshot,include_sales_teams=True)
        with closing(core.connect(self.snapshot)) as db:
            db.execute('PRAGMA foreign_keys=OFF')
            with core.write(db):
                db.execute('UPDATE customer_contacts SET customer=? WHERE company=? AND customer=?',
                           (self.customers[self.b]['own'],self.a,self.customers[self.a]['own']))
        with self.assertRaisesRegex(ValueError,'foreign key'):
            sales.preflight(self.snapshot,include_customer_contacts=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class ContactPostgreSQLTests(ContactsFixture,unittest.TestCase):
    connect = teams_fixture.SalesTeamsPostgreSQLTests.connect
    role = teams_fixture.SalesTeamsPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_contacts_'+uuid4().hex
        self.seed_contacts()

    def initialize(self):
        self.assertEqual(23,self.pg.initialize_customer_contacts(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_customer_contacts=True)

    def test_concurrent_import_matches_contact_digests_and_preserves_leading_zero(self):
        self.initialize()
        gate = Barrier(2)

        def run_import():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(run_import) for _ in range(2)]
            results = [task.result(timeout=20) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[r['status'] for r in results])
        expected = sales.preflight(self.snapshot,include_customer_contacts=True)
        for result in results:
            self.assertEqual(expected['tables'],result['tables'])
            self.assertEqual(expected['companies'],result['verification']['companies'])
        with closing(self.connect()) as db,self.pg.read(db):
            self.assertEqual({'phone':'0012025550133','revision':1},self.pg.one(db,
                'SELECT phone,revision FROM customer_contacts WHERE company=%s AND customer=%s',
                self.a,self.other_customer))

    def test_changed_contact_row_rolls_back_without_printing_fields(self):
        from madar import postgres_migration
        self.initialize()
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute("""
                CREATE FUNCTION change_contact() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN NEW.revision := NEW.revision+1; RETURN NEW; END $$;
                CREATE TRIGGER change_contact BEFORE INSERT ON customer_contacts
                FOR EACH ROW EXECUTE FUNCTION change_contact();
            """)
        with self.assertRaisesRegex(ValueError,'Post-import verification found differences') as rejected:
            self.apply()
        self.assertNotIn(self.addresses[self.a],str(rejected.exception))
        with closing(self.connect()) as db,self.pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.CONTACT_TABLES)
            self.assertTrue(all(row['rows']==0 for row in state['tables'].values()))

    def test_upgrade_keeps_bound_role_and_rejects_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_sales_teams(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 23'):
            self.apply()
        sales.apply_snapshot(self.before_contacts,self.dsn,self.schema,include_sales_teams=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_contacts)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT customer FROM customer_contacts'))

    def test_database_read_requires_company_and_customer_and_clears_reused_context(self):
        from madar import postgres_tenant as tenant
        self.initialize()
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            own = self.customers[company]['own']
            principal,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,principal,company)
            with closing(self.connect(login)) as db:
                db.execute("SELECT pg_catalog.set_config('madar.contact_customer',%s,false)",(own,))
                self.assertEqual([],self.pg.rows(db,'SELECT company FROM customer_contacts'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([],self.pg.rows(db,'SELECT customer FROM customer_contacts'))
                    db.execute("SELECT pg_catalog.set_config('madar.contact_customer',%s,true)",(own,))
                    self.assertEqual([{'customer':own}],self.pg.rows(db,'SELECT customer FROM customer_contacts'))
                    db.execute("SELECT pg_catalog.set_config('madar.contact_customer',%s,true)",
                               (self.customers[other]['own'],))
                    self.assertEqual([],self.pg.rows(db,'SELECT customer FROM customer_contacts'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([],self.pg.rows(db,'SELECT customer FROM customer_contacts'))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute("UPDATE customer_contacts SET phone=''")
                self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_customer_profile_preserves_authorization_and_legacy_empty_rows(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('contacts-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(23,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        principals = {c:self.role(target) for c in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,{c:p[0] for c,p in principals.items()})['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:p[1] for c,p in principals.items()}}))
        restored = self.snapshot.with_name('contacts-restored.sqlite3')
        operations.snapshot(self.snapshot,restored,restore=True)
        with server.make_server(restored,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_http(client,target,restored)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_http(self,client,target,restored):
        def get(company,customer,cookie=''):
            client.request('GET',f'/api/v1/companies/{company}/customers/{customer}/profile',
                           headers={'Cookie':cookie})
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

        with closing(core.connect(restored)) as db:
            roles = ((self.a,'owner','a@example.test'),(self.b,'owner','b@example.test'),
                     (self.a,'accountant','team-accountant@example.test'),
                     (self.a,'rep','rep-a@example.test'),(self.b,'rep','rep-b@example.test'))
            for company,role,email in roles:
                user = core.one(db,'SELECT id FROM users WHERE email=?',email)
                cookie = login(email)
                for customer in self.customers[company].values():
                    expected = customer_profiles.workspace(db,company,user,role,customer)
                    self.assertEqual((200,expected),get(company,customer,cookie))
                other = self.b if company==self.a else self.a
                self.assertEqual(404,get(other,self.customers[other]['own'],cookie)[0])
            rep = login('rep-a@example.test')
            other_rep = login('other-rep@example.test')
            own = self.customers[self.a]['own']
            self.assertEqual(401,get(self.a,own)[0])
            self.assertEqual(404,get(self.a,self.other_customer,rep)[0])
            self.assertEqual(404,get(self.a,self.unassigned,rep)[0])
            self.assertEqual(404,get(self.a,own,other_rep)[0])
            self.assertEqual(200,get(self.a,self.other_customer,other_rep)[0])
            self.assertEqual(200,get(self.a,self.unassigned,login('a@example.test'))[0])
        with closing(self.connect(target)) as db,self.pg.write(db):
            db.execute('UPDATE customers SET rep=%s WHERE company=%s AND id=%s',
                       (self.other_rep,self.a,own))
        self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),get(self.a,own,rep))
        with closing(self.connect(target)) as db,self.pg.write(db):
            db.execute('UPDATE customers SET rep=%s WHERE company=%s AND id=%s',(self.reps[self.a],self.a,own))
            db.execute("UPDATE customer_contacts SET address='Synthetic mismatch' WHERE company=%s AND customer=%s",
                       (self.a,own))
        self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),get(self.a,own,rep))
