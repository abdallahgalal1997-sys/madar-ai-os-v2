import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from http.client import HTTPConnection
from threading import Barrier, Thread
from unittest.mock import patch
from uuid import uuid4

import test_postgres_contacts as contacts_fixture
from madar import core, fieldwork, followups, operations, postgres_sales_migration as sales, server, today


class FollowupFixture(contacts_fixture.ContactsFixture):
    def seed_followups(self):
        self.seed_contacts()
        self.before_followups = self.snapshot
        self.snapshot = self.snapshot.with_name('customer-followups.sqlite3')
        self.day = fieldwork.today()
        previous = self.day-timedelta(days=7)
        self.missed, self.closed, self.visited, self.manual, self.deferred, self.actual = {}, {}, {}, {}, {}, {}
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,owner in ((self.a,self.owner_a),(self.b,self.owner_b)):
                rep = {'id':self.reps[company]}
                own,missing,cleared = (self.customers[company][kind] for kind in ('own','missing','cleared'))
                with patch('madar.fieldwork.today',return_value=previous):
                    past = self.plan(db,company,owner,rep,(own,missing,cleared),previous)
                    self.missed[company],self.closed[company],self.visited[company] = past
                    # A visit logged without a plan item still satisfies the same customer/date/rep.
                    fieldwork.record_visit(db,company,rep,{'customer':cleared,'notes':'زيارة غير مرتبطة بالخطة'})
                with patch('madar.fieldwork.today',return_value=self.day):
                    current, _ = self.plan(db,company,owner,rep,(own,missing),self.day)
                    self.actual[company] = fieldwork.record_visit(db,company,rep,{'plan_item':current})['id']
                    task = {'customer':own,'date':self.day.isoformat(),'reason':'collection','note':'متابعة تجريبية'}
                    self.manual[company] = followups.create(db,company,rep,'rep',task)['id']
                    future = followups.create(db,company,rep,'rep',task)['id']
                    defer = (self.day+timedelta(days=2)).isoformat()
                    followups.update(db,company,rep,'rep',future,'reschedule',{'date':defer})
                    self.deferred[company] = future
                    done = followups.create(db,company,rep,'rep',task)['id']
                    followups.update(db,company,owner,'owner',done,'complete',{'outcome':'تم التواصل'})
                    followups.set_policy(db,company,self.master,{'enabled':True})
                    followups.complete_missed(db,company,rep,'rep',self.closed[company],{'outcome':'أغلقت الزيارة الفائتة'})
                    if company==self.b:
                        followups.set_policy(db,company,self.master,{'enabled':False})
            self.hidden = followups.create(db,self.a,self.owner_a,'owner',{
                'customer':self.other_customer,'date':self.day.isoformat(),'reason':'general','note':'متابعة لمندوب مختلف',
            })['id']
        operations.snapshot(self.live,self.snapshot)

    def plan(self,db,company,owner,rep,customers,day):
        added = [fieldwork.add_item(db,company,rep,{'customer':customer,'date':day.isoformat()})
                 for customer in customers]
        plan = added[0]['plan']
        fieldwork.transition(db,company,rep,plan,'submit',{})
        fieldwork.transition(db,company,owner,plan,'approve',{})
        return [item['id'] for item in added]


