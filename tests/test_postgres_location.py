import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from time import time
from uuid import uuid4

import test_postgres_followups as followup_fixture
from madar import core, customer_profiles, fieldwork, operations, postgres_sales_migration as sales, server, visit_location


class LocationFixture(followup_fixture.FollowupFixture):
    def seed_location(self):
        self.seed_followups()
        self.before_location = self.snapshot
        self.snapshot = self.snapshot.with_name('visit-location.sqlite3')
        self.anchors, self.nearby, self.coordinates = {}, {}, {}
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,lat,lon in ((self.a,30.1234567890123,31.9876543210987),
                                    (self.b,-33.5432198765432,151.234567890123)):
                rep = {'id':self.reps[company]}
                customer = self.customers[company]['own']
                self.coordinates[company] = (lat,lon)
                visit_location.set_policy(db,company,self.master,{'required':True})
                self.anchors[company] = fieldwork.record_visit(db,company,rep,{
                    'customer':customer,'location':self.location(company),
                })['id']
                self.nearby[company] = fieldwork.record_visit(db,company,rep,{
                    'customer':customer,'location':self.location(company,0.00035,accuracy=13.125),
                })['id']
            visit_location.set_policy(db,self.b,self.master,{'required':False})
            fieldwork.record_visit(db,self.b,{'id':self.reps[self.b]},{'customer':self.customers[self.b]['own']})
        operations.snapshot(self.live,self.snapshot)

    def location(self,company,adjustment=0,*,accuracy=14.75):
        lat,lon = self.coordinates[company]
        return {'latitude':lat+adjustment,'longitude':lon,'accuracy':accuracy,'captured_at':time()*1000}


