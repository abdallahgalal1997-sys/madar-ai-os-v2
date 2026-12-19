import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

import test_postgres_finance_reports as finance_fixture
from madar import catalog, commercial, core, postgres_sales_migration as sales, server, storage


class ProductCatalogFixture(finance_fixture.FinanceReportFixture):
    def seed_product_catalog(self):
        self.seed_finance_reports()
        self.before_catalog = self.snapshot
        self.snapshot = self.snapshot.with_name('product-catalog.sqlite3')
        with closing(core.connect(self.live)) as db, core.write(db):
            self.category_a = catalog.create_category(db,self.a,self.owner_a,{'name':'Supplies'})['id']
            self.category_b = catalog.create_category(db,self.b,self.owner_b,{'name':'supplies'})['id']
            for name in ('أصناف','Équipements','équipements'):
                catalog.create_category(db,self.a,self.owner_a,{'name':name})
            self.new_product = core.add_product(db,self.a,self.owner_a,{
                'name':'صنف مُصنف','category':self.category_a,'price':5100,'stock':1,
            })['id']
            self.legacy_product = core.add_product(db,self.a,self.owner_a,{
                'name':'صنف افتراضي','price':4200,'stock':1,
            })['id']
            for revision,price,category in ((0,7100,self.category_a),(1,7200,None)):
                catalog.update_product(db,self.a,self.owner_a,self.product_a,{
                    'active':False,'revision':revision,'price':price,'category':category,
                })
            catalog.update_product(db,self.b,self.owner_b,self.product_b,{
                'active':True,'revision':0,'price':8900,'category':self.category_b,
            })
        self.capture_legacy_snapshot(self.snapshot)


