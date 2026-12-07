import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from threading import Barrier
from uuid import uuid4

from madar import core, operations, postgres_migration as migration, storage


KEY = '12345678-1234-4234-9234-123456789012'
TEXT_PAYLOAD = '{ "company" : "company-a", "label" : "طلب", "amount" : 250 }'


class SnapshotFixture:
    def seed_snapshot(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name)
        self.live = self.path/'sqlite.sqlite3'
        self.source = self.path/'backup.sqlite3'
        # The legacy import contract accepts schema 47/48. Build the fixture
        # from the real historical migrations so it exercises that contract.
        storage.migrate(self.live, tuple(Path(core.__file__).with_name(name)
                                         for name in core.MIGRATIONS[:47]))
        with closing(core.connect(self.live)) as db, core.write(db):
            db.executemany('INSERT INTO companies(id,name) VALUES (?,?)',
                           [('company-a','الشركة الأولى'),('Company-B','شركة ثانية')])
            db.execute('INSERT INTO users(id,email,password) VALUES (?,?,?)',
                       ('actor','actor@example.test','fixture-only-hash'))
            db.execute("""INSERT INTO audit(id,company,actor,action,subject,created)
                          VALUES(500,NULL,'actor','system.fixture','bootstrap','2026-11-28 10:15:19.123456')""")

            def apply():
                core.audit(db,'company-a','actor','test.committed','order-a',{'amount':250})
                return {'amount':250,'reference':'order-a'}

            core.command(db,'company-a',{'id':'actor'},KEY,'/fixture',{'amount':250},apply)
            db.execute('UPDATE outbox SET payload=?,created=? WHERE id=501',
                       (TEXT_PAYLOAD,'2026-12-01T23:45:00+02:00'))
            db.execute("UPDATE audit SET created='2026-12-01 21:45:00' WHERE id=501")
            core.command(db,'Company-B',{'id':'actor'},KEY,'/fixture',{'amount':99},lambda:{'amount':99})
        operations.snapshot(self.live,self.source)

    def snapshot_hash(self):
        return sha256(self.source.read_bytes()).hexdigest()


class SQLitePreflightTests(SnapshotFixture, unittest.TestCase):
    def setUp(self):
        self.seed_snapshot()

    def test_dry_run_uses_read_only_snapshot_without_postgres_configuration(self):
        before = self.snapshot_hash()
        expected = migration.preflight(self.source)
        self.assertEqual('dry_run',expected['status'])
        self.assertEqual({'companies':2,'users':2,'commands':2,'audit':2,'outbox':1},
                         {table:result['rows'] for table,result in expected['tables'].items()})
        self.assertEqual(501,expected['max_audit_id'])
        env = {**os.environ,'MADAR_POSTGRES_DSN':'unreachable-test-value','MADAR_POSTGRES_SCHEMA':'invalid'}
        run = subprocess.run([sys.executable,'-m','madar.postgres_migration','dry-run',str(self.source)],
                             env=env,capture_output=True,text=True,check=True)
        self.assertEqual(expected,json.loads(run.stdout))
        self.assertNotIn('fixture-only-hash',run.stdout)
        self.assertNotIn('actor@example.test',run.stdout)
        self.assertNotIn(TEXT_PAYLOAD,run.stdout)
        self.assertEqual(before,self.snapshot_hash())
        self.assertFalse(Path(str(self.source)+'-wal').exists())
        blocked = subprocess.run([sys.executable,'-m','madar.postgres_migration','apply',str(self.source)],
                                 env=env,capture_output=True,text=True)
        self.assertEqual(2,blocked.returncode)
        self.assertIn('--synthetic',blocked.stderr)

    def test_rejects_live_wal_database_and_unverified_schema(self):
        with self.assertRaisesRegex(ValueError,'standalone SQLite backup|madar.operations backup'):
            migration.preflight(self.live)
        with closing(core.connect(self.source)) as db, core.write(db):
            db.execute('PRAGMA user_version=46')
        with self.assertRaisesRegex(ValueError,'schema 47'):
            migration.preflight(self.source)

    def test_rejects_corrupt_foreign_key_without_changing_the_source(self):
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("UPDATE audit SET actor='missing-user' WHERE id=501")
        before = self.snapshot_hash()
        with self.assertRaisesRegex(ValueError,'foreign key'):
            migration.preflight(self.source)
        self.assertEqual(before,self.snapshot_hash())

    def test_rejects_malformed_timestamp_and_json_instead_of_silently_reformatting(self):
        with closing(core.connect(self.source)) as db, core.write(db):
            db.execute("UPDATE audit SET created='2026-12-01T21:45:00.1234567' WHERE id=501")
        with self.assertRaisesRegex(ValueError,'audit, ordered row 2'):
            migration.preflight(self.source)
        with closing(core.connect(self.source)) as db, core.write(db):
            db.execute("UPDATE audit SET created='2026-12-01T21:45:00.123456' WHERE id=501")
            db.execute("UPDATE outbox SET payload='invalid legacy JSON' WHERE id=501")
        with self.assertRaisesRegex(ValueError,'outbox, ordered row 1'):
            migration.preflight(self.source)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'Isolated PostgreSQL test DSN is not configured')
