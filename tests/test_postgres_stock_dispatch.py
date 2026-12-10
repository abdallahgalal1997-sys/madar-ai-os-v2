import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Barrier, Thread
from uuid import uuid4

from madar import core, dispatch_overdue, operations, postgres_sales_migration as sales, server, stock_custody
from madar import stock_dispatch_incidents
from test_postgres_stock_custody import StockCustodyFixture


class StockDispatchFixture(StockCustodyFixture):
    def seed_stock_dispatch(self):
        self.seed_stock_custody()
        self.before_dispatch = self.snapshot
        self.snapshot = self.snapshot.with_name('stock-dispatch.sqlite3')
        with closing(core.connect(self.live)) as db:
            with core.write(db):
                self.ship_a = stock_custody.create(db,self.a,self.owner_a,'owner',{
                    'product':self.product_a,'rep':self.reps[self.a],'direction':'issue','qty':10,'expected_on':'2001-01-01',
                })['id']
                self.ship_b = stock_custody.create(db,self.b,self.owner_b,'owner',{
                    'product':self.product_b,'rep':self.reps[self.b],'direction':'issue','qty':4,
                })['id']
                stock_custody.review(db,self.b,self.owner_b,'owner',self.ship_b,'approve',{})
                rep = {'id':self.reps[self.a],'master':0}
                data = {'qty':6,'note':'Synthetic partial receipt'}
                key = str(uuid4())

                def receive():
                    return stock_custody.move_dispatch(db,self.a,rep,'rep',self.ship_a,'receive',data)

                first = core.command(db,self.a,rep,key,'dispatch-receive',data,receive)
                self.assertEqual((6,4), (first['received'],first['remaining']))
                self.assertEqual(first,core.command(db,self.a,rep,key,'dispatch-receive',data,receive))
                self.assertEqual(4,stock_custody.permitted_dispatch(db,self.a,rep,'rep',self.ship_a)['remaining'])
            self.assertEqual(1,dispatch_overdue.collect(db))
            self.assertEqual(0,dispatch_overdue.collect(db))
            with core.write(db):
                stock_custody.reschedule(db,self.a,self.owner_a,'owner',self.ship_a,
                                         {'expected_on':'2001-01-02','revision':0})
            self.assertEqual(1,dispatch_overdue.collect(db))
            self.assertEqual(0,dispatch_overdue.collect(db))
            with core.write(db):
                stock_custody.move_dispatch(db,self.a,self.owner_a,'owner',self.ship_a,'recover',
                                            {'qty':1,'note':'Synthetic recovered piece'})
                self.incident = stock_dispatch_incidents.create(db,self.a,rep,'rep',self.ship_a,
                                                                {'qty':2,'reason':'Synthetic shortage'})['id']
                stock_dispatch_incidents.review(db,self.a,self.owner_a,'owner',self.ship_a,self.incident,
                                                'approve',{'qty':1,'reason':'Synthetic counted loss'})
                self.pending_incident = stock_dispatch_incidents.create(
                    db,self.b,self.owner_b,'owner',self.ship_b,{'qty':1,'reason':'Synthetic pending incident'})['id']
        operations.snapshot(self.live,self.snapshot)


