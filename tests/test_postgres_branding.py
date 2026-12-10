import base64
import json
import os
import struct
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4
from zlib import compress, crc32

import test_postgres_product_catalog as catalog_fixture
from madar import branding, core, operations, postgres_sales_migration as sales, print_documents, server


def png(red, green, blue):
    def chunk(kind,data):
        return struct.pack('>I',len(data)) + kind + data + struct.pack('>I',crc32(kind+data))
    return (branding.PNG_SIGNATURE + chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))
            + chunk(b'IDAT',compress(bytes((0,red,green,blue)))) + chunk(b'IEND',b''))


class BrandingFixture(catalog_fixture.ProductCatalogFixture):
    def seed_branding(self):
        self.seed_product_catalog()
        self.before_branding = self.snapshot
        self.snapshot = self.snapshot.with_name('company-branding.sqlite3')
        self.logos = {self.a:png(25,100,100),self.b:png(100,25,100)}
        self.names = {self.a:'مبيعات أ & شركاؤها',self.b:'مبيعات ب'}
        self.footers = {self.a:'تذييل <أ>',self.b:'تذييل ب'}
        with closing(core.connect(self.live)) as db, core.write(db):
            master = core.one(db,"SELECT id,master FROM users WHERE email='master@example.test'")
            for company,accent in ((self.a,'blue'),(self.b,'slate')):
                branding.update(db,company,master,{
                    'display_name':self.names[company],'footer':'تجربة الهوية',
                    'accent':accent,'revision':0,'logo':base64.b64encode(self.logos[company]).decode(),
                })
                branding.update(db,company,master,{
                    'display_name':self.names[company],'footer':self.footers[company],'accent':accent,'revision':1,
                })
        operations.snapshot(self.live,self.snapshot)


