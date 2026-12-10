import hashlib
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from madar import core, migration_readiness as readiness, operations, storage
import test_workflows


class MigrationReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.live=self.root/'live.sqlite3';self.backup=self.root/'backup.sqlite3'
        core.initialize(self.live)
        with closing(core.connect(self.live)) as db, core.write(db):
            uid=core.new_user(db,{'email':'master@example.test','password':'fixture-password-only'},master=True)
            db.execute('INSERT INTO companies VALUES (?,?)',('c','شركة اختبار'))
            db.execute('INSERT INTO financial_wallets VALUES (?,?,?,?)',('c','w','محفظة','wallet'))
            db.execute('INSERT INTO sessions VALUES (?,?,?)',('synthetic-token-hash',uid,123456789))
        operations.snapshot(self.live,self.backup)

    def test_complete_inventory_and_restore(self):
        before=hashlib.sha256(self.backup.read_bytes()).hexdigest()
        data=readiness.inspect(self.backup)
        self.assertEqual(len(core.MIGRATIONS),data['sqlite_schema']);self.assertFalse(data['operational_postgres_supported'])
        self.assertEqual(95,len(data['tables']))
        self.assertEqual(1,data['tables']['financial_wallets']['rows'])
        for name in ('sales_documents','sales_document_lines','commercial_products','field_prospects','workspace_releases','access_releases','financial_allocations','automation_rules','automation_runs'):
            self.assertIn(name,data['tables'])
        target=self.root/'restored.sqlite3'
        result=readiness.rehearse_restore(self.backup,target)
        self.assertTrue(result['verified']);self.assertEqual(93,result['tables_compared'])
        self.assertEqual(0,readiness.inspect(target)['tables']['sessions']['rows'])
        self.assertEqual(before,hashlib.sha256(self.backup.read_bytes()).hexdigest())
        self.assertEqual(0o600,target.stat().st_mode&0o777)
        with self.assertRaises(FileExistsError): readiness.rehearse_restore(self.backup,target)

    def test_changed_row_detected_without_disclosing_value(self):
        before=readiness.inspect(self.backup)
        with closing(core.connect(self.backup)) as db, core.write(db):
            db.execute("UPDATE financial_wallets SET name='new secret value' WHERE id='w'")
        after=readiness.inspect(self.backup)
        self.assertNotEqual(before['tables']['financial_wallets']['sha256'],after['tables']['financial_wallets']['sha256'])
        self.assertEqual(before['tables']['companies'],after['tables']['companies'])
        self.assertNotIn('new secret value',readiness.canonical(after))

    def test_refuses_old_live_or_nonisolated_target(self):
        with self.assertRaises(ValueError): readiness.inspect(self.live)
        with self.assertRaises(ValueError): readiness.stage(self.backup,'unused','public')
        with self.assertRaises(ValueError): readiness.stage(self.backup,'','madar_archive_test')
        with closing(core.connect(self.backup)) as db:
            db.execute('PRAGMA user_version=54')
        with self.assertRaisesRegex(ValueError,'current SQLite schema'): readiness.inspect(self.backup)

    def test_canonical_types(self):
        self.assertEqual({'blob_base64':'AP8='},readiness.encode(b'\x00\xff'))
        self.assertEqual({'real_hex':'0x1.0000000000000p-1'},readiness.encode(.5))
        self.assertNotEqual(readiness.canonical([1]),readiness.canonical(['1']))
        self.assertEqual('"a""b"',readiness.identifier('a"b'))

    def test_transactional_sales_and_wallet_restore(self):
        f=test_workflows.FlowTests(); f.setUp();self.addCleanup(f.doCleanups)
        r=f.records(f.direct,f.owner_a,stock=8)
        body={'customer':r['customer'],'lines':[{'product':r['product'],'qty':2,'expected_unit_price':4750}], 'receipt_amount':2000}
        f.request(f.direct+'/sales-documents/orders',f.owner_a,body,uuid4())
        backup=self.root/'sales.sqlite3';restored=self.root/'sales-restored.sqlite3'
        operations.snapshot(f.database,backup)
        self.assertTrue(readiness.rehearse_restore(backup,restored)['verified'])
        company=f.direct.rsplit('/',1)[1]
        with closing(core.connect(restored)) as db:
            self.assertEqual(7500,core.customer_balance(db,company,r['customer']))
            self.assertEqual(1,db.execute('SELECT COUNT(*) FROM sales_documents WHERE company=?',(company,)).fetchone()[0])
            self.assertEqual(6,db.execute('SELECT stock FROM main_stock WHERE company=? AND product=?',(company,r['product'])).fetchone()[0])



@unittest.skipUnless(__import__('os').environ.get('MADAR_TEST_POSTGRES_DSN'), 'Isolated PostgreSQL test DSN is not configured')
class PostgreSQLArchiveRehearsalTests(unittest.TestCase):
    def test_real_postgres_archive_roundtrip(self):
        import os
        import psycopg
        from psycopg import sql
        dsn=os.environ['MADAR_TEST_POSTGRES_DSN']; schema='madar_archive_'+uuid4().hex
        with tempfile.TemporaryDirectory() as d:
            live=Path(d)/'live'; backup=Path(d)/'backup'
            core.initialize(live)
            with closing(core.connect(live)) as db,core.write(db):
                db.execute('INSERT INTO companies VALUES (?,?)',('c','شركة تجربة'))
            operations.snapshot(live,backup)
            try:
                result=readiness.stage(backup,dsn,schema)
                self.assertTrue(result['archive_verified']);self.assertFalse(result['operational_postgres_supported'])
                self.assertEqual(len(readiness.inspect(backup)['tables']),result['tables']);self.assertEqual(readiness.inspect(backup)['total_rows'],result['rows'])
                with self.assertRaises(psycopg.errors.DuplicateSchema): readiness.stage(backup,dsn,schema)
            finally:
                with psycopg.connect(dsn) as db:
                    db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
