import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from madar import core, storage, cutover_inventory, backup_worker


class GuardTests(unittest.TestCase):
    def test_no_sqlite_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'forbidden.sqlite3'
            for env, engine in [('production','sqlite'), ('production','postgres'), ('development','postgres')]:
                with patch.dict(os.environ, {'MADAR_ENV':env,'MADAR_DATABASE_ENGINE':engine}):
                    with self.assertRaisesRegex(ValueError, 'M280'):
                        storage.connect(path)
                    with self.assertRaisesRegex(ValueError, 'M280'):
                        core.initialize(path)
                    self.assertFalse(path.exists())
                    with self.assertRaisesRegex(ValueError, 'M280'):
                        backup_worker.tick(path, Path(directory)/'absent', None, 7, at=None)

    def test_inventory_is_not_acceptance(self):
        result = cutover_inventory.collect()
        self.assertEqual(len(core.MIGRATIONS), result['sqlite_schema'])
        self.assertEqual(result['sqlite_table_count'], result['same_name_count'] + result['no_same_name_count'])
        self.assertEqual(result['no_same_name_count'], 0)
        self.assertFalse(result['release_ready'])
        session = next(row for row in result['tables'] if row['table']=='sessions')
        self.assertEqual(['031_server_sessions.sql'], session['postgres_declarations'])
        for row in result['tables']:
            if row['table'] in ('commercial_products','commercial_customers','commercial_policies','sales_documents','sales_document_lines'):
                self.assertEqual(['032_commercial_documents.sql'],row['postgres_declarations'])


class SessionContract:
    def exercise(self, db, backend):
        email = 'checkpoint@example.invalid'
        password = 'example-long-test-password'
        salt = bytes.fromhex('b0'*16)
        stored = salt.hex()+':'+core.password_digest(password,salt)
        placeholder = '%s' if backend is not storage else '?'
        with backend.write(db):
            db.execute('INSERT INTO users(id,email,password,master) VALUES ('+','.join([placeholder]*4)+')',
                       ('test-user',email,stored,0))
        for invalid in ('wrong-password',''):
            with self.assertRaises(core.Problem) as problem:
                core.login(db, {'email':email,'password':invalid},backend=backend)
            self.assertEqual(401,problem.exception.status)
        with patch('madar.core.time.time', return_value=1000):
            token = core.login(db, {'email':email,'password':password},backend=backend)
            self.assertEqual('test-user',core.identity(db,token,backend=backend)['id'])
        with patch('madar.core.time.time', return_value=29800):
            with self.assertRaises(core.Problem):
                core.identity(db,token,backend=backend)
            second = core.login(db, {'email':email,'password':password},backend=backend)
            with self.assertRaises(RuntimeError), backend.write(db):
                core.revoke_session(db,second,backend=backend)
                raise RuntimeError('rollback')
            self.assertEqual('test-user',core.identity(db,second,backend=backend)['id'])
            with backend.write(db):
                core.revoke_session(db,second,backend=backend)
            with self.assertRaises(core.Problem):
                core.identity(db,second,backend=backend)
        self.assertEqual(0,db.execute('SELECT count(*) AS n FROM sessions').fetchone()['n'])


class SQLiteSessionTests(SessionContract, unittest.TestCase):
    def test_shared_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'test.sqlite3'
            core.initialize(path)
            with closing(storage.connect(path)) as db:
                self.exercise(db,storage)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN'), 'isolated PostgreSQL test DSN required')
class PostgreSQLSessionTests(SessionContract, unittest.TestCase):
    def test_shared_contract(self):
        from madar import postgres_storage as pg
        from psycopg import sql
        dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        schema = 'madar_pilot_auth_'+uuid4().hex
        # New random test schema; no existing schema can be replaced.
        self.assertEqual(31,pg.initialize_server_auth(dsn,schema))
        try:
            with closing(pg.connect(dsn,schema)) as db:
                self.exercise(db,pg)
        finally:
            with closing(pg.connect(dsn,schema)) as db, pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))


    def test_commercial_schema_rehearsal(self):
        from madar import postgres_storage as pg
        from psycopg import sql
        dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        schema = 'madar_pilot_comm_'+uuid4().hex
        self.assertEqual(32,pg.initialize_commercial_documents(dsn,schema))
        try:
            with closing(pg.connect(dsn,schema)) as db:
                expected = {e['table']:e['sqlite_columns'] for e in cutover_inventory.collect()['tables'] if '032_commercial_documents.sql' in e['postgres_declarations']}
                for table,columns in expected.items():
                    actual = pg.rows(db, 'SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position',schema,table)
                    self.assertEqual(set(columns),{r['column_name'] for r in actual})
                    info = pg.one(db, 'SELECT c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s AND c.relname=%s',schema,table)
                    self.assertTrue(info['relrowsecurity'])
        finally:
            with closing(pg.connect(dsn,schema)) as db, pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