class DispatchSourceTests(StockDispatchFixture,unittest.TestCase):
    def setUp(self):
        self.seed_stock_dispatch()

    def test_partial_recovery_loss_and_alerts_reconcile(self):
        digest = self.digest()
        previous = sales.preflight(self.before_dispatch,include_stock_custody=True)
        report = sales.preflight(self.snapshot,include_stock_dispatch=True)
        a,b = (report['companies'][company] for company in (self.a,self.b))
        ship = a['dispatches'][self.ship_a]
        self.assertEqual((10,6,1,1,2,'partial'),tuple(ship[key] for key in
                         ('qty','received','recovered','lost','remaining','status')))
        self.assertEqual({'0','1'},set(ship['alerts']))
        self.assertEqual({'qty':2,'settled_qty':1,'status':'approved'},ship['incidents'][self.incident])
        self.assertEqual({'stock':27,'reserved':3},a['products'][self.product_a])
        self.assertEqual({'stock':12,'reserved':3},a['main_stock'][self.product_a])
        self.assertEqual(13,a['stock_custody'][0]['stock'])
        self.assertEqual((4,'in_transit'),tuple(b['dispatches'][self.ship_b][key] for key in ('remaining','status')))
        self.assertEqual('pending',b['dispatches'][self.ship_b]['incidents'][self.pending_incident]['status'])
        self.assertEqual({'stock':7,'reserved':0},b['main_stock'][self.product_b])
        for company,stats in ((self.a,a),(self.b,b)):
            for key in ('cash','customers','suppliers','accounts'):
                self.assertEqual(previous['companies'][company][key],stats[key])
        self.assertEqual(digest,self.digest())

    def test_blocks_overshoot_and_wrong_recipient(self):
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE stock_dispatch_movements SET actor=? WHERE kind='receive'",(self.owner_a['id'],))
        with self.assertRaisesRegex(ValueError,'invalid actor or quantity'):
            sales.preflight(self.snapshot,include_stock_dispatch=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute("UPDATE stock_dispatch_movements SET actor=?,qty=11 WHERE kind='receive'",(self.reps[self.a],))
            db.execute('UPDATE stock_custody SET stock=stock+5 WHERE company=? AND product=?',(self.a,self.product_a))
        with self.assertRaisesRegex(ValueError,'operational dry run requires review'):
            sales.preflight(self.snapshot,include_stock_dispatch=True)
        from madar import postgres_stock_custody, postgres_stock_dispatch
        with closing(core.connect(self.snapshot)) as db:
            transfers = postgres_stock_custody.transfer_documents(db,includes_dispatch=True)
            with self.assertRaisesRegex(ValueError,'exceeds the historical quantity'):
                postgres_stock_dispatch.historical_metrics(db,transfers)

    def test_blocks_inconsistent_alert_and_older_slice(self):
        with self.assertRaisesRegex(ValueError,'stock_dispatch'):
            sales.preflight(self.snapshot,include_stock_custody=True)
        with closing(core.connect(self.snapshot)) as db,core.write(db):
            db.execute('UPDATE stock_dispatch_overdue_alerts SET schedule_revision=2 WHERE schedule_revision=1')
        with self.assertRaisesRegex(ValueError,'alert does not match'):
            sales.preflight(self.snapshot,include_stock_dispatch=True)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'),'PostgreSQL source DSN is required')
class DispatchPostgreSQLTests(StockDispatchFixture,unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage
        self.pg = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_stock_dispatch_'+uuid4().hex
        self.seed_stock_dispatch()

    def connect(self,dsn=None):
        return self.pg.connect(dsn or self.dsn,self.schema)

    def apply(self):
        return sales.apply_snapshot(self.snapshot,self.dsn,self.schema,include_stock_dispatch=True)

    def role(self,dsn):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        name,password = 'madar_dispatch_'+uuid4().hex,uuid4().hex
        with closing(self.connect(dsn)) as admin,self.pg.write(admin):
            admin.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(sql.Identifier(name),sql.Literal(password)))
        return name,make_conninfo(dsn,user=name,password=password)

    def test_concurrent_import_reconciles_and_does_not_duplicate(self):
        self.assertEqual(16,self.pg.initialize_stock_dispatch(self.dsn,self.schema))
        gate = Barrier(2)

        def execute():
            gate.wait(timeout=5)
            return self.apply()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(execute) for _ in range(2)]
            results = [task.result(timeout=12) for task in tasks]
        self.assertCountEqual(['imported','already_imported'],[result['status'] for result in results])
        expected = sales.preflight(self.snapshot,include_stock_dispatch=True)
        for result in results:
            self.assertEqual(expected['companies'],result['verification']['companies'])
            self.assertEqual(expected['tables'],result['tables'])

    def test_wrong_postgres_view_rolls_back_all_rows(self):
        from madar import postgres_migration
        self.pg.initialize_stock_dispatch(self.dsn,self.schema)
        with closing(self.connect()) as db,self.pg.write(db):
            db.execute('ALTER VIEW sales_dispatch_progress RENAME TO original_dispatch_progress')
            db.execute('CREATE VIEW sales_dispatch_progress AS SELECT company,id,rep,product,qty,'
                       'received,recovered,lost,remaining+1 AS remaining FROM original_dispatch_progress')
        with self.assertRaisesRegex(ValueError,'differs from the audited movements'):
            self.apply()
        with closing(self.connect()) as db,self.pg.read(db):
            manifest = postgres_migration.manifest(db,postgres=True,tables=sales.STOCK_DISPATCH_TABLES)
            self.assertTrue(all(row['rows']==0 for row in manifest['tables'].values()))

    def test_upgrade_015_keeps_roles_and_refuses_different_snapshot(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_stock_custody(self.dsn,self.schema)
        with self.assertRaisesRegex(ValueError,'version 16'):
            self.apply()
        sales.apply_snapshot(self.before_dispatch,self.dsn,self.schema,include_stock_custody=True)
        name,login = self.role(self.dsn)
        tenant.bind_role(self.dsn,self.schema,name,self.a)
        self.assertEqual(16,self.pg.initialize_stock_dispatch(self.dsn,self.schema))
        replay = sales.apply_snapshot(self.before_dispatch,self.dsn,self.schema,include_stock_dispatch=True)
        self.assertEqual('already_imported',replay['status'])
        with self.assertRaisesRegex(ValueError,'No merge'):
            self.apply()
        with closing(self.connect(login)) as db,tenant.tenant_transaction(db,self.schema,self.a):
            self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_dispatch_progress'))

    def test_tenant_traffic_is_scoped_and_text_is_private(self):
        from madar import postgres_tenant as tenant
        self.pg.initialize_stock_dispatch(self.dsn,self.schema)
        self.apply()
        for company,other,ship,qty in ((self.a,self.b,self.ship_a,2),(self.b,self.a,self.ship_b,4)):
            name,login = self.role(self.dsn)
            tenant.bind_role(self.dsn,self.schema,name,company)
            with closing(self.connect(login)) as db:
                self.assertEqual([],self.pg.rows(db,'SELECT id FROM sales_dispatch_progress'))
                with tenant.tenant_transaction(db,self.schema,company):
                    self.assertEqual([{'id':ship,'remaining':qty}],self.pg.rows(db,'SELECT id,remaining FROM sales_dispatch_progress'))
                    self.assertEqual([],self.pg.rows(db,'SELECT id FROM stock_dispatch_incidents WHERE company=%s',other))
                for statement in ('SELECT reason FROM stock_dispatch_incidents','SELECT note FROM stock_dispatch_movements',
                                  'UPDATE stock_dispatch_overdue_alerts SET schedule_revision=99'):
                    with self.assertRaises(self.pg.DatabaseError) as denied:
                        with tenant.tenant_transaction(db,self.schema,company,writable=True):
                            db.execute(statement)
                    self.assertEqual('42501',denied.exception.sqlstate)

    @unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),'PostgreSQL restore DSN is required')
    def test_restore_preserves_transit_and_http_usable_stock(self):
        from madar import postgres_recovery as recovery
        target = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.pg.initialize_stock_dispatch(self.dsn,self.schema)
        imported = self.apply()
        bundle = self.snapshot.with_name('dispatch-pg-backup')
        recovery.backup(self.dsn,self.schema,bundle)
        self.assertEqual(16,json.loads((bundle/'manifest.json').read_text())['schema_version'])
        self.assertEqual('restored',recovery.restore(target,self.schema,bundle)['status'])
        self.assertEqual('already_restored',recovery.restore(target,self.schema,bundle)['status'])
        owners = {company:self.role(target) for company in (self.a,self.b)}
        self.assertEqual('activated',recovery.activate(target,self.schema,bundle,
                         {company:identity[0] for company,identity in owners.items()})['status'])
        with closing(self.connect(target)) as db,self.pg.read(db):
            self.assertEqual(imported['verification']['companies'],sales.target_metrics(db,include_stock_dispatch=True))
        config = self.snapshot.with_name('private-config.json')
        config.touch(mode=0o600)
        config.write_text(json.dumps({'schema':self.schema,'companies':{c:v[1] for c,v in owners.items()}}))
        with server.make_server(self.live,0,postgres_read_config=config) as http:
            thread = Thread(target=http.serve_forever)
            thread.start()
            try:
                with closing(HTTPConnection('127.0.0.1',http.server_port,timeout=5)) as client:
                    payload = json.dumps({'email':'a@example.test','password':'synthetic-fixture-only'})
                    client.request('POST','/api/v1/login',payload,{'Content-Type':'application/json'})
                    response = client.getresponse()
                    self.assertEqual(200,response.status)
                    cookie = response.getheader('Set-Cookie').split(';',1)[0]
                    response.read()
                    root = f'/api/v1/companies/{self.a}/products/{self.product_a}'
                    client.request('GET',root+'/inventory-ledger',headers={'Cookie':cookie})
                    result = client.getresponse()
                    self.assertEqual(200,result.status)
                    data = json.loads(result.read())
                    self.assertEqual(2,data['in_transit'])
                    self.assertEqual({'stock':27,'reserved':3,'available':22},data['current'])
            finally:
                http.shutdown()
                thread.join(timeout=5)
