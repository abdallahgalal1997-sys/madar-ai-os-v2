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
from unittest.mock import patch
from uuid import uuid4

from madar import current_snapshot, master_access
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


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test',
                     'independent disposable PostgreSQL staging clusters required')
class PostgresHTTPTests(cutover.Fixture, unittest.TestCase):
    def setUp(self):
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
        self.receipt_path = self.company_a+'/customers/'+self.customer+'/receipts'
        self.legacy_receipt_key = uuid4()
        self.legacy_receipt = fixture.request(self.receipt_path, fixture.owner_a,
                                              {'amount':100},self.legacy_receipt_key)[0]
        workflow = '/master'+fixture.approval+'/workflow'
        draft = fixture.request(workflow+'/draft', fixture.master,
                                {'approval':True,'fulfillment':True,'expected_version':1})[0]
        fixture.request(workflow+'/publish', fixture.master, {'draft_id':draft['draft']['id']})
        self.sqlite_cookie = fixture.owner_a
        self.transfer_path = Path(fixture.temp.name)/'staff-flow.sqlite3'
        cutover.operations.snapshot(fixture.database,self.transfer_path)
        self.assertEqual(35,pg.initialize_affiliate(self.dsn,self.schema))
        self.assertEqual('imported',current_snapshot.rehearse(
            self.transfer_path,self.dsn,self.schema,synthetic=True)['status'])
        fixture.doCleanups()

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.database = Path(tmp.name)/'must-not-exist.sqlite3'
        self.sqlite_open = self.enterContext(patch('madar.server.core.connect', side_effect=AssertionError('SQLite open')))
        self.sqlite_init = self.enterContext(patch('madar.server.core.initialize', side_effect=AssertionError('SQLite init')))
        self.sqlite_worker = self.enterContext(patch('madar.server.dispatch_overdue.run'))
        self.start()
        self.addCleanup(self.stop)

    def start(self):
        self.server = make_server(self.database, 0, postgres_staging_schema=self.schema)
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

    def request(self, path, session='', *, data=None, key=None, status=200, api=True):
        headers = {'Cookie':session}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        if key:
            headers['Idempotency-Key'] = str(key)
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=10)) as connection:
            connection.request('GET' if data is None else 'POST', ('/api/v1' if api else '')+path,
                               json.dumps(data) if data is not None else None, headers)
            response = connection.getresponse()
            result = json.loads(response.read())
        self.assertEqual(status,response.status,result)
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
        self.request(self.company_a+'/products',owner,status=404)
        self.request('/logout',owner,data={})
        self.request('/me',owner,status=401)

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
