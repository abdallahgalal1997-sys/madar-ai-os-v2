import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from time import sleep
from unittest.mock import patch
from uuid import uuid4

from madar import core, storage


class CommandStorageContract:
    def seed(self):
        with closing(self.connect()) as db, self.backend.write(db):
            for company in ('company-a','company-b'):
                db.execute(f'INSERT INTO companies(id,name) VALUES ({self.bind},{self.bind})', (company,company))
            for user in ('actor-a','actor-b'):
                db.execute(f'INSERT INTO users(id,email,password) VALUES ({self.bind},{self.bind},{self.bind})',
                           (user,user+'@example.test','fixture-hash'))

    def run_command(self, company, actor, key, amount=250, *, audit_actor=None, delay=0):
        with closing(self.connect()) as db, self.backend.write(db):
            def apply():
                if delay:
                    sleep(delay)
                core.audit(db,company,audit_actor or actor,'test.command',key,
                           {'amount':amount,'label':'طلب'},backend=self.backend)
                return {'amount':amount,'reference':key}
            return core.command(db,company,{'id':actor},key,'/fixture',{'amount':amount},
                                apply,backend=self.backend)

    def counts(self, db):
        return tuple(self.backend.one(db, f'SELECT COUNT(*) AS count FROM {table}')['count']
                     for table in ('commands','audit','outbox'))

    def test_replay_checks_actor_and_payload_and_scopes_keys_by_company(self):
        key = str(uuid4())
        result = self.run_command('company-a','actor-a',key)
        self.assertEqual(result,self.run_command('company-a','actor-a',key))
        for actor, amount in [('actor-b',250),('actor-a',251)]:
            with self.assertRaises(core.Problem) as problem:
                self.run_command('company-a',actor,key,amount)
            self.assertEqual((409,'idempotency_conflict'),(problem.exception.status,problem.exception.code))
        self.assertEqual({'amount':99,'reference':key},self.run_command('company-b','actor-a',key,99))
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual((2,2,2),self.counts(db))
            events = self.backend.rows(db, """SELECT a.company,a.subject,o.event,o.payload FROM audit a
                                              JOIN outbox o ON o.id=a.id ORDER BY a.company""")
            self.assertEqual([('company-a',250),('company-b',99)],
                             [(row['company'],json.loads(row['payload'])['amount']) for row in events])
            for row in events:
                self.assertEqual(key,row['subject'])
                self.assertEqual('test.command',row['event'])
                self.assertEqual({'company':row['company'],'amount':json.loads(row['payload'])['amount'],
                                  'label':'طلب'},json.loads(row['payload']))

    def test_constraint_at_final_write_rolls_back_audit_and_outbox_then_retries(self):
        key = str(uuid4())
        with self.assertRaises(self.backend.DatabaseError) as error:
            self.run_command('company-a','missing-actor',key,audit_actor='actor-a')
        self.assertEqual('constraint',self.backend.error_kind(error.exception))
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual((0,0,0),self.counts(db))
        self.run_command('company-a','actor-a',key)
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual((1,1,1),self.counts(db))

    def test_parallel_retries_commit_one_result_and_one_event(self):
        key = str(uuid4())
        barrier = Barrier(2)

        def send():
            barrier.wait(timeout=5)
            return self.run_command('company-a','actor-a',key,delay=0.1)

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(send) for _ in range(2)]
            self.assertEqual([{'amount':250,'reference':key}]*2,
                             [job.result(timeout=10) for job in futures])
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertEqual((1,1,1),self.counts(db))

    def test_read_snapshot_holds_during_concurrent_commit(self):
        with closing(self.connect()) as db:
            with self.backend.read(db):
                self.assertEqual((0,0,0),self.counts(db))
                self.run_command('company-a','actor-a',str(uuid4()))
                self.assertEqual((0,0,0),self.counts(db))
            with self.backend.read(db):
                self.assertEqual((1,1,1),self.counts(db))


class SQLiteCommandContractTests(CommandStorageContract, unittest.TestCase):
    backend = storage
    bind = '?'

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'madar.sqlite3'
        core.initialize(self.path)
        self.seed()

    def connect(self):
        return storage.connect(self.path)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'Isolated PostgreSQL test DSN is not configured')
class PostgreSQLCommandContractTests(CommandStorageContract, unittest.TestCase):
    bind = '%s'

    def setUp(self):
        from madar import postgres_storage
        self.backend = postgres_storage
        self.dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.schema = 'madar_pilot_test_'+uuid4().hex
        self.assertEqual(1,self.backend.initialize(self.dsn,self.schema))
        self.seed()

    def connect(self):
        return self.backend.connect(self.dsn,self.schema)

    def test_migration_restarts_and_read_is_read_only(self):
        self.assertEqual(1,self.backend.initialize(self.dsn,self.schema))
        with closing(self.connect()) as db:
            self.assertEqual([{'version':1}],self.backend.rows(db,'SELECT version FROM storage_migrations'))
            self.assertEqual(self.schema,self.backend.one(db,'SELECT current_schema() AS name')['name'])
            self.assertEqual('UTC',self.backend.one(db,'SHOW TIMEZONE')['TimeZone'])
            with self.assertRaises(self.backend.DatabaseError) as error, self.backend.read(db):
                db.execute('INSERT INTO companies(id,name) VALUES (%s,%s)', ('rejected','Rejected'))
            self.assertEqual('access',self.backend.error_kind(error.exception))
            self.assertEqual(2,self.backend.one(db,'SELECT COUNT(*) AS count FROM companies')['count'])

    def test_migration_failure_rolls_back_schema_and_versions(self):
        target = 'madar_pilot_test_'+uuid4().hex
        with patch.object(self.backend,'MIGRATIONS',('001_commands.sql','missing.sql')):
            with self.assertRaises(FileNotFoundError):
                self.backend.initialize(self.dsn,target)
        with closing(self.connect()) as db, self.backend.read(db):
            self.assertIsNone(self.backend.one(db,'SELECT to_regnamespace(%s) AS schema',target)['schema'])
        self.assertEqual(1,self.backend.initialize(self.dsn,target))