class ProductCatalogSourceTests(ProductCatalogFixture,unittest.TestCase):
    def setUp(self):
        self.seed_product_catalog()

    def test_catalog_preserves_defaults_archive_and_historical_money_and_stock(self):
        digest = self.digest()
        prior = sales.preflight(self.before_catalog,include_finance_reports=True)['companies']
        result = sales.preflight(self.snapshot,include_product_catalog=True)
        self.assertEqual(5,result['tables']['product_categories']['rows'])
        self.assertEqual(3,result['tables']['product_settings']['rows'])
        a,b = (result['companies'][c] for c in (self.a,self.b))
        items = {row['id']:row for row in a['product_catalog']['products']}
        archived = items[self.product_a]
        self.assertEqual((None,0,2,7200,22,5,15,2,2),
                         tuple(archived[k] for k in ('category','active','revision','price','stock',
                                                     'reserved','available','in_transit','damaged')))
        self.assertEqual((None,1,0),tuple(items[self.legacy_product][k]
                                        for k in ('category','active','revision')))
        self.assertEqual((self.category_a,1,1),tuple(items[self.new_product][k]
                                                   for k in ('category','active','revision')))
        self.assertEqual([{'id':self.category_b,'name':'supplies'}],b['product_catalog']['product_categories'])
        for company in (self.a,self.b):
            for key in ('accounts','customers','suppliers','returns','account_ledger_digest'):
                self.assertEqual(prior[company][key],result['companies'][company][key])
        self.assertEqual(prior[self.a]['products'][self.product_a],a['products'][self.product_a])
        self.assertEqual(digest,self.digest())
        with closing(core.connect(self.live)) as db, storage.read(db):
            with self.assertRaisesRegex(core.Problem,'product_archived'):
                core.sale_product(db,self.a,self.product_a)
            self.assertEqual(4200,core.sale_product(db,self.a,self.legacy_product)['price'])
            self.assertTrue(core.permitted_order(db,self.a,self.owner_a,'owner',self.custody_order))

    def test_refuses_old_slice_and_cross_company_category(self):
        with self.assertRaisesRegex(ValueError,'product_categories'):
            sales.preflight(self.snapshot,include_finance_reports=True)
        with closing(core.connect(self.snapshot)) as db:
            db.execute('PRAGMA foreign_keys=OFF')
            with core.write(db):
                db.execute('UPDATE product_settings SET category=? WHERE company=? AND product=?',
                           (self.category_b,self.a,self.new_product))
        with self.assertRaisesRegex(ValueError,'foreign key'):
            sales.preflight(self.snapshot,include_product_catalog=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class ProductCatalogPostgreSQLTests(ProductCatalogFixture,unittest.TestCase):
    connect = finance_fixture.FinanceReportPostgreSQLTests.connect
    role = finance_fixture.FinanceReportPostgreSQLTests.role

    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_product_catalog_'+uuid4().hex
        self.seed_product_catalog()

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_product_catalog=True)

    def test_concurrent_import_preserves_rows_and_catalog_projection(self):
        self.assertEqual(19,self.pg.initialize_product_catalog(self.dsn,self.schema))
        gate = Barrier(2)

        def execute():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(execute) for _ in range(2)]
            results = [future.result(timeout=20) for future in futures]
        self.assertCountEqual(['imported','already_imported'],[result['status'] for result in results])
        expected = sales.preflight(self.snapshot,include_product_catalog=True)
        for result in results:
            self.assertEqual(expected['tables'],result['tables'])
            self.assertEqual(expected['companies'],result['verification']['companies'])

    def test_projection_difference_rolls_back_categories_settings_and_prior_tables(self):
        from madar import postgres_migration
        self.pg.initialize_product_catalog(self.dsn,self.schema)
        with closing(self.connect()) as db, self.pg.write(db):
            db.execute('ALTER VIEW sales_product_catalog RENAME TO original_catalog')
            db.execute('CREATE VIEW sales_product_catalog AS SELECT company,id,name,price,stock,reserved,'
                       'available,in_transit,damaged,category,1 AS active,revision FROM original_catalog')
        with self.assertRaisesRegex(ValueError,'differ from the SQLite dry run'):
            self.apply()
        with closing(self.connect()) as db, self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.PRODUCT_CATALOG_TABLES)
            self.assertTrue(all(row['rows']==0 for row in manifest['tables'].values()))

    def test_upgrade_keeps_existing_bound_role_and_never_merges_newer_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_finance_reports(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 19'):
            self.apply()
        previous = sales.apply_snapshot(self.before_catalog,self.dsn,self.schema,include_finance_reports=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(19,self.pg.initialize_product_catalog(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_catalog,self.dsn,self.schema,include_product_catalog=True)
        self.assertEqual('already_imported',replay['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db, tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM product_categories'))
            self.assertTrue(self.pg.rows(db,'SELECT id FROM sales_product_catalog WHERE active=1 AND revision=0'))
        self.assertEqual(previous['verification']['companies'][self.a]['accounts'],
                         replay['verification']['companies'][self.a]['accounts'])

    def test_rls_and_tenant_link_and_ascii_name_constraints(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_product_catalog(self.dsn,self.schema)
        self.apply()
        for company,foreign in ((self.a,self.b),(self.b,self.a)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                for relation in ('product_categories','product_settings','sales_product_catalog'):
                    self.assertEqual([],self.pg.rows(db,'SELECT company FROM '+relation))
                with tenant.tenant_transaction(db,self.schema,company):
                    for relation in ('product_categories','product_settings','sales_product_catalog'):
                        self.assertEqual([{'company':company}],self.pg.rows(db,'SELECT DISTINCT company FROM '+relation))
                        self.assertEqual([],self.pg.rows(db,'SELECT company FROM '+relation+' WHERE company=%s',foreign))
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_product_catalog'))
                with self.assertRaises(self.pg.DatabaseError) as denied:
                    with tenant.tenant_transaction(db,self.schema,company,writable=True):
                        db.execute('UPDATE product_settings SET active=1')
                self.assertEqual('42501',denied.exception.sqlstate)
        with closing(self.connect()) as db:
            with self.assertRaises(self.pg.DatabaseError) as duplicate, self.pg.write(db):
                db.execute('INSERT INTO product_categories VALUES (%s,%s,%s)',(self.a,'duplicate','sUpPlIeS'))
            self.assertEqual('23505',duplicate.exception.sqlstate)
            with self.assertRaises(self.pg.DatabaseError) as cross_company, self.pg.write(db):
                db.execute('UPDATE product_settings SET category=%s WHERE company=%s AND product=%s',
                           (self.category_b,self.a,self.new_product))
            self.assertEqual('23503',cross_company.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restored_http_matches_two_owners_and_rep_and_fails_on_mismatch(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_product_catalog(self.dsn,self.schema)
        imported = self.apply()
        bundle = self.snapshot.with_name('catalog-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(19,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        principals = {company:self.role(target) for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,
                         {company:pair[0] for company,pair in principals.items()})['status'])
        with closing(self.connect(target)) as db, self.pg.read(db):
            self.assertEqual(imported['verification']['companies'],sales.target_metrics(db,include_product_catalog=True))
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:v[1] for c,v in principals.items()}}))
        with closing(core.connect(self.live)) as db, core.write(db):
            commercial.configure_product(db, self.a, self.owner_a, 'owner', self.product_a, {
                'pack_size': 6, 'wholesale_price': 250, 'retail_price': 450, 'revision': 0,
            })

        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    self.check_workspace(client,target)
            finally:
                http.shutdown()
                thread.join(timeout=5)

    def check_workspace(self,client,target):
        def login(email):
            payload = json.dumps({'email':email,'password':'synthetic-fixture-only'})
            client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
            response = client.getresponse()
            self.assertEqual(200,response.status)
            cookie = response.getheader('Set-Cookie').split(';',1)[0]
            response.read()
            return cookie

        def request(company,cookie):
            client.request('GET',f'/api/v1/companies/{company}',headers={'Cookie':cookie})
            result = client.getresponse()
            return result.status,json.loads(result.read())

        with closing(core.connect(self.live)) as db:
            rep = {'id':self.reps[self.a]}
            for company,user,role,email in (
                    (self.a,self.owner_a,'owner','a@example.test'),
                    (self.b,self.owner_b,'owner','b@example.test'),
                    (self.a,rep,'rep','rep-a@example.test')):
                cookie = login(email)
                status,actual = request(company,cookie)
                self.assertEqual(200,status,actual)
                reference = server.workspace(db,company,user,role)
                for key in ('products','product_categories','orders'):
                    self.assertEqual(reference[key],actual[key])
                other = self.b if company==self.a else self.a
                self.assertEqual(404,request(other,cookie)[0])
                if role=='rep':
                    product = next(p for p in actual['products'] if p['id']==self.product_a)
                    self.assertEqual((8,2,6),(product['stock'],product['reserved'],product['available']))
                    self.assertNotIn('damaged',product)
                    self.assertNotIn('in_transit',product)
        with closing(self.connect(target)) as db, self.pg.write(db):
            db.execute('UPDATE product_settings SET active=1 WHERE company=%s AND product=%s',
                       (self.a,self.product_a))
        status,body = request(self.a,cookie)
        self.assertEqual((503,'postgres_pilot_mismatch'),(status,body['error']))
        with closing(self.connect(target)) as db, self.pg.write(db):
            db.execute('DROP VIEW sales_product_catalog')
        status,body = request(self.a,cookie)
        self.assertEqual((503,'postgres_pilot_unavailable'),(status,body['error']))
