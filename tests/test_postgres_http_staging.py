"""Exercise the existing MADAR HTTP server against a migrated PostgreSQL schema."""
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from threading import Thread
from time import monotonic, sleep
from unittest.mock import patch
from uuid import uuid4

from madar import core, current_snapshot, master_access
from madar.server import make_server
import test_v102_checkpoint14 as cutover
from test_workflows import PASSWORD


class PostgresHTTPGuardTests(unittest.TestCase):
    def test_exposure_and_runtime_are_rejected_before_database_initialization(self):
        cases = [
            ('production', {}),
            ('development', {}),
            ('test', {'bind':'0.0.0.0'}),
            ('test', {'public_origin':'https://example.invalid'}),
            ('test', {'postgres_read_config':'unused'}),
            ('test', {'blanca_pilot':object()}),
            ('production', {'postgres_staging_account_read_config':'unused'}),
            ('development', {'postgres_staging_auth_config':'unused'}),
            ('production', {'postgres_staging_workspace_read_config':'unused'}),
            ('production', {'postgres_staging_platform_read_config':'unused'}),
        ]
        for environment, options in cases:
            with self.subTest(environment=environment, options=options), patch.dict(
                    os.environ, {'MADAR_ENV':environment, 'MADAR_DATABASE_ENGINE':'sqlite'}), patch(
                    'madar.server.core.initialize') as sqlite_initialize:
                with self.assertRaises(ValueError):
                    make_server('never-created.sqlite3', 0,
                                postgres_staging_schema='madar_pilot_c14_'+uuid4().hex, **options)
                sqlite_initialize.assert_not_called()
        with patch.dict(os.environ, {'MADAR_ENV':'test', 'MADAR_DATABASE_ENGINE':'postgresql'}), patch(
                'madar.server.core.initialize') as sqlite_initialize:
            with self.assertRaisesRegex(ValueError, 'fallback forbidden'):
                make_server('never-created.sqlite3', 0)
            sqlite_initialize.assert_not_called()