class LocationSourceTests(LocationFixture,unittest.TestCase):
    def setUp(self):
        self.seed_location()

    def test_location_counts_and_policies_without_coordinates_in_dry_run(self):
        digest = self.digest()
        report = sales.preflight(self.snapshot,include_visit_location=True)
        self.assertEqual(2,report['tables']['customer_visit_sites']['rows'])
        self.assertEqual(4,report['tables']['visit_location_checks']['rows'])
        self.assertEqual(2,report['tables']['visit_location_policies']['rows'])
        for company,required in ((self.a,1),(self.b,0)):
            self.assertEqual({'required':required,'sites':1,'checks':2},report['companies'][company]['visit_location'])
            for coordinate in self.coordinates[company]:
                self.assertNotIn(str(coordinate),json.dumps(report))
        self.assertEqual(digest,self.digest())

    def test_refuses_old_scope_and_non_anchor_visit(self):
        with self.assertRaisesRegex(ValueError,'customer_visit_sites'):
            sales.preflight(self.snapshot,include_followups=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE customer_visit_sites SET first_visit=? WHERE company=?',(self.nearby[self.a],self.a))
        with self.assertRaisesRegex(ValueError,'own verified visit at zero distance'):
            sales.preflight(self.snapshot,include_visit_location=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class LocationPostgreSQLTests(LocationFixture,unittest.TestCase):
    connect = followup_fixture.FollowupPostgreSQLTests.connect
    role = followup_fixture.FollowupPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_location_'+uuid4().hex
        self.seed_location()

    def initialize(self):
        self.assertEqual(25,self.pg.initialize_visit_location(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_visit_location=True)

    def test_concurrent_import_preserves_numeric_precision_and_historical_coordinates(self):
        self.initialize()
        gate = Barrier(2)

        def run_import():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(run_import) for _ in range(2)]
            results = [task.result(timeout=20) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[r['status'] for r in results])
        expected = sales.preflight(self.snapshot,include_visit_location=True)
        for result in results:
            self.assertEqual(expected['tables'],result['tables'])
            self.assertEqual(expected['companies'],result['verification']['companies'])
        with closing(self.connect()) as db,self.pg.read(db),closing(core.connect(self.snapshot)) as source:
            for company in (self.a,self.b):
                row = self.pg.one(db,'SELECT latitude,longitude,first_visit FROM customer_visit_sites WHERE company=%s',company)
                self.assertEqual((*self.coordinates[company],self.anchors[company]),
                                 (row['latitude'],row['longitude'],row['first_visit']))
                check = self.pg.one(db,'SELECT distance,accuracy FROM visit_location_checks WHERE company=%s AND visit=%s',
                                    company,self.nearby[company])
                expected_check = core.one(source,'SELECT distance,accuracy FROM visit_location_checks WHERE company=? AND visit=?',
                                          company,self.nearby[company])
                self.assertEqual(dict(expected_check),check)

    def test_changed_location_row_rolls_back_full_import(self):
        from madar import postgres_migration
        self.initialize()
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute("""
                CREATE FUNCTION change_accuracy() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN NEW.accuracy := NEW.accuracy+1; RETURN NEW; END $$;
                CREATE TRIGGER change_accuracy BEFORE INSERT ON visit_location_checks
                FOR EACH ROW EXECUTE FUNCTION change_accuracy();
            """)
        with self.assertRaisesRegex(ValueError,'Post-import verification found differences'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.LOCATION_TABLES)
            self.assertTrue(all(row['rows']==0 for row in state['tables'].values()))

    def test_upgrade_keeps_bound_role_and_rejects_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_followups(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 25'):
            self.apply()
        sales.apply_snapshot(self.before_location,self.dsn,self.schema,include_followups=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_location)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT distance FROM visit_location_checks'))

    def test_tenant_can_read_distance_but_not_coordinates_or_accuracy(self):
        from madar import postgres_tenant as tenant
        self.initialize()
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            principal,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,principal,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT distance FROM visit_location_checks'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'company':company}],self.pg.rows(db,'SELECT DISTINCT company FROM visit_location_checks'))
                    self.assertEqual([],self.pg.rows(db,'SELECT distance FROM visit_location_checks WHERE company=%s',other))
                    self.assertEqual([],self.pg.rows(db,'SELECT required FROM visit_location_policies WHERE company=%s',other))
                for statement in ('SELECT latitude FROM customer_visit_sites','SELECT accuracy FROM visit_location_checks',
                                  'UPDATE visit_location_policies SET required=0'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_fieldwork_and_profile_match_and_location_gate_keeps_old_anchor(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('location-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(25,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        principals = {c:self.role(target) for c in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,{c:p[0] for c,p in principals.items()})['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:p[1] for c,p in principals.items()}}))
        restored = self.snapshot.with_name('location-restored.sqlite3')
        operations.snapshot(self.snapshot,restored,restore=True)
        with server.make_server(restored,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_http(client,restored,target)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_http(self,client,restored,target):
        def request(method,company,path,cookie='',data=None):
            payload = json.dumps(data) if data is not None else None
            client.request(method,f'/api/v1/companies/{company}/{path}',payload,
                           {'Cookie':cookie,'Content-Type':'application/json','Idempotency-Key':str(uuid4())})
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

        cookie_a = login('rep-a@example.test')
        cookie_b = login('rep-b@example.test')
        customer_a = self.customers[self.a]['own']
        with closing(core.connect(restored)) as db:
            roles = ((self.a,'owner','a@example.test'),(self.b,'owner','b@example.test'),
                     (self.a,'accountant','team-accountant@example.test'),
                     (self.a,'rep','rep-a@example.test'),(self.b,'rep','rep-b@example.test'))
            for company,role,email in roles:
                user = core.one(db,'SELECT id FROM users WHERE email=?',email)
                cookie = login(email)
                customer = self.customers[company]['own']
                week = 'week='+self.day.isoformat()
                expected = fieldwork.workspace(db,company,user,role,week)
                self.assertEqual((200,expected),request('GET',company,'fieldwork?'+week,cookie))
                self.assertEqual(company==self.a,expected['location_required'])
                profile = customer_profiles.workspace(db,company,user,role,customer)
                self.assertEqual((200,profile),request('GET',company,f'customers/{customer}/profile',cookie))
                for visit in profile['visits']:
                    self.assertNotIn('latitude',visit)
                    self.assertNotIn('longitude',visit)
                    self.assertNotIn('accuracy',visit)
                other = self.b if company==self.a else self.a
                self.assertEqual(404,request('GET',other,'fieldwork',cookie)[0])
            self.assertEqual(404,request('GET',self.a,f'customers/{self.other_customer}/profile',cookie_a)[0])

        with closing(self.connect(target)) as db,self.pg.write(db):
            db.execute('UPDATE visit_location_checks SET distance=90 WHERE company=%s AND visit=%s',
                       (self.a,self.nearby[self.a]))
        for path in ('fieldwork?week='+self.day.isoformat(),f'customers/{customer_a}/profile'):
            self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),request('GET',self.a,path,cookie_a))

        intent = {'customer':customer_a}
        self.assertEqual((400,{'error':'visit_location_required'}),request('POST',self.a,'visits',cookie_a,intent))
        far = {**intent,'location':self.location(self.a,0.002)}
        self.assertEqual((409,{'error':'visit_outside_radius'}),request('POST',self.a,'visits',cookie_a,far))
        near = {**intent,'location':self.location(self.a,0.0005)}
        status,saved = request('POST',self.a,'visits',cookie_a,near)
        self.assertEqual(200,status,saved)
        self.assertEqual(200,request('POST',self.b,'visits',cookie_b,{'customer':self.customers[self.b]['own']})[0])
        with closing(core.connect(restored)) as db:
            site = core.one(db,'SELECT first_visit FROM customer_visit_sites WHERE company=? AND customer=?',self.a,customer_a)
            self.assertEqual(self.anchors[self.a],site['first_visit'])
            self.assertEqual(3,core.one(db,'SELECT COUNT(*) AS total FROM visit_location_checks WHERE company=?',self.a)['total'])
            observed = core.one(db,'SELECT distance FROM visit_location_checks WHERE company=? AND visit=?',self.a,saved['id'])
            self.assertLess(observed['distance'],visit_location.RADIUS_METERS)