class PostgreSQLSnapshotTests(SnapshotFixture, unittest.TestCase):
    def setUp(self):
        from madar import postgres_storage

        self.backend = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        # The fixture cluster is disposable and unique schemas remain available for inspecting failures.
        self.schema = 'madar_pilot_import_'+uuid4().hex
        self.backend.initialize(self.dsn,self.schema)
        self.seed_snapshot()

    def connect(self):
        return self.backend.connect(self.dsn,self.schema)

    def apply(self):
        return migration.import_snapshot(self.source,self.dsn,self.schema)

    def test_exact_contents_survive_import_retry_and_next_id(self):
        before = self.snapshot_hash()
        expected = migration.preflight(self.source)
        report = self.apply()
        self.assertEqual('imported',report['status'])
        self.assertEqual(expected['tables'],report['tables'])
        self.assertEqual(502,report['next_audit_id'])
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual(expected['tables'],migration.manifest(db,postgres=True)['tables'])
            row = self.backend.one(db,'SELECT id,payload,created FROM outbox')
            self.assertEqual({'id':501,'payload':TEXT_PAYLOAD,
                              'created':datetime(2026,12,1,21,45,tzinfo=timezone.utc)},row)
            self.assertIsNone(self.backend.one(db,'SELECT company FROM audit WHERE id=500')['company'])
            self.assertEqual([{'company':'Company-B'},{'company':'company-a'}],
                             self.backend.rows(db,'SELECT company FROM commands ORDER BY company COLLATE "C"'))
        self.assertEqual('already_imported',self.apply()['status'])
        self.assertEqual(before,self.snapshot_hash())
        with closing(self.connect()) as db, self.backend.write(db):
            self.assertEqual(502,self.backend.record_audit(db,'company-a','actor','test.after_import','ref'))

    def test_rejects_different_nonempty_target_without_merging(self):
        with closing(self.connect()) as db, self.backend.write(db):
            db.execute("INSERT INTO companies(id,name) VALUES ('company-a','Different')")
        with self.assertRaisesRegex(ValueError,'Target has different data'):
            self.apply()
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual([{'name':'Different'}],self.backend.rows(db,'SELECT name FROM companies'))
            self.assertEqual(0,self.backend.one(db,'SELECT COUNT(*) AS count FROM audit')['count'])

    def test_rejects_identical_target_if_the_next_generated_id_is_stale(self):
        self.assertEqual('imported',self.apply()['status'])
        with closing(self.connect()) as db, self.backend.write(db):
            db.execute('ALTER TABLE audit ALTER COLUMN id RESTART WITH 1')
        with self.assertRaisesRegex(ValueError,'identity is not ahead'):
            self.apply()
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual({'last_value':1,'is_called':False},
                             self.backend.one(db,'SELECT last_value,is_called FROM audit_id_seq'))

    def test_late_failure_rolls_back_all_five_tables_and_allows_retry(self):
        with closing(self.connect()) as db, self.backend.write(db):
            db.execute("ALTER TABLE outbox ADD CONSTRAINT fixture_reject CHECK (event<>'test.committed')")
        with self.assertRaises(self.backend.DatabaseError) as error:
            self.apply()
        self.assertEqual('constraint',self.backend.error_kind(error.exception))
        with closing(self.connect()) as db, self.backend.write(db):
            self.assertTrue(all(entry['rows']==0 for entry in migration.manifest(db,postgres=True)['tables'].values()))
            self.assertEqual({'last_value':1,'is_called':False},
                             self.backend.one(db,'SELECT last_value,is_called FROM audit_id_seq'))
            db.execute('ALTER TABLE outbox DROP CONSTRAINT fixture_reject')
        self.assertEqual('imported',self.apply()['status'])

    def test_parallel_imports_commit_exactly_one_copy(self):
        ready = Barrier(2)

        def start():
            ready.wait(timeout=5)
            return self.apply()['status']

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(start) for _ in range(2)]
            self.assertCountEqual(['imported','already_imported'],[job.result(timeout=10) for job in futures])
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual(migration.preflight(self.source)['tables'],migration.manifest(db,postgres=True)['tables'])