class BrandingSourceTests(BrandingFixture,unittest.TestCase):
    def setUp(self):
        self.seed_branding()

    def test_preserves_bytes_identity_revision_and_default_without_rewriting_snapshot(self):
        original = self.digest()
        before = sales.preflight(self.before_branding,include_company_branding=True)['companies']
        plan = sales.preflight(self.snapshot,include_company_branding=True)
        self.assertEqual(2,plan['tables']['company_branding']['rows'])
        for company in (self.a,self.b):
            first = before[company]['company_branding']
            self.assertEqual(0,first['settings']['revision'])
            self.assertEqual(first['settings']['name'],first['settings']['public_name'])
            self.assertIsNone(first['settings']['logo_url'])
            current = plan['companies'][company]['company_branding']
            self.assertEqual(self.names[company],current['settings']['public_name'])
            self.assertEqual(self.footers[company],current['settings']['footer'])
            self.assertEqual(2,current['settings']['revision'])
            self.assertEqual(f'/companies/{company}/logo?v=2',current['settings']['logo_url'])
            self.assertEqual(sha256(self.logos[company]).hexdigest(),current['logo_sha256'])
            for key in ('accounts','customers','products','product_catalog','account_ledger_digest'):
                self.assertEqual(before[company][key],plan['companies'][company][key])
        self.assertEqual(original,self.digest())

    def test_rejects_incompatible_scope_and_invalid_logo_type(self):
        with self.assertRaisesRegex(ValueError,'populated tables: company_branding'):
            sales.preflight(self.snapshot,include_product_catalog=True)
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            db.execute("UPDATE company_branding SET logo_type='image/jpeg' WHERE company=?",(self.a,))
        with self.assertRaisesRegex(ValueError,'format differs'):
            sales.preflight(self.snapshot,include_company_branding=True)

    def test_cleared_logo_keeps_revision_and_falls_back_to_company_name(self):
        with closing(core.connect(self.snapshot)) as db, core.write(db):
            master = core.one(db,"SELECT id,master FROM users WHERE email='master@example.test'")
            branding.update(db,self.a,master,{'display_name':'','footer':'','accent':'teal','revision':2,'logo':None})
        result = sales.preflight(self.snapshot,include_company_branding=True)['companies'][self.a]['company_branding']
        item = result['settings']
        self.assertEqual((3,item['name'],'teal'),(item['revision'],item['public_name'],item['accent']))
        self.assertIsNone(item['logo_url'])
        self.assertIsNone(result['logo_sha256'])


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class BrandingPostgreSQLTests(BrandingFixture,unittest.TestCase):
    connect = catalog_fixture.ProductCatalogPostgreSQLTests.connect
    role = catalog_fixture.ProductCatalogPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_branding_'+uuid4().hex
        self.seed_branding()

    def initialize(self):
        self.assertEqual(20,self.pg.initialize_company_branding(self.dsn,self.schema))

    def apply(self,path=None):
        return sales.apply_snapshot(path or self.snapshot,self.dsn,self.schema,include_company_branding=True)

    def test_concurrent_import_matches_binary_manifest_and_does_not_duplicate(self):
        self.initialize()
        gate = Barrier(2)

        def run():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(run) for _ in range(2)]
            results = [task.result(timeout=20) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[row['status'] for row in results])
        expected = sales.preflight(self.snapshot,include_company_branding=True)
        for row in results:
            self.assertEqual(expected['tables'],row['tables'])
            self.assertEqual(expected['companies'],row['verification']['companies'])

    def test_changed_logo_in_target_rolls_back_all_rows(self):
        from madar import postgres_migration
        self.initialize()
        with closing(self.connect()) as db, self.pg.write(db):
            db.execute("""
                CREATE FUNCTION replace_logo() RETURNS trigger LANGUAGE plpgsql AS $$
                BEGIN NEW.logo := decode('01','hex'); RETURN NEW; END $$;
                CREATE TRIGGER replace_logo BEFORE INSERT ON company_branding
                FOR EACH ROW EXECUTE FUNCTION replace_logo();
            """)
        with self.assertRaisesRegex(ValueError,'Post-import verification found differences'):
            self.apply()
        with closing(self.connect()) as db, self.pg.read(db):
            state = postgres_migration.manifest(db,postgres=True,tables=sales.COMPANY_BRANDING_TABLES)
            self.assertTrue(all(row['rows']==0 for row in state['tables'].values()))

    def test_upgrade_keeps_bound_role_and_rejects_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_product_catalog(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 20'):
            self.apply()
        sales.apply_snapshot(self.before_branding,self.dsn,self.schema,include_product_catalog=True)
        principal,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,principal,self.a)
        self.initialize()
        self.assertEqual('already_imported',self.apply(self.before_branding)['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db, tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT logo FROM company_branding'))

    def test_company_role_only_reads_its_branding_and_cannot_write(self):
        from madar import postgres_tenant as tenant
        self.initialize()
        self.apply()
        for company,other in ((self.a,self.b),(self.b,self.a)):
            principal,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,principal,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT logo FROM company_branding'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'logo':self.logos[company]}],self.pg.rows(db,'SELECT logo FROM company_branding'))
                    self.assertEqual([],self.pg.rows(db,'SELECT logo FROM company_branding WHERE company=%s',other))
                self.assertEqual([],self.pg.rows(db,'SELECT logo FROM company_branding'))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute("UPDATE company_branding SET footer='wrong'")
                self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_http_matches_prints_and_protected_logos_of_two_companies(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.initialize()
        self.apply()
        bundle = self.snapshot.with_name('branding-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(20,json.loads((bundle/'manifest.json').read_text())['schema_version'])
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
        def login(email):
            payload = json.dumps({'email':email,'password':'synthetic-fixture-only'})
            client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
            response = client.getresponse()
            self.assertEqual(200,response.status)
            cookie = response.getheader('Set-Cookie').split(';',1)[0]
            response.read()
            return cookie

        def get(path,cookie=''):
            client.request('GET',path,headers={'Cookie':cookie})
            response = client.getresponse()
            return response.status,response.getheader('Content-Type'),response.read()

        master = login('master@example.test')
        rep = login('rep-a@example.test')
        with closing(core.connect(self.live)) as db:
            for company,other,order,owner,email in (
                    (self.a,self.b,self.custody_order,self.owner_a,'a@example.test'),
                    (self.b,self.a,self.direct_order_b,self.owner_b,'b@example.test')):
                cookie = login(email)
                base = f'/companies/{company}'
                print_path = base+f'/orders/{order}/print'
                identity = branding.settings(db,company)
                html = print_documents.invoice(db,company,owner,'owner',order).encode()
                self.assertEqual((200,'text/html; charset=utf-8',html),get(print_path,cookie))
                self.assertIn(identity['logo_url'].encode(),html)
                customer = self.customer_a if company==self.a else self.customer_b
                returned = self.custody_return if company==self.a else self.main_return_b
                for path,document in (
                        (print_path+'-with-receipts',print_documents.invoice(
                            db,company,owner,'owner',order,with_day_summary=True)),
                        (base+f'/customers/{customer}/print',print_documents.statement(
                            db,company,owner,'owner',customer)),
                        (base+f'/returns/{returned}/print',print_documents.sale_return(
                            db,company,owner,'owner',returned)),
                ):
                    self.assertEqual((200,'text/html; charset=utf-8',document.encode()),get(path,cookie))
                self.assertEqual(identity,json.loads(get('/api/v1'+base,cookie)[2])['branding'])
                self.assertEqual(identity,json.loads(get('/api/v1/master'+base+'/branding',master)[2]))
                self.assertEqual(403,get('/api/v1/master'+base+'/branding',cookie)[0])
                for authorized in (master,cookie):
                    self.assertEqual((200,'image/png',self.logos[company]),get(base+'/logo',authorized))
                self.assertEqual(404,get(f'/companies/{other}/logo',cookie)[0])
                self.assertEqual(401,get(base+'/logo')[0])
            self.assertEqual((200,'image/png',self.logos[self.a]),get(f'/companies/{self.a}/logo',rep))
            self.assertEqual(404,get(f'/companies/{self.b}/logo',rep)[0])

        owner_a = login('a@example.test')
        with closing(self.connect(target)) as db, self.pg.write(db):
            db.execute('UPDATE company_branding SET footer=%s, logo=%s WHERE company=%s',
                       ('Mismatch',self.logos[self.b],self.a))
        for path in (f'/companies/{self.a}/logo',f'/companies/{self.a}/orders/{self.custody_order}/print'):
            status,_,body = get(path,owner_a)
            self.assertEqual((503,'postgres_pilot_mismatch'),(status,json.loads(body)['error']))
        self.assertEqual(404,get(f'/companies/{self.a}/orders/{self.direct_order_b}/print',owner_a)[0])
