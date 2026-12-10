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

import test_postgres_location as location_fixture
from madar import catalog, core, customer_profiles, fieldwork, operations, postgres_sales_migration as sales, quotations, server


class QuotationFixture(location_fixture.LocationFixture):
    def seed_quotations(self):
        self.seed_location()
        self.before_quotes = self.snapshot
        self.snapshot = self.snapshot.with_name('quotations.sqlite3')
        self.quote_day = fieldwork.today()
        self.quotes, self.orders, self.quote_products = {}, {}, {}
        with closing(core.connect(self.live)) as db,core.write(db):
            for company,owner in ((self.a,self.owner_a),(self.b,self.owner_b)):
                user = {'id':self.reps[company]}
                product = core.add_product(db,company,owner,{'name':'صنف عرض السعر','price':4100,'stock':20})['id']
                self.quote_products[company] = product
                data = {'customer':self.customers[company]['own'],'product':product,'qty':2}
                past = self.quote_day-timedelta(days=1)
                with patch('madar.fieldwork.today',return_value=past):
                    expired = quotations.create(db,company,user,'rep',{**data,'valid_until':past.isoformat()})['id']
                ready = quotations.create(db,company,user,'rep',{**data,'qty':3})['id']
                original = quotations.create(db,company,user,'rep',data)['id']
                voided = quotations.create(db,company,owner,'owner',data)['id']
                quotations.advance(db,company,owner,'owner',voided,'void',{})
                catalog.update_product(db,company,owner,product,
                                       {'price':9900,'category':None,'active':True,'revision':0})
                result = quotations.advance(db,company,user,'rep',original,'convert',{})
                self.orders[company] = result['order_id']
                if company==self.b:
                    core.advance_order(db,company,owner,'owner',self.orders[company],'cancel')
                self.quotes[company] = {'issued':ready,'void':voided,'converted':original,'expired':expired}
        operations.snapshot(self.live,self.snapshot)