class InvoiceDayProjectionTests(unittest.TestCase):
    def test_complete_cairo_day_and_unknown_date(self):
        from datetime import datetime, timezone
        from madar.postgres_sales_documents import posted_day_summary
        from madar import paper

        def entry(kind,debit,credit,stamp):
            return {'kind':kind,'debit':debit,'credit':credit,
                    'posted_at':datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)}
        # Cairo midnight is 22:00 UTC in December.
        prior=entry('opening_balance',500,0,'2026-12-28T21:59:00')
        sale=entry('invoice',3000,0,'2026-12-28T22:00:00')
        receipt=entry('receipt',0,800,'2026-12-29T10:00:00')
        independent=entry('receipt',0,1200,'2026-12-29T11:00:00')
        returned=entry('sale_return',0,200,'2026-12-29T12:00:00')
        other=entry('customer_refund',100,0,'2026-12-29T13:00:00')
        future=entry('invoice',400,0,'2026-12-29T22:00:00')
        account={'entries':[prior,sale,receipt,independent,returned,other,future],'balance':1800}
        facts=dict(posted_day_summary(account,[sale]))
        self.assertEqual(paper.balance(500),facts['الرصيد بداية اليوم'])
        self.assertEqual(paper.money(3000),facts['فواتير اليوم'])
        self.assertEqual(paper.money(2000),facts['تحصيلات اليوم المسجلة'])
        self.assertEqual(paper.money(200),facts['مرتجعات اليوم'])
        self.assertEqual(paper.balance(100),facts['صافي حركات أخرى'])
        self.assertEqual(paper.balance(1400),facts['الرصيد حتى آخر حركة في اليوم'])
        for changed in ({**account,'balance':1801},
                        {**account,'entries':[dict(prior,posted_at=None),*account['entries'][1:]]}):
            self.assertEqual({'غير متاح'},set(dict(posted_day_summary(changed,[sale])).values()))
        self.assertEqual({'غير متاح'},set(dict(posted_day_summary(account,[sale,future])).values()))


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresHTTPTests(cutover.Fixture, unittest.TestCase):
    def setUp(self, *, custody=False, keep_snapshot=False, procurement_staff=False, procurement_history=False):
        from psycopg import sql
        from madar import postgres_storage as pg
        from tools.run_staging_acceptance import preflight

        preflight()
        self.pg = pg
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_c14_'+uuid4().hex

        def drop_schema():
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(self.schema)))
        self.addCleanup(drop_schema)
        self.seed()
        fixture = self.fixture
        self.company_b = fixture.approval
        self.company_a = fixture.direct
        self.rep_id = fixture.rep_id
        rep_records = fixture.records(fixture.approval,fixture.owner_b,self.rep_id)
        other_records = fixture.records(fixture.approval,fixture.owner_b)
        self.rep_customer = rep_records['customer']
        self.rep_product = rep_records['product']
        self.office_customer = other_records['customer']
        for record in (rep_records,other_records):
            fixture.request(fixture.approval+'/quotations',fixture.owner_b,
                            {'customer':record['customer'],'product':record['product'],'qty':1},uuid4())
        for company, owner, customer, address in (
                (self.company_a, fixture.owner_a, self.customer, 'Synthetic office account'),
                (self.company_b, fixture.owner_b, self.rep_customer, 'Synthetic assigned account'),
                (self.company_b, fixture.owner_b, self.office_customer, 'Synthetic unassigned account')):
            fixture.request(company+'/customers/'+customer+'/profile', owner,
                            {'phone':'+201234567890', 'address':address, 'revision':0}, uuid4())
        self.receipt_path = self.company_a+'/customers/'+self.customer+'/receipts'
        self.legacy_receipt_key = uuid4()
        self.legacy_receipt = fixture.request(self.receipt_path, fixture.owner_a,
                                              {'amount':100},self.legacy_receipt_key)[0]
        workflow = '/master'+fixture.approval+'/workflow'
        draft = fixture.request(workflow+'/draft', fixture.master,
                                {'approval':True,'fulfillment':True,'expected_version':1})[0]
        fixture.request(workflow+'/publish', fixture.master, {'draft_id':draft['draft']['id']})
        if procurement_staff:
            self.accountant_id=fixture.member(self.company_b,fixture.owner_b,'procurement-accountant','accountant')
        if custody:
            self.other_rep = fixture.member(self.company_b,fixture.owner_b,'custody-other','rep')
            transfer = fixture.request(self.company_b+'/stock-transfers',fixture.owner_b,{
                'product':self.rep_product,'rep':self.rep_id,'direction':'issue','qty':6,
            },uuid4())[0]['id']
            transfer_path = self.company_b+'/stock-transfers/'+transfer
            fixture.request(transfer_path+'/approve',fixture.owner_b,{},uuid4())
            fixture.request(transfer_path+'/receive',fixture.rep,{'qty':6},uuid4())
            self.custody_sale = fixture.request(self.company_b+'/sales-documents/orders',fixture.rep,{
                'customer':self.rep_customer,'stock_source':self.rep_id,
                'lines':[{'product':self.rep_product,'qty':4,'expected_unit_price':4750}],
            },uuid4())[0]
            order_path = self.company_b+'/orders/'+self.custody_sale['lines'][0]['id']
            for action in ('approve','ready','ship','deliver'):
                fixture.request(order_path+'/'+action,fixture.owner_b,{},uuid4())
        if procurement_history:
            route=self.company_b
            actor=fixture.owner_b
            self.legacy_supplier=fixture.request(route+'/suppliers',actor,{'name':'Historical supplier'},uuid4())[0]['id']
            order=fixture.request(route+'/purchase-orders',actor,{'supplier':self.legacy_supplier,'product':self.rep_product,'qty':6},uuid4())[0]['id']
            receipt=fixture.request(route+'/purchase-orders/'+order+'/receive',actor,{'qty':4,'unit_cost':1000},uuid4())[0]['id']
            endpoint=route+'/supplier-receipts/'+receipt
            fixture.request(endpoint+'/unbilled-returns',actor,{'qty':1,'reason':'Historical return'},uuid4())
            fixture.request(endpoint+'/invoice',actor,{'amount':3000,'invoice_ref':'Historical invoice'},uuid4())
            fixture.request(route+'/customers/'+self.rep_customer+'/receipts',actor,{'amount':5000},uuid4())
            fixture.request(route+'/suppliers/'+self.legacy_supplier+'/payments',actor,{'amount':1000},uuid4())
            fixture.request(endpoint+'/returns',actor,{'qty':1,'amount':1000,'credit_ref':'Historical credit'},uuid4())
        self.sqlite_cookie = fixture.owner_a
        self.transfer_path = Path(fixture.temp.name)/'staff-flow.sqlite3'
        cutover.operations.snapshot(fixture.database,self.transfer_path)
        self.assertEqual(35,pg.initialize_affiliate(self.dsn,self.schema))
        self.assertEqual('imported',current_snapshot.rehearse(
            self.transfer_path,self.dsn,self.schema,synthetic=True)['status'])
        if keep_snapshot:
            import shutil
            retained = tempfile.TemporaryDirectory()
            self.addCleanup(retained.cleanup)
            path = Path(retained.name)/'snapshot.sqlite3'
            shutil.copyfile(self.transfer_path,path)
            self.transfer_path = path
        fixture.doCleanups()

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.database = Path(tmp.name)/'must-not-exist.sqlite3'
        self.sqlite_open = self.enterContext(patch('madar.server.core.connect', side_effect=AssertionError('SQLite open')))
        self.sqlite_init = self.enterContext(patch('madar.server.core.initialize', side_effect=AssertionError('SQLite init')))
        self.sqlite_worker = self.enterContext(patch('madar.server.dispatch_overdue.run'))
        self.start()
        self.addCleanup(self.stop)

    def start(self, account_read_config=None, auth_config=None, receipt_write_config=None,
              sales_write_config=None, blanca_pilot=None, *, workspace_read_config=None, platform_read_config=None, overdue_worker_config=None):
        self.server = make_server(self.database, 0, postgres_staging_schema=self.schema,
                                  postgres_staging_account_read_config=account_read_config,
                                  postgres_staging_auth_config=auth_config,
                                  postgres_staging_receipt_write_config=receipt_write_config,
                                  postgres_staging_sales_write_config=sales_write_config,blanca_pilot=blanca_pilot,
                                  postgres_staging_workspace_read_config=workspace_read_config,
                                  postgres_staging_platform_read_config=platform_read_config,
                                  postgres_staging_overdue_worker_config=overdue_worker_config)
        self.thread = Thread(target=self.server.serve_forever)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.assertFalse(self.thread.is_alive())
        self.assertFalse(self.database.exists())
        self.sqlite_init.assert_not_called()
        self.sqlite_open.assert_not_called()
        self.sqlite_worker.assert_not_called()

    def request(self, path, session='', *, data=None, key=None, status=200, api=True, device=None):
        headers = {'Cookie':session}
        if device is not None:headers['X-Madar-Device']=device
        if data is not None:
            headers['Content-Type'] = 'application/json'
        if key:
            headers['Idempotency-Key'] = str(key)
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)) as connection:
            connection.request('GET' if data is None else 'POST', ('/api/v1' if api else '')+path,
                               json.dumps(data) if data is not None else None, headers)
            response = connection.getresponse()
            body = response.read().decode()
            result = json.loads(body) if response.headers.get_content_type() == 'application/json' else body
            self.assertEqual('no-store', response.getheader('Cache-Control'))
        self.assertIn(response.status,status if isinstance(status,tuple) else (status,),result)
        return result,response.getheader('Set-Cookie','').split(';',1)[0]

    def login(self, name):
        return self.request('/login',data={'email':name+'@example.test','password':PASSWORD})[1]

    def test_migrated_authentication_reads_and_tenant_scope(self):
        self.assertEqual({'status':'ready'},self.request('/readyz',api=False)[0])
        self.request('/me',self.sqlite_cookie,status=401)
        self.request('/login',data={'email':'direct@example.test','password':'incorrect'},status=401)
        owner = self.login('direct')
        user,_ = self.request('/me',owner)
        self.assertEqual(self.company,user['companies'][0]['id'])
        customers,_ = self.request(self.company_a+'/customers',owner)
        self.assertEqual([self.customer],[c['id'] for c in customers])
        quotes,_ = self.request(self.company_a+'/quotations',owner)
        quote, = quotes
        self.assertEqual(22700,quote['total'])
        self.assertEqual('converted',quote['status'])
        rep = self.login('rep')
        self.request(self.company_a+'/quotations/'+quote['id'],rep,status=404)
        self.request(self.company_a+'/customers',rep,status=404)
        self.request(self.company_b+'/customers/'+self.office_customer,rep,status=404)
        self.assertEqual([self.rep_customer],
                         [r['id'] for r in self.request(self.company_b+'/customers',rep)[0]])
        self.assertEqual([self.rep_customer],
                         [r['customer'] for r in self.request(self.company_b+'/quotations',rep)[0]])
        self.request(self.company_a+'/customers/'+self.customer+'/statement?from=invalid',owner,status=400)
        # Catalog is now an implemented staging route. Verify actual tenant data and denial instead of the old unsupported-route expectation.
        catalog=self.request(self.company_a+'/products',owner)[0]
        self.assertEqual([self.product],[x['id'] for x in catalog['products']])
        self.assertEqual(4750,catalog['products'][0]['price'])
        self.request(self.company_a+'/products',rep,status=404)
        self.request(self.company_b+'/products',owner,status=404)
        self.request('/logout',owner,data={})
        self.request('/me',owner,status=401)

    def test_bootstrap_respects_membership_representative_scope_and_profile(self):
        owner = self.login('direct')
        self.request(self.company_a, status=401)
        self.request(self.company_b, owner, status=404)
        workspace, _ = self.request(self.company_a, owner)
        self.assertEqual('postgres_staging', workspace['mode'])
        self.assertEqual('wholesale', workspace['customers'][0]['price_tier'])
        self.assertEqual(4000, workspace['products'][0]['wholesale_price'])
        self.assertEqual(22700, workspace['order_documents'][0]['total'])
        self.assertEqual([], workspace['order_documents'][0]['actions'])

        rep = self.login('rep')
        payload = {'customer':self.rep_customer, 'lines':[{'product':self.rep_product,'qty':1,
                                                         'expected_unit_price':4750}]}
        self.request(self.company_b+'/sales-documents/orders', rep, data=payload, key=uuid4())
        workspace, _ = self.request(self.company_b, rep)
        self.assertEqual([self.rep_customer], [row['id'] for row in workspace['customers']])
        self.assertEqual([], workspace['stock_custody']['positions'])
        order, = workspace['order_documents']
        self.assertEqual(self.rep_customer, order['customer'])
        self.assertEqual([], order['actions'])
        workspace, _ = self.request(self.company_b, self.login('accountant'))
        self.assertEqual(['approve'], workspace['order_documents'][0]['actions'])
        config = master_access.defaults()
        config['profiles']['read-only'] = {'name':'Read only','base':'rep','write':[], 'read':['customers']}
        config['assignments'][self.rep_id] = 'read-only'
        company = self.company_b.split('/')[-1]
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("""INSERT INTO access_releases(company,version,config,actor)
                          SELECT company,1,%s,user_id FROM members WHERE company=%s AND role='owner'""",
                       (json.dumps(config),company))
        # Restricted workspace is now implemented, not the unrestricted workspace.
        restricted, _ = self.request(self.company_b, rep)
        self.assertEqual({'restricted','role','branding','access_config'},set(restricted))
        self.assertTrue(restricted['restricted'])
        self.assertEqual(['customers'],restricted['access_config']['read'])
        rows=self.request(self.company_b+'/restricted-view/customers',rep)[0]['items']
        self.assertEqual(1,len(rows));self.assertEqual({'name','phone','address'},set(rows[0]))
        for endpoint in ('/customers','/products','/restricted-view/orders','/live-summary'):
            error,_=self.request(self.company_b+endpoint,rep,status=403)
            self.assertEqual('profile_read_denied',error['error'])
        self.request(self.company_b+'/sales-documents/orders',rep,data=payload,key=uuid4(),status=403)
        self.request('/blanca', owner, status=404, api=False)

    def test_account_and_statement_print_enforce_tenant_and_rep_scope(self):
        owner = self.login('direct')
        rep = self.login('rep')
        own = self.company_b+'/customers/'+self.rep_customer
        unassigned = self.company_b+'/customers/'+self.office_customer
        other_company = self.company_a+'/customers/'+self.customer
        same_customer_id_wrong_company = self.company_b+'/customers/'+self.customer
        for path in (unassigned, other_company, same_customer_id_wrong_company):
            self.request(path+'/account',rep,status=404)
            self.request(path+'/print',rep,status=404,api=False)
        self.request(own+'/account',status=401)
        self.request(own+'/print',status=401,api=False)
        account,_ = self.request(own+'/account',rep)
        self.assertEqual('Synthetic assigned account',account['contact']['address'])
        self.assertEqual([],account['orders'])
        scoped,_ = self.request(own+'/print',rep,api=False)
        self.assertIn('كشف حساب عميل',scoped)
        self.assertNotIn('Synthetic unassigned account',scoped)

        account,_ = self.request(other_company+'/account',owner)
        self.assertEqual('Synthetic office account',account['contact']['address'])
        self.assertEqual([22700],[line['total'] for line in account['orders']])
        self.assertEqual(20900,account['account']['balance'])
        self.assertEqual(account['account'],self.request(other_company+'/statement',owner)[0])
        html,_ = self.request(other_company+'/print',owner,api=False)
        self.assertIn('209.00 ج.م.',html)
        self.assertIn('رصيد العميل الحالي',html)
        self.request(other_company+'/print?from=invalid',owner,status=400,api=False)
        self.request(other_company+'/account?from=2026-12-11',owner,status=400)

    def test_company_bound_database_reader_serves_account_and_never_falls_back(self):
        from psycopg import errors, sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_account_reader, postgres_tenant

        role = 'madar_ci_account_reader_'+uuid4().hex
        password = uuid4().hex
        principal = sql.Identifier(role)

        def drop_reader():
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute(sql.SQL('DROP OWNED BY {}').format(principal))
                db.execute(sql.SQL('DROP ROLE IF EXISTS {}').format(principal))

        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(principal,sql.Literal(password)))
        self.addCleanup(drop_reader)
        postgres_account_reader.bind(self.dsn,self.schema,role,self.company)
        reader_dsn = make_conninfo(self.dsn,user=role,password=password)
        company_b = self.company_b.rsplit('/',1)[-1]
        with closing(self.pg.connect(reader_dsn,self.schema)) as db:
            with postgres_tenant.tenant_transaction(db,self.schema,self.company):
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM customers WHERE company=%s',company_b))
                self.assertEqual([],self.pg.rows(db,'SELECT ref FROM sales_account_entries WHERE company=%s',company_b))
                self.assertIsNone(self.pg.one(db,'SELECT phone FROM customer_contacts WHERE company=%s AND customer=%s',
                                              self.company,self.customer))
            with self.assertRaises(errors.InsufficientPrivilege),self.pg.write(db):
                db.execute("UPDATE customers SET name='unauthorized' WHERE id=%s",(self.customer,))
            with self.assertRaises(errors.InsufficientPrivilege),self.pg.read(db):
                db.execute("SELECT password FROM users")
        config = self.database.parent/'account-readers.json'
        config.touch(mode=0o600)
        record = {'user':role,'password':password}
        config.write_text(json.dumps({company_b:record}))
        with self.assertRaisesRegex(ValueError,'Invalid or unavailable'):
            postgres_account_reader.AccountReader(self.dsn,self.schema,config)
        config.write_text(json.dumps({self.company:record}))

        self.stop()
        self.start(config)
        owner, other_owner = self.login('direct'), self.login('approval')
        path = self.company_a+'/customers/'+self.customer
        account,_ = self.request(path+'/account',owner)
        self.assertEqual('Synthetic office account',account['contact']['address'])
        self.assertEqual(20900,self.request(path+'/statement',owner)[0]['balance'])
        self.assertIn('209.00 ج.م.',self.request(path+'/print',owner,api=False)[0])
        self.request(self.company_b+'/customers/'+self.rep_customer+'/account',other_owner,status=503)

        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('REVOKE SELECT ({}) ON {} FROM {}').format(
                sql.SQL(', ').join(map(sql.Identifier,postgres_account_reader.PROJECTIONS['customer_contacts'])),
                sql.Identifier(self.schema,'customer_contacts'),principal))
        self.request(path+'/account',owner,status=503)

    def test_workspace_read_projection_preserves_staff_scope_and_rejects_privilege_drift(self):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_tenant

        owner = self.login('approval')
        documents = self.company_b+'/sales-documents/orders'
        for customer in (self.rep_customer,self.office_customer):
            self.request(documents,owner,data={'customer':customer,'lines':[
                {'product':self.rep_product,'qty':1,'expected_unit_price':4750}]},key=uuid4())
        rep = self.login('rep')
        baseline = self.request(self.company_b,rep)[0]
        self.assertEqual([self.rep_customer],[doc['customer'] for doc in baseline['order_documents']])
        config, readers = self.workspace_readers()
        company_b = self.company_b.rsplit('/',1)[-1]
        self.stop()
        self.start(workspace_read_config=config)
        actual = self.request(self.company_b,rep)[0]
        for field in ('customers','order_documents'):
            self.assertEqual(baseline[field],actual[field])
        self.assertEqual(2,len(self.request(self.company_b,owner)[0]['order_documents']))
        self.assertEqual(1,len(self.request(self.company_b+'/live-summary',rep)[0]['orders']))
        self.assertEqual(actual['customers'],self.request(self.company_b+'/customers',rep)[0])
        self.request(self.company_b+'/customers/'+self.office_customer+'/account',rep,status=404)
        self.request(self.company_b+'/customers/'+self.customer+'/account',owner,status=404)
        self.request(self.company_a+'/customers/'+self.customer+'/account',rep,status=404)
        self.request(self.company_b+'/customers/'+self.rep_customer+'/print',rep,api=False)
        direct = self.login('direct')
        self.assertEqual(20900,self.request(self.company_a+'/customers/'+self.customer+'/statement',direct)[0]['balance'])
        with closing(self.pg.connect(make_conninfo(self.dsn,**readers[company_b]),self.schema)) as db:
            with postgres_tenant.tenant_transaction(db,self.schema,company_b):
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_documents WHERE company=%s',self.company))
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('REVOKE SELECT (number) ON sales_documents FROM {}').format(
                sql.Identifier(readers[company_b]['user'])))
        self.request(self.company_b,owner,status=503)
        self.request(self.company_b+'/live-summary',rep,status=503)
        self.request(self.company_b+'/customers/'+self.rep_customer+'/statement',owner,status=503)
        self.request(self.company_a,direct)

    def test_platform_reader_preserves_master_projections_and_fails_closed(self):
        from psycopg import errors, sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_platform_reader

        master, owner, rep = (self.login(account) for account in ('master','approval','rep'))
        master_token = master.split('=',1)[1]
        company_b = self.company_b.rsplit('/',1)[-1]
        pending = self.request('/master/companies',master,data={
            'name':'Synthetic pending tenant','email':'platform-pending@example.test',
            'password':PASSWORD,'approval':False})[0]['id']
        automation_path = '/master'+self.company_b+'/event-automation'
        self.request(automation_path+'/rules',master,data={'event':'receipt.posted','assigned_only':True,
                     'due_days':0,'reason':'collection','note':'Synthetic platform reader rule'})
        self.request(self.company_b+'/customers/'+self.rep_customer+'/receipts',owner,
                     data={'amount':100},key=uuid4())
        self.assertEqual(1,self.request(automation_path+'/run',master,data={'confirm':True})[0]['created'])
        paths = ['/master/companies','/master/automation-companies']
        paths.extend('/master'+self.company_b+'/'+kind for kind in
                     ('workflow','workspace','branding','access','location-policy','event-automation'))
        baseline = {path:self.request(path,master)[0] for path in paths}
        self.assertEqual('PENDING_WRITER',next(row['activation_state'] for row in baseline[paths[0]]
                                              if row['id']==pending))
        self.assertEqual(1,len(baseline[automation_path]['runs']))
        credentials = self.provision_company_writer(
            lambda dsn,schema,login,_: postgres_platform_reader.bind(dsn,schema,login),self.company)
        config = self.database.parent/'platform-read.json'
        config.touch(mode=0o600)
        config.write_text(json.dumps(credentials))
        self.stop()
        self.start(platform_read_config=config)
        with patch('madar.postgres_http.StagingRuntime.connect',side_effect=AssertionError('privileged platform read')):
            for path,expected in baseline.items():
                self.assertEqual(expected,self.request(path,master)[0])
                self.request(path,owner,status=403)
                self.request(path,rep,status=403)
            self.request('/master/companies/'+str(uuid4())+'/workspace',master,status=404)
        runtime_dsn = make_conninfo(self.dsn,**credentials)
        with closing(self.pg.connect(runtime_dsn,self.schema)) as db:
            with self.pg.read(db):
                db.execute("SELECT set_config('madar.platform_company',%s,true)",(company_b,))
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM companies'))
                self.assertEqual([],self.pg.rows(db,'SELECT * FROM platform_reader_members(%s)',company_b))
            with self.pg.read(db):
                db.execute("SELECT set_config('madar.platform_company',%s,true), "
                           "set_config('madar.platform_session',%s,true)",(company_b,core.digest(master_token)))
                self.assertEqual([{'id':company_b}],self.pg.rows(db,'SELECT id FROM companies'))
                self.assertEqual([],self.pg.rows(db,'SELECT * FROM platform_reader_members(%s)',self.company))
            with self.assertRaises(errors.InsufficientPrivilege), self.pg.read(db):
                db.execute('SELECT password FROM users')
            with self.assertRaises(errors.InsufficientPrivilege), self.pg.write(db):
                db.execute("UPDATE companies SET name='unauthorized'")
        self.request('/logout',master,data={})
        self.request('/master/companies',master,status=401)
        with self.assertRaises(core.Problem) as revoked:
            with postgres_platform_reader.PlatformReader(self.dsn,self.schema,config).transaction(master_token,company_b):
                self.fail('The reader accepted a revoked master session.')
        self.assertEqual(403,revoked.exception.status)
        fresh_master = self.login('master')
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('REVOKE SELECT (name) ON companies FROM {}').format(sql.Identifier(credentials['user'])))
        self.request('/master/companies',fresh_master,status=503)
        self.request(self.company_b,rep)

    def workspace_readers(self):
        from functools import partial
        from madar import postgres_account_reader

        bind = partial(postgres_account_reader.bind, workspace=True)
        company_b = self.company_b.rsplit('/',1)[-1]
        readers = {company:self.provision_company_writer(bind,company) for company in (self.company,company_b)}
        config = self.database.parent/'workspace-readers.json'
        config.touch(mode=0o600)
        config.write_text(json.dumps(readers))
        return config, readers

    def test_dedicated_authentication_role_serializes_revocation_and_denies_business_access(self):
        from psycopg import errors, sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_auth

        role = 'madar_ci_auth_'+uuid4().hex
        password = uuid4().hex
        principal = sql.Identifier(role)

        def drop_role():
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute(sql.SQL('DROP OWNED BY {}').format(principal))
                db.execute(sql.SQL('DROP ROLE IF EXISTS {}').format(principal))

        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(principal,sql.Literal(password)))
        self.addCleanup(drop_role)
        postgres_auth.bind(self.dsn,self.schema,role)
        reader_dsn = make_conninfo(self.dsn,user=role,password=password)
        with closing(self.pg.connect(reader_dsn,self.schema)) as db:
            for statement in (
                    'SELECT id FROM customers',
                    "UPDATE users SET password='unauthorized'",
                    'UPDATE sessions SET expires=expires+1',
                    'DELETE FROM journal'):
                with self.assertRaises(errors.InsufficientPrivilege),self.pg.write(db):
                    db.execute(statement)

        config = self.database.parent/'auth.json'
        config.touch(mode=0o600)
        config.write_text(json.dumps({'user':role,'password':password}))
        self.stop()
        self.start(auth_config=config)
        self.request('/login',data={'email':'direct@example.test','password':'invalid'},status=401)
        owner = self.login('direct')
        self.assertEqual('direct@example.test', self.request('/me',owner)[0]['email'])
        path = self.company_a+'/customers/'+self.customer+'/receipts'
        key = uuid4()
        body = {'amount':1100}
        issued = self.request(path,owner,data=body,key=key)[0]
        self.assertEqual(issued,self.request(path,owner,data=body,key=key)[0])

        def observe_waiter():
            with closing(self.pg.connect(self.dsn,self.schema)) as db:
                deadline = monotonic()+5
                while monotonic()<deadline:
                    if self.pg.one(db,"SELECT COUNT(*) AS n FROM pg_locks WHERE locktype='advisory' AND NOT granted")['n']:
                        return
                    sleep(0.02)
            self.fail('Expected an HTTP request to wait for the session lock.')

        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.server.postgres_runtime.auth.command_actor(owner.split('=',1)[1]):
                logout = pool.submit(self.request,'/logout',owner,data={})
                observe_waiter()
                self.assertFalse(logout.done())
            self.assertEqual({'ok':True},logout.result(timeout=5)[0])
        self.request('/me',owner,status=401)
        self.request(path,owner,data=body,key=key,status=401)

        owner = self.login('direct')
        with ThreadPoolExecutor(max_workers=1) as pool:
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                self.pg.delete_session(db,core.digest(owner.split('=',1)[1]))
                replay = pool.submit(self.request,path,owner,data=body,key=key,status=401)
                observe_waiter()
                self.assertFalse(replay.done())
            self.assertEqual({'error':'login_required'},replay.result(timeout=5)[0])

        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('REVOKE SELECT (password) ON {} FROM {}').format(
                       sql.Identifier(self.schema,'users'),principal))
        self.request('/readyz',status=503,api=False)
        self.request('/login',data={'email':'direct@example.test','password':PASSWORD},status=503)

    def test_company_bound_receipt_writer_posts_once_and_enforces_database_scope(self):
        from psycopg import errors, sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_receipt_writer, postgres_tenant

        company_b = self.company_b.rsplit('/',1)[-1]
        config = self.database.parent/'receipt-writers.json'
        config.touch(mode=0o600)
        writers = {}

        def drop_login(login):
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute(sql.SQL('DROP OWNED BY {} CASCADE').format(login))
                db.execute(sql.SQL('DROP ROLE {}').format(login))

        for company in (self.company, company_b):
            name = 'madar_stage_receipts_'+uuid4().hex
            login = sql.Identifier(name)
            password = uuid4().hex
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(login,sql.Literal(password)))
            self.addCleanup(drop_login,login)
            postgres_receipt_writer.bind(self.dsn,self.schema,name,company)
            writers[company] = {'user':name,'password':password}
        config.write_text(json.dumps(writers))
        self.stop()
        self.start(receipt_write_config=config)
        owner,rep = self.login('direct'), self.login('rep')
        path_a = self.company_a+'/customers/'+self.customer+'/receipts'
        path_b = self.company_b+'/customers/'+self.rep_customer+'/receipts'
        self.assertEqual(self.legacy_receipt,self.request(path_a,owner,data={'amount':100},
                                                        key=self.legacy_receipt_key)[0])
        key=uuid4()
        with ThreadPoolExecutor(max_workers=3) as pool:
            a = pool.submit(self.request,path_a,owner,data={'amount':1100},key=key)
            b = pool.submit(self.request,path_b,rep,data={'amount':1600},key=uuid4())
            replay = pool.submit(self.request,path_a,owner,data={'amount':1100},key=key)
            receipt_a, receipt_b = a.result()[0],b.result()[0]
            self.assertEqual(receipt_a,replay.result()[0])
        self.assertEqual(19800,receipt_a['balance'])
        self.assertEqual(-1600,receipt_b['balance'])
        self.request(path_a,owner,data={'amount':1200},key=key,status=409)
        self.request(self.company_b+'/customers/'+self.office_customer+'/receipts',rep,
                     data={'amount':1000},key=uuid4(),status=404)
        self.request(path_a,rep,data={'amount':1000},key=uuid4(),status=404)

        scoped = make_conninfo(self.dsn,**writers[self.company])
        insert = "INSERT INTO receipts(company,id,customer,actor,amount,created,source_sequence) VALUES (%s,%s,%s,%s,100,clock_timestamp(),999999)"
        with closing(self.pg.connect(scoped,self.schema)) as db:
            with postgres_tenant.tenant_transaction(db,self.schema,self.company):
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM receipts WHERE company=%s',company_b))
            with self.assertRaises(errors.InsufficientPrivilege),postgres_tenant.tenant_transaction(
                    db,self.schema,self.company,writable=True):
                db.execute(insert,(company_b,str(uuid4()),self.rep_customer,self.rep_id))
            with self.assertRaises(errors.InsufficientPrivilege),postgres_tenant.tenant_transaction(
                    db,self.schema,self.company,writable=True):
                db.execute('SELECT * FROM receipt_write_sequences(%s)',(company_b,))
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            for company,receipt,debit in ((self.company,receipt_a,'CASH'),(company_b,receipt_b,'REP_CUSTODY')):
                self.assertEqual(debit,self.pg.one(db,'SELECT debit FROM journal WHERE company=%s AND ref=%s',
                                                 company,receipt['id'])['debit'])
                self.assertEqual(1,self.pg.one(db,"SELECT count(*) AS count FROM audit a JOIN outbox o ON o.id=a.id WHERE a.company=%s AND a.subject=%s AND o.event='receipt.posted'",
                                               company,receipt['id'])['count'])
        principal = sql.Identifier(writers[self.company]['user'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("""
                INSERT INTO posting_period_locks(company,closed_through,cutoff_utc,revision,reason,changed_by,changed_at)
                SELECT company,DATE '2099-01-01',TIMESTAMP '2099-01-02' AT TIME ZONE 'Africa/Cairo',
                       1,'Synthetic lock',user_id,clock_timestamp()
                FROM members WHERE company=%s AND role='owner'
            """,(self.company,))
        result = self.request(path_a,owner,data={'amount':1300},key=uuid4(),status=409)[0]
        self.assertEqual('posting_period_closed',result['error'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute('DELETE FROM posting_period_locks WHERE company=%s',(self.company,))
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(
                sql.Identifier(self.schema,'outbox'),principal))
        retry_key = uuid4()
        self.request(path_a,owner,data={'amount':1300},key=retry_key,status=503)
        self.assertEqual(19800,self.request(path_a.removesuffix('/receipts')+'/statement',owner)[0]['balance'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            self.assertIsNone(self.pg.one(db,'SELECT id FROM receipts WHERE company=%s AND amount=1300',
                                          self.company))
            self.assertIsNone(self.pg.one(db,'SELECT result FROM commands WHERE company=%s AND command_key=%s',
                                          self.company,str(retry_key)))
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(
                sql.Identifier(self.schema,'outbox'),principal))
        retry = self.request(path_a,owner,data={'amount':1300},key=retry_key)[0]
        self.assertEqual(18500,retry['balance'])
        self.assertEqual(retry,self.request(path_a,owner,data={'amount':1300},key=retry_key)[0])

    def provision_company_writer(self, binder, company):
        from psycopg import sql

        name = 'madar_stage_sales_'+uuid4().hex
        principal = sql.Identifier(name)
        password = uuid4().hex
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(principal,sql.Literal(password)))

        def drop():
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute(sql.SQL('DROP OWNED BY {} CASCADE').format(principal))
                db.execute(sql.SQL('DROP ROLE {}').format(principal))

        self.addCleanup(drop)
        binder(self.dsn,self.schema,name,company)
        return {'user':name,'password':password}

    def test_company_bound_sales_posts_and_reserves_alongside_scoped_receipts(self):
        from psycopg import errors, sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_receipt_writer, postgres_sales_writer, postgres_tenant

        company_b = self.company_b.rsplit('/',1)[-1]

        sales = {c:self.provision_company_writer(postgres_sales_writer.bind,c) for c in (self.company,company_b)}
        receipts = {self.company:self.provision_company_writer(postgres_receipt_writer.bind,self.company)}
        sales_config = self.database.parent/'sales.json'
        receipt_config = self.database.parent/'receipts.json'
        for path, data in ((sales_config,sales),(receipt_config,receipts)):
            path.touch(mode=0o600)
            path.write_text(json.dumps(data))
        self.stop()
        self.start(receipt_write_config=receipt_config,sales_write_config=sales_config)
        owner, other, rep = self.login('direct'),self.login('approval'),self.login('rep')
        path = self.company_a+'/sales-documents/orders'
        body = {'customer':self.customer,'lines':[{'product':self.product,'qty':1,'expected_unit_price':4000}]}
        sale_key = uuid4()
        with ThreadPoolExecutor(max_workers=2) as pool:
            sale = pool.submit(self.request,path,owner,data=body,key=sale_key)
            receipt = pool.submit(self.request,self.receipt_path,owner,data={'amount':1100},key=uuid4())
            posted = sale.result()[0]
            collected = receipt.result()[0]
        self.assertEqual(('invoiced',2),(posted['status'],posted['number']))
        self.assertEqual(posted,self.request(path,owner,data=body,key=sale_key)[0])
        statement = self.request(self.receipt_path.removesuffix('/receipts')+'/statement',owner)[0]
        self.assertEqual(23800,statement['balance'])
        self.request(path,rep,data=body,key=uuid4(),status=404)
        self.request(path,owner,data={**body,'customer':self.rep_customer},key=uuid4(),status=404)

        b_path = self.company_b+'/sales-documents/orders'
        b_body = {'customer':self.rep_customer,'lines':[{'product':self.rep_product,'qty':6,'expected_unit_price':4750}]}
        first = self.request(b_path,rep,data=b_body,key=uuid4())[0]
        second = self.request(b_path,rep,data=b_body,key=uuid4())[0]
        url = lambda sale:self.company_b+'/orders/'+sale['lines'][0]['id']+'/approve'
        self.request(url(first),rep,data={},key=uuid4(),status=403)
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(self.request,url(item),other,data={},key=uuid4(),status=(200,409))
                        for item in (first,second)]
            replies = [task.result()[0] for task in attempts]
        self.assertEqual(['preparing','stock_short'],sorted(
            result.get('status',result.get('error')) for result in replies))

        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            rows = self.pg.rows(db,'SELECT source_sequence FROM journal WHERE ref IN (%s,%s)',
                                posted['lines'][0]['id'],collected['id'])
            self.assertEqual(2,len({row['source_sequence'] for row in rows}))
            stock = self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                company_b,self.rep_product)
            self.assertEqual({'stock':8,'reserved':6},stock)
        winner_index = next(index for index,result in enumerate(replies) if result.get('status') == 'preparing')
        orders = (first, second)
        cancelled, shipped = orders[winner_index],orders[1-winner_index]
        cancelled_line = cancelled['lines'][0]['id']
        delivered_line = shipped['lines'][0]['id']
        cancelled_path = self.company_b+'/orders/'+cancelled_line
        delivered_path = self.company_b+'/orders/'+delivered_line
        self.request(cancelled_path+'/ready',rep,data={},key=uuid4(),status=403)
        changed = self.request(cancelled_path+'/ready',other,data={},key=uuid4())[0]
        self.assertEqual('ready',changed['status'])
        cancel_key = uuid4()
        released = self.request(cancelled_path+'/cancel',other,data={},key=cancel_key)[0]
        self.assertEqual('cancelled',released['status'])
        self.assertEqual(released,self.request(cancelled_path+'/cancel',other,data={},key=cancel_key)[0])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual({'stock':8,'reserved':0},
                             self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                         company_b,self.rep_product))
            self.assertIsNone(self.pg.one(db,'SELECT ref FROM journal WHERE company=%s AND ref=%s',
                                          company_b,cancelled_line))
        for action, expected in (('approve','preparing'),('ready','ready'),('ship','shipped')):
            result = self.request(delivered_path+'/'+action,other,data={},key=uuid4())[0]
            self.assertEqual(expected,result['status'])
        self.request(delivered_path+'/cancel',other,data={},key=uuid4(),status=409)
        self.request(self.company_a+'/orders/'+delivered_line+'/deliver',owner,data={},key=uuid4(),status=404)

        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            # Seed attribution for the staged delivery to exercise the existing commerce event hook.
            db.execute("""
                INSERT INTO affiliate_partners(company,partner,name,code,status,rate_bps)
                VALUES (%s,%s,'Synthetic partner',%s,'active',1000)
            """,(company_b,self.rep_id,uuid4().hex))
            db.execute("""
                INSERT INTO online_orders(company,document,acquisition_source,referral)
                VALUES (%s,%s,'AFFILIATE','synthetic-link')
            """,(company_b,shipped['id']))
            db.execute("""
                INSERT INTO affiliate_attributions(company,document,partner,rate_bps)
                VALUES (%s,%s,%s,1000)
            """,(company_b,shipped['id'],self.rep_id))
            db.execute("""
                INSERT INTO posting_period_locks(company,closed_through,cutoff_utc,revision,reason,changed_by,changed_at)
                SELECT company,DATE '2099-01-01',TIMESTAMP '2099-01-02' AT TIME ZONE 'Africa/Cairo',
                       1,'Synthetic lock',user_id,clock_timestamp()
                FROM members WHERE company=%s AND role='owner'
            """,(company_b,))
        delivery = {'recipient':'Synthetic customer','delivery_note':'Handed over','receipt_amount':1500}
        delivery_key = uuid4()
        blocked = self.request(delivered_path+'/deliver',rep,data=delivery,key=delivery_key,status=409)[0]
        self.assertEqual('posting_period_closed',blocked['error'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            self.assertEqual({'stock':8,'reserved':6},
                             self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                         company_b,self.rep_product))
            self.assertEqual('shipped',self.pg.one(db,'SELECT stage FROM orders WHERE company=%s AND id=%s',
                                                   company_b,delivered_line)['stage'])
            self.assertIsNone(self.pg.one(db,'SELECT ref FROM journal WHERE company=%s AND ref=%s',
                                          company_b,delivered_line))
            db.execute('DELETE FROM posting_period_locks WHERE company=%s',(company_b,))
        delivered = self.request(delivered_path+'/deliver',rep,data=delivery,key=delivery_key)[0]
        self.assertEqual(('invoiced',27000),(delivered['status'],delivered['receipt']['balance']))
        self.assertEqual(delivered,self.request(delivered_path+'/deliver',rep,data=delivery,key=delivery_key)[0])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual({'stock':2,'reserved':0},
                             self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                         company_b,self.rep_product))
            self.assertEqual({'recipient':'Synthetic customer','note':'Handed over'}, self.pg.one(db,
                              'SELECT recipient,note FROM order_delivery_details WHERE company=%s AND order_id=%s',
                              company_b,delivered_line))
            self.assertEqual({'debit':'REP_CUSTODY','credit':'AR','amount':1500},self.pg.one(db,
                              'SELECT debit,credit,amount FROM journal WHERE company=%s AND ref=%s',
                              company_b,delivered['receipt']['id']))
            events = self.pg.rows(db, """
                SELECT o.event, count(*) AS total FROM audit a JOIN outbox o ON o.id=a.id
                WHERE a.company=%s AND a.subject IN (%s,%s,%s,%s) GROUP BY o.event
            """,company_b,cancelled_line,delivered_line,cancelled['id'],shipped['id'])
            counts = {row['event']:row['total'] for row in events}
            for expected in ('order.cancelled','order.shipped','order.delivered','sales_document.cancel',
                             'sales_document.deliver','affiliate.commission.updated'):
                self.assertEqual(1,counts.get(expected),counts)
        bundled = self.request(path,owner,data={**body,'receipt_amount':800},key=uuid4())[0]
        self.assertEqual(('invoiced',27000),(bundled['status'],bundled['receipt']['balance']))
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (document) ON {} FROM {}').format(
                sql.Identifier(self.schema,'sales_document_lines'),sql.Identifier(sales[self.company]['user'])))
            before = self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                 self.company,self.product)
        self.request(path,owner,data=body,key=uuid4(),status=503)
        self.assertEqual(27000,self.request(self.receipt_path.removesuffix('/receipts')+'/statement',owner)[0]['balance'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual(before,self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                                self.company,self.product))
        scoped = make_conninfo(self.dsn,**sales[self.company])
        with closing(self.pg.connect(scoped,self.schema)) as db:
            with postgres_tenant.tenant_transaction(db,self.schema,self.company,writable=True):
                changed = db.execute('UPDATE products SET reserved=0 WHERE company=%s',(company_b,)).rowcount
                self.assertEqual(0,changed)
            with self.assertRaises(errors.InsufficientPrivilege),postgres_tenant.tenant_transaction(
                    db,self.schema,self.company,writable=True):
                db.execute('SELECT * FROM staff_sale_stock(%s,%s)',(company_b,self.rep_product))

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST') == '1', 'opt-in native Chromium test')
    def test_browser_sales_approval_delivery_and_customer_statement(self):
        from playwright.sync_api import expect, sync_playwright

        config, _ = self.workspace_readers()
        self.stop()
        self.start(workspace_read_config=config)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),
                                                   args=['--no-sandbox','--no-proxy-server'])
            page = browser.new_page()
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{self.server.server_port}/')

            def login(account):
                sign_in = page.locator('form').filter(
                    has=page.get_by_role('button', name='دخول', exact=True))
                sign_in.locator('input[name=email]').fill(account+'@example.test')
                sign_in.locator('input[name=password]').fill(PASSWORD)
                expect(sign_in.locator('input[name=email]')).to_have_value(account+'@example.test')
                with page.expect_response(lambda r: r.url.endswith('/api/v1/login')
                                          and r.request.method=='POST') as response:
                    sign_in.get_by_role('button',name='دخول',exact=True).click()
                self.assertTrue(response.value.ok, response.value.text())
                expect(page.get_by_role('heading',name='طلب جديد',exact=True)).to_be_visible()

            def sale(company, customer):
                composer = page.locator('.sales-composer').filter(has=page.get_by_role('heading',name='طلب جديد',exact=True))
                composer.locator('select[name=customer]').select_option(customer)
                composer.get_by_role('button',name='+ إضافة',exact=True).first.click()
                composer.get_by_role('button',name='مراجعة وحفظ',exact=True).click()
                with page.expect_response(lambda r: r.url.endswith(company+'/sales-documents/orders')
                                          and r.request.method=='POST') as response:
                    composer.get_by_role('button',name='تأكيد الحفظ',exact=True).click()
                self.assertTrue(response.value.ok, response.value.text())
                return response.value.json()

            def statement(company, customer, balance, receipt_amount=None):
                account = page.locator('section').filter(
                    has=page.get_by_role('heading',name='كشف حساب العميل',exact=True))
                account.locator('select').select_option(customer)
                with page.expect_response(lambda r: r.url.endswith(company+'/customers/'+customer+'/account')) as response:
                    account.get_by_role('button',name='عرض كشف الحساب',exact=True).click()
                self.assertTrue(response.value.ok, response.value.text())
                ledger = response.value.json()['account']
                self.assertEqual(balance, ledger['balance'])
                if receipt_amount is not None:
                    self.assertEqual([receipt_amount], [
                        entry['credit'] for entry in ledger['entries'] if entry['kind']=='receipt'])
                expect(account.locator('.account-balance')).to_be_visible()
                expect(account.get_by_text('Synthetic office account' if company==self.company_a
                                           else 'Synthetic assigned account',exact=True)).to_be_visible()
                account.get_by_text('آخر طلبات العميل',exact=True).click()
                expect(account.get_by_role('cell',name='صنف',exact=True).first).to_be_visible()
                with page.expect_popup() as opened:
                    account.get_by_role('link',name='طباعة كشف الحساب',exact=True).click()
                printed = opened.value
                expect(printed.get_by_role('heading',name='كشف حساب عميل',exact=True)).to_be_visible()
                expect(printed.get_by_text(f'{balance/100:.2f} ج.م. على العميل',exact=True).first).to_be_visible()
                printed.close()
                page.bring_to_front()

            def order_row(document):
                orders = page.get_by_role('table').filter(
                    has=page.get_by_role('columnheader', name='رقم الطلب', exact=True))
                number_cell = page.get_by_role(
                    'cell', name=str(document['number']), exact=True).and_(page.locator('td:first-child'))
                row = orders.get_by_role('row').filter(has=number_cell)
                expect(row).to_have_count(1)
                return row

            login('direct')
            direct = sale(self.company_a, self.customer)
            self.assertEqual(('invoiced',4000),(direct['status'],direct['total']))
            expect(page.get_by_text('تم حفظ المستند الموحد بنجاح.',exact=True)).to_be_visible()
            statement(self.company_a,self.customer,24900)
            with page.expect_response(lambda r: r.url.endswith('/api/v1/logout')
                                      and r.request.method=='POST') as response:
                page.get_by_role('button',name='خروج',exact=True).click()
            self.assertTrue(response.value.ok, response.value.text())

            login('approval')
            voidable = sale(self.company_b,self.rep_customer)
            void_row = order_row(voidable)
            void_row.get_by_role('button',name='اعتماد',exact=True).click()
            expect(void_row.get_by_role('cell',name='قيد التجهيز',exact=True)).to_be_visible()
            void_row.get_by_role('button',name='إلغاء الطلب',exact=True).click()
            expect(void_row.get_by_role('cell',name='ملغى',exact=True)).to_be_visible()
            pending = sale(self.company_b,self.rep_customer)
            self.assertEqual(('waiting',4750),(pending['status'],pending['total']))
            row = order_row(pending)
            for button, next_state in (('اعتماد','قيد التجهيز'),('تم التجهيز','جاهز للشحن'),
                                       ('تسجيل الشحن','تم الشحن')):
                row.get_by_role('button',name=button,exact=True).click()
                expect(row.get_by_role('cell',name=next_state,exact=True)).to_be_visible()
            row.locator('input[name=recipient]').fill('Synthetic browser recipient')
            row.locator('input[name=receipt_amount]').fill('10.00')
            row.get_by_role('button',name='تأكيد التسليم',exact=True).click()
            expect(row.get_by_role('cell',name='تم التسليم',exact=True)).to_be_visible()
            statement(self.company_b,self.rep_customer,3750,receipt_amount=1000)
            transactions = page.get_by_role('table', name='الحركات الأصلية', exact=True)
            expect(transactions.get_by_role('cell',name='تحصيل',exact=True)).to_be_visible()
            self.assertEqual([],errors)

    def configure_sales_writers(self):
        from madar import postgres_sales_writer

        companies = (self.company,self.company_b.rsplit('/',1)[-1])
        writers = {company:self.provision_company_writer(postgres_sales_writer.bind,company)
                   for company in companies}
        config = self.database.parent/'company-sales.json'
        config.touch(mode=0o600)
        config.write_text(json.dumps(writers))
        self.stop()
        self.start(sales_write_config=config)
        return writers

    def test_native_custody_read_contract(self):
        """Native custody snapshot uses existing stock and treasury scopes and real handover phases."""
        self.configure_sales_writers()
        direct,owner,accountant,rep=(self.login(name) for name in ('direct','approval','accountant','rep'))
        endpoint=self.company_b+'/mobile/custody-context'
        self.request(endpoint,status=401)
        self.request(endpoint,direct,status=404)
        self.request(self.company_a+'/mobile/custody-context',rep,status=404)
        transfer=self.request(self.company_b+'/stock-transfers',owner,key=uuid4(),data={
            'product':self.rep_product,'rep':self.rep_id,'direction':'issue','qty':2})[0]['id']
        route=self.company_b+'/stock-transfers/'+transfer
        self.request(route+'/approve',owner,key=uuid4(),data={})
        self.request(route+'/receive',rep,key=uuid4(),data={'qty':2})
        self.request(self.company_b+'/customers/'+self.rep_customer+'/receipts',rep,key=uuid4(),data={'amount':6000})
        handover=self.request(self.company_b+'/handovers',rep,key=uuid4(),data={'amount':4000})[0]['id']
        for session,role in ((owner,'owner'),(accountant,'accountant'),(rep,'rep')):
            result=self.request(endpoint,session)[0]
            full=self.request(self.company_b,session)[0]
            me=self.request('/me',session)[0]
            self.assertEqual((self.company_b.rsplit('/',1)[-1],me['account_id'],role,100),
                             (result['company'],result['account_id'],result['role'],result['limit']))
            self.assertEqual(full['treasury']['balances'][:100],result['balances'])
            self.assertEqual(full['treasury']['handovers'][:100],result['handovers'])
            self.assertEqual(full['treasury'].get('cash'),result['cash'])
            self.assertEqual(full['stock_transfers'],result['transfers'])
            self.assertTrue(result['stock_available'])
            position=next(r for r in result['positions'] if r['product']==self.rep_product and r['rep']==self.rep_id)
            self.assertEqual((2,0),(position['stock'],position['reserved']))
            self.assertEqual('pending',next(h for h in result['handovers'] if h['id']==handover)['status'])
            if role=='rep':
                self.assertTrue(all(r['rep']==self.rep_id for r in result['positions']+result['balances']+result['transfers']))
                self.assertIsNone(result['cash'])
        review=self.company_b+'/handovers/'+handover+'/approve'
        self.request(review,rep,key=uuid4(),data={},status=403)
        key=uuid4()
        approved=self.request(review,accountant,key=key,data={})[0]
        self.assertEqual(approved,self.request(review,accountant,key=key,data={})[0])
        result=self.request(endpoint,rep)[0]
        self.assertEqual('approved',next(h for h in result['handovers'] if h['id']==handover)['status'])
        self.assertEqual(2000,result['balances'][0]['custody'])
        config=master_access.defaults()
        config['profiles']['custody-restricted']={'name':'Customers only','base':'rep','write':[], 'read':['customers']}
        config['assignments'][self.rep_id]='custody-restricted'
        company=self.company_b.rsplit('/',1)[-1]
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("""INSERT INTO access_releases(company,version,config,actor)
                          SELECT company,1,%s,user_id FROM members WHERE company=%s AND role='owner'""",
                       (json.dumps(config),company))
        self.assertEqual('profile_read_denied',self.request(endpoint,rep,status=403)[0]['error'])
        self.request(endpoint,owner)

    def test_native_returns_read_contract(self):
        """Native projection, four real return commands, replay and permission boundaries."""
        self.configure_sales_writers()
        direct, owner, accountant, rep = (self.login(name) for name in ('direct','approval','accountant','rep'))
        endpoint=self.company_b+'/mobile/returns-context'
        self.request(endpoint,status=401)
        self.request(endpoint,direct,status=404)
        self.request(self.company_a+'/mobile/returns-context',rep,status=404)
        sales=[]
        for customer in (self.rep_customer,self.office_customer):
            sale=self.request(self.company_b+'/sales-documents/orders',owner,key=uuid4(),data={
                'customer':customer,'lines':[{'product':self.rep_product,'qty':2,
                                             'expected_unit_price':4750}]})[0]
            ref=sale['lines'][0]['id']
            for action in ('approve','ready','ship','deliver'):
                self.request(self.company_b+'/orders/'+ref+'/'+action,owner,key=uuid4(),data={})
            sales.append((sale['id'],ref))
        created=[]
        for index,(_,ref) in enumerate(sales):
            path=self.company_b+'/orders/'+ref+'/returns'
            session=rep if index==0 else owner
            if index==1:
                self.request(path,rep,key=uuid4(),data={'qty':1},status=404)
            key=uuid4()
            returned=self.request(path,session,key=key,data={'qty':1})[0]
            self.assertEqual(('pending',4750),(returned['status'],returned['amount']))
            self.assertEqual(returned,self.request(path,session,key=key,data={'qty':1})[0])
            created.append(returned['id'])
        for session,role,visible in ((owner,'owner',sales),(accountant,'accountant',sales),(rep,'rep',sales[:1])):
            me=self.request('/me',session)[0]
            result=self.request(endpoint,session)[0]
            self.assertEqual({'company','account_id','role','limit','invoices','returns','can_request','can_review','locations'},set(result))
            self.assertEqual((self.company_b.rsplit('/',1)[-1],me['account_id'],role,100),
                             (result['company'],result['account_id'],result['role'],result['limit']))
            full=self.request(self.company_b,session)[0]
            expected=[{k:d[k] for k in ('id','number','customer_name','returnable')}
                      for d in full['order_documents'] if d['returnable']]
            self.assertEqual(expected,result['invoices'])
            self.assertEqual(full['sales_returns'],result['returns'])
            self.assertIs(result['can_request'],True)
            self.assertIs(result['can_review'],role!='rep')
            self.assertEqual(full['return_locations'][:100] if role!='rep' else [],result['locations'])
            for doc_id,line_id in visible:
                doc=next(d for d in result['invoices'] if d['id']==doc_id)
                line=next(l for l in doc['returnable'] if l['id']==line_id)
                self.assertEqual(1,line['remaining'])
            if role=='rep':
                self.assertNotIn(sales[1][0],{d['id'] for d in result['invoices']})
                self.assertNotIn(created[1],{r['id'] for r in result['returns']})
        ref=self.company_b+'/returns/'+created[0]
        self.request(ref+'/approve',rep,key=uuid4(),data={},status=403)
        self.request(self.company_a+'/returns/'+created[0]+'/approve',direct,key=uuid4(),data={},status=404)
        approve_key=uuid4()
        approved=self.request(ref+'/approve',accountant,key=approve_key,data={})[0]
        self.assertEqual({'id':created[0],'status':'approved','amount':4750,'sellable_qty':None},approved)
        self.assertEqual(approved,self.request(ref+'/approve',accountant,key=approve_key,data={})[0])
        self.assertEqual('approved',next(r for r in self.request(endpoint,rep)[0]['returns'] if r['id']==created[0])['status'])
        receive_key=uuid4()
        received=self.request(ref+'/receive',owner,key=receive_key,data={'sellable_qty':1})[0]
        self.assertEqual({'id':created[0],'status':'received','amount':4750,'sellable_qty':1},received)
        self.assertEqual(received,self.request(ref+'/receive',owner,key=receive_key,data={'sellable_qty':1})[0])
        record=next(r for r in self.request(endpoint,rep)[0]['returns'] if r['id']==created[0])
        self.assertEqual(('received',1,4750),(record['status'],record['sellable_qty'],record['amount']))
        reject_path=self.company_b+'/returns/'+created[1]+'/reject'
        reject_key=uuid4()
        rejected=self.request(reject_path,accountant,key=reject_key,data={})[0]
        self.assertEqual({'id':created[1],'status':'rejected','amount':4750,'sellable_qty':None},rejected)
        self.assertEqual(rejected,self.request(reject_path,accountant,key=reject_key,data={})[0])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual(1,self.pg.one(db,'SELECT COUNT(*) AS n FROM journal WHERE company=%s AND ref=%s',
                                          self.company_b.rsplit('/',1)[-1],created[0])['n'])
            self.assertEqual(0,self.pg.one(db,'SELECT COUNT(*) AS n FROM journal WHERE company=%s AND ref=%s',
                                          self.company_b.rsplit('/',1)[-1],created[1])['n'])
        config=master_access.defaults()
        config['profiles']['returns-restricted']={'name':'Customers only','base':'rep','write':[], 'read':['customers']}
        config['assignments'][self.rep_id]='returns-restricted'
        company=self.company_b.rsplit('/',1)[-1]
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("""INSERT INTO access_releases(company,version,config,actor)
                          SELECT company,1,%s,user_id FROM members WHERE company=%s AND role='owner'""",
                       (json.dumps(config),company))
        self.assertEqual('profile_read_denied',self.request(endpoint,rep,status=403)[0]['error'])
        self.request(endpoint,owner)
        self.request('/logout',rep,data={})
        self.request(endpoint,rep,status=401)

    def test_native_office_read_contract(self):
        """Existing native office GETs retain tenant/profile and representative boundaries."""
        self.configure_sales_writers()
        direct, owner, accountant, rep = (self.login(name) for name in ('direct','approval','accountant','rep'))
        company = self.company_b.rsplit('/',1)[-1]
        for session, expected in ((owner,'owner'),(accountant,'accountant'),(rep,'rep')):
            me,_=self.request('/me',session)
            self.assertEqual(expected,next(row['role'] for row in me['companies'] if row['id']==company))
        # The existing source of the office overview must match the authorized accounting projection.
        summary,_=self.request(self.company_b+'/live-summary',owner)
        other,_=self.request(self.company_b+'/live-summary',accountant)
        for key in ('orders','inventory'):
            self.assertEqual(summary[key],other[key])
        self.assertLessEqual(len(summary['orders']),10)
        self.assertLessEqual(len(summary['inventory']),10)
        self.assertIsInstance(summary['notifications_unread'],int)
        # Notification counts are actor-scoped; do not require equality if their inbox differs.
        a,_=self.request(self.company_b+'/finance-receivables',owner)
        b,_=self.request(self.company_b+'/finance-receivables',accountant)
        scoped,_=self.request(self.company_b+'/receivables',owner)
        for key in ('due','credit','due_count'):
            self.assertEqual(a[key],b[key])
            self.assertEqual(a[key],scoped['summary'][key])
            self.assertIsInstance(a[key],int)
        self.assertEqual(a['due_count'],sum(a['followups'].values()))
        rep_finance,_=self.request(self.company_b+'/finance-receivables',rep)
        self.assertLessEqual(rep_finance['due'],a['due'])
        # A distinct tenant and a missing session must never obtain either office projection.
        for endpoint in ('/live-summary','/finance-receivables'):
            self.request(self.company_b+endpoint,direct,status=404)
            self.request(self.company_a+endpoint,accountant,status=404)
            self.request(self.company_b+endpoint,status=401)
        for session in (owner,accountant):
            self.request(self.company_b+'/mobile/business-context',session,status=403)
        # Restricted read profile is authoritative even if /me still says accountant.
        me,_=self.request('/me',accountant)
        config=master_access.defaults()
        config['profiles']['office-restricted']={'name':'Office restricted','base':'accountant','write':[], 'read':['customers']}
        config['assignments'][me['account_id']]='office-restricted'
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("""INSERT INTO access_releases(company,version,config,actor)
                          SELECT company,1,%s,user_id FROM members WHERE company=%s AND role='owner'""",
                       (json.dumps(config),company))
        for endpoint in ('/live-summary','/finance-receivables'):
            error,_=self.request(self.company_b+endpoint,accountant,status=403)
            self.assertEqual('profile_read_denied',error['error'])
            self.request(self.company_b+endpoint,owner)
        self.request('/logout',accountant,data={})
        self.request(self.company_b+'/live-summary',accountant,status=401)

    def test_unity_print_uses_complete_same_day_customer_statement(self):
        from datetime import datetime
        from madar import paper, reports

        self.configure_sales_writers()
        owner, rep = self.login('direct'), self.login('rep')
        # New synthetic account has no historical undated entries. Never UPDATE
        # the derived sales-account view or existing ledger records.
        customer_id=str(uuid4())
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("INSERT INTO customers(company,id,name,rep) VALUES (%s,%s,%s,NULL)",
                       (self.company,customer_id,'Synthetic day-print customer'))
            db.execute("INSERT INTO commercial_customers(company,customer,price_tier) VALUES (%s,%s,'wholesale')",
                       (self.company,customer_id))
        receipt_path=self.company_a+'/customers/'+customer_id+'/receipts'
        sale, _ = self.request(self.company_a+'/sales-documents/orders',owner,key=uuid4(),data={
            'customer':customer_id,
            'lines':[{'product':self.product,'qty':2,'expected_unit_price':4000}],
            'receipt_amount':800})
        self.request(receipt_path,owner,key=uuid4(),data={'amount':1200})
        statement_path = receipt_path.removesuffix('/receipts')+'/statement'
        before, _ = self.request(statement_path,owner)
        ref=sale['lines'][0]['id']
        invoice=next(e for e in before['entries'] if e['kind']=='invoice' and e['ref']==ref)
        day=datetime.fromisoformat(invoice['posted_at']).astimezone(reports.CAIRO).date()
        same=[e for e in before['entries'] if datetime.fromisoformat(e['posted_at']).astimezone(reports.CAIRO).date()==day]
        collected=sum(e['credit']-e['debit'] for e in same if e['kind']=='receipt')
        day_closing=sum(e['debit']-e['credit'] for e in before['entries']
                    if datetime.fromisoformat(e['posted_at']).astimezone(reports.CAIRO).date()<=day)
        self.assertGreaterEqual(collected,2000)
        path=self.company_a+'/sales-documents/'+sale['id']+'/print'
        self.request(path,status=401,api=False)
        self.request(path,rep,status=404,api=False)
        html,_=self.request(path,owner,api=False)
        self.assertIn('<dt>تحصيلات اليوم المسجلة</dt><dd>'+paper.money(collected)+'</dd>',html)
        self.assertIn('<dt>الرصيد حتى آخر حركة في اليوم</dt><dd>'+paper.balance(day_closing)+'</dd>',html)
        self.assertIn('<dt>الرصيد الحالي (قد يشمل أيامًا لاحقة)</dt><dd>'+paper.balance(before['balance'])+'</dd>',html)
        self.assertEqual(before,self.request(statement_path,owner)[0])

    def test_quotation_conversion_keeps_stored_commercial_terms_and_enforces_scope(self):
        self.configure_sales_writers()
        owner = self.login('direct')
        rep = self.login('rep')
        path = self.company_a+'/sales-documents/quotations'
        body = {'customer':self.customer,'lines':[{'product':self.product,'qty':1,'unit':'carton',
                'expected_pack_size':6,'expected_unit_price':4000,'discount_per_unit':200,'bonus_qty':1}],
                'document_discount':100}
        key = uuid4()
        quote,_ = self.request(path,owner,data=body,key=key)
        self.assertEqual(('issued',22700),(quote['status'],quote['total']))
        self.assertEqual(quote,self.request(path,owner,data=body,key=key)[0])
        convert = self.company_a+'/quotations/'+quote['lines'][0]['id']+'/convert'
        self.request(convert,rep,data={},key=uuid4(),status=404)
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("UPDATE commercial_products SET wholesale_price=5000 WHERE company=%s AND product=%s",
                       (self.company,self.product))
            self.assertEqual(33,self.pg.one(db,'SELECT stock FROM products WHERE company=%s AND id=%s',
                                            self.company,self.product)['stock'])
        key = uuid4()
        with ThreadPoolExecutor(max_workers=2) as pool:
            retries = [pool.submit(self.request,convert,owner,data={},key=key) for _ in range(2)]
            order, duplicate = [attempt.result()[0] for attempt in retries]
        self.assertEqual(order,duplicate)
        self.assertEqual(('invoiced',22700),(order['status'],order['total']))
        self.assertEqual(order,self.request(convert,owner,data={},key=key)[0])
        self.request(convert,owner,data={},key=uuid4(),status=409)
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual(26,self.pg.one(db,'SELECT stock FROM products WHERE company=%s AND id=%s',
                                            self.company,self.product)['stock'])
            self.assertEqual(quote['id'],self.pg.one(db,'SELECT source_quote FROM sales_documents WHERE company=%s AND id=%s',
                                                   self.company,order['id'])['source_quote'])

    def test_failed_quotation_conversion_rolls_back_and_void_is_replayable(self):
        self.configure_sales_writers()
        owner = self.login('direct')
        path = self.company_a+'/sales-documents/quotations'
        quote,_ = self.request(path,owner,key=uuid4(),data={'customer':self.customer,
            'lines':[{'product':self.product,'qty':34,'expected_unit_price':4000}]})
        base = self.company_a+'/quotations/'+quote['lines'][0]['id']
        self.assertEqual('stock_short',self.request(base+'/convert',owner,data={},key=uuid4(),status=409)[0]['error'])
        self.assertEqual('issued',self.request(base,owner)[0]['status'])
        workspace,_ = self.request(self.company_a,owner)
        self.assertEqual([22700],[row['total'] for row in workspace['order_documents']])
        key = uuid4()
        voided = self.request(base+'/void',owner,data={},key=key)[0]
        self.assertEqual('void',voided['status'])
        self.assertEqual(voided,self.request(base+'/void',owner,data={},key=key)[0])
        self.assertEqual('quotation_closed',self.request(base+'/convert',owner,data={},key=uuid4(),status=409)[0]['error'])
        print_path = self.company_a+'/sales-documents/'+quote['id']+'/print'
        self.request(print_path,api=False,status=401)
        self.request(print_path,self.login('rep'),api=False,status=404)

    def test_company_bound_partial_return_and_cash_refund(self):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_affiliate

        writers = self.configure_sales_writers()
        owner, other, rep = self.login('direct'), self.login('approval'), self.login('rep')
        sale = self.request(self.company_a+'/sales-documents/orders',owner,key=uuid4(),data={
            'customer':self.customer,
            'lines':[{'product':self.product,'qty':3,'expected_unit_price':4000}],
        })[0]
        receipt = self.request(self.receipt_path,owner,key=uuid4(),data={'amount':35000})[0]
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("INSERT INTO affiliate_partners(company,partner,name,code,status,rate_bps)"
                       " VALUES (%s,%s,'Synthetic partner',%s,'active',2000)",
                       (self.company,self.rep_id,uuid4().hex))
            db.execute("INSERT INTO online_orders(company,document,acquisition_source,referral)"
                       " VALUES (%s,%s,'AFFILIATE','synthetic-link')",(self.company,sale['id']))
            db.execute("INSERT INTO affiliate_attributions(company,document,partner,rate_bps)"
                       " VALUES (%s,%s,%s,2000)",(self.company,sale['id'],self.rep_id))
            db.execute("INSERT INTO affiliate_order_receipts(company,document,receipt) VALUES (%s,%s,%s)",
                       (self.company,sale['id'],receipt['id']))
            self.assertEqual(2400,postgres_affiliate._statement(db,self.company,sale['id'])['commission'])
        request = self.company_a+'/orders/'+sale['lines'][0]['id']+'/returns'
        self.request(request,rep,key=uuid4(),data={'qty':2},status=404)
        returned = self.request(request,owner,key=uuid4(),data={'qty':2})[0]
        self.assertEqual(('pending',8000),(returned['status'],returned['amount']))
        transition = self.company_a+'/returns/'+returned['id']
        self.request(self.company_b+'/returns/'+returned['id']+'/approve',other,key=uuid4(),data={},status=404)
        self.request(transition+'/receive',owner,key=uuid4(),data={'sellable_qty':1},status=409)
        self.assertEqual('approved',self.request(transition+'/approve',owner,key=uuid4(),data={})[0]['status'])
        writer = sql.Identifier(writers[self.company]['user'])
        outbox = sql.Identifier(self.schema,'outbox')
        receive_key = uuid4()
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,writer))
        self.request(transition+'/receive',owner,key=receive_key,data={'sellable_qty':1},status=503)
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            self.assertEqual('approved',self.pg.one(db,'SELECT status FROM sales_returns WHERE id=%s',returned['id'])['status'])
            self.assertEqual(30,self.pg.one(db,'SELECT stock FROM products WHERE id=%s',self.product)['stock'])
            self.assertIsNone(self.pg.one(db,'SELECT ref FROM journal WHERE company=%s AND ref=%s',
                                          self.company,returned['id']))
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,writer))
        received = self.request(transition+'/receive',owner,key=receive_key,data={'sellable_qty':1})[0]
        self.assertEqual(('received',8000,1),(received['status'],received['amount'],received['sellable_qty']))
        self.assertEqual(received,self.request(transition+'/receive',owner,key=receive_key,data={'sellable_qty':1})[0])
        self.request(request,owner,key=uuid4(),data={'qty':2},status=409)
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual(800,postgres_affiliate._statement(db,self.company,sale['id'])['commission'])
            self.assertEqual(1,self.pg.one(db,"SELECT COUNT(*) AS n FROM audit WHERE company=%s AND subject=%s"
                                          " AND action='affiliate.commission.updated'",self.company,sale['id'])['n'])
        printable = '/companies/'+self.company+'/returns/'+returned['id']+'/print'
        self.request(printable,rep,api=False,status=404)
        self.request(printable,api=False,status=401)

        refund = self.receipt_path.removesuffix('/receipts')+'/refunds'
        data = {'amount':6000,'reason':'Synthetic cash refund'}
        self.request(refund,rep,key=uuid4(),data=data,status=404)
        self.request(self.company_b+'/customers/'+self.rep_customer+'/refunds',rep,key=uuid4(),data=data,status=403)
        self.request(self.company_b+'/customers/'+self.customer+'/refunds',other,key=uuid4(),data=data,status=404)
        key = uuid4()
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,writer))
        self.request(refund,owner,key=key,data=data,status=503)
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            self.assertIsNone(self.pg.one(db,'SELECT id FROM customer_refunds WHERE customer=%s',self.customer))
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,writer))

        with ThreadPoolExecutor(max_workers=2) as pool:
            retries = [pool.submit(self.request,refund,owner,key=key,data=data) for _ in range(2)]
            refunded, duplicate = [attempt.result()[0] for attempt in retries]
        self.assertEqual(refunded,duplicate)
        self.assertEqual(-4100,refunded['balance'])
        self.assertEqual('insufficient_customer_credit',self.request(
            refund,owner,key=uuid4(),data=data,status=409)[0]['error'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            estimate = postgres_affiliate._statement(db,self.company,sale['id'])
            self.assertEqual((True,0),(estimate['refund_hold'],estimate['commission']))
            self.assertEqual({'stock':31,'reserved':0},self.pg.one(db,
                'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',self.company,self.product))
            self.assertEqual([{'kind':'sale_return','debit':'SALES_RETURNS','credit':'AR','amount':8000},
                              {'kind':'customer_refund','debit':'AR','credit':'CASH','amount':6000}],
                self.pg.rows(db,'SELECT kind,debit,credit,amount FROM journal WHERE company=%s AND ref IN (%s,%s) '
                             'ORDER BY source_sequence',self.company,returned['id'],refunded['id']))
        self.assertEqual(-4100,self.request(self.receipt_path.removesuffix('/receipts')+'/statement',owner)[0]['balance'])
        other_company = self.company_b.rsplit('/',1)[-1]
        other_dsn = make_conninfo(self.dsn,**writers[other_company])
        with closing(self.pg.connect(other_dsn,self.schema)) as db,self.pg.write(db):
            db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
            self.assertIsNone(self.pg.one(db,'SELECT id FROM customer_refunds WHERE id=%s',refunded['id']))
            self.assertEqual(0,db.execute("UPDATE sales_returns SET status='rejected' WHERE id=%s",
                                          (returned['id'],)).rowcount)

    def test_company_bound_quotation_role_denies_foreign_rows(self):
        from psycopg.conninfo import make_conninfo

        writers = self.configure_sales_writers()
        owner = self.login('direct')
        other = self.login('approval')
        other_company = self.company_b.rsplit('/',1)[-1]
        quote = self.request(self.company_b+'/sales-documents/quotations',other,key=uuid4(),data={
            'customer':self.rep_customer,
            'lines':[{'product':self.rep_product,'qty':1,'expected_unit_price':4750}],
        })[0]
        line = quote['lines'][0]['id']
        self.request(self.company_a+'/quotations/'+line+'/void',owner,data={},key=uuid4(),status=404)

        credential = writers[self.company]
        dsn = make_conninfo(self.dsn,user=credential['user'],password=credential['password'])
        with closing(self.pg.connect(dsn,self.schema)) as db,self.pg.write(db):
            db.execute("SELECT set_config('madar.company',%s,true)",(other_company,))
            updated = db.execute("UPDATE quotations SET status='void' WHERE company=%s AND id=%s",
                                 (other_company,line))
            self.assertEqual(0,updated.rowcount)
        self.assertEqual('issued',self.request(self.company_b+'/quotations/'+line,other)[0]['status'])

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST') == '1', 'opt-in native Chromium test')
    def test_browser_main_stock_return_print_and_cash_refund(self):
        from playwright.sync_api import expect, sync_playwright

        self.configure_sales_writers()
        owner = self.login('direct')
        order = self.request(self.company_a+'/sales-documents/orders',owner,key=uuid4(),data={
            'customer':self.customer,
            'lines':[{'product':self.product,'qty':3,'expected_unit_price':4000}],
        })[0]
        self.request(self.receipt_path,owner,key=uuid4(),data={'amount':35000})
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),
                                                   args=['--no-sandbox','--no-proxy-server'])
            page = browser.new_page()
            errors = []
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{self.server.server_port}/')
            page.locator('input[name=email]').fill('direct@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            orders = page.locator('section').filter(has=page.get_by_role('heading',name='أحدث 100 طلب',exact=True))
            invoice = orders.get_by_role('row').filter(has=page.get_by_role('cell',name=str(order['number']),exact=True))
            invoice.locator('input[name=qty]').fill('2')
            with page.expect_response(lambda r:r.url.endswith('/orders/'+order['lines'][0]['id']+'/returns')
                                      and r.request.method=='POST') as request:
                invoice.get_by_role('button',name='طلب مرتجع',exact=True).click()
            self.assertTrue(request.value.ok,request.value.text())
            returned = request.value.json()
            returns = page.locator('section').filter(has=page.get_by_role('heading',name='مرتجعات البيع',exact=True))
            row = returns.get_by_role('row').filter(has=page.get_by_role('cell',name=order['lines'][0]['id'][:8],exact=True))
            row.get_by_role('button',name='اعتماد',exact=True).click()
            row.get_by_label('الكمية الصالحة للبيع').fill('1')
            row.get_by_role('button',name='تأكيد الاستلام',exact=True).click()
            with page.expect_popup() as popup:
                row.get_by_role('link',name='طباعة المرتجع',exact=True).click()
            expect(popup.value.get_by_role('heading',name='مرتجع بيع',exact=True)).to_be_visible()
            expect(popup.value.get_by_text(returned['id'],exact=True)).to_be_visible()
            popup.value.close()

            account = page.locator('section').filter(has=page.get_by_role('heading',name='كشف حساب العميل',exact=True))
            account.locator('select[name=customer]').select_option(self.customer)
            account.get_by_role('button',name='عرض كشف الحساب',exact=True).click()
            account.get_by_label('مبلغ الرد بالجنيه').fill('60')
            account.get_by_label('سبب رد المبلغ').fill('Synthetic Chromium')
            with page.expect_response(lambda r:r.url.endswith('/refunds') and r.request.method=='POST') as refund:
                account.get_by_role('button',name='تسجيل رد نقدي من الخزينة',exact=True).click()
            self.assertTrue(refund.value.ok,refund.value.text())
            self.assertEqual(-4100,refund.value.json()['balance'])
            self.assertEqual([],errors)
            browser.close()

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST') == '1', 'opt-in native Chromium test')
    def test_browser_quotation_create_print_convert(self):
        from playwright.sync_api import expect, sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),
                                                   args=['--no-sandbox','--no-proxy-server'])
            page = browser.new_page()
            origin = f'http://127.0.0.1:{self.server.server_port}'
            page.goto(origin+'/')
            page.locator('input[name=email]').fill('direct@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            composer = page.locator('.sales-composer').filter(
                has=page.get_by_role('heading',name='عرض سعر جديد',exact=True))
            composer.get_by_role('button',name='+ إضافة',exact=True).click()
            composer.get_by_role('button',name='مراجعة وحفظ',exact=True).click()
            with page.expect_response(lambda r: r.url.endswith('/sales-documents/quotations')
                                      and r.request.method=='POST') as response:
                composer.get_by_role('button',name='تأكيد الحفظ',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            quote = response.value.json()
            self.assertEqual(4000,quote['total'])
            row = page.locator('section').filter(has=page.get_by_role('heading',name='أحدث 100 عرض سعر',exact=True)).get_by_role('row').filter(
                has=page.get_by_role('cell',name=str(quote['number']),exact=True))
            with page.expect_popup() as popup:
                row.get_by_role('link',name='طباعة عرض السعر',exact=True).click()
            printed = popup.value
            expect(printed.get_by_role('heading',name=f"عرض سعر موحد M-{quote['number']}")).to_be_visible()
            expect(printed.get_by_role('cell',name='40.00 ج.م.',exact=True).first).to_be_visible()
            printed.close()
            with page.expect_response(lambda r: r.url.endswith('/convert') and r.request.method=='POST') as response:
                row.get_by_role('button',name='تحويل إلى طلب',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            self.assertEqual(4000,response.value.json()['total'])
            expect(row.get_by_role('cell',name='تم التحويل',exact=True)).to_be_visible()

    def test_order_receipt_replay_and_restart_on_the_imported_snapshot(self):
        owner = self.login('direct')
        sale_path = self.company_a+'/sales-documents/orders'
        receipt_path = self.receipt_path
        statement_path = self.company_a+'/customers/'+self.customer+'/statement'
        self.assertEqual(20900,self.request(statement_path,owner)[0]['balance'])
        self.assertEqual(self.legacy_receipt,self.request(receipt_path,owner,data={'amount':100},
                                                         key=self.legacy_receipt_key)[0])
        sale = {'customer':self.customer,'lines':[{'product':self.product,'qty':1,'expected_unit_price':4000}]}
        key = uuid4()
        order,_ = self.request(sale_path,owner,data=sale,key=key)
        self.assertEqual(('invoiced',4000),(order['status'],order['total']))
        self.assertEqual(order,self.request(sale_path,owner,data=sale,key=key)[0])
        receipt_key = uuid4()
        def receive():
            return self.request(receipt_path,owner,data={'amount':2000},key=receipt_key)[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            result, duplicate = list(pool.map(lambda _:receive(),range(2)))
        self.assertEqual(result,duplicate)
        self.assertEqual(22900,result['balance'])
        self.request(receipt_path,owner,data={'amount':2100},key=receipt_key,status=409)
        self.request(receipt_path,owner,data={'amount':2000,'invoice':order['id']},key=uuid4(),status=400)
        self.stop()
        self.start()
        statement,_ = self.request(statement_path,owner)
        self.assertEqual(22900,statement['balance'])
        self.assertEqual(1,sum(entry['ref']==self.legacy_receipt['id'] for entry in statement['entries']))
        self.assertEqual(1,sum(entry['ref']==result['id'] for entry in statement['entries']))
        self.assertEqual(result,receive())
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual(32,self.pg.one(db,'SELECT stock FROM products WHERE company=%s AND id=%s',
                                           self.company,self.product)['stock'])
        self.request('/logout',owner,data={})
        self.request(receipt_path,owner,data={'amount':2000},key=receipt_key,status=401)

    def test_order_pipeline_and_cairo_statement_period(self):
        owner = self.login('approval')
        rep = self.login('rep')
        accountant = self.login('accountant')
        outsider = self.login('direct')
        company = self.company_b.split('/')[-1]
        doc,_ = self.request(self.company_b+'/sales-documents/orders',rep,key=uuid4(),
                             data={'customer':self.rep_customer,
                                   'lines':[{'product':self.rep_product,'qty':2,'expected_unit_price':4750}]})
        self.assertEqual('waiting',doc['status'])
        line = doc['lines'][0]['id']
        path = self.company_b+'/orders/'+line
        self.request(path+'/approve',rep,data={},key=uuid4(),status=403)
        self.request(path+'/approve',outsider,data={},key=uuid4(),status=404)
        self.request(path+'/ship',owner,data={},key=uuid4(),status=409)
        for action, session, expected in (('approve',accountant,'preparing'),
                                          ('ready',owner,'ready'),('ship',owner,'shipped')):
            result,_ = self.request(path+'/'+action,session,data={},key=uuid4())
            self.assertEqual(expected,result['status'])
        payload = {'recipient':'Synthetic receiver','receipt_amount':1000}
        key = uuid4()
        config = master_access.defaults()
        config['profiles']['limited'] = {'name':'Sales only','base':'rep','write':['sales']}
        config['assignments'][self.rep_id] = 'limited'

        def publish(version):
            with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
                db.execute("""INSERT INTO access_releases(company,version,config,actor)
                              SELECT company,%s,%s,user_id FROM members WHERE company=%s AND role='owner'""",
                           (version,json.dumps(config),company))

        publish(1)
        self.request(path+'/deliver',rep,data=payload,key=key,status=403)
        config['profiles']['limited']['write'].append('collections')
        publish(2)
        delivered,_ = self.request(path+'/deliver',rep,data=payload,key=key)
        self.assertEqual('invoiced',delivered['status'])
        self.assertEqual(delivered,self.request(path+'/deliver',rep,data=payload,key=key)[0])
        self.request(path+'/cancel',owner,data={},key=uuid4(),status=409)
        receipt = delivered['receipt']['id']
        # Anchor the synthetic postings either side of midnight in Cairo.
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute('UPDATE journal SET posted_at=%s WHERE company=%s AND ref=%s',
                       ('2026-12-10T21:59:59Z',company,line))
            db.execute('UPDATE journal SET posted_at=%s WHERE company=%s AND ref=%s',
                       ('2026-12-10T22:00:00Z',company,receipt))
            stock = self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                company,self.rep_product)
            self.assertEqual({'stock':6,'reserved':0},stock)
        statement_path = self.company_b+'/customers/'+self.rep_customer+'/statement'
        report,_ = self.request(statement_path+'?from=2026-12-11&to=2026-12-11',rep)
        self.assertEqual({'from':'2026-12-11','to':'2026-12-11','opening':9500,'undated':0},report['period'])
        self.assertEqual([receipt],[row['ref'] for row in report['entries']])
        self.assertEqual(8500,report['balance'])
        printable = statement_path.removesuffix('/statement')+'/print?from=2026-12-11&to=2026-12-11'
        html,_ = self.request(printable,rep,api=False)
        for entry in ('رصيد أول الفترة','95.00 ج.م.','رصيد آخر الفترة','85.00 ج.م.','10.00 ج.م.',receipt):
            self.assertIn(entry,html)
        self.assertNotIn(line,html)
        self.request(statement_path+'?from=2026-12-12&to=2026-12-11',rep,status=400)
        waiting,_ = self.request(self.company_b+'/sales-documents/orders',rep,key=uuid4(),
                                 data={'customer':self.rep_customer,
                                       'lines':[{'product':self.rep_product,'qty':1,'expected_unit_price':4750}]})
        cancellable = self.company_b+'/orders/'+waiting['lines'][0]['id']
        self.request(cancellable+'/approve',owner,data={},key=uuid4())
        self.assertEqual('cancelled',self.request(cancellable+'/cancel',owner,data={},key=uuid4())[0]['status'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.read(db):
            self.assertEqual({'stock':6,'reserved':0},
                             self.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                         company,self.rep_product))

    def test_published_access_changes_apply_before_replay(self):
        rep = self.login('rep')
        company = self.company_b.split('/')[-1]
        config = master_access.defaults()
        config['profiles']['limited'] = {'name':'Sales only','base':'rep','write':['sales']}
        config['assignments'][self.rep_id] = 'limited'
        path = self.company_b+'/customers/'+self.rep_customer+'/receipts'
        key = uuid4()
        created,_ = self.request(path,rep,data={'amount':1000},key=key)
        self.assertEqual(-1000,created['balance'])
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("""INSERT INTO access_releases(company,version,config,actor)
                          SELECT company,1,%s,user_id FROM members WHERE company=%s AND role='owner'""",
                       (json.dumps(config),company))
        error,_ = self.request(path,rep,data={'amount':1000},key=key,status=403)
        self.assertEqual('profile_write_denied',error['error'])
        self.request(self.company_b+'/customers/'+self.office_customer+'/receipts',rep,
                     data={'amount':1000},key=uuid4(),status=403)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresCustodyReturnTests(unittest.TestCase):
    def setUp(self):
        self.case = PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp(custody=True)
        self.writers = self.case.configure_sales_writers()
        self.company = self.case.company_b.rsplit('/',1)[-1]
        self.line = self.case.custody_sale['lines'][0]['id']
        self.order = self.case.company_b+'/orders/'+self.line

    def stock(self):
        case = self.case
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
            total = case.pg.one(db,'SELECT stock,reserved FROM products WHERE company=%s AND id=%s',
                                self.company,case.rep_product)
            main = case.pg.one(db,'SELECT stock::bigint,reserved::bigint FROM sales_main_stock_check WHERE company=%s AND id=%s',
                               self.company,case.rep_product)
            custody = case.pg.rows(db,'SELECT rep,stock,reserved FROM stock_custody WHERE company=%s AND product=%s ORDER BY rep',
                                   self.company,case.rep_product)
            ledger = case.pg.rows(db,'SELECT rep,stock::bigint,reserved::bigint FROM sales_stock_custody_check '
                                     'WHERE company=%s AND product=%s ORDER BY rep',self.company,case.rep_product)
            self.assertEqual(custody,ledger)
            self.assertEqual(total['stock'],main['stock']+sum(r['stock'] for r in custody))
            self.assertEqual(total['reserved'],main['reserved']+sum(r['reserved'] for r in custody))
            return total['stock'],main['stock'],custody

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST') == '1','opt-in native Chromium test')
    def test_custody_return_to_representative_and_main_with_reconciliation(self):
        from playwright.sync_api import expect, sync_playwright
        from psycopg import sql
        from psycopg.conninfo import make_conninfo

        case = self.case
        rep, owner, outside, other = (case.login(name) for name in
                                      ('rep','approval','direct','custody-other'))
        before = self.stock()
        self.assertEqual((4,2,[{'rep':case.rep_id,'stock':2,'reserved':0}]),before)
        case.request(self.order+'/returns',outside,key=uuid4(),data={'qty':1},status=404)
        case.request(self.order+'/returns',other,key=uuid4(),data={'qty':1},status=404)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),
                                                  args=['--no-sandbox','--no-proxy-server'])
            page = browser.new_page()
            errors = []
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{case.server.server_port}/')
            page.locator('input[name=email]').fill('rep@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            orders = page.locator('section').filter(has=page.get_by_role('heading',name='أحدث 100 طلب',exact=True))
            row = orders.get_by_role('row').filter(has=page.get_by_role('cell',name=str(case.custody_sale['number']),exact=True))
            row.locator('input[name=qty]').fill('2')
            with page.expect_response(lambda r:r.url.endswith(self.order+'/returns') and r.request.method=='POST') as request:
                row.get_by_role('button',name='طلب مرتجع',exact=True).click()
            self.assertTrue(request.value.ok,request.value.text())
            first = request.value.json()
            self.assertEqual(9500,first['amount'])
            self.assertEqual(before,self.stock())
            self.assertEqual([],errors)
            page.close()
            page = browser.new_page()
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{case.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            returns = page.locator('section').filter(has=page.get_by_role('heading',name='مرتجعات البيع',exact=True))
            entry = returns.get_by_role('row').filter(has=page.get_by_role('cell',name=self.line[:8],exact=True))
            entry.get_by_role('button',name='اعتماد',exact=True).click()
            destination = entry.get_by_label('مكان الاستلام')
            expect(destination).to_have_value(case.rep_id)
            entry.get_by_label('الكمية الصالحة للبيع').fill('1')
            entry.get_by_role('button',name='تأكيد الاستلام',exact=True).click()
            with page.expect_popup() as popup:
                entry.get_by_role('link',name='طباعة المرتجع',exact=True).click()
            expect(popup.value.get_by_role('heading',name='مرتجع بيع',exact=True)).to_be_visible()
            expect(popup.value.get_by_text(first['id'],exact=True)).to_be_visible()
            popup.value.close()
            self.assertEqual([],errors)
            browser.close()
        self.assertEqual((5,2,[{'rep':case.rep_id,'stock':3,'reserved':0}]),self.stock())
        self.assertEqual([case.rep_id],[r['id'] for r in case.request(case.company_b,rep)[0]['return_locations']])
        second = case.request(self.order+'/returns',rep,key=uuid4(),data={'qty':1})[0]
        endpoint = case.company_b+'/returns/'+second['id']
        case.request(endpoint+'/approve',rep,key=uuid4(),data={},status=403)
        case.request(endpoint+'/approve',owner,key=uuid4(),data={})
        case.request(endpoint+'/receive',owner,key=uuid4(),data={'sellable_qty':1,'stock_destination':case.customer},status=404)
        # A corrupted materialized custody position must be detected before posting.
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute('UPDATE stock_custody SET stock=stock+1 WHERE company=%s AND product=%s AND rep=%s',
                       (self.company,case.rep_product,case.rep_id))
        key = uuid4()
        data = {'sellable_qty':1,'stock_destination':'main'}
        self.assertEqual('postgres_stock_reconciliation_required',
                         case.request(endpoint+'/receive',owner,key=key,data=data,status=409)[0]['error'])
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute('UPDATE stock_custody SET stock=stock-1 WHERE company=%s AND product=%s AND rep=%s',
                       (self.company,case.rep_product,case.rep_id))
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(
                sql.Identifier(case.schema,'outbox'),sql.Identifier(self.writers[self.company]['user'])))
        case.request(endpoint+'/receive',owner,key=key,data=data,status=503)
        self.assertEqual((5,2,[{'rep':case.rep_id,'stock':3,'reserved':0}]),self.stock())
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            self.assertEqual('approved',case.pg.one(db,'SELECT status FROM sales_returns WHERE id=%s',second['id'])['status'])
            self.assertIsNone(case.pg.one(db,'SELECT ref FROM journal WHERE company=%s AND ref=%s',self.company,second['id']))
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(
                sql.Identifier(case.schema,'outbox'),sql.Identifier(self.writers[self.company]['user'])))
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(case.request,endpoint+'/receive',owner,key=key,data=data) for _ in range(2)]
            one,two = [result.result()[0] for result in attempts]
        self.assertEqual(one,two)
        self.assertEqual((6,3,[{'rep':case.rep_id,'stock':3,'reserved':0}]),self.stock())
        last = case.request(self.order+'/returns',rep,key=uuid4(),data={'qty':1})[0]
        last_endpoint = case.company_b+'/returns/'+last['id']
        case.request(last_endpoint+'/reject',owner,key=uuid4(),data={})
        last = case.request(self.order+'/returns',rep,key=uuid4(),data={'qty':1})[0]
        last_endpoint = case.company_b+'/returns/'+last['id']
        case.request(last_endpoint+'/approve',owner,key=uuid4(),data={})
        case.request(last_endpoint+'/receive',owner,key=uuid4(),
                     data={'sellable_qty':1,'stock_destination':case.other_rep})
        total,main,custody = self.stock()
        self.assertEqual((7,3),(total,main))
        self.assertEqual({case.rep_id:3,case.other_rep:1},{r['rep']:r['stock'] for r in custody})
        # A representative may view their assigned customer but not another rep's stock location.
        own_records = case.request(case.company_b,rep)[0]['sales_returns']
        self.assertIsNone(next(row['stock_rep'] for row in own_records if row['id']==last['id']))
        self.assertEqual([],case.request(case.company_b,other)[0]['sales_returns'])
        case.request(self.order+'/returns',rep,key=uuid4(),data={'qty':1},status=409)
        account = case.request(case.company_b+'/customers/'+case.rep_customer+'/statement',owner)[0]
        self.assertEqual(0,account['balance'])
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
            self.assertEqual([{'amount':9500,'debit':'SALES_RETURNS','credit':'AR'},
                              {'amount':4750,'debit':'SALES_RETURNS','credit':'AR'},
                              {'amount':4750,'debit':'SALES_RETURNS','credit':'AR'}],
                             case.pg.rows(db,"SELECT amount,debit,credit FROM journal WHERE company=%s AND kind='sale_return' ORDER BY source_sequence",
                                          self.company))
            self.assertEqual(1,case.pg.one(db,'SELECT SUM(qty-sellable_qty)::bigint AS damaged FROM sales_returns '
                                              "WHERE company=%s AND status='received'",self.company)['damaged'])
        dsn = make_conninfo(case.dsn,**self.writers[case.company])
        with closing(case.pg.connect(dsn,case.schema)) as db,case.pg.write(db):
            db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
            self.assertEqual(0,db.execute('UPDATE stock_custody SET stock=stock+1 WHERE company=%s',
                                          (self.company,)).rowcount)

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST') == '1','opt-in native Chromium test')
    def test_custody_sale_create_reserve_cancel_deliver_and_return(self):
        from playwright.sync_api import expect, sync_playwright
        from psycopg import sql

        case = self.case
        rep, owner, other, outside = (case.login(name) for name in
                                      ('rep','approval','custody-other','direct'))
        path = case.company_b+'/sales-documents/orders'
        body = {'customer':case.rep_customer,'stock_source':case.rep_id,
                'lines':[{'product':case.rep_product,'qty':2,'expected_unit_price':4750}]}
        self.assertEqual((4,2,[{'rep':case.rep_id,'stock':2,'reserved':0}]),self.stock())
        case.request(path,rep,key=uuid4(),data={**body,'stock_source':case.other_rep},status=404)
        case.request(path,other,key=uuid4(),data=body,status=404)
        case.request(path,outside,key=uuid4(),data=body,status=404)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),
                                                  args=['--no-sandbox','--no-proxy-server'])
            page = browser.new_page()
            errors = []
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{case.server.server_port}/')
            page.locator('input[name=email]').fill('rep@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            composer = page.locator('.sales-composer').filter(has=page.get_by_role('heading',name='طلب جديد',exact=True))
            composer.locator('select[name=stock_source]').select_option(case.rep_id)
            composer.locator('.sale-product').filter(has_text='متاح 2').get_by_role(
                'button',name='+ إضافة',exact=True).click()
            composer.locator('input[name=qty]').fill('2')
            composer.get_by_role('button',name='مراجعة وحفظ',exact=True).click()
            with page.expect_response(lambda r:r.url.endswith(path) and r.request.method=='POST') as event:
                composer.get_by_role('button',name='تأكيد الحفظ',exact=True).click()
            self.assertTrue(event.value.ok,event.value.text())
            first = event.value.json()
            self.assertEqual(case.rep_product,first['lines'][0]['product'])
            self.assertEqual('waiting',first['status'])
            self.assertEqual([],errors)
            browser.close()
        second = case.request(path,rep,key=uuid4(),data=body)[0]
        paths = [case.company_b+'/orders/'+item['lines'][0]['id'] for item in (first,second)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = [pool.submit(case.request,p+'/approve',owner,key=uuid4(),data={},status=(200,409)) for p in paths]
            replies = [f.result()[0] for f in attempts]
        self.assertEqual(['preparing','stock_short'],sorted(r.get('status',r.get('error')) for r in replies))
        self.assertEqual((4,2,[{'rep':case.rep_id,'stock':2,'reserved':2}]),self.stock())
        winner = next(i for i,r in enumerate(replies) if r.get('status')=='preparing')
        case.request(paths[winner]+'/cancel',owner,key=uuid4(),data={})
        self.assertEqual((4,2,[{'rep':case.rep_id,'stock':2,'reserved':0}]),self.stock())
        delivery = paths[1-winner]
        for action in ('approve','ready','ship'):
            case.request(delivery+'/'+action,owner,key=uuid4(),data={})
        writer = sql.Identifier(self.writers[self.company]['user'])
        outbox = sql.Identifier(case.schema,'outbox')
        key = uuid4()
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,writer))
        case.request(delivery+'/deliver',rep,key=key,data={'receipt_amount':1000},status=503)
        self.assertEqual((4,2,[{'rep':case.rep_id,'stock':2,'reserved':2}]),self.stock())
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,writer))
        posted = case.request(delivery+'/deliver',rep,key=key,data={'receipt_amount':1000})[0]
        self.assertEqual(posted,case.request(delivery+'/deliver',rep,key=key,data={'receipt_amount':1000})[0])
        self.assertEqual('invoiced',posted['status'])
        self.assertEqual((2,2,[{'rep':case.rep_id,'stock':0,'reserved':0}]),self.stock())
        returned = case.request(delivery+'/returns',rep,key=uuid4(),data={'qty':2})[0]
        endpoint = case.company_b+'/returns/'+returned['id']
        case.request(endpoint+'/approve',owner,key=uuid4(),data={})
        case.request(endpoint+'/receive',owner,key=uuid4(),data={'sellable_qty':1})
        self.assertEqual((3,2,[{'rep':case.rep_id,'stock':1,'reserved':0}]),self.stock())
        self.assertEqual(18000,case.request(case.company_b+'/customers/'+case.rep_customer+'/statement',owner)[0]['balance'])
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
            self.assertEqual({'debit':'REP_CUSTODY','credit':'AR','amount':1000},
                             case.pg.one(db,'SELECT debit,credit,amount FROM journal WHERE company=%s AND ref=%s',
                                         self.company,posted['receipt']['id']))

    def test_custody_direct_and_quote_conversion_keep_location_and_amount(self):
        case = self.case
        rep, owner = case.login('rep'),case.login('approval')
        # Publish a synthetic direct-sales flow in the disposable fixture. The
        # application configuration writer is a separate runtime parity gap.
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute("""INSERT INTO flows(company,version,approval,actor,created,fulfillment)
                          SELECT company,MAX(version)+1,0,MIN(actor),CURRENT_TIMESTAMP,0
                          FROM flows WHERE company=%s GROUP BY company""",(self.company,))
        body = {'customer':case.rep_customer,'stock_source':case.rep_id,
                'lines':[{'product':case.rep_product,'qty':1,'expected_unit_price':4750}]}
        path = case.company_b+'/sales-documents/orders'
        first = case.request(path,rep,key=uuid4(),data={**body,'receipt_amount':500})[0]
        self.assertEqual(('invoiced',4750),(first['status'],first['total']))
        quote = case.request(case.company_b+'/sales-documents/quotations',rep,key=uuid4(),
                             data={k:v for k,v in body.items() if k!='stock_source'})[0]
        quote_path = case.company_b+'/quotations/'+quote['lines'][0]['id']+'/convert'
        key = uuid4()
        second = case.request(quote_path,rep,key=key,data={'stock_source':case.rep_id})[0]
        self.assertEqual(('invoiced',4750),(second['status'],second['total']))
        self.assertEqual(second,case.request(quote_path,rep,key=key,data={'stock_source':case.rep_id})[0])
        self.assertEqual((2,2,[{'rep':case.rep_id,'stock':0,'reserved':0}]),self.stock())
        case.request(path,rep,key=uuid4(),data=body,status=409)
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
            self.assertEqual([{'stock_rep':case.rep_id,'total':4750}]*2,case.pg.rows(db,
                'SELECT stock_rep,total FROM orders WHERE company=%s AND id IN (%s,%s)',
                self.company,first['lines'][0]['id'],second['lines'][0]['id']))
        self.assertEqual(28000,case.request(case.company_b+'/customers/'+case.rep_customer+'/statement',owner)[0]['balance'])


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresStockTransferTests(unittest.TestCase):
    def setUp(self, *, keep_snapshot=False):
        self.case=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp(custody=True,keep_snapshot=keep_snapshot)
        self.writers=self.case.configure_sales_writers()
        self.company=self.case.company_b.rsplit('/',1)[-1]
        self.path=self.case.company_b+'/stock-transfers'
        self.owner=self.case.login('approval')
        self.rep=self.case.login('rep')
        self.other=self.case.login('custody-other')

    def balances(self):
        case=self.case
        company,product=self.company,case.rep_product
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
            total=case.pg.one(db,'SELECT stock FROM products WHERE company=%s AND id=%s',company,product)['stock']
            main=case.pg.one(db,'SELECT stock::bigint FROM sales_main_stock_check WHERE company=%s AND id=%s',company,product)['stock']
            custody=case.pg.one(db,'SELECT stock FROM stock_custody WHERE company=%s AND product=%s AND rep=%s',
                                company,product,case.rep_id)['stock']
            transit=case.pg.one(db,'SELECT COALESCE(SUM(qty),0)::bigint AS qty FROM sales_stock_transit_check WHERE company=%s AND product=%s',
                                 company,product)['qty']
            self.assertEqual(total,main+custody+transit)
            return total,main,custody,transit

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in native Chromium test')
    def test_company_bound_transfer_concurrency_partial_receive_recover_and_return(self):
        from playwright.sync_api import expect, sync_playwright
        from psycopg import sql
        from psycopg.conninfo import make_conninfo

        case=self.case
        body={'product':case.rep_product,'rep':case.rep_id,'direction':'issue','qty':2}
        self.assertEqual((4,2,2,0),self.balances())
        case.request(self.path,self.rep,key=uuid4(),data=body,status=403)
        case.request(self.path,self.other,key=uuid4(),data={**body,'direction':'return'},status=404)
        origin=f'http://127.0.0.1:{case.server.server_port}/'
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),
                                                args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(origin)
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('section').filter(has=page.get_by_role('heading',name='تحويلات المخزون والعهد',exact=True))
            request=panel.locator('form').filter(has=page.get_by_role('button',name='تسجيل تحويل',exact=True))
            request.locator('select[name=rep]').select_option(case.rep_id)
            request.locator('select[name=product]').select_option(case.rep_product)
            request.locator('input[name=qty]').fill('2')
            with page.expect_response(lambda r:r.url.endswith(self.path) and r.request.method=='POST') as response:
                request.get_by_role('button',name='تسجيل تحويل',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            first=response.value.json()
            self.assertEqual('pending',first['status'])
            second=case.request(self.path,self.owner,key=uuid4(),data=body)[0]
            refs=[first['id'],second['id']]
            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes=[pool.submit(case.request,self.path+'/'+r+'/approve',self.owner,
                                      key=uuid4(),data={},status=(200,409)) for r in refs]
                outcomes=[result.result()[0] for result in outcomes]
            self.assertEqual(['in_transit','stock_short'],sorted(r.get('status',r.get('error')) for r in outcomes))
            winner=next(i for i,r in enumerate(outcomes) if r.get('status')=='in_transit')
            endpoint=self.path+'/'+refs[winner]
            case.request(self.path+'/'+refs[1-winner]+'/reject',self.owner,key=uuid4(),data={})
            self.assertEqual((4,0,2,2),self.balances())
            case.request(endpoint+'/receive',self.other,key=uuid4(),data={'qty':1},status=404)
            case.request(endpoint+'/receive',self.owner,key=uuid4(),data={'qty':1},status=403)
            case.request(endpoint+'/receive',self.rep,key=uuid4(),data={'qty':3},status=409)

            page.close()
            page=browser.new_page()
            page.goto(origin)
            page.locator('input[name=email]').fill('rep@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('section').filter(has=page.get_by_role('heading',name='تحويلات المخزون والعهد',exact=True))
            row=panel.get_by_role('row').filter(has=page.get_by_role('cell',name=refs[winner][:8],exact=True))
            row.get_by_role('spinbutton',name='الكمية',exact=True).fill('1')
            with page.expect_response(lambda r:r.url.endswith(endpoint+'/receive') and r.request.method=='POST') as response:
                row.get_by_role('button',name='تأكيد الاستلام',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            self.assertEqual('partial',response.value.json()['status'])
            expect(row.get_by_role('cell',name='متبقي في الطريق',exact=True)).to_be_visible()
            browser.close()
        self.assertEqual((4,0,3,1),self.balances())
        self.assertEqual([],case.request(self.path,self.other)[0])
        writer=sql.Identifier(self.writers[self.company]['user'])
        outbox=sql.Identifier(case.schema,'outbox')
        key=uuid4()
        data={'qty':1,'note':'Synthetic recovery'}
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,writer))
        case.request(endpoint+'/recover',self.owner,key=key,data=data,status=503)
        self.assertEqual((4,0,3,1),self.balances())
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,writer))
        recovered=case.request(endpoint+'/recover',self.owner,key=key,data=data)[0]
        self.assertEqual(recovered,case.request(endpoint+'/recover',self.owner,key=key,data=data)[0])
        self.assertEqual(('closed',0),(recovered['status'],recovered['remaining']))
        self.assertEqual((4,1,3,0),self.balances())
        returned=case.request(self.path,self.rep,key=uuid4(),data={**body,'direction':'return'})[0]
        case.request(self.path+'/'+returned['id']+'/approve',self.owner,key=uuid4(),data={})
        self.assertEqual((4,3,1,0),self.balances())
        dsn=make_conninfo(case.dsn,**self.writers[case.company])
        with closing(case.pg.connect(dsn,case.schema)) as db,case.pg.write(db):
            db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
            self.assertIsNone(case.pg.one(db,'SELECT id FROM stock_transfers WHERE id=%s',returned['id']))

    def test_company_bound_schedule_revision_and_replay(self):
        case=self.case
        body={'product':case.rep_product,'rep':case.rep_id,'direction':'issue','qty':2,
              'expected_on':'2026-12-15'}
        initial=self.balances()
        ref=case.request(self.path,self.owner,key=uuid4(),data=body)[0]['id']
        endpoint=self.path+'/'+ref+'/schedule'
        data={'expected_on':'2026-12-16','revision':0}
        case.request(endpoint,self.rep,key=uuid4(),data=data,status=403)
        key=uuid4()
        changed=case.request(endpoint,self.owner,key=key,data=data)[0]
        self.assertEqual({'id':ref,'expected_on':'2026-12-16','revision':1},changed)
        self.assertEqual(changed,case.request(endpoint,self.owner,key=key,data=data)[0])
        case.request(endpoint,self.owner,key=uuid4(),data=data,status=409)
        self.assertEqual(initial,self.balances())
        case.request(self.path+'/'+ref+'/approve',self.owner,key=uuid4(),data={})
        case.request(self.path+'/'+ref+'/receive',self.rep,key=uuid4(),data={'qty':1})
        partial=self.balances()
        cleared=case.request(endpoint,self.owner,key=uuid4(),data={'expected_on':None,'revision':1})[0]
        self.assertEqual(2,cleared['revision'])
        self.assertIsNone(cleared['expected_on'])
        self.assertEqual(partial,self.balances())
        case.request(self.path+'/'+ref+'/receive',self.rep,key=uuid4(),data={'qty':1})
        case.request(endpoint,self.owner,key=uuid4(),data={'expected_on':'2026-12-17','revision':2},status=409)
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
            events=case.pg.rows(db,"""SELECT o.payload FROM audit a JOIN outbox o ON o.id=a.id
                 WHERE a.company=%s AND a.subject=%s AND a.action='stock_dispatch.rescheduled' ORDER BY a.id""",
                 self.company,ref)
        self.assertEqual(2,len(events))
        self.assertEqual(['2026-12-15','2026-12-16'],[json.loads(e['payload'])['previous_expected_on'] for e in events])

    def test_company_bound_dispatch_incident_review_replay_and_report(self):
        case=self.case
        body={'product':case.rep_product,'rep':case.rep_id,'direction':'issue','qty':2}
        ref=case.request(self.path,self.owner,key=uuid4(),data=body)[0]['id']
        case.request(self.path+'/'+ref+'/approve',self.owner,key=uuid4(),data={})
        endpoint=self.path+'/'+ref+'/incidents'
        self.assertEqual((4,0,2,2),self.balances())
        case.request(endpoint,self.other,key=uuid4(),data={'qty':1,'reason':'wrong rep'},status=404)
        case.request(endpoint,self.rep,key=uuid4(),data={'qty':3,'reason':'over limit'},status=409)
        key=uuid4()
        body={'qty':2,'reason':'synthetic difference'}
        first=case.request(endpoint,self.rep,key=key,data=body)[0]
        self.assertEqual(first,case.request(endpoint,self.rep,key=key,data=body)[0])
        case.request(endpoint,self.rep,key=uuid4(),data=body,status=409)
        self.assertEqual((4,0,2,2),self.balances())
        self.assertEqual(first['id'],case.request(endpoint+'?page=1',self.rep)[0]['items'][0]['id'])
        case.request(endpoint,self.other,status=404)
        detail=endpoint+'/'+first['id']
        case.request(detail,self.other,status=404)
        case.request(detail+'/approve',self.rep,key=uuid4(),data={'qty':1,'reason':'denied'},status=403)
        case.request(self.path+'/'+ref+'/receive',self.rep,key=uuid4(),data={'qty':1})
        case.request(detail+'/approve',self.owner,key=uuid4(),data={'qty':2,'reason':'too much'},status=409)
        key=uuid4()
        body={'qty':1,'reason':'confirmed loss'}
        from psycopg import sql
        writer=sql.Identifier(self.writers[self.company]['user'])
        outbox=sql.Identifier(case.schema,'outbox')
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,writer))
        before=self.balances()
        case.request(detail+'/approve',self.owner,key=key,data=body,status=503)
        self.assertEqual(before,self.balances())
        self.assertEqual('pending',case.request(detail,self.owner)[0]['item']['status'])
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,writer))
        result=case.request(detail+'/approve',self.owner,key=key,data=body)[0]
        self.assertEqual(result,case.request(detail+'/approve',self.owner,key=key,data=body)[0])
        case.request(detail+'/approve',self.owner,key=uuid4(),data=body,status=409)
        self.assertEqual((3,0,3,0),self.balances())
        self.assertEqual('approved',case.request(detail,self.owner)[0]['item']['status'])
        report=case.company_b+'/stock-dispatch-incident-report'
        case.request(report,self.rep,status=403)
        report_data=case.request(report+'?status=approved',self.owner)[0]
        self.assertEqual(1,report_data['totals']['settled_qty'])
        # A second dispatch can be dismissed after its remaining quantity reaches zero.
        # Use a return to replenish main stock first.
        ret=case.request(self.path,self.rep,key=uuid4(),data={'product':case.rep_product,'rep':case.rep_id,'direction':'return','qty':1})[0]['id']
        case.request(self.path+'/'+ret+'/approve',self.owner,key=uuid4(),data={})
        ref2=case.request(self.path,self.owner,key=uuid4(),data={'product':case.rep_product,'rep':case.rep_id,'direction':'issue','qty':1})[0]['id']
        case.request(self.path+'/'+ref2+'/approve',self.owner,key=uuid4(),data={})
        endpoint2=self.path+'/'+ref2+'/incidents'
        second=case.request(endpoint2,self.rep,key=uuid4(),data={'qty':1,'reason':'late'})[0]['id']
        case.request(self.path+'/'+ref2+'/receive',self.rep,key=uuid4(),data={'qty':1})
        before=self.balances()
        dismissed=case.request(endpoint2+'/'+second+'/dismiss',self.owner,key=uuid4(),data={'reason':'arrived'})[0]
        self.assertEqual(('dismissed',0,0),(dismissed['status'],dismissed['settled_qty'],dismissed['remaining']))
        self.assertEqual(before,self.balances())

    def test_dispatch_history_overdue_worker_and_csv(self):
        from datetime import datetime, timedelta
        from madar import postgres_dispatch_overdue, reports
        case=self.case
        yesterday=(datetime.now(reports.CAIRO).date()-timedelta(days=1)).isoformat()
        ref=case.request(self.path,self.owner,key=uuid4(),data={'product':case.rep_product,'rep':case.rep_id,
                         'direction':'issue','qty':2,'expected_on':yesterday})[0]['id']
        case.request(self.path+'/'+ref+'/approve',self.owner,key=uuid4(),data={})
        path=self.path+'/history?schedule=late'
        self.assertIn(ref,[r['id'] for r in case.request(path,self.rep)[0]['items']])
        self.assertNotIn(ref,[r['id'] for r in case.request(path,self.other)[0]['items']])
        case.request(self.path+'/history?page=0',self.owner,status=400)
        before=self.balances()
        from psycopg.conninfo import make_conninfo
        from madar import postgres_tenant
        foreign=case.company_a.rsplit('/',1)[-1]
        scoped=case.provision_company_writer(postgres_dispatch_overdue.bind,self.company)
        config=case.database.parent/'overdue-worker.json'
        config.touch(mode=0o600)
        config.write_text(json.dumps({self.company:scoped}))
        worker=postgres_dispatch_overdue.CompanyOverdueWorker(case.dsn,case.schema,self.company,config)
        login=make_conninfo(case.dsn,**scoped)
        with closing(case.pg.connect(login,case.schema)) as db:
            with self.assertRaises(PermissionError):
                with postgres_tenant.tenant_transaction(db,case.schema,foreign,writable=True):pass
            for statement,args in (('SELECT id FROM users',()),
                                   ('SELECT * FROM stock_dispatch_collect_overdue(%s)',(foreign,))):
                with self.assertRaises(case.pg.DatabaseError) as denied:
                    with postgres_tenant.tenant_transaction(db,case.schema,self.company,writable=True):
                        db.execute(statement,args)
                self.assertEqual('42501',denied.exception.sqlstate)
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=list(pool.map(lambda _:worker.collect(),range(2)))
        self.assertEqual(1,sum(outcomes))
        self.assertEqual(before,self.balances())
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
            alerts=case.pg.rows(db,'SELECT a.event_id,o.event FROM stock_dispatch_overdue_alerts a JOIN outbox o ON o.id=a.event_id WHERE a.company=%s AND a.transfer=%s',self.company,ref)
            self.assertEqual(['stock_dispatch.overdue'],[a['event'] for a in alerts])
        # Exercise the actual server worker, with a new overdue schedule revision.
        changed=(datetime.now(reports.CAIRO).date()-timedelta(days=2)).isoformat()
        case.request(self.path+'/'+ref+'/schedule',self.owner,key=uuid4(),
                     data={'expected_on':changed,'revision':0})
        case.stop()
        with patch.dict(os.environ,{'MADAR_STAGING_DISPATCH_OVERDUE':'1'}):
            case.start(sales_write_config=case.database.parent/'company-sales.json',overdue_worker_config=config)
            deadline=monotonic()+8
            while monotonic()<deadline:
                with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.read(db):
                    alert=case.pg.one(db,'SELECT event_id FROM stock_dispatch_overdue_alerts WHERE company=%s AND transfer=%s AND schedule_revision=1',
                                      self.company,ref)
                if alert is not None:
                    break
                sleep(0.1)
            self.assertIsNotNone(alert)
        self.assertEqual(before,self.balances())
        case.request(self.path+'/'+ref+'/incidents',self.rep,key=uuid4(),data={'qty':1,'reason':'=synthetic'})
        report=case.company_b+'/stock-dispatch-incident-report.csv'
        case.request(report,self.rep,status=403)
        csv=case.request(report,self.owner)[0]
        self.assertIn(ref,csv)
        self.assertIn("'=synthetic",csv)
        case.request(self.path+'/'+ref+'/receive',self.rep,key=uuid4(),data={'qty':2})
        self.assertNotIn(ref,[r['id'] for r in case.request(path,self.owner)[0]['items']])
        self.assertEqual(0,worker.collect())

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in native Chromium test')
    def test_browser_dispatch_schedule_incident_and_report(self):
        from playwright.sync_api import expect, sync_playwright
        case=self.case
        ref=case.request(self.path,self.owner,key=uuid4(),data={
            'product':case.rep_product,'rep':case.rep_id,'direction':'issue','qty':2,
        })[0]['id']
        case.request(self.path+'/'+ref+'/approve',self.owner,key=uuid4(),data={})
        origin=f'http://127.0.0.1:{case.server.server_port}/'
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),
                                                args=['--no-sandbox','--no-proxy-server'])
            errors=[]
            def login(name):
                page=browser.new_page()
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(origin)
                page.locator('input[name=email]').fill(name+'@example.test')
                page.locator('input[name=password]').fill(PASSWORD)
                page.get_by_role('button',name='دخول',exact=True).click()
                return page
            def transfer_row(page):
                panel=page.locator('section').filter(has=page.get_by_role('heading',name='تحويلات المخزون والعهد',exact=True))
                return panel.get_by_role('row').filter(has=page.get_by_role('cell',name=ref[:8],exact=True)).filter(visible=True)
            owner=login('approval')
            row=transfer_row(owner)
            row.locator('input[name=expected_on]').fill('2026-12-20')
            with owner.expect_response(lambda r:r.url.endswith('/schedule') and r.request.method=='POST') as response:
                row.get_by_role('button',name='حفظ الموعد',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            expect(row.get_by_role('cell',name='2026-12-20',exact=True)).to_be_visible()
            owner.close()
            rep=login('rep')
            row=transfer_row(rep)
            row.get_by_role('spinbutton',name='الكمية اللي ماوصلتش',exact=True).fill('1')
            row.get_by_label('تفاصيل الفرق',exact=True).fill('Synthetic browser incident')
            with rep.expect_response(lambda r:r.url.endswith('/incidents') and r.request.method=='POST') as response:
                row.get_by_role('button',name='إرسال البلاغ',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            incident=response.value.json()['id']
            rep.close()
            owner=login('approval')
            report=owner.locator('section').filter(has=owner.get_by_role('heading',name='تقرير فروق الاستلام',exact=True))
            report.get_by_role('row').filter(has_text='Synthetic browser incident').get_by_role('button',name='فتح البلاغ',exact=True).click()
            dialog=owner.get_by_role('dialog')
            dialog.get_by_label('سبب اعتماد التسوية',exact=True).fill('Synthetic loss confirmed')
            with owner.expect_response(lambda r:r.url.endswith('/incidents/'+incident+'/approve') and r.request.method=='POST') as response:
                dialog.get_by_role('button',name='اعتماد التسوية',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            expect(report.get_by_role('row').filter(has_text='Synthetic browser incident')).to_contain_text('Synthetic loss confirmed')
            expect(report.get_by_role('link',name='تصدير CSV')).to_be_visible()
            self.assertEqual([],errors)
            browser.close()
        self.assertEqual((3,0,2,1),self.balances())

    def test_company_bound_stock_batch_is_atomic_and_direct_policy_dispatches(self):
        case=self.case
        with closing(case.pg.connect(case.dsn,case.schema)) as db,case.pg.write(db):
            product=case.pg.one(db,'SELECT id FROM products WHERE company=%s AND id<>%s',self.company,case.rep_product)['id']
            db.execute("""INSERT INTO stock_transfer_settings(company,approval) VALUES (%s,0)
                          ON CONFLICT(company) DO UPDATE SET approval=0""",(self.company,))
        path=self.path+'/batch'
        body={'rep':case.rep_id,'direction':'issue','items':[{'product':case.rep_product,'qty':1},{'product':product,'qty':99}]}
        before=case.request(self.path,self.owner)[0]
        case.request(path,self.owner,key=uuid4(),data=body,status=409)
        self.assertEqual(before,case.request(self.path,self.owner)[0])
        self.assertEqual((4,2,2,0),self.balances())
        body['items'][1]['qty']=1
        key=uuid4()
        result=case.request(path,self.owner,key=key,data=body)[0]
        self.assertEqual(result,case.request(path,self.owner,key=key,data=body)[0])
        self.assertEqual(2,result['count'])
        self.assertEqual(['in_transit']*2,[r['status'] for r in result['transfers']])
        self.assertEqual((4,1,2,1),self.balances())
        receipt=self.path+'/'+result['transfers'][0]['id']+'/receive'
        receive_key=uuid4()
        received=case.request(receipt,self.rep,key=receive_key,data={'qty':1})[0]
        self.assertEqual(('posted',0),(received['status'],received['remaining']))
        self.assertEqual(received,case.request(receipt,self.rep,key=receive_key,data={'qty':1})[0])
        self.assertEqual((4,1,3,0),self.balances())
        sale=case.request(case.company_b+'/sales-documents/orders',self.rep,key=uuid4(),data={
            'customer':case.rep_customer,'stock_source':case.rep_id,
            'lines':[{'product':case.rep_product,'qty':2,'expected_unit_price':4750}],
        })[0]
        case.request(case.company_b+'/orders/'+sale['lines'][0]['id']+'/approve',self.owner,key=uuid4(),data={})
        case.request(self.path,self.rep,key=uuid4(),data={
            'direction':'return','rep':case.rep_id,'product':case.rep_product,'qty':2,
        },status=409)
        self.assertEqual((4,1,3,0),self.balances())


class PostgresInventoryCountTests(unittest.TestCase):
    def setUp(self):
        self.fixture = PostgresStockTransferTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp(keep_snapshot=True)
        self.case = self.fixture.case
        self.company = self.fixture.company
        self.owner, self.rep, self.other = self.fixture.owner,self.fixture.rep,self.fixture.other
        self.main = self.case.company_b+'/products/'+self.case.rep_product+'/inventory-counts'
        self.custody = self.case.company_b+'/stock-custody/'+self.case.rep_id+'/products/'+self.case.rep_product+'/counts'

    def record(self,path,actor,counted,key=None):
        snapshot = self.case.request(path,actor)[0]['position']
        body = {'expected':snapshot['expected'],'movement_revision':snapshot['movement_revision'],
                'counted':counted,'note':'Synthetic count'}
        ident = self.case.request(path,actor,key=key or uuid4(),data=body)[0]
        return ident,body

    def test_count_adjust_close_replay_and_scope(self):
        from psycopg import sql
        c=self.case
        self.assertEqual((4,2,2,0),self.fixture.balances())
        self.assertEqual({'expected':2,'reserved':0,'movement_revision':2},c.request(self.main,self.owner)[0]['position'])
        self.assertEqual({'expected':2,'reserved':0,'movement_revision':2},c.request(self.custody,self.rep)[0]['position'])
        c.request(self.main,self.rep,status=403)
        c.request(self.custody,self.other,status=404)
        c.request(self.custody,self.rep,key=uuid4(),data={'counted':3},status=400)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute('INSERT INTO product_reference_costs(company,product,unit_cost,revision) VALUES (%s,%s,1250,1) ON CONFLICT(company,product) DO UPDATE SET unit_cost=1250',
                       (self.company,c.rep_product))
        valuation=c.company_b+'/inventory-valuation'
        c.request(valuation,self.rep,status=403)
        self.assertEqual('5000',next(p['value'] for p in c.request(valuation,self.owner)[0]['items'] if p['id']==c.rep_product))
        key=uuid4()
        count,body=self.record(self.custody,self.rep,3,key)
        self.assertEqual(count,c.request(self.custody,self.rep,key=key,data=body)[0])
        c.request(self.custody+'/'+count['id']+'/adjust',self.rep,key=uuid4(),data={'reason':'No'},status=403)
        pending=c.request(c.company_b+'/stock-custody-counts',self.owner)[0]
        self.assertEqual(1,pending['count'])
        c.request(c.company_b+'/stock-custody-counts',self.rep,status=403)
        review=self.custody+'/'+count['id']+'/adjust'
        writer=sql.Identifier(self.fixture.writers[self.company]['user'])
        outbox=sql.Identifier(c.schema,'outbox')
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,writer))
        key=uuid4()
        c.request(review,self.owner,key=key,data={'reason':'Verified count'},status=503)
        self.assertEqual((4,2,2,0),self.fixture.balances())
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,writer))
        result=c.request(review,self.owner,key=key,data={'reason':'Verified count'})[0]
        self.assertEqual(result,c.request(review,self.owner,key=key,data={'reason':'Verified count'})[0])
        self.assertEqual((5,2,3,0),self.fixture.balances())
        self.assertEqual(0,c.request(c.company_b+'/stock-custody-counts',self.owner)[0]['count'])
        self.assertEqual(3,c.request(self.custody,self.rep)[0]['position']['movement_revision'])
        old,_=self.record(self.main,self.owner,1)
        latest,_=self.record(self.main,self.owner,3)
        c.request(self.main+'/'+old['id']+'/adjust',self.owner,key=uuid4(),data={'reason':'Old'},status=409)
        c.request(self.main+'/'+old['id']+'/close',self.owner,key=uuid4(),data={'reason':'Superseded'})
        c.request(self.main+'/'+latest['id']+'/adjust',self.owner,key=uuid4(),data={'reason':'Verified'})
        self.assertEqual((6,3,3,0),self.fixture.balances())
        self.assertEqual('7500',next(p['value'] for p in c.request(valuation,self.owner)[0]['items'] if p['id']==c.rep_product))
        matched,_=self.record(self.main,self.owner,3)
        c.request(self.main+'/'+matched['id']+'/close',self.owner,key=uuid4(),data={'reason':'Matched'},status=409)
        c.request(self.main+'/'+count['id']+'/close',self.owner,key=uuid4(),data={'reason':'Wrong location'},status=404)
        c.request(self.main,self.case.login('direct'),status=404)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(3,c.pg.one(db,"SELECT count(*) AS n FROM outbox WHERE event IN ('inventory_count.adjusted','inventory_count.closed') AND payload::jsonb->>'company'=%s",self.company)['n'])
            self.assertEqual(2,c.pg.one(db,"SELECT count(*) AS n FROM inventory_count_reviews WHERE company=%s AND decision='adjust'",self.company)['n'])

    def test_stale_snapshot_and_reserved_guard(self):
        c=self.case
        old,body=self.record(self.main,self.owner,0)
        transfer=c.request(self.fixture.path,self.owner,key=uuid4(),data={'product':c.rep_product,'rep':c.rep_id,'direction':'issue','qty':1})[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[pool.submit(c.request,self.fixture.path+'/'+transfer['id']+'/approve',self.owner,key=uuid4(),data={},status=(200,409)),
                pool.submit(c.request,self.main+'/'+old['id']+'/adjust',self.owner,key=uuid4(),data={'reason':'Count'},status=(200,409))]
            outcomes=[r.result()[0] for r in results]
        self.assertEqual(1,sum('error' in r for r in outcomes))
        c.request(self.main,self.owner,key=uuid4(),data=body,status=409)
        # Exercise a reservation at the representative location: adjustment
        # must not consume stock reserved by a newly approved order.
        count,_=self.record(self.custody,self.rep,0)
        order=c.request(c.company_b+'/sales-documents/orders',self.rep,key=uuid4(),data={'customer':c.rep_customer,
             'stock_source':c.rep_id,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]})[0]
        c.request(c.company_b+'/orders/'+order['lines'][0]['id']+'/approve',self.owner,key=uuid4(),data={})
        snapshot=c.request(self.custody,self.rep)[0]
        self.assertEqual(1,snapshot['position']['reserved'])
        self.assertEqual('inventory_count_reserved',snapshot['items'][0]['adjustment_block'])
        self.assertEqual('inventory_count_reserved',c.request(self.custody+'/'+count['id']+'/adjust',self.owner,
            key=uuid4(),data={'reason':'Blocked'},status=409)[0]['error'])
        c.request(self.custody+'/'+count['id']+'/close',self.owner,key=uuid4(),data={'reason':'Count without settlement'})

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in native Chromium test')
    def test_browser_count_and_review(self):
        from playwright.sync_api import sync_playwright, expect
        c=self.case
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("UPDATE products SET name='Synthetic Count Browser Product' WHERE company=%s AND id=%s",(self.company,c.rep_product))
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('section').filter(has=page.get_by_role('heading',name='الجرد وتسوية الفروق',exact=True))
            panel.locator('select[name=product]').select_option(c.rep_product)
            panel.get_by_role('button',name='فتح سجل الجرد').click()
            panel.get_by_role('button',name='بدء الجرد').click()
            panel.locator('input[name=counted]').fill('1')
            with page.expect_response(lambda r:r.url.endswith(self.main) and r.request.method=='POST') as response:
                panel.get_by_role('button',name='حفظ نتيجة الجرد').click()
            self.assertTrue(response.value.ok,response.value.text())
            ident=response.value.json()['id']
            panel.get_by_text('اعتماد تسوية الكمية',exact=True).first.click()
            panel.locator('details[open] input[name=reason]').fill('Verified synthetic count')
            old_panel=panel.element_handle()
            with page.expect_response(lambda r:r.url.endswith('/'+ident+'/adjust') and r.request.method=='POST') as response:
                panel.get_by_role('button',name='اعتماد تسوية الكمية',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            page.wait_for_function('(node) => !node.isConnected',arg=old_panel)
            expect(page.get_by_role('heading',name='الجرد وتسوية الفروق',exact=True)).to_be_visible()
            panel.locator('select[name=product]').select_option(c.rep_product)
            panel.get_by_role('button',name='فتح كشف الحركة').click()
            expect(panel.get_by_role('cell',name='تسوية جرد',exact=True)).to_be_visible()
            reconciliation=page.locator('section').filter(has=page.get_by_role('heading',name='مطابقة أرصدة وحجوزات المخزون',exact=True))
            reconciliation.get_by_role('button',name='فحص سلامة المخزون').click()
            expect(reconciliation.get_by_text('لم تظهر فروق في نطاق الفحص.',exact=True)).to_be_visible()
            product_name=panel.locator('select[name=product] option:checked').inner_text()
            valuation=page.locator('section').filter(has=page.get_by_role('heading',name='تقييم المخزون بالتكلفة المرجعية',exact=True))
            valuation.get_by_role('button',name='عرض التقييم').click()
            row=valuation.get_by_role('row').filter(has=page.get_by_role('cell',name=product_name,exact=True))
            row.get_by_text('تعديل التكلفة',exact=True).click()
            row.locator('input[name=cost]').fill('12.50')
            with page.expect_response(lambda r:r.url.endswith('/'+c.rep_product+'/reference-cost') and r.request.method=='POST') as response:
                row.get_by_role('button',name='حفظ التكلفة').click()
            self.assertTrue(response.value.ok,response.value.text())
            transfer=page.locator('section').filter(has=page.get_by_role('heading',name='تحويلات المخزون والعهد',exact=True))
            transfer.locator('select[name=approval]').select_option('no')
            with page.expect_response(lambda r:r.url.endswith('/stock-transfer-settings') and r.request.method=='POST') as response:
                transfer.get_by_role('button',name='حفظ طريقة الترحيل').click()
            self.assertTrue(response.value.ok,response.value.text())
            browser.close()
        self.assertEqual((3,1,2,0),self.fixture.balances())

    def test_stock_reconciliation_matches_legacy_and_detects_drift(self):
        c=self.case
        path=c.company_b+'/stock-reconciliation'
        clean=c.request(path,self.owner)[0]
        self.assertEqual((2,0),(clean['checked_products'],clean['difference_count']))
        c.request(path,self.rep,status=403)
        c.request(path,self.case.login('direct'),status=404)
        c.request(path+'?page=0',self.owner,status=400)
        count,_=self.record(self.main,self.owner,3)
        c.request(self.main+'/'+count['id']+'/adjust',self.owner,key=uuid4(),data={'reason':'Verified'})
        self.assertEqual(0,c.request(path,self.owner)[0]['difference_count'])
        # Introduce a synthetic discrepancy in the materialized total, not in
        # the source documents. Read-only reconciliation must detect it.
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute('UPDATE products SET stock=stock+2 WHERE company=%s AND id=%s',(self.company,c.rep_product))
        report=c.request(path,self.owner)[0]
        self.assertEqual({'location_stock':1,'total_stock':1},report['counts'])
        self.assertEqual([(3,5),(5,7)],sorted((i['expected'],i['actual']) for i in report['issues']))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(7,c.pg.one(db,'SELECT stock FROM products WHERE company=%s AND id=%s',self.company,c.rep_product)['stock'])

    def test_inventory_ledger_snapshot_parity_and_adjustment(self):
        c=self.case
        endpoint=c.company_b+'/products/'+c.rep_product+'/inventory-ledger'
        # The imported fixture contains the actual opening, transfer, receive
        # and custody sale. Read the SQLite snapshot with the shared reporter.
        import sqlite3
        from madar import inventory_ledger
        from datetime import datetime
        from madar.reports import CAIRO
        today=datetime.now(CAIRO).date().isoformat()
        period='from='+today+'&to='+today
        for location,actor in [('all',self.owner),('main',self.owner),(c.rep_id,self.rep)]:
            query=period+'&location='+location
            actual=c.request(endpoint+'?'+query,actor)[0]
            with closing(sqlite3.connect(c.transfer_path.as_uri()+'?mode=ro',uri=True)) as sqlite:
                sqlite.row_factory=sqlite3.Row
                reference=inventory_ledger.report(sqlite,self.company,'rep' if actor==self.rep else 'owner',
                                                c.rep_product,query,{'id':c.rep_id})
            self.assertEqual(reference,actual)
        c.request(endpoint+'?'+period,self.rep,status=403)
        c.request(endpoint+'?'+period+'&location='+c.rep_id,self.other,status=404)
        count,_=self.record(self.custody,self.rep,3)
        c.request(self.custody+'/'+count['id']+'/adjust',self.owner,key=uuid4(),data={'reason':'Verified'})
        after=c.request(endpoint+'?'+period+'&location='+c.rep_id,self.rep)[0]
        self.assertEqual((3,0),(after['closing'],after['stock_difference']))
        self.assertEqual('adjustment',after['entries'][-1]['kind'])
        self.assertEqual(1,after['entries'][-1]['delta'])

    def test_inventory_settings_cost_and_transfer_policy(self):
        c=self.case
        path=c.company_b+'/products/'+c.rep_product+'/reference-cost'
        valuation=c.company_b+'/inventory-valuation'
        item=next(p for p in c.request(valuation,self.owner)[0]['items'] if p['id']==c.rep_product)
        key=uuid4()
        body={'unit_cost':1234,'revision':item['revision']}
        c.request(path,self.rep,key=uuid4(),data=body,status=403)
        c.request(path,c.login('direct'),key=uuid4(),data=body,status=404)
        cost=c.request(path,self.owner,key=key,data=body)[0]
        self.assertEqual(cost,c.request(path,self.owner,key=key,data=body)[0])
        self.assertEqual(item['revision']+1,cost['revision'])
        c.request(path,self.owner,key=uuid4(),data=body,status=409)
        item=next(p for p in c.request(valuation,self.owner)[0]['items'] if p['id']==c.rep_product)
        self.assertEqual('4936',item['value'])
        c.request(path,self.owner,key=uuid4(),data={'unit_cost':None,'revision':cost['revision']})
        self.assertIsNone(next(p for p in c.request(valuation,self.owner)[0]['items'] if p['id']==c.rep_product)['value'])
        settings=c.company_b+'/stock-transfer-settings'
        c.request(settings,self.rep,key=uuid4(),data={'approval':False},status=403)
        key=uuid4()
        self.assertEqual({'approval':False},c.request(settings,self.owner,key=key,data={'approval':False})[0])
        self.assertEqual({'approval':False},c.request(settings,self.owner,key=key,data={'approval':False})[0])
        self.assertFalse(c.request(c.company_b,self.owner)[0]['stock_transfer_approval'])
        transfer=c.request(self.fixture.path,self.owner,key=uuid4(),data={'product':c.rep_product,'rep':c.rep_id,'direction':'issue','qty':1})[0]
        self.assertEqual('in_transit',transfer['status'])
        self.assertEqual((4,1,2,1),self.fixture.balances())


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresProcurementTests(unittest.TestCase):
    def setUp(self):
        self.case=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp(procurement_staff=True)
        self.writers=self.case.configure_sales_writers()
        self.company=self.case.company_b.rsplit('/',1)[-1]
        self.path=self.case.company_b
        self.owner=self.case.login('approval')
        self.accountant=self.case.login('procurement-accountant')
        self.rep=self.case.login('rep')

    def post(self,route,data,actor=None,key=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,data=data,key=key or uuid4(),status=status)[0]

    def get(self,route,actor=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,status=status)[0]

    def test_procurement_multi_line_partial_invoice_and_scope(self):
        c=self.case
        self.post('/suppliers',{'name':'Supplier A'},self.accountant,status=403)
        key=uuid4()
        supplier=self.post('/suppliers',{'name':'Supplier A','phone':'0123'},key=key)['id']
        self.assertEqual(supplier,self.post('/suppliers',{'name':'Supplier A','phone':'0123'},key=key)['id'])
        self.post('/suppliers',{'name':'supplier a'},status=409)
        self.get('/procurement',self.rep,status=403)
        c.request(self.path+'/procurement',c.login('direct'),status=404)
        product=c.rep_product
        other=next(p['id'] for p in self.get('')['products'] if p['id']!=product)
        doc=self.post('/purchase-documents',{'supplier':supplier,'expected_on':'2026-12-20','lines':[{'product':product,'qty':5},{'product':other,'qty':3}]},self.accountant)['id']
        record=next(d for d in self.get('/purchase-documents?schedule=all')['items'] if d['id']==doc)
        self.assertEqual('2026-12-20',record['expected_on'])
        order=next(l['id'] for l in record['lines'] if l['product']==product)
        second=next(l['id'] for l in record['lines'] if l['product']==other)
        self.post('/purchase-documents/'+doc+'/schedule',{'expected_on':'2026-12-21','revision':0},self.accountant)
        self.post('/purchase-documents/'+doc+'/schedule',{'expected_on':None,'revision':0},self.accountant,status=409)
        body={'qty':2,'unit_cost':1200,'supplier_ref':'R1'}
        key=uuid4()
        receipt=self.post('/purchase-orders/'+order+'/receive',body,self.accountant,key)
        self.assertEqual(receipt,self.post('/purchase-orders/'+order+'/receive',body,self.accountant,key))
        self.assertEqual(3,receipt['remaining'])
        self.post('/purchase-orders/'+order+'/receive',{'qty':4,'unit_cost':1200},self.accountant,status=409)
        receipt2=self.post('/purchase-orders/'+order+'/receive',{'qty':3,'unit_cost':1400},self.accountant)
        self.assertEqual(0,receipt2['remaining'])
        self.post('/purchase-orders/'+second+'/cancel',{'reason':'Remaining not needed'},self.accountant)
        record=next(d for d in self.get('/purchase-documents?schedule=all')['items'] if d['id']==doc)
        self.assertEqual('closed_partial',record['status'])
        self.assertEqual(2,self.get('/suppliers/'+supplier+'/uninvoiced-receipts')['count'])
        self.assertEqual('0',self.get('/suppliers/'+supplier+'/statement')['balance'])
        invoice_body={'amount':6600,'invoice_ref':'INV-1','receipts':[receipt['id'],receipt2['id']]}
        key=uuid4()
        invoice=self.post('/suppliers/'+supplier+'/invoices',invoice_body,self.accountant,key)
        self.assertEqual(invoice,self.post('/suppliers/'+supplier+'/invoices',invoice_body,self.accountant,key))
        self.post('/supplier-receipts/'+receipt2['id']+'/invoice',{'amount':4200,'invoice_ref':'duplicate'},self.accountant,status=409)
        self.assertEqual('6600',self.get('/suppliers/'+supplier+'/statement')['balance'])
        self.assertEqual('6600',self.get('/supplier-balances?state=due')['totals']['due'])
        self.assertEqual(0,self.get('/suppliers/'+supplier+'/uninvoiced-receipts')['count'])
        self.assertEqual(0,self.get('/stock-reconciliation')['difference_count'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            journal=c.pg.one(db,"SELECT count(*) n,SUM(amount)::bigint amount FROM journal WHERE company=%s AND kind='supplier_invoice'",self.company)
            self.assertEqual({'n':1,'amount':6600},journal)

    def test_purchase_concurrent_receive_and_late_rollback(self):
        c=self.case
        supplier=self.post('/suppliers',{'name':'Supplier B'})['id']
        product=c.rep_product
        order=self.post('/purchase-orders',{'supplier':supplier,'product':product,'qty':5})['id']
        path='/purchase-orders/'+order+'/receive'
        body={'qty':4,'unit_cost':1000}
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(self.post,path,body,self.accountant,uuid4(),(200,409)) for _ in range(2)]
            results=[f.result() for f in futures]
        self.assertEqual(1,sum('id' in r for r in results))
        self.assertEqual(1,next(r for r in self.get('/purchase-orders')['items'] if r['id']==order)['remaining'])
        from psycopg import sql
        role=sql.Identifier(self.writers[self.company]['user'])
        outbox=sql.Identifier(c.schema,'outbox')
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,role))
        key=uuid4()
        self.post(path,{'qty':1,'unit_cost':1000},self.accountant,key,503)
        self.assertEqual(1,next(r for r in self.get('/purchase-orders')['items'] if r['id']==order)['remaining'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,role))
        receipt=self.post(path,{'qty':1,'unit_cost':1000},self.accountant,key)
        self.assertEqual(0,receipt['remaining'])
        self.assertEqual(0,self.get('/stock-reconciliation')['difference_count'])

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in native Chromium test')
    def test_browser_supplier_purchase_receipt_invoice_statement(self):
        from playwright.sync_api import expect, sync_playwright
        c=self.case
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("UPDATE products SET name='Procurement Browser Product' WHERE company=%s AND id=%s",(self.company,c.rep_product))
        with sync_playwright() as playwright:
            browser=playwright.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('section').filter(has=page.get_by_role('heading',name='الموردون واستلام البضاعة',exact=True)).last
            panel.locator('input[name=name]').fill('Browser Supplier')
            with page.expect_response(lambda r:r.url.endswith('/suppliers') and r.request.method=='POST') as response:
                panel.get_by_role('button',name='إضافة مورد',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            supplier=response.value.json()['id']
            orders=page.locator('section').filter(has=page.get_by_role('heading',name='أوامر الشراء',exact=True)).last
            create=orders.locator('form').filter(has=page.get_by_role('button',name='إنشاء أمر شراء',exact=True))
            create.locator('select[name=supplier]').select_option(supplier)
            create.locator('.luxe-product-field summary').click()
            create.locator('.luxe-tree-choice').filter(has_text='Procurement Browser Product').get_by_role('button').click()
            create.locator('input[type=number]').fill('5')
            with page.expect_response(lambda r:r.url.endswith('/purchase-documents') and r.request.method=='POST') as response:
                create.get_by_role('button',name='إنشاء أمر شراء',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            document=response.value.json()['id']
            order=next(d for d in self.get('/purchase-documents')['items'] if d['id']==document)['lines'][0]['id']
            orders.locator('[data-purchase-id="'+document+'"]').click()
            dialog=page.get_by_role('dialog',name='ملف أمر الشراء الشامل')
            dialog.locator('[data-view=receive]').click()
            entry=dialog.locator('form').filter(has=page.get_by_role('button',name='حفظ الاستلام',exact=True))
            entry.locator('input[name=qty]').fill('2')
            entry.locator('input[name=unit_cost]').fill('12')
            old_panel=panel.element_handle()
            with page.expect_response(lambda r:r.url.endswith('/purchase-orders/'+order+'/receive') and r.request.method=='POST') as response:
                entry.get_by_role('button',name='حفظ الاستلام',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            receipt=response.value.json()['id']
            page.wait_for_function('(node) => !node.isConnected',arg=old_panel)
            # The shared purchase view reopens the active document after refresh.
            dialog.wait_for(state='visible')
            dialog.get_by_role('button',name='إغلاق الملف').click()
            dialog.wait_for(state='hidden')
            record=panel.get_by_role('row').filter(has=page.get_by_role('cell',name='Procurement Browser Product',exact=True)).last
            record.get_by_text('إثبات فاتورة',exact=True).click()
            record.locator('input[name=invoice_ref]').fill('Browser Invoice')
            old_panel=panel.element_handle()
            with page.expect_response(lambda r:r.url.endswith('/supplier-receipts/'+receipt+'/invoice') and r.request.method=='POST') as response:
                record.get_by_role('button',name='إثبات المستحق',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            page.wait_for_function('(node) => !node.isConnected',arg=old_panel)
            expect(panel.get_by_text('Browser Invoice',exact=False)).to_be_visible()
            panel.locator('[data-supplier-id="'+supplier+'"]').click()
            supplier_dialog=page.get_by_role('dialog',name='ملف المورد الشامل')
            supplier_dialog.locator('[data-view=statement]').click()
            expect(supplier_dialog.get_by_text('Browser Invoice',exact=True)).to_be_visible()
            browser.close()
        self.assertEqual('2400',self.get('/suppliers/'+supplier+'/statement')['balance'])
        self.assertEqual(0,self.get('/stock-reconciliation')['difference_count'])

    def test_procurement_posting_period_and_module_guard(self):
        from psycopg.conninfo import make_conninfo
        from psycopg import errors
        c=self.case
        supplier=self.post('/suppliers',{'name':'Supplier C'})['id']
        credential=self.writers[c.company]
        dsn=make_conninfo(c.dsn,user=credential['user'],password=credential['password'])
        with closing(c.pg.connect(dsn,c.schema)) as db,c.pg.write(db):
            db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
            self.assertIsNone(c.pg.one(db,'SELECT id FROM suppliers WHERE company=%s AND id=%s',self.company,supplier))
        with self.assertRaises(errors.InsufficientPrivilege):
            with closing(c.pg.connect(dsn,c.schema)) as db,c.pg.write(db):
                db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
                db.execute("INSERT INTO suppliers(company,id,name,phone) VALUES (%s,%s,'Foreign supplier','')",(self.company,str(uuid4())))
        receipt=self.post('/supplier-receipts',{'supplier':supplier,'product':c.rep_product,'qty':2,'unit_cost':1250},self.accountant)['id']
        path='/supplier-receipts/'+receipt+'/invoice'
        body={'amount':2500,'invoice_ref':'Closed then reopened'}
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("""INSERT INTO posting_period_locks(company,closed_through,cutoff_utc,revision,reason,changed_by,changed_at)
                 SELECT company,DATE '2099-01-01',TIMESTAMP '2099-01-02' AT TIME ZONE 'Africa/Cairo',1,'Synthetic lock',user_id,clock_timestamp()
                 FROM members WHERE company=%s AND role='owner'""",(self.company,))
        key=uuid4()
        self.assertEqual('posting_period_closed',self.post(path,body,self.accountant,key,409)['error'])
        self.assertEqual(1,self.get('/suppliers/'+supplier+'/uninvoiced-receipts')['count'])
        self.assertEqual('0',self.get('/suppliers/'+supplier+'/statement')['balance'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute('DELETE FROM posting_period_locks WHERE company=%s',(self.company,))
        self.post(path,body,self.accountant,key)
        self.assertEqual('2500',self.get('/suppliers/'+supplier+'/statement')['balance'])
        config=master_access.defaults()
        config['modules']['procurement']=False
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("""INSERT INTO access_releases(company,version,config,actor)
                SELECT company,COALESCE((SELECT max(version) FROM access_releases WHERE company=m.company),0)+1,%s,user_id
                FROM members m WHERE company=%s AND role='owner'""",(json.dumps(config),self.company))
        self.assertEqual('module_disabled',self.post(path,body,self.accountant,key,403)['error'])
        self.assertEqual('module_disabled',self.get('/procurement',self.owner,403)['error'])

    def test_supplier_full_financial_cycle_and_wallet_guard(self):
        c=self.case
        supplier=self.post('/suppliers',{'name':'Supplier settlement'})['id']
        path='/suppliers/'+supplier
        product=c.rep_product
        receipt=self.post('/supplier-receipts',{'supplier':supplier,'product':product,'qty':5,'unit_cost':1000},self.accountant)['id']
        endpoint='/supplier-receipts/'+receipt
        self.post(endpoint+'/returns',{'qty':1,'amount':1000,'credit_ref':'Before invoice'},self.accountant,status=409)
        key=uuid4()
        returned=self.post(endpoint+'/unbilled-returns',{'qty':1,'reason':'Damaged'},self.accountant,key)
        self.assertEqual(returned,self.post(endpoint+'/unbilled-returns',{'qty':1,'reason':'Damaged'},self.accountant,key))
        self.assertEqual('0',self.get(path+'/statement')['balance'])
        self.assertEqual(4,self.get(path+'/uninvoiced-receipts')['items'][0]['qty'])
        self.post(endpoint+'/invoice',{'amount':4000,'invoice_ref':'Invoice for remaining four'},self.accountant)
        self.post(endpoint+'/unbilled-returns',{'qty':1,'reason':'After invoice'},self.accountant,status=409)
        self.post(path+'/payments',{'amount':4001},self.accountant,status=409)
        self.post(path+'/payments',{'amount':4000},self.accountant,status=409)
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':5000},self.owner)
        # Synthetic allocation must not be treated as cash in the main wallet.
        wallet=str(uuid4())
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute('INSERT INTO financial_wallets(company,id,name,kind) VALUES (%s,%s,%s,%s)',(self.company,wallet,'Reserved wallet','bank'))
            db.execute("""INSERT INTO financial_allocations(company,id,source,destination,amount,actor,reason)
                VALUES (%s,%s,'main',%s,2000,%s,'Synthetic allocation')""",(self.company,str(uuid4()),wallet,c.accountant_id))
        self.assertEqual('wallet_main_insufficient',self.post(path+'/payments',{'amount':4000},self.accountant,status=409)['error'])
        # A partial payment fits the main wallet; the return then creates credit.
        key=uuid4()
        pay=self.post(path+'/payments',{'amount':3000,'note':'Partial payment'},self.accountant,key)
        self.assertEqual('1000',pay['balance'])
        self.assertEqual(pay,self.post(path+'/payments',{'amount':3000,'note':'Partial payment'},self.accountant,key))
        self.post(endpoint+'/returns',{'qty':2,'amount':4001,'credit_ref':'Excess credit'},self.accountant,status=409)
        credit=self.post(endpoint+'/returns',{'qty':2,'amount':2000,'credit_ref':'Credit note'},self.accountant)
        self.assertEqual('1000',self.get('/supplier-balances?state=credit')['totals']['supplier_credit'])
        self.post(path+'/refunds',{'amount':1001},self.accountant,status=409)
        key=uuid4()
        refund=self.post(path+'/refunds',{'amount':1000,'note':'Cash refund'},self.accountant,key)
        self.assertEqual('0',refund['balance'])
        self.assertEqual(refund,self.post(path+'/refunds',{'amount':1000,'note':'Cash refund'},self.accountant,key))
        self.assertEqual('0',self.get(path+'/statement')['balance'])
        self.assertEqual(0,self.get('/stock-reconciliation')['difference_count'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            rows=c.pg.rows(db,"SELECT kind,debit,credit,amount FROM journal WHERE company=%s AND kind LIKE 'supplier_%%' ORDER BY source_sequence",self.company)
            self.assertEqual([
                {'kind':'supplier_invoice','debit':'PURCHASES_CLEARING','credit':'AP','amount':4000},
                {'kind':'supplier_payment','debit':'AP','credit':'CASH','amount':3000},
                {'kind':'supplier_return','debit':'AP','credit':'PURCHASES_CLEARING','amount':2000},
                {'kind':'supplier_refund','debit':'CASH','credit':'AP','amount':1000},
            ],rows)

    def test_concurrent_invoice_payment_and_main_reservations(self):
        c=self.case
        supplier=self.post('/suppliers',{'name':'Concurrent settlement'})['id']
        path='/suppliers/'+supplier
        receipt=self.post('/supplier-receipts',{'supplier':supplier,'product':c.rep_product,'qty':5,'unit_cost':1000})['id']
        endpoint='/supplier-receipts/'+receipt
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[f.result() for f in [pool.submit(self.post,endpoint+'/invoice',{'amount':5000,'invoice_ref':'same invoice'},
                       self.accountant,uuid4(),(200,409)) for _ in range(2)]]
        self.assertEqual(1,sum('id' in r for r in results))
        self.assertEqual('5000',self.get(path+'/statement')['balance'])
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':7000})
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[f.result() for f in [pool.submit(self.post,path+'/payments',{'amount':3000},
                       self.accountant,uuid4(),(200,409)) for _ in range(2)]]
        self.assertEqual(1,sum('id' in r for r in results))
        self.assertEqual('2000',self.get(path+'/statement')['balance'])
        # Reserve nearly all main stock for an approved sales order; a supplier
        # return must not consume reservations even when the receipt has qty.
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            stock=c.pg.one(db,'SELECT stock FROM products WHERE company=%s AND id=%s',self.company,c.rep_product)['stock']
        order=self.post('/sales-documents/orders',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':stock-1,'expected_unit_price':4750}]})['lines'][0]['id']
        self.post('/orders/'+order+'/approve',{})
        self.assertEqual('stock_short',self.post(endpoint+'/returns',{'qty':2,'amount':2000,'credit_ref':'Reserved'},status=409)['error'])
        self.assertEqual(0,self.get('/stock-reconciliation')['difference_count'])

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in native Chromium test')
    def test_browser_supplier_payment_return_and_refund(self):
        from playwright.sync_api import sync_playwright, expect
        c=self.case
        supplier=self.post('/suppliers',{'name':'Browser settlement'})['id']
        path='/suppliers/'+supplier
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("UPDATE products SET name='Settlement Browser Product' WHERE company=%s AND id=%s",(self.company,c.rep_product))
        receipt=self.post('/supplier-receipts',{'supplier':supplier,'product':c.rep_product,'qty':3,'unit_cost':1000})['id']
        self.post('/supplier-receipts/'+receipt+'/invoice',{'amount':3000,'invoice_ref':'Browser settlement invoice'})
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':5000})
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('procurement-accountant@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('section').filter(has=page.get_by_role('heading',name='الموردون واستلام البضاعة',exact=True)).last
            dialog=page.get_by_role('dialog',name='ملف المورد الشامل')
            def open_statement():
                panel.locator('[data-supplier-id="'+supplier+'"]').click()
                dialog.locator('[data-view=statement]').click()
            def dismiss_reopened():
                # The staging shell is rebuilt after mutations. Wait for the
                # new receipt row before deciding whether a dialog was reopened.
                expect(panel.get_by_role('cell',name='Settlement Browser Product',exact=True)).to_be_visible()
                if dialog.is_visible():
                    dialog.get_by_role('button',name='إغلاق الملف').click()
            open_statement()
            dialog.locator('input[name=amount]').fill('30')
            old=panel.element_handle()
            with page.expect_response(lambda r:r.url.endswith(path+'/payments') and r.request.method=='POST') as response:
                dialog.get_by_role('button',name='تسجيل دفعة من الخزينة').click()
            self.assertTrue(response.value.ok,response.value.text())
            page.wait_for_function('(node)=>!node.isConnected',arg=old)
            dismiss_reopened()
            row=panel.get_by_role('row').filter(has=page.get_by_role('cell',name='Settlement Browser Product',exact=True)).last
            row.get_by_text('مرتجع للمورد',exact=True).click()
            row.locator('input[name=qty]').fill('1')
            row.locator('input[name=amount]').fill('10')
            row.locator('input[name=credit_ref]').fill('Browser credit')
            old=panel.element_handle()
            with page.expect_response(lambda r:r.url.endswith('/supplier-receipts/'+receipt+'/returns') and r.request.method=='POST') as response:
                row.get_by_role('button',name='تأكيد المرتجع').click()
            self.assertTrue(response.value.ok,response.value.text())
            page.wait_for_function('(node)=>!node.isConnected',arg=old)
            dismiss_reopened()
            open_statement()
            dialog.locator('input[name=amount]').fill('10')
            with page.expect_response(lambda r:r.url.endswith(path+'/refunds') and r.request.method=='POST') as response:
                dialog.get_by_role('button',name='تسجيل استرداد إلى الخزينة').click()
            self.assertTrue(response.value.ok,response.value.text())
            browser.close()
        self.assertEqual('0',self.get(path+'/statement')['balance'])
        self.assertEqual(0,self.get('/stock-reconciliation')['difference_count'])


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresProcurementSnapshotTests(unittest.TestCase):
    def test_migrated_supplier_reports_match_and_continue(self):
        import sqlite3
        from madar import procurement, purchase_documents, purchase_orders, supplier_accounts
        c=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(c.doCleanups)
        c.setUp(keep_snapshot=True,procurement_history=True)
        company=c.company_b.rsplit('/',1)[-1]
        supplier=c.legacy_supplier
        owner=c.login('approval')
        path=c.company_b
        with closing(sqlite3.connect(c.transfer_path.as_uri()+'?mode=ro',uri=True)) as sqlite:
            sqlite.row_factory=sqlite3.Row
            checks=[
                ('/procurement?state=returned',lambda:procurement.workspace(sqlite,company,'owner','state=returned')),
                ('/purchase-orders',lambda:purchase_orders.workspace(sqlite,company,'owner','')),
                ('/purchase-documents?schedule=all',lambda:purchase_documents.workspace(sqlite,company,'owner','schedule=all')),
                ('/supplier-balances?state=due',lambda:supplier_accounts.overview(sqlite,company,'owner','state=due')),
                ('/suppliers/'+supplier+'/statement',lambda:supplier_accounts.statement(sqlite,company,'owner',supplier,'')),
                ('/suppliers/'+supplier+'/uninvoiced-receipts',lambda:supplier_accounts.uninvoiced_receipts(sqlite,company,'owner',supplier,'')),
            ]
            for route,reference in checks:
                self.assertEqual(reference(),c.request(path+route,owner)[0],route)
        # Exercise the explicitly isolated unbound fallback, then scoped writer.
        result=c.request(path+'/suppliers/'+supplier+'/payments',owner,data={'amount':500},key=uuid4())[0]
        self.assertEqual('500',result['balance'])
        c.configure_sales_writers()
        owner=c.login('approval')
        result=c.request(path+'/suppliers/'+supplier+'/payments',owner,data={'amount':500},key=uuid4())[0]
        self.assertEqual('0',result['balance'])
        self.assertEqual(0,c.request(path+'/stock-reconciliation',owner)[0]['difference_count'])


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresFinanceTests(unittest.TestCase):
    def setUp(self):
        self.case=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp(procurement_staff=True)
        self.writers=self.case.configure_sales_writers()
        self.company=self.case.company_b.rsplit('/',1)[-1]
        self.path=self.case.company_b
        self.owner=self.case.login('approval')
        self.accountant=self.case.login('procurement-accountant')
        self.rep=self.case.login('rep')

    def post(self,route,data,actor=None,key=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,data=data,key=key or uuid4(),status=status)[0]

    def get(self,route,actor=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,status=status)[0]

    def test_wallet_allocation_custody_expenses_and_refund(self):
        c=self.case
        wallet=self.post('/financial-wallets',{'name':'Bank','kind':'bank'})['id']
        self.post('/financial-wallets',{'name':'bank','kind':'cash'},status=409)
        self.post('/financial-wallets',{'name':'No','kind':'cash'},self.accountant,status=403)
        self.get('/financial-wallets',self.rep,status=403)
        cat=self.post('/expense-categories',{'name':'Travel'})['id']
        child=self.post('/expense-categories',{'name':'Fuel','parent':cat})['id']
        self.post('/expense-categories',{'name':'fuel','parent':cat},status=409)
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':6000},self.rep)
        expense=self.post('/expenses',{'category':child,'amount':1000,'note':'Fuel'},self.rep)['id']
        handover=self.post('/handovers',{'amount':4000},self.rep)['id']
        self.post('/handovers',{'amount':1001},self.rep,status=409)
        view=self.get('',self.rep)
        self.assertEqual((6000,5000),(view['treasury']['balances'][0]['custody'],view['treasury']['balances'][0]['pending']))
        self.post('/expenses/'+expense+'/approve',{},self.accountant)
        self.post('/financial-wallets/handovers',{'handover':handover,'wallet':wallet},self.accountant)
        self.assertEqual(1000,self.get('',self.rep)['treasury']['balances'][0]['custody'])
        self.assertEqual({wallet:4000,'main':0},{w['id']:w['balance'] for w in self.get('/financial-wallets')['wallets']})
        self.post('/expenses',{'category':child,'amount':100,'note':'Not main cash'},self.accountant,status=409)
        self.post('/financial-wallets/transfers',{'source':wallet,'destination':'main','amount':1500,'reason':'Cash funding'},self.accountant)
        self.post('/expenses',{'category':child,'amount':1000,'note':'Office fuel'},self.accountant)
        self.post('/customers/'+c.rep_customer+'/refunds',{'amount':1000,'reason':'Above main'},self.accountant,status=409)
        key=uuid4()
        body={'customer':c.rep_customer,'wallet':wallet,'amount':2000,'reason':'Selected wallet'}
        refunded=self.post('/financial-wallets/refunds',body,self.accountant,key)
        self.assertEqual(refunded,self.post('/financial-wallets/refunds',body,self.accountant,key))
        balances=self.get('/financial-wallets')
        self.assertEqual(1000,balances['total'])
        self.assertEqual({'main':500,wallet:500},{w['id']:w['balance'] for w in balances['wallets']})
        self.assertEqual(3,self.get('/financial-wallets/'+wallet+'/movements')['count'])
        self.assertEqual(1,len(self.get('',self.rep)['expenses']['items']))
        self.assertEqual(2,len(self.get('',self.owner)['expenses']['items']))
        self.assertNotIn('cash',self.get('',self.rep)['treasury'])
        c.request(self.path+'/financial-wallets',c.login('direct'),status=404)

    def test_cash_counts_and_posting_period(self):
        c=self.case
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':5000},self.accountant)
        snapshot=self.get('/cash-counts')['position']
        count=self.post('/cash-counts',{'counted':4500,'journal_revision':snapshot['journal_revision'],'note':'Shortage'},self.accountant)
        self.assertEqual(-500,count['difference'])
        self.post('/cash-counts/'+count['id']+'/adjust',{'reason':'No'},self.accountant,status=403)
        self.post('/cash-counts/'+count['id']+'/adjust',{'reason':'Verified'},self.owner)
        self.assertEqual(4500,self.get('/cash-counts')['position']['expected'])
        snapshot=self.get('/cash-counts')['position']
        stale=self.post('/cash-counts',{'counted':4600,'journal_revision':snapshot['journal_revision'],'note':''})
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':100})
        self.post('/cash-counts/'+stale['id']+'/adjust',{'reason':'Stale'},status=409)
        self.post('/cash-counts/'+stale['id']+'/close',{'reason':'No adjustment'})
        state=self.get('/posting-period')
        key=uuid4()
        body={'revision':state['revision'],'through':state['today'],'reason':'Test lock'}
        closed=self.post('/posting-period/close',body,key=key)
        self.assertEqual(closed,self.post('/posting-period/close',body,key=key))
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':100},status=409)
        self.post('/posting-period/reopen',{'revision':closed['revision'],'reason':'Reopen'})
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':100})
        self.assertEqual(4700,self.get('/cash-counts')['position']['expected'])

    def test_finance_concurrency_wallet_receipt_rollback_and_isolation(self):
        from psycopg import sql, errors
        from psycopg.conninfo import make_conninfo
        c=self.case
        wallet=self.post('/financial-wallets',{'name':'Concurrent bank','kind':'bank'})['id']
        receipt_body={'customer':c.rep_customer,'wallet':wallet,'amount':5000}
        key=uuid4()
        receipt=self.post('/financial-wallets/receipts',receipt_body,self.accountant,key)
        self.assertEqual(receipt,self.post('/financial-wallets/receipts',receipt_body,self.accountant,key))
        self.assertEqual(5000,self.get('/financial-wallets')['total'])
        pos=self.get('/cash-counts')['position']
        self.assertEqual('wallet_count_unsupported',self.post('/cash-counts',{'counted':5000,'journal_revision':pos['journal_revision'],'note':''},status=409)['error'])
        transfer={'source':wallet,'destination':'main','amount':3000,'reason':'Concurrent'}
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes=[f.result() for f in [pool.submit(self.post,'/financial-wallets/transfers',transfer,self.accountant,uuid4(),(200,409)) for _ in range(2)]]
        self.assertEqual(1,sum('id' in r for r in outcomes))
        before=self.get('/financial-wallets')
        outbox=sql.Identifier(c.schema,'outbox')
        role=sql.Identifier(self.writers[self.company]['user'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (payload) ON {} FROM {}').format(outbox,role))
        retry_key=uuid4()
        self.post('/financial-wallets/receipts',receipt_body,self.accountant,retry_key,503)
        self.assertEqual(before,self.get('/financial-wallets'))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('GRANT INSERT (payload) ON {} TO {}').format(outbox,role))
        self.post('/financial-wallets/receipts',receipt_body,self.accountant,retry_key)
        self.assertEqual(10000,self.get('/financial-wallets')['total'])
        cat=self.post('/expense-categories',{'name':'Concurrent expense'})['id']
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':4000},self.rep)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[f.result() for f in (
                pool.submit(self.post,'/handovers',{'amount':3000},self.rep,uuid4(),(200,409)),
                pool.submit(self.post,'/expenses',{'category':cat,'amount':3000,'note':'Concurrent'},self.rep,uuid4(),(200,409)))]
        self.assertEqual(1,sum('id' in r for r in results))
        self.assertEqual(3000,self.get('',self.rep)['treasury']['balances'][0]['pending'])
        if 'id' in results[0]:
            self.post('/handovers/'+results[0]['id']+'/reject',{},self.accountant)
        else:
            self.post('/expenses/'+results[1]['id']+'/reject',{},self.accountant)
        self.assertEqual(0,self.get('',self.rep)['treasury']['balances'][0]['pending'])
        foreign=self.writers[c.company]
        dsn=make_conninfo(c.dsn,user=foreign['user'],password=foreign['password'])
        with closing(c.pg.connect(dsn,c.schema)) as db,c.pg.write(db):
            db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
            self.assertIsNone(c.pg.one(db,'SELECT id FROM financial_wallets WHERE company=%s AND id=%s',self.company,wallet))
        with self.assertRaises(errors.InsufficientPrivilege):
            with closing(c.pg.connect(dsn,c.schema)) as db,c.pg.write(db):
                db.execute("SELECT set_config('madar.company',%s,true)",(self.company,))
                db.execute("INSERT INTO financial_wallets(company,id,name,kind) VALUES (%s,%s,'Foreign','bank')",(self.company,str(uuid4())))
        config=master_access.defaults()
        config['profiles']['sales-only']={'name':'Sales only','base':'accountant','write':['sales']}
        config['assignments'][c.accountant_id]='sales-only'
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("""INSERT INTO access_releases(company,version,config,actor)
                SELECT company,COALESCE((SELECT max(version) FROM access_releases WHERE company=m.company),0)+1,%s,user_id
                FROM members m WHERE company=%s AND role='owner'""",(json.dumps(config),self.company))
        self.assertEqual('profile_write_denied',self.post('/financial-wallets/receipts',receipt_body,self.accountant,key,403)['error'])

    @unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in native Chromium test')
    def test_browser_rep_handover_and_office_wallet_cash_count(self):
        from playwright.sync_api import sync_playwright,expect
        c=self.case
        cat=self.post('/expense-categories',{'name':'Browser category'})['id']
        wallet=self.post('/financial-wallets',{'name':'Browser bank','kind':'bank'})['id']
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':6000},self.rep)
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            rep=browser.new_page()
            def login(page,email):
                page.goto(f'http://127.0.0.1:{c.server.server_port}/')
                page.locator('input[name=email]').fill(email+'@example.test')
                page.locator('input[name=password]').fill(PASSWORD)
                page.get_by_role('button',name='دخول',exact=True).click()
            login(rep,'rep')
            expense_panel=rep.locator('section').filter(has=rep.get_by_role('heading',name='مصروف من العهدة',exact=True)).last
            expense_panel.locator('select[name=category]').select_option(cat)
            expense_panel.locator('input[name=amount]').fill('10')
            expense_panel.locator('input[name=note]').fill('Browser fuel')
            old=expense_panel.element_handle()
            with rep.expect_response(lambda r:r.url.endswith('/expenses') and r.request.method=='POST') as response:
                expense_panel.get_by_role('button',name='إرسال للمراجعة').click()
            self.assertTrue(response.value.ok,response.value.text())
            expense=response.value.json()['id']
            rep.wait_for_function('(node)=>!node.isConnected',arg=old)
            treasury=rep.locator('section').filter(has=rep.get_by_role('heading',name='عهدة التحصيل',exact=True)).last
            treasury.locator('input[name=amount]').fill('40')
            with rep.expect_response(lambda r:r.url.endswith('/handovers') and r.request.method=='POST') as response:
                treasury.get_by_role('button',name='طلب تسليم').click()
            self.assertTrue(response.value.ok,response.value.text())
            handover=response.value.json()['id']
            rep.close()
            office=browser.new_page()
            login(office,'approval')
            expenses=office.locator('section').filter(has=office.get_by_role('heading',name='المصروفات',exact=True)).last
            row=expenses.get_by_role('row').filter(has=office.get_by_role('cell',name='Browser fuel',exact=True))
            old=expenses.element_handle()
            with office.expect_response(lambda r:r.url.endswith('/expenses/'+expense+'/approve') and r.request.method=='POST') as response:
                row.get_by_role('button',name='اعتماد',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            office.wait_for_function('(node)=>!node.isConnected',arg=old)
            office.locator('[data-wallet-id="'+wallet+'"]').click()
            dialog=office.get_by_role('dialog',name='ملف الحساب المالي الشامل')
            dialog.locator('[data-view=handover]').click()
            dialog.locator('select[name=handover]').select_option(handover)
            old=dialog.element_handle()
            with office.expect_response(lambda r:r.url.endswith('/financial-wallets/handovers') and r.request.method=='POST') as response:
                dialog.get_by_role('button',name='اعتماد الاستلام').click()
            self.assertTrue(response.value.ok,response.value.text())
            office.wait_for_function('(node)=>!node.isConnected',arg=old)
            expect(dialog).to_be_visible()
            dialog.locator('[data-view=transfer]').click()
            transfer=dialog
            transfer.locator('select[name=destination]').select_option('main')
            transfer.locator('input[name=amount]').fill('40')
            transfer.locator('input[name=reason]').fill('Browser main funding')
            old=transfer.element_handle()
            with office.expect_response(lambda r:r.url.endswith('/financial-wallets/transfers') and r.request.method=='POST') as response:
                transfer.get_by_role('button',name='تأكيد التحويل').click()
            self.assertTrue(response.value.ok,response.value.text())
            office.wait_for_function('(node)=>!node.isConnected',arg=old)
            expect(dialog).to_be_visible()
            dialog.get_by_role('button',name='إغلاق الملف').click()
            count=office.locator('section').filter(has=office.get_by_role('heading',name='جرد الخزينة',exact=True)).last
            count.get_by_role('button',name='بدء الجرد').click()
            count.locator('input[name=counted]').fill('41')
            old=count.element_handle()
            with office.expect_response(lambda r:r.url.endswith('/cash-counts') and r.request.method=='POST') as response:
                count.get_by_role('button',name='حفظ نتيجة الجرد').click()
            self.assertTrue(response.value.ok,response.value.text())
            ident=response.value.json()['id']
            office.wait_for_function('(node)=>!node.isConnected',arg=old)
            count.get_by_text('اعتماد قيد التسوية',exact=True).first.click()
            count.locator('details[open] input[name=reason]').fill('Browser verified surplus')
            with office.expect_response(lambda r:r.url.endswith('/cash-counts/'+ident+'/adjust') and r.request.method=='POST') as response:
                count.get_by_role('button',name='اعتماد قيد التسوية',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            browser.close()
        self.assertEqual(4100,self.get('/cash-counts')['position']['expected'])
        self.assertEqual(1000,self.get('',self.rep)['treasury']['balances'][0]['custody'])

    def test_accounting_reports_ledger_chart_and_receivables(self):
        from madar import reports
        from datetime import datetime
        today=datetime.now(reports.CAIRO).date().isoformat()
        query='?from='+today+'&to='+today
        c=self.case
        before=self.get('/trial-balance'+query)
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':6000},self.rep)
        handover=self.post('/handovers',{'amount':4000},self.rep)['id']
        self.post('/handovers/'+handover+'/approve',{},self.accountant)
        category=self.post('/expense-categories',{'name':'Account expense'})['id']
        self.post('/expenses',{'category':category,'amount':1000,'note':'Account expense'},self.accountant)
        result=self.get('/trial-balance'+query,self.accountant)
        self.assertEqual(result['totals']['debit'],result['totals']['credit'])
        account=lambda data,code:next(r for r in data['accounts'] if r['account']==code)
        self.assertEqual(3000,account(result,'CASH')['closing_debit']-account(before,'CASH')['closing_debit'])
        ledger=self.get('/account-ledger'+query+'&account=CASH')
        self.assertEqual(account(result,'CASH')['closing_debit']-account(result,'CASH')['closing_credit'],ledger['closing'])
        self.assertEqual(0,self.get('/reconciliation')['count'])
        for route in ('/trial-balance'+query,'/account-ledger'+query+'&account=CASH','/reconciliation','/chart-of-accounts'):
            self.get(route,self.rep,status=403)
        self.get('/account-ledger'+query+'&account=UNKNOWN_ACCOUNT',status=404)
        self.get('/trial-balance?from=bad&to=bad',status=400)
        chart=self.get('/chart-of-accounts')
        cash=next(a for a in chart['accounts'] if a['code']=='CASH')
        key=uuid4()
        data={'display_name':'Central Cash Test','revision':cash['revision']}
        self.post('/chart-of-accounts/CASH',data,self.accountant,status=403)
        changed=self.post('/chart-of-accounts/CASH',data,key=key)
        self.assertEqual(changed,self.post('/chart-of-accounts/CASH',data,key=key))
        self.post('/chart-of-accounts/CASH',data,status=409)
        self.assertEqual('Central Cash Test',self.get('/account-ledger'+query+'&account=CASH')['name'])
        self.assertEqual('Central Cash Test',account(self.get('/trial-balance'+query),'CASH')['name'])
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(self.post,'/chart-of-accounts/CASH',
                  {'display_name':name,'revision':changed['revision']},self.owner,uuid4(),(200,409))
                  for name in ('One','Two')]
            outcomes=[job.result() for job in jobs]
        self.assertEqual(1,sum('error' not in r for r in outcomes))
        self.post('/chart-of-accounts/CASH',{'display_name':'','revision':changed['revision']+1})

        rows=self.get('/receivables?status=all&operational=1',self.rep)
        self.assertIn(c.rep_customer,[r['id'] for r in rows['items']])
        self.assertEqual(rows['summary']['credit'],self.get('/finance-receivables',self.rep)['credit'])
        self.get('/receivables?rep='+c.rep_id,self.rep,status=403)
        office=self.get('/receivables?status=all&search=missing-search')
        self.assertEqual(0,office['count'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("UPDATE journal SET amount=amount+1 WHERE company=%s AND kind='handover' AND ref=%s",(self.company,handover))
        report=self.get('/reconciliation')
        self.assertEqual(1,report['counts']['mismatch'])
        self.assertEqual(handover,report['issues'][0]['ref'])

    def test_browser_chart_trial_ledger_reconciliation(self):
        from playwright.sync_api import sync_playwright,expect
        c=self.case
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':5000},self.accountant)
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            chart=page.locator('section').filter(has=page.get_by_role('heading',name='دليل الحسابات التشغيلية',exact=True)).last
            cash=chart.get_by_role('row').filter(has=page.get_by_role('cell',name='CASH',exact=True))
            cash.get_by_text('تعديل الاسم',exact=True).click()
            cash.locator('input[name=display_name]').fill('Browser ledger cash')
            old=chart.element_handle()
            with page.expect_response(lambda r:r.url.endswith('/chart-of-accounts/CASH') and r.request.method=='POST') as response:
                cash.get_by_role('button',name='حفظ الاسم').click()
            self.assertTrue(response.value.ok,response.value.text())
            page.wait_for_function('(node)=>!node.isConnected',arg=old)
            trial=page.locator('section').filter(has=page.get_by_role('heading',name='ميزان مراجعة القيود التشغيلية',exact=True)).last
            with page.expect_response(lambda r:'/account-ledger?' in r.url) as response:
                trial.get_by_role('button',name='Browser ledger cash',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            expect(page.get_by_text('كشف حركة Browser ledger cash',exact=False)).to_be_visible()
            with page.expect_response(lambda r:'/reconciliation?' in r.url) as response:
                page.get_by_role('button',name='فحص المطابقة',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            self.assertEqual(0,response.value.json()['count'])
            directory=page.locator('section').filter(has=page.get_by_role('heading',name='الأواجل وأرصدة العملاء',exact=True)).last
            with page.expect_response(lambda r:r.url.endswith('/customers/'+c.rep_customer+'/account')) as response:
                directory.locator('[data-customer-id="'+c.rep_customer+'"]').click()
            self.assertTrue(response.value.ok,response.value.text())
            browser.close()


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresAccountingSnapshotTests(unittest.TestCase):
    def test_migrated_financial_reports_match_sqlite(self):
        import sqlite3
        from madar import account_ledger, trial_balance, chart_accounts, reconciliation, finance_workspace, receivables, reports
        from datetime import datetime,timedelta
        c=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(c.doCleanups)
        c.setUp(keep_snapshot=True,procurement_history=True,procurement_staff=True)
        company=c.company_b.rsplit('/',1)[-1]
        owner=c.login('approval')
        today=datetime.now(reports.CAIRO).date()
        day=today.isoformat()
        period='from='+day+'&to='+day
        prev='from='+(today-timedelta(days=1)).isoformat()+'&to='+day
        with closing(sqlite3.connect(c.transfer_path)) as db:
            db.row_factory=sqlite3.Row
            tests=[
                ('/chart-of-accounts',chart_accounts.report(db,company,'owner')),
                ('/trial-balance?'+period,trial_balance.report(db,company,'owner',period)),
                ('/trial-balance?'+prev,trial_balance.report(db,company,'owner',prev)),
                ('/account-ledger?'+period+'&account=CASH',account_ledger.report(db,company,'owner',period+'&account=CASH')),
                ('/account-ledger?'+period+'&account=AP',account_ledger.report(db,company,'owner',period+'&account=AP')),
                ('/reconciliation',reconciliation.report(db,company,'owner','')),
                ('/receivables?status=all&operational=1',receivables.workspace(db,company,{},'owner','status=all&operational=1')),
                ('/finance-receivables',finance_workspace.workspace(db,company,{},'owner')),
            ]
            for route,reference in tests:
                self.assertEqual(reference,c.request(c.company_b+route,owner)[0],route)
        c.configure_sales_writers()
        owner=c.login('approval')
        result=c.request(c.company_b+'/chart-of-accounts/CASH',owner,data={'display_name':'Migrated treasury','revision':0},key=uuid4())[0]
        self.assertEqual('Migrated treasury',result['name'])
        other=c.login('direct')
        foreign=c.request(c.company_a+'/chart-of-accounts',other)[0]
        self.assertNotIn('Migrated treasury',[a['name'] for a in foreign['accounts']])


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresCatalogTests(unittest.TestCase):
    def setUp(self):
        self.case=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(self.case.doCleanups)
        self.case.setUp(procurement_staff=True)
        self.writers=self.case.configure_sales_writers()
        self.path=self.case.company_b
        self.company=self.path.rsplit('/',1)[-1]
        self.owner=self.case.login('approval')
        self.accountant=self.case.login('procurement-accountant')
        self.rep=self.case.login('rep')
    def post(self,path,data,actor=None,key=None,status=200):
        return self.case.request(self.path+path,actor or self.owner,data=data,key=key or uuid4(),status=status)[0]
    def get(self,path,actor=None,status=200):
        return self.case.request(self.path+path,actor or self.owner,status=status)[0]
    def test_catalog_customer_and_commercial_commands(self):
        c=self.case
        cat=self.post('/product-categories',{'name':'Staging Category'})['id']
        self.post('/product-categories',{'name':'staging category'},status=409)
        self.post('/products',{'name':'Scope Product','price':1000,'stock':12,'category':cat},self.rep,status=403)
        key=uuid4(); body={'name':'Scope Product','price':1000,'stock':12,'category':cat}
        product=self.post('/products',body,key=key)['id']
        self.assertEqual(product,self.post('/products',body,key=key)['id'])
        row=next(x for x in self.get('/products')['products'] if x['id']==product)
        self.assertEqual((12,12,1),(row['stock'],row['available'],row['revision']))
        customer=self.post('/customers',{'name':'Catalog Customer','phone':'010 1234 5678','address':'Synthetic','rep':c.rep_id})['id']
        self.post('/customers/'+customer+'/profile',{'phone':'01012345679','address':'Changed','revision':1},self.accountant)
        self.post('/customers/'+customer+'/profile',{'phone':'','address':'','revision':1},self.accountant,status=409)
        self.post('/customers/'+customer+'/profile',{'phone':'','address':'','revision':2},self.rep,status=403)
        self.assertIn(customer,[x['id'] for x in self.get('/customers',self.rep)])
        self.assertEqual('01012345679',self.get('/customers/'+customer+'/account')['contact']['phone'])
        self.post('/products/'+product+'/commercial',{'pack_size':2,'wholesale_price':700,'retail_price':900,'revision':0})
        self.post('/customers/'+customer+'/commercial',{'price_tier':'wholesale'})
        self.post('/commercial-policy',{'rep_discount_bps':0,'rep_bonus_bps':0})
        quote=self.post('/sales-documents/quotations',{'customer':customer,'lines':[{'product':product,'qty':2,'expected_unit_price':700}]})
        self.assertEqual(1400,quote['total'])
        self.post('/products/'+product+'/settings',{'category':cat,'price':1200,'active':True,'revision':1})
        row=next(x for x in self.get('/products')['products'] if x['id']==product)
        self.assertEqual((1200,700,2),(row['price'],row['commercial']['wholesale_price'],row['revision']))
        self.post('/products/'+product+'/commercial',{'pack_size':2,'wholesale_price':800,'retail_price':1000,'revision':1})
        preserved=next(x for x in self.get('')['quote_documents'] if x['id']==quote['id'])
        self.assertEqual(1400,preserved['total'])
        self.post('/products/'+product+'/settings',{'category':cat,'price':1200,'active':False,'revision':1},status=409)
        self.post('/products/'+product+'/settings',{'category':cat,'price':1200,'active':False,'revision':2})
        self.assertNotIn(product,[x['id'] for x in self.get('')['products']])
        self.get('/products',self.rep,status=403)
        self.assertEqual(0,self.get('/stock-reconciliation')['difference_count'])
        other=c.login('direct')
        c.request(c.company_a+'/products/'+product+'/settings',other,data={'category':None,'price':1000,'active':True,'revision':3},key=uuid4(),status=404)

    def test_import_preview_policy_replay_and_concurrency(self):
        from test_customer_workbook import workbook
        from madar import master_workspace
        c=self.case
        config=master_workspace.defaults()
        config['_settings']=master_workspace.settings_defaults()|{'required_contact':['phone']}
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("INSERT INTO workspace_releases(company,version,config,actor) VALUES (%s,1,%s,%s)",
                (self.company,json.dumps(config),c.pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='owner'",self.company)['user_id']))
        self.post('/customers',{'name':'Missing phone'},status=400)
        file=workbook([['Address','Phone','Name'],['طنطا','01012345678','XLSX Test'],['محلة','01012345679','XLSX Test 2']])
        parsed=self.post('/customers/import/workbook',{'file':file,'sheet':0})
        items=[dict(zip(('address','phone','name'),r['cells'])) for r in parsed['rows']]
        payload={'items':items,'rep':c.rep_id}
        self.post('/customers/import/preview',payload,self.rep,status=403)
        initial=len(self.get('/customers'))
        self.assertEqual(2,self.post('/customers/import/preview',payload)['valid_count'])
        self.assertEqual(initial,len(self.get('/customers')))
        key=uuid4()
        result=self.post('/customers/import',payload,key=key)
        self.assertEqual(result,self.post('/customers/import',payload,key=key))
        self.assertEqual(2,result['count'])
        self.assertEqual(initial+2,len(self.get('/customers')))
        self.assertTrue(set(result['customers']).issubset({r['id'] for r in self.get('/customers',self.rep)}))
        bad={'items':[{'name':'Not committed','phone':'01012345677','address':''},items[0]],'rep':None}
        self.assertEqual(1,self.post('/customers/import/preview',bad)['valid_count'])
        self.post('/customers/import',bad,status=409)
        self.assertEqual(initial+2,len(self.get('/customers')))
        race={'items':[{'name':'Race','phone':'01012345676','address':''}],'rep':None}
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(self.post,'/customers/import',race,self.owner,uuid4(),(200,409)) for _ in range(2)]
            answers=[f.result() for f in futures]
        self.assertEqual(1,sum('count' in v for v in answers))
        self.assertEqual(initial+3,len(self.get('/customers')))

    def test_browser_customer_and_product_management(self):
        from playwright.sync_api import sync_playwright,expect
        c=self.case
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            crm=page.locator('section').filter(has=page.get_by_role('heading',name='إدارة العملاء',exact=True)).last
            crm.get_by_text('إضافة عميل',exact=True).click()
            crm.locator('input[name=name]').fill('Browser customer')
            crm.locator('input[name=phone]').fill('01012345674')
            crm.locator('select[name=rep]').first.select_option(c.rep_id)
            old=crm.element_handle()
            with page.expect_response(lambda r:r.url.endswith('/customers') and r.request.method=='POST') as response:
                crm.get_by_role('button',name='حفظ العميل').click()
            self.assertTrue(response.value.ok,response.value.text())
            customer=response.value.json()['id']
            page.wait_for_function('(node)=>!node.isConnected',arg=old)
            catalog=page.locator('section').filter(has=page.get_by_role('heading',name='إدارة الأصناف والأسعار',exact=True)).last
            fresh=catalog.locator('section').filter(has=page.get_by_role('heading',name='صنف جديد',exact=True)).last
            fresh.locator('input[name=name]').fill('Browser SKU')
            fresh.locator('input[name=price]').fill('25')
            fresh.locator('input[name=stock]').fill('8')
            old=catalog.element_handle()
            with page.expect_response(lambda r:r.url.endswith('/products') and r.request.method=='POST') as response:
                fresh.get_by_role('button',name='إضافة صنف').click()
            self.assertTrue(response.value.ok,response.value.text())
            product=response.value.json()['id']
            page.wait_for_function('(node)=>!node.isConnected',arg=old)
            row=catalog.get_by_role('row').filter(has=page.get_by_role('cell',name='Browser SKU',exact=True))
            row.get_by_text('إعدادات الصنف',exact=True).click()
            row.locator('input[name=price]').fill('30')
            with page.expect_response(lambda r:r.url.endswith('/products/'+product+'/settings') and r.request.method=='POST') as response:
                row.get_by_role('button',name='حفظ',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            directory=page.locator('section').filter(has=page.get_by_role('heading',name='الأواجل وأرصدة العملاء',exact=True)).last
            with page.expect_response(lambda r:r.url.endswith('/customers/'+customer+'/account')) as response:
                directory.locator('[data-customer-id="'+customer+'"]').click()
            self.assertTrue(response.value.ok,response.value.text())
            self.assertEqual('01012345674',response.value.json()['contact']['phone'])
            browser.close()


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresOpeningTests(unittest.TestCase):
    def setUp(self):
        from madar import reports
        from datetime import datetime, timedelta
        c=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.case=c
        self.addCleanup(c.doCleanups)
        c.setUp(procurement_staff=True)
        self.path=c.company_b;self.company=self.path.rsplit('/',1)[-1]
        self.route='/customers/'+c.rep_customer+'/opening-balance'
        self.today=datetime.now(reports.CAIRO).date()
        self.yesterday=self.today-timedelta(days=1)
        c.stop()
        self.assertEqual(36,c.pg.initialize_opening_balances(c.dsn,c.schema))
        self.assertEqual(36,c.pg.initialize_opening_balances(c.dsn,c.schema))
        c.start()
        self.writers=c.configure_sales_writers()
        self.owner=c.login('approval');self.accountant=c.login('procurement-accountant');self.rep=c.login('rep')
    def post(self,route,body,actor=None,key=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,data=body,key=key or uuid4(),status=status)[0]
    def get(self,route,actor=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,status=status)[0]
    def opening(self,amount,revision,day=None):
        return {'amount':amount,'revision':revision,'effective_on':(day or self.yesterday).isoformat(),
                'source':'Synthetic legacy ledger','reason':'Opening reconciliation'}
    def test_opening_and_correction_balance_reports_and_scope(self):
        c=self.case
        customer='/customers/'+c.rep_customer
        before=self.get(customer+'/statement')['balance']
        self.assertFalse(self.get(self.route)['known'])
        self.get(self.route,self.rep,status=403)
        self.post(self.route,self.opening(10000,0),self.accountant,status=403)
        self.post(self.route,self.opening(10000,0),self.rep,status=403)
        key=uuid4()
        result=self.post(self.route,self.opening(10000,0),key=key)
        self.assertEqual(result,self.post(self.route,self.opening(10000,0),key=key))
        self.post(self.route,self.opening(10000,0),status=409)
        self.assertEqual(before+10000,self.get(customer+'/statement')['balance'])
        self.assertEqual(10000,self.get(self.route,self.accountant)['amount'])
        self.post(self.route,self.opening(-2000,1))
        self.assertEqual(before-2000,self.get(customer+'/statement')['balance'])
        self.assertEqual([-2000,10000],[x['amount'] for x in self.get(self.route)['items']])
        self.assertEqual(0,self.get('/reconciliation')['count'])
        query='?from='+self.yesterday.isoformat()+'&to='+self.today.isoformat()
        trial=self.get('/trial-balance'+query)
        self.assertEqual(trial['totals']['debit'],trial['totals']['credit'])
        equity=next(v for v in trial['accounts'] if v['account']=='OPENING_EQUITY')
        self.assertEqual((12000,10000,2000),(equity['debit'],equity['credit'],equity['closing_debit']))
        self.assertEqual(2000,self.get('/account-ledger'+query+'&account=OPENING_EQUITY')['closing'])
        position=self.get(customer+'/statement?from='+self.today.isoformat()+'&to='+self.today.isoformat())
        self.assertEqual(before-2000,position['balance'])
        self.assertEqual(-2000,position['period']['opening'])
        other=c.login('direct')
        c.request(c.company_a+self.route,other,status=404)
        self.post('/posting-period/close',{'through':self.yesterday.isoformat(),'revision':0,'reason':'Close opening date'})
        self.post(self.route,self.opening(500,2),status=409)
        self.post(self.route,self.opening(500,2,self.today),status=200)
        self.assertEqual(3,self.get(self.route)['revision'])

    def test_concurrent_zero_opening_and_late_failure_rollback(self):
        from psycopg import errors
        from concurrent.futures import ThreadPoolExecutor
        c=self.case
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(self.post,self.route,self.opening(n,0),self.owner,uuid4(),(200,409)) for n in (2000,4000)]
            results=[f.result() for f in futures]
        self.assertEqual(1,sum('id' in r for r in results))
        value=self.get(self.route)['amount']
        self.assertIn(value,(2000,4000))
        self.post(self.route,self.opening(value,1),status=409)
        self.post(self.route,self.opening(5000,1,self.today.replace(year=self.today.year+1)),status=400)
        # An explicit known zero is not a receipt or a positive journal entry.
        zero='/customers/'+c.office_customer+'/opening-balance'
        result=self.post(zero,self.opening(0,0))
        self.assertTrue(self.get(zero)['known'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertIsNone(c.pg.one(db,"SELECT ref FROM journal WHERE company=%s AND ref=%s",self.company,result['id']))
        # Direct insertion without a matching journal must fail on commit.
        with closing(c.pg.connect(c.dsn,c.schema)) as db:
            actor=c.pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='owner'",self.company)['user_id']
            with self.assertRaises(errors.CheckViolation),c.pg.write(db):
                db.execute("""INSERT INTO customer_opening_entries(company,id,customer,actor,revision,previous_amount,amount,effective_on,
                            effective_at,source,reason) VALUES (%s,%s,%s,%s,2,%s,9999,%s,%s::date::timestamp AT TIME ZONE 'Africa/Cairo','Synthetic','No journal')""",
                           (self.company,str(uuid4()),c.rep_customer,actor,value,self.today,self.today))
            with self.assertRaises(errors.CheckViolation),c.pg.write(db):
                db.execute("DELETE FROM customer_opening_entries WHERE company=%s AND customer=%s", (self.company,c.rep_customer))
        self.assertEqual(1,self.get(self.route)['revision'])
        self.post(self.route,self.opening(0,1,self.today))
        self.assertEqual(0,self.get(self.route)['amount'])
        self.assertEqual(0,self.get('/reconciliation')['count'])

    def test_browser_opening_and_print(self):
        from playwright.sync_api import sync_playwright,expect
        c=self.case
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            directory=page.locator('section').filter(has=page.get_by_role('heading',name='الأواجل وأرصدة العملاء',exact=True)).last
            directory.locator('[data-customer-id="'+c.rep_customer+'"]').click()
            section=page.locator('section').filter(has=page.get_by_role('heading',name='الرصيد الافتتاحي للعميل',exact=True)).last
            section.locator('input[name=amount]').fill('-25.50')
            section.locator('input[name=effective_on]').fill(self.yesterday.isoformat())
            section.locator('input[name=source]').fill('Verified test source')
            section.locator('input[name=reason]').fill('Opening browser')
            with page.expect_response(lambda r:r.url.endswith('/opening-balance') and r.request.method=='POST') as response:
                section.get_by_role('button',name='ترحيل الرصيد الافتتاحي',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            self.assertEqual(-2550,response.value.json()['amount'])
            browser.close()
        print_path=self.path+'/customers/'+c.rep_customer+'/print'
        html=c.request(print_path,self.owner,api=False)[0]
        self.assertIn('رصيد افتتاحي / تصحيح',html)

    def test_opening_with_dedicated_account_reader_and_receipt_writer(self):
        from madar import postgres_account_reader,postgres_receipt_writer,postgres_tenant
        from psycopg import errors
        from psycopg.conninfo import make_conninfo
        c=self.case
        self.post(self.route,self.opening(8000,0))
        before=self.get('/customers/'+c.rep_customer+'/statement')['balance']
        readers={company:c.provision_company_writer(postgres_account_reader.bind,company) for company in (c.company,self.company)}
        writers={company:c.provision_company_writer(postgres_receipt_writer.bind,company) for company in (c.company,self.company)}
        configs={}
        for name,data in (('reader',readers),('receipts',writers),('sales',self.writers)):
            f=c.database.parent/('opening-'+name+'.json');f.touch(mode=0o600);f.write_text(json.dumps(data));configs[name]=f
        c.stop();c.start(account_read_config=configs['reader'],receipt_write_config=configs['receipts'],sales_write_config=configs['sales'])
        self.owner=c.login('approval');self.rep=c.login('rep')
        customer='/customers/'+c.rep_customer
        self.assertEqual(before,self.get(customer+'/statement',self.rep)['balance'])
        key=uuid4()
        receipt=self.post(customer+'/receipts',{'amount':1500},self.rep,key)
        self.assertEqual(receipt,self.post(customer+'/receipts',{'amount':1500},self.rep,key))
        self.assertEqual(before-1500,self.get(customer+'/statement',self.rep)['balance'])
        self.assertEqual(0,self.get('/reconciliation')['count'])
        # Dedicated reader cannot mutate the source even with valid tenant scope.
        dsn=make_conninfo(c.dsn,**readers[self.company])
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company):
            self.assertIsNone(c.pg.one(db,'SELECT customer FROM customer_opening_entries WHERE company=%s',c.company))
        with closing(c.pg.connect(dsn,c.schema)) as db:
            with self.assertRaises(errors.InsufficientPrivilege),postgres_tenant.tenant_transaction(db,c.schema,self.company,writable=True):
                db.execute("DELETE FROM customer_opening_entries WHERE company=%s",(self.company,))



    def test_batch_preview_atomic_correction_and_browser(self):
        from playwright.sync_api import sync_playwright,expect
        c=self.case
        a,b=c.rep_customer,c.office_customer
        route_b='/customers/'+b+'/opening-balance'
        payload={'items':[{'customer':a,**self.opening(3000,0)},{'customer':b,**self.opening(-1000,0)}]}
        self.post('/opening-balances/preview',payload,self.accountant,status=403)
        self.post('/opening-balances/batch',payload,self.rep,status=403)
        preview=self.post('/opening-balances/preview',payload)
        self.assertEqual((2,3000,1000),(preview['valid_count'],preview['debit_delta'],preview['credit_delta']))
        self.assertEqual(0,self.get(self.route)['revision'])
        bad={'items':[payload['items'][0],{**payload['items'][1],'customer':c.customer}]}
        self.assertEqual(1,self.post('/opening-balances/preview',bad)['valid_count'])
        self.post('/opening-balances/batch',bad,status=404)
        self.assertEqual(0,self.get(self.route)['revision'])
        dup={'items':[payload['items'][0],payload['items'][0]]}
        self.post('/opening-balances/batch',dup,status=409)
        self.assertEqual(0,self.get(self.route)['revision'])
        key=uuid4()
        result=self.post('/opening-balances/batch',payload,key=key)
        self.assertEqual(result,self.post('/opening-balances/batch',payload,key=key))
        self.assertEqual((3000,-1000),(self.get(self.route)['amount'],self.get(route_b)['amount']))
        # A stale revision on the second row must roll back the entire correction.
        stale={'items':[{'customer':a,**self.opening(3500,1,self.today)},{'customer':b,**self.opening(0,0,self.today)}]}
        self.post('/opening-balances/batch',stale,status=409)
        self.assertEqual(3000,self.get(self.route)['amount'])
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'),args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('section').filter(has=page.get_by_role('heading',name='استيراد أرصدة افتتاحية أو تصحيح جماعي',exact=True)).last
            panel.locator('textarea').fill(a+'\t35.50\t1\n'+b+'\t0\t1')
            panel.locator('input[name=source]').fill('Verified batch source')
            panel.locator('input[name=reason]').fill('Batch correction')
            with page.expect_response(lambda r:r.url.endswith('/opening-balances/preview')) as response:
                panel.get_by_role('button',name='معاينة الدفعة').click()
            self.assertTrue(response.value.ok,response.value.text())
            expect(panel.get_by_role('button',name='ترحيل الدفعة المعتمدة')).to_be_enabled()
            with page.expect_response(lambda r:r.url.endswith('/opening-balances/batch')) as response:
                panel.get_by_role('button',name='ترحيل الدفعة المعتمدة').click()
            self.assertTrue(response.value.ok,response.value.text())
            browser.close()
        self.assertEqual((3550,0),(self.get(self.route)['amount'],self.get(route_b)['amount']))
        self.assertEqual(0,self.get('/reconciliation')['count'])


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresOpeningRecoveryTests(unittest.TestCase):
    def test_c14_upgrade_preserves_history_and_restore(self):
        from madar import current_snapshot,postgres_migration,postgres_recovery,postgres_statements,reconciliation,reports
        from datetime import datetime
        from psycopg import sql
        c=PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(c.doCleanups)
        c.setUp(procurement_staff=True,procurement_history=True)
        company=c.company_b.rsplit('/',1)[-1]
        # The 94-table contract is still 57 -> 035. Only the account chart
        # receives a new seed; compare all other mapped fingerprints unchanged.
        tables=tuple(t for t in current_snapshot.TABLES if t.name!='operating_accounts')
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            before=postgres_migration.manifest(db,postgres=True,tables=tables)
        c.stop()
        self.assertEqual(36,c.pg.initialize_opening_balances(c.dsn,c.schema))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(before,postgres_migration.manifest(db,postgres=True,tables=tables))
        c.start()
        owner=c.login('approval');today=datetime.now(reports.CAIRO).date().isoformat()
        c.request(c.company_b+'/customers/'+c.rep_customer+'/opening-balance',owner,
                  data={'amount':9000,'revision':0,'effective_on':today,'source':'Synthetic books','reason':'Opening'},key=uuid4())
        # Rehearsal backup uses the existing native tools and excludes auth sessions.
        c.stop()
        target=os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        def cleanup_target():
            with closing(c.pg.connect(target,c.schema)) as db,c.pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(c.schema)))
        self.addCleanup(cleanup_target)
        def state(db):
            rows=c.pg.rows(db,"SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema() AND table_type='BASE TABLE' ORDER BY table_name")
            import hashlib
            result={}
            for r in rows:
                name=r['table_name']
                if name in ('sessions','tenant_bindings'):continue
                values=db.execute(sql.SQL('SELECT to_jsonb(t)::text AS value FROM {} t ORDER BY to_jsonb(t)::text COLLATE "C"').format(sql.Identifier(name)))
                digest=hashlib.sha256();count=0
                for v in values:
                    digest.update(v['value'].encode()+b'\n');count+=1
                result[name]=(count,digest.hexdigest())
            return result
        with tempfile.TemporaryDirectory() as directory:
            archive=Path(directory)/'opening036.dump'
            with closing(c.pg.connect(c.dsn,c.schema)) as db:
                before=state(db)
                expected=postgres_statements.statement(db,company,{'id':c.rep_customer})
                postgres_recovery._native(db,'pg_dump','--format=custom','--no-owner','--no-privileges',
                    '--schema='+c.schema,'--exclude-table-data='+c.schema+'.sessions',
                    '--exclude-table-data='+c.schema+'.tenant_bindings','--file='+str(archive))
            with closing(c.pg.connect(target,c.schema)) as db:
                postgres_recovery._native(db,'pg_restore','--exit-on-error','--single-transaction','--no-owner','--no-privileges',str(archive))
                self.assertEqual(before,state(db))
                self.assertEqual(expected,postgres_statements.statement(db,company,{'id':c.rep_customer}))
                self.assertEqual(0,reconciliation.report(db,company,'owner','',postgres=True)['count'])
                self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM sessions')['n'])
                self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM tenant_bindings')['n'])
                self.assertEqual(36,c.pg.one(db,'SELECT max(version) AS n FROM storage_migrations')['n'])
        c.start()