class FollowupSourceTests(FollowupFixture,unittest.TestCase):
    def setUp(self):
        self.seed_followups()

    def test_policies_and_candidate_fingerprints_are_stable_across_days(self):
        original = self.digest()
        report = sales.preflight(self.snapshot,include_followups=True)
        self.assertEqual(9,report['tables']['customer_followups']['rows'])
        self.assertEqual(4,report['tables']['weekly_plans']['rows'])
        self.assertEqual(10,report['tables']['plan_items']['rows'])
        self.assertEqual(4,report['tables']['visits']['rows'])
        for company,enabled in ((self.a,True),(self.b,False)):
            metrics = report['companies'][company]['followups']
            self.assertEqual(enabled,metrics['automatic'])
            self.assertEqual(2,metrics['candidates'])  # One past and one due today, independent of the clock.
            self.assertEqual(2,metrics['stored']['completed'])
        with patch('madar.fieldwork.today',return_value=self.day+timedelta(days=30)):
            later = sales.preflight(self.snapshot,include_followups=True)
        self.assertEqual(report,later)
        self.assertEqual(original,self.digest())

    def test_rejects_older_scope_and_visit_link_to_wrong_customer(self):
        with self.assertRaisesRegex(ValueError,'customer_followups'):
            sales.preflight(self.snapshot,include_customer_contacts=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE visits SET customer=? WHERE company=? AND id=?',
                       (self.customers[self.a]['missing'],self.a,self.actual[self.a]))
        with self.assertRaisesRegex(ValueError,'does not match its customer'):
            sales.preflight(self.snapshot,include_followups=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class FollowupPostgreSQLTests(FollowupFixture,unittest.TestCase):
    connect = contacts_fixture.ContactPostgreSQLTests.connect
    role = contacts_fixture.ContactPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_followups_'+uuid4().hex
        self.seed_followups()

    def initialize(self):
        self.assertEqual(24,self.pg.initialize_followups(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_followups=True)

    def test_concurrent_import_preserves_history_and_missed_completion_uniqueness(self):
        self.initialize()
        gate = Barrier(2)

        def run_import():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(run_import) for _ in range(2)]
            results = [task.result(timeout=20) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[r['status'] for r in results])
        expected = sales.preflight(self.snapshot,include_followups=True)
        for result in results:
            self.assertEqual(expected['tables'],result['tables'])
            self.assertEqual(expected['companies'],result['verification']['companies'])
        with closing(self.connect()) as db:
            with self.assertRaises(self.pg.DatabaseError) as duplicate,self.pg.write(db):
                db.execute("""
                    INSERT INTO customer_followups
                    SELECT company,'duplicate',customer,actor,due_date,reason,note,source,plan_item,
                           created,completed_at,completed_by,outcome
                      FROM customer_followups WHERE company=%s AND plan_item=%s
                """,(self.a,self.closed[self.a]))
            self.assertEqual('23505',duplicate.exception.sqlstate)

    def test_candidate_projection_difference_rolls_back_full_import(self):
        from madar import postgres_migration
        self.initialize()
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_missed_followup_candidates RENAME TO original_candidates')
            db.execute("""CREATE VIEW sales_missed_followup_candidates AS
                          SELECT company,id,customer,due_date+1 AS due_date FROM original_candidates""")
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.FOLLOWUP_TABLES)
            self.assertTrue(all(row['rows']==0 for row in state['tables'].values()))

    def test_upgrade_keeps_bound_role_and_rejects_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_customer_contacts(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 24'):
            self.apply()
        sales.apply_snapshot(self.before_followups,self.dsn,self.schema,include_customer_contacts=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_followups)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM customer_followups'))
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_missed_followup_candidates'))

    def test_fieldwork_reads_and_missed_candidates_are_company_scoped(self):
        from madar import postgres_tenant as tenant
        self.initialize()
        self.apply()
        relations = ('weekly_plans','plan_items','visits','followup_policies','customer_followups',
                     'sales_missed_followup_candidates')
        for company,other in ((self.a,self.b),(self.b,self.a)):
            principal,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,principal,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM customer_followups'))
                with tenant.tenant_transaction(db,self.schema,company):
                    for relation in relations:
                        self.assertEqual([{'company':company}],self.pg.rows(db,'SELECT DISTINCT company FROM '+relation))
                        self.assertEqual([],self.pg.rows(db,'SELECT company FROM '+relation+' WHERE company=%s',other))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute("UPDATE customer_followups SET note='wrong'")
                self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_followups_today_and_idempotent_completion(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('followup-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(24,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        principals = {c:self.role(target) for c in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,{c:p[0] for c,p in principals.items()})['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:p[1] for c,p in principals.items()}}))
        restored = self.snapshot.with_name('followups-restored.sqlite3')
        operations.snapshot(self.snapshot,restored,restore=True)
        with patch('madar.fieldwork.today',return_value=self.day):
            self.check_http(restored,config,target)

    def check_http(self,restored,config,target):
        with server.make_server(restored,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_routes(client,restored,target)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_routes(self,client,restored,target):
        def get(company,path,cookie=''):
            client.request('GET',f'/api/v1/companies/{company}/{path}',headers={'Cookie':cookie})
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
                closed = followups.workspace(db,company,user,role,'status=completed')
                self.assertEqual((200,closed),get(company,'followups?status=completed',cookie))
                opened = followups.workspace(db,company,user,role,'')
                self.assertEqual((200,opened),get(company,'followups',cookie))
                self.assertEqual((200,opened),get(company,'followups',cookie))
                ids = {item['id'] for item in opened['items']}
                self.assertEqual(company==self.a,self.missed[company] in ids)
                self.assertNotIn(self.closed[company],ids)
                self.assertNotIn(self.visited[company],ids)
                other = self.b if company==self.a else self.a
                self.assertEqual(404,get(other,'followups',cookie)[0])
                if role=='rep':
                    self.assertNotIn(self.hidden,ids)
                    actual = today.workspace(db,company,user)
                    self.assertEqual((200,actual),get(company,'today',cookie))
                    self.assertEqual((2,1,1),(actual['planned_count'],actual['completed_planned'],actual['visits']))
                    self.assertEqual(2 if company==self.a else 1,actual['followups_due'])
                else:
                    self.assertEqual(403,get(company,'today',cookie)[0])

        rep = login('rep-a@example.test')
        missed = self.missed[self.a]
        def complete(key):
            route = f'/api/v1/companies/{self.a}/missed-visit-followups/{missed}/complete'
            client.request('POST',route,json.dumps({'outcome':'تم التواصل مرة واحدة'}),
                           {'Cookie':rep,'Content-Type':'application/json','Idempotency-Key':key})
            response = client.getresponse()
            return response.status,json.loads(response.read())

        key = str(uuid4())
        result = complete(key)
        self.assertEqual(200,result[0])
        self.assertEqual(result,complete(key))
        self.assertEqual(404,complete(str(uuid4()))[0])
        self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),get(self.a,'followups',rep))
        with closing(core.connect(restored)) as db:
            self.assertEqual([{'id':result[1]['id']}],core.rows(db,
                'SELECT id FROM customer_followups WHERE company=? AND plan_item=?',self.a,missed))
            self.assertNotIn(missed,{row['id'] for row in followups.workspace(
                db,self.a,{'id':self.reps[self.a]},'rep','')['items']})
        with closing(self.connect(target)) as db,self.pg.read(db):
            self.assertIsNone(self.pg.one(db,'SELECT id FROM customer_followups WHERE company=%s AND plan_item=%s',
                                          self.a,missed))
