"""Current snapshot mapping tests; all fixtures are synthetic."""
import hashlib
import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from madar import automation, core, current_snapshot as snapshot, financial_wallets, master_access, master_workspace, operations, storage, postgres_migration as migration
import test_commercial


class Fixture:
    def seed(self):
        self.fixture = test_commercial.CommercialTests()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        f = self.fixture
        company, owner = f.direct, f.owner_a
        r = f.setup_commercial(company, owner)
        body = {'customer':r['customer'],'lines':[{'product':r['product'],'qty':1,'unit':'carton','expected_pack_size':6,'expected_unit_price':4000,'discount_per_unit':200,'bonus_qty':1}], 'document_discount':100}
        quote = f.request(company+'/sales-documents/quotations',owner,body,uuid4())[0]
        order = f.request(company+'/quotations/'+quote['lines'][0]['id']+'/convert',owner,{},uuid4())[0]
        self.assertEqual(22700,order['total'])
        self.company = company.split('/')[-1]
        self.product = r['product']
        self.customer = r['customer']
        with closing(storage.connect(f.database)) as db, storage.write(db):
            actor = db.execute("SELECT user_id FROM members WHERE company=? AND role='owner'",(self.company,)).fetchone()[0]
            owner_user = {'id':actor,'master':0}
            master_user = core.one(db,'SELECT id,master FROM users WHERE master=1')
            wallet = financial_wallets.create(db,self.company,owner_user,'owner',
                                             {'name':'synthetic-wallet-name','kind':'wallet'})['id']
            rule = {'event':'receipt.posted','assigned_only':False,'due_days':1,
                    'reason':'collection','note':'Synthetic receipt follow-up'}
            automation.create(db,self.company,master_user,rule)
            financial_wallets.receive(db,self.company,owner_user,'owner',
                                      {'customer':self.customer,'wallet':wallet,'amount':1700})
            self.assertEqual(1,automation.run(db,self.company,master_user,{'confirm':True})['created'])
            for studio in (master_workspace, master_access):
                config = studio.defaults()
                draft = studio.save(db,self.company,master_user,
                                    {'expected_version':0,'expected_draft':None,'config':config})['draft']
                studio.publish(db,self.company,master_user,{'draft_id':draft['id']})
                studio.save(db,self.company,master_user,
                            {'expected_version':1,'expected_draft':None,'config':config})
            db.execute('INSERT INTO field_target_defaults VALUES (?,?,?)',(self.company,'2026-12-07',40))
            db.execute('INSERT INTO field_target_overrides VALUES (?,?,?,?)',(self.company,actor,'2026-12-07',55))
            db.execute("INSERT INTO field_performance_policies VALUES (?,?,'2026-12-07',50000,12000,12,200,100)",
                       (self.company,actor))
            db.execute("INSERT INTO field_territories VALUES (?,'territory-1','Synthetic territory',?)",(self.company,actor))
            db.execute("""INSERT INTO field_prospects(company,id,rep,name,region,phone,note,status,customer,
                                                      latitude,longitude,accuracy,location_at)
                          VALUES (?,'lead-1',?,'Synthetic lead','Synthetic territory','','','converted',?,
                                  30.25,31.125,8,150)""",(self.company,actor,self.customer))
            db.execute("INSERT INTO commercial_policies VALUES (?,500,1000)",(self.company,))
            db.execute("INSERT INTO location_policies VALUES (?,1,'{}')",(self.company,))
            db.execute("INSERT INTO location_devices VALUES (?,'device-1',?,'synthetic-credential-hash',NULL)",
                       (self.company,actor))
            db.execute("INSERT INTO tracking_sessions VALUES (?,'session-1',?,'device-1',1,100,200,NULL)",
                       (self.company,actor))
            db.execute("""INSERT INTO location_events(company,id,session,captured_at,received_at,kind)
                          VALUES (?,'event-1','session-1',150,151,'gps_disabled')""",(self.company,))
            db.execute("""INSERT INTO customer_tracking_sites
                          VALUES (?,?,'site-1',1,'Synthetic site',30.25,31.125,1,?,150,'synthetic')""",
                       (self.company,self.customer,actor))
        self.path = Path(f.temp.name)/'cutover57.sqlite3'
        operations.snapshot(f.database,self.path)