class QuotationSourceTests(QuotationFixture,unittest.TestCase):
    def setUp(self):
        self.seed_quotations()

    def test_statuses_and_original_prices_match_independently_of_the_clock(self):
        digest = self.digest()
        result = sales.preflight(self.snapshot,include_quotations=True)
        self.assertEqual(8,result['tables']['quotations']['rows'])
        for company,owner in ((self.a,self.owner_a),(self.b,self.owner_b)):
            with closing(core.connect(self.snapshot)) as db:
                rows = quotations.workspace(db,company,owner,'owner')
                self.assertEqual(self.quotes[company],{row['status']:row['id'] for row in rows})
                order = core.permitted_order(db,company,owner,'owner',self.orders[company])
                self.assertEqual(8200,order['total'])
                if company==self.b:
                    self.assertEqual('cancelled',order['stage'])
            metric = result['companies'][company]['quotations']
            self.assertEqual((4,1),(metric['rows'],metric['converted']))
        with patch('madar.fieldwork.today',return_value=self.quote_day+timedelta(days=10)):
            self.assertEqual(result,sales.preflight(self.snapshot,include_quotations=True))
        self.assertEqual(digest,self.digest())

    def test_old_scope_and_mismatched_quotation_order_fail_before_writing(self):
        with self.assertRaisesRegex(ValueError,'quotations'):
            sales.preflight(self.snapshot,include_visit_location=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE quotations SET unit_price=unit_price+1 WHERE company=? AND id=?',
                       (self.a,self.quotes[self.a]['converted']))
        with self.assertRaisesRegex(ValueError,'differs from its linked order'):
            sales.preflight(self.snapshot,include_quotations=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class QuotationPostgreSQLTests(QuotationFixture,unittest.TestCase):
    connect = location_fixture.LocationPostgreSQLTests.connect
    role = location_fixture.LocationPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_quotes_'+uuid4().hex
        self.seed_quotations()

    def initialize(self):
        self.assertEqual(26,self.pg.initialize_quotations(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_quotations=True)

    def test_concurrent_import_and_unique_conversion_reference(self):
        self.initialize()
        barrier = Barrier(2)

        def run():
            barrier.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run) for _ in range(2)]
            results = [future.result(timeout=25) for future in futures]
        self.assertCountEqual(['imported','already_imported'],[result['status'] for result in results])
        plan = sales.preflight(self.snapshot,include_quotations=True)
        for result in results:
            self.assertEqual(plan['tables'],result['tables'])
            self.assertEqual(plan['companies'],result['verification']['companies'])
        with closing(self.connect()) as db:
            with self.assertRaises(self.pg.DatabaseError) as duplicate,self.pg.write(db):
                db.execute("""
                    INSERT INTO quotations
                    SELECT company,'duplicate',number+100,customer,product,actor,qty,unit_price,
                           issued_date,valid_until,status,order_id
                    FROM quotations WHERE company=%s AND order_id=%s
                """,(self.a,self.orders[self.a]))
            self.assertEqual('23505',duplicate.exception.sqlstate)

    def test_altered_target_price_rolls_back_every_table(self):
        from madar import postgres_migration
        self.initialize()
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute("""
                CREATE FUNCTION change_quote_price() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN NEW.unit_price := NEW.unit_price+1; RETURN NEW; END $$;
                CREATE TRIGGER change_quote_price BEFORE INSERT ON quotations
                FOR EACH ROW EXECUTE FUNCTION change_quote_price();
            """)
        with self.assertRaisesRegex(ValueError,'Post-import verification found differences'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.QUOTATION_TABLES)
            self.assertTrue(all(not table['rows'] for table in state['tables'].values()))

    def test_upgrade_keeps_role_and_rejects_merge(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_visit_location(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 26'):
            self.apply()
        sales.apply_snapshot(self.before_quotes,self.dsn,self.schema,include_visit_location=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_quotes)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM quotations'))

    def test_tenant_scope_and_order_relationship(self):
        from madar import postgres_tenant as tenant
        self.initialize()
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM quotations'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'company':company}],self.pg.rows(db,'SELECT DISTINCT company FROM quotations'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM quotations WHERE company=%s',other))
                for statement in ('SELECT actor FROM quotations',"UPDATE quotations SET status='void'"):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)
        with closing(self.connect()) as db:
            with self.assertRaises(self.pg.DatabaseError) as invalid,self.pg.write(db):
                db.execute('UPDATE quotations SET order_id=%s WHERE company=%s AND order_id=%s',
                           (self.orders[self.b],self.a,self.orders[self.a]))
            self.assertEqual('23503',invalid.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_workspace_profile_print_and_single_conversion(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('quotes-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(26,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        roles = {c:self.role(target) for c in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,{c:p[0] for c,p in roles.items()})['status'])
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:p[1] for c,p in roles.items()}}))
        restored = self.snapshot.with_name('quotes-restored.sqlite3')
        operations.snapshot(self.snapshot,restored,restore=True)
        with patch('madar.fieldwork.today',return_value=self.quote_day),server.make_server(restored,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_http(client,restored,target)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_http(self,client,restored,target):
        def get(path,cookie=''):
            client.request('GET',path,headers={'Cookie':cookie})
            response = client.getresponse()
            return response.status,response.read()

        def login(email):
            client.request('POST','/api/v1/login',json.dumps({'email':email,'password':'synthetic-fixture-only'}),
                           {'Content-Type':'application/json'})
            response = client.getresponse()
            self.assertEqual(200,response.status)
            cookie = response.getheader('Set-Cookie').split(';',1)[0]
            response.read()
            return cookie

        with closing(core.connect(restored)) as db:
            for company,role,email in ((self.a,'owner','a@example.test'),(self.b,'owner','b@example.test'),
                                       (self.a,'accountant','team-accountant@example.test'),
                                       (self.a,'rep','rep-a@example.test'),(self.b,'rep','rep-b@example.test')):
                user = core.one(db,'SELECT id FROM users WHERE email=?',email)
                cookie = login(email)
                base = f'/api/v1/companies/{company}'
                code,data = get(base,cookie)
                self.assertEqual(200,code,data)
                self.assertEqual(quotations.workspace(db,company,user,role),json.loads(data)['quotations'])
                customer = self.customers[company]['own']
                reference = customer_profiles.workspace(db,company,user,role,customer)
                code,data = get(base+f'/customers/{customer}/profile',cookie)
                self.assertEqual((200,reference['quotations']),(code,json.loads(data)['quotations']))
                for quote in self.quotes[company].values():
                    printed = quotations.document(db,company,user,role,quote).encode()
                    self.assertEqual((200,printed),get(f'/companies/{company}/quotations/{quote}/print',cookie))
                other = self.b if company==self.a else self.a
                foreign = self.quotes[other]['issued']
                self.assertEqual(404,get(f'/companies/{other}/quotations/{foreign}/print',cookie)[0])

        quote = self.quotes[self.a]['issued']
        url = f'/companies/{self.a}/quotations/{quote}/print'
        rep = login('rep-a@example.test')
        self.assertEqual(404,get(url,login('other-rep@example.test'))[0])
        self.assertEqual(401,get(url)[0])
        with closing(self.connect(target)) as db,self.pg.write(db):
            db.execute('UPDATE quotations SET unit_price=unit_price+1 WHERE company=%s AND id=%s',(self.a,quote))
        status,body = get(url,rep)
        self.assertEqual((503,{'error':'postgres_pilot_mismatch'}),(status,json.loads(body)))

        def convert(quote_id,key):
            route = f'/api/v1/companies/{self.a}/quotations/{quote_id}/convert'
            client.request('POST',route,'{}',{'Cookie':rep,'Content-Type':'application/json','Idempotency-Key':key})
            reply = client.getresponse()
            return reply.status,json.loads(reply.read())

        self.assertEqual((409,{'error':'quotation_expired'}),convert(self.quotes[self.a]['expired'],str(uuid4())))
        key = str(uuid4())
        result = convert(quote,key)
        self.assertEqual(200,result[0],result)
        self.assertEqual(result,convert(quote,key))
        self.assertEqual((409,{'error':'quotation_closed'}),convert(quote,str(uuid4())))
        with closing(core.connect(restored)) as db:
            rows = core.rows(db,'SELECT id,qty,total FROM orders WHERE company=? AND product=? ORDER BY rowid',
                             self.a,self.quote_products[self.a])
            self.assertEqual([{'id':self.orders[self.a],'qty':2,'total':8200},
                              {'id':result[1]['order_id'],'qty':3,'total':12300}],rows)