class CurrentSnapshotTests(Fixture,unittest.TestCase):
    def setUp(self):
        self.seed()

    def test_all_tables_mapped_and_sensitive_values_not_reported(self):
        before=hashlib.sha256(self.path.read_bytes()).hexdigest()
        report=snapshot.preflight(self.path)
        self.assertEqual(94,report['mapped_tables'])
        self.assertEqual(95,report['source_tables'])
        self.assertGreater(report['excluded_sessions'],0)
        self.assertFalse(report['production_approved'])
        for name in ('commercial_products','quotations','sales_documents','sales_document_lines','financial_wallets','field_target_defaults'):
            self.assertGreater(report['tables'][name]['rows'],0,name)
        self.assertNotIn('synthetic-wallet-name',str(report))
        self.assertNotIn('synthetic-credential-hash',str(report))
        self.assertEqual(1,report['tables']['location_devices']['rows'])
        self.assertEqual(1,report['tables']['location_events']['rows'])
        for table in snapshot.EXTRA:
            self.assertGreater(report['tables'][table.name]['rows'],0,table.name)
        self.assertNotIn('sessions',report['tables'])
        self.assertEqual(before,hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertIn('endpoint',report['credential_columns_omitted']['web_push_subscriptions'])

    def test_commercial_total_preserved_in_mapping_and_detected_when_changed(self):
        quote = next(t for t in snapshot.TABLES if t.name=='quotations')
        with migration.open_snapshot(self.path,snapshot.TABLES,supported_versions=(57,)) as db:
            self.assertEqual(22700,next(migration.canonical_rows(db,quote))[-1])
        with closing(storage.connect(self.path)) as db,storage.write(db):
            db.execute('UPDATE quotations SET commercial_total=commercial_total+1')
        with self.assertRaisesRegex(ValueError,'does not reconcile'):
            snapshot.preflight(self.path)

    def test_new_table_or_column_requires_explicit_mapping(self):
        with closing(storage.connect(self.path)) as db,storage.write(db):
            db.execute('CREATE TABLE unexpected_private_records(id TEXT PRIMARY KEY)')
        with self.assertRaisesRegex(ValueError,'table mappings'):
            snapshot.preflight(self.path)
        with closing(storage.connect(self.path)) as db,storage.write(db):
            db.execute('DROP TABLE unexpected_private_records')
            db.execute('ALTER TABLE financial_wallets ADD COLUMN extra TEXT')
        with self.assertRaisesRegex(ValueError,'financial_wallets'):
            snapshot.preflight(self.path)


class SnapshotGuardTests(unittest.TestCase):
    def test_parent_first_and_cycles_and_missing(self):
        parent=('a','z','quotations',1,'c','u',None,None,None)
        child=('a','a','orders',1,'c','u',None,'z',None)
        self.assertEqual([parent,child],list(snapshot.ordered_documents([child,parent])))
        with self.assertRaisesRegex(ValueError,'missing'):
            list(snapshot.ordered_documents([child]))
        with self.assertRaisesRegex(ValueError,'cyclic'):
            list(snapshot.ordered_documents([('a','z','quotations',1,'c','u',None,'a',None),child]))

    def test_production_or_non_synthetic_refused_before_database_access(self):
        with patch.dict(os.environ,{'MADAR_ENV':'production','MADAR_DISPOSABLE_TEST_CLUSTERS':'yes','MADAR_TEST_POSTGRES_DSN':'fixture'}):
            with self.assertRaisesRegex(ValueError,'Synthetic disposable'):
                snapshot.rehearse('not-a-file','fixture','madar_pilot_c14_'+uuid4().hex,synthetic=True)
        with patch.dict(os.environ,{'MADAR_ENV':'test','MADAR_DISPOSABLE_TEST_CLUSTERS':'yes','MADAR_TEST_POSTGRES_DSN':'fixture'}):
            for name,synthetic in [('public',True),('madar_pilot_c14_'+uuid4().hex,False)]:
                with self.assertRaisesRegex(ValueError,'Synthetic disposable'):
                    snapshot.rehearse('not-a-file','fixture',name,synthetic=synthetic)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL staging clusters required')
class CurrentSnapshotPostgresTests(Fixture,unittest.TestCase):
    def test_full_current_snapshot_rehearsal(self):
        from tools.run_staging_acceptance import preflight
        preflight()
        from psycopg import sql
        from madar import postgres_recovery, postgres_storage as pg
        from madar.postgres_quotations import workspace
        self.seed()
        dsn=os.environ['MADAR_TEST_POSTGRES_DSN'];schema='madar_pilot_c14_'+uuid4().hex
        def cleanup():
            with closing(pg.connect(dsn,schema)) as db,pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
        self.addCleanup(cleanup)
        self.assertEqual(35,pg.initialize_affiliate(dsn,schema))
        result=snapshot.rehearse(self.path,dsn,schema,synthetic=True)
        self.assertEqual('imported',result['status'])
        self.assertEqual('already_imported',snapshot.rehearse(self.path,dsn,schema,synthetic=True)['status'])
        restore_dsn = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        def clean_restore():
            with closing(pg.connect(restore_dsn,schema)) as db,pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
        self.addCleanup(clean_restore)

        with closing(pg.connect(dsn,schema)) as db,pg.read(db):
            self.assertEqual(22700,pg.one(db,'SELECT commercial_total FROM quotations')['commercial_total'])
            quote, = workspace(db,self.company,rep=None)
            self.assertEqual((22700,22700,'converted'),
                             (quote['total'],quote['commercial_total'],quote['status']))
            self.assertEqual([],workspace(db,self.company,rep='another-representative'))
            self.assertEqual([],workspace(db,'another-company',rep=None))
            self.assertEqual(0,pg.one(db,'SELECT count(*) AS n FROM sessions')['n'])
            self.assertEqual({'credential_hash':'archived:device-1','revoked_at':0},
                             pg.one(db,'SELECT credential_hash,revoked_at FROM location_devices'))
            self.assertEqual(151,pg.one(db,'SELECT ended_at FROM tracking_sessions')['ended_at'])
            self.assertEqual(150,pg.one(db,'SELECT captured_at FROM location_events')['captured_at'])
            self.assertEqual(94,len(result['import']['tables']))
            self.assertEqual(21000,int(pg.one(db,"""SELECT SUM(debit-credit) AS balance FROM sales_account_entries
                                                    WHERE company=%s AND customer=%s""",
                                             self.company,self.customer)['balance']))
            self.assertEqual(33,pg.one(db,'SELECT stock FROM products WHERE company=%s AND id=%s',
                                       self.company,self.product)['stock'])
            self.assertEqual(1700,pg.one(db,'SELECT amount FROM financial_allocations WHERE company=%s',
                                         self.company)['amount'])
            manifest = migration.manifest(db,postgres=True,tables=snapshot.TABLES)
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory)/'schema57.dump'
            with closing(pg.connect(dsn,schema)) as db:
                postgres_recovery._native(db,'pg_dump','--format=custom','--schema='+schema,'--file='+str(archive))
            with closing(pg.connect(restore_dsn,schema)) as db:
                postgres_recovery._native(db,'pg_restore','--exit-on-error','--single-transaction',str(archive))
                with pg.read(db):
                    self.assertEqual(manifest,migration.manifest(db,postgres=True,tables=snapshot.TABLES))
                    self.assertEqual(0,pg.one(db,'SELECT count(*) AS n FROM sessions')['n'])

