import hashlib
import json
import os
import re
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from madar import core, financial_wallets, operations, postgres_migration as legacy, postgres_v2 as v2, quotations, storage
from test_postgres_sales_migration import SalesFixture


class CandidateSourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.live = Path(tmp.name) / 'live.sqlite3'
        self.backup = Path(tmp.name) / 'backup.sqlite3'
        core.initialize(self.live)

    def snapshot(self):
        operations.snapshot(self.live, self.backup)

    def test_schema55_preflight_and_private_data_not_exported(self):
        with closing(core.connect(self.live)) as db, core.write(db):
            db.execute("INSERT INTO companies VALUES ('a','private company')")
            db.execute("INSERT INTO users VALUES ('owner','private@example.test','private hash',1)")
            db.execute("INSERT INTO financial_wallets VALUES ('a','w','private wallet','bank')")
            db.execute("INSERT INTO financial_allocations(company,id,source,destination,amount,actor,reason) VALUES ('a','move','main','w',9000,'owner','private reason')")
            db.execute("INSERT INTO workspace_drafts VALUES ('a','draft',0,'{}','owner')")
            db.execute("INSERT INTO sessions VALUES ('private token','owner',9000)")
        self.snapshot()
        before = hashlib.sha256(self.backup.read_bytes()).hexdigest()
        result = v2.preflight(self.backup)
        self.assertEqual(55, result['source_schema'])
        self.assertEqual(93, result['source_table_count'])
        self.assertEqual(17, len(result['validated_tables']))
        self.assertEqual(1, result['validated_tables']['financial_allocations']['rows'])
        self.assertEqual(1, result['validated_tables']['workspace_drafts']['rows'])
        self.assertNotIn('sessions', result['validated_tables'])
        self.assertTrue(result['sessions_excluded'])
        self.assertFalse(result['import_performed'])
        self.assertFalse(result['operational_postgres_supported'])
        self.assertNotIn('private', json.dumps(result))
        self.assertEqual(before, hashlib.sha256(self.backup.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError, '47 or 48'):
            legacy.preflight(self.backup)

    def test_invalid_timestamp_and_json_fail_closed(self):
        with closing(core.connect(self.live)) as db, core.write(db):
            db.execute("INSERT INTO companies VALUES ('a','A')")
            db.execute("INSERT INTO users VALUES ('u','a@example.test','hash',1)")
            db.execute("INSERT INTO access_releases VALUES ('a',1,'{}','u','bad timestamp')")
        self.snapshot()
        with self.assertRaisesRegex(ValueError, 'Invalid value in access_releases'):
            v2.preflight(self.backup)
        self.backup.unlink()
        with closing(core.connect(self.live)) as db, core.write(db):
            db.execute("UPDATE access_releases SET created=CURRENT_TIMESTAMP,config='bad json'")
        self.snapshot()
        with self.assertRaisesRegex(ValueError, 'Invalid value in access_releases'):
            v2.preflight(self.backup)

    def test_old_schema_and_live_database_refused(self):
        with self.assertRaises(ValueError):
            v2.preflight(self.live)
        self.snapshot()
        with closing(storage.connect(self.backup)) as db:
            db.execute('PRAGMA user_version=54')
        with self.assertRaisesRegex(ValueError, 'Unsupported SQLite schema'):
            v2.preflight(self.backup)
        for schema in ('public','madar_pilot_existing','madar_pilot_v2_;DROP',''):
            with self.assertRaises(ValueError):
                v2.require_schema(schema)

    def test_rehearsal_rejects_unmapped_tracking_before_connecting(self):
        with closing(core.connect(self.live)) as db, core.write(db):
            db.execute("INSERT INTO companies VALUES ('a','A')")
            db.execute("INSERT INTO location_policies VALUES ('a',1,'{}')")
        self.snapshot()
        with self.assertRaisesRegex(ValueError, 'Field location data is outside'):
            v2.import_synthetic(self.backup, None, 'madar_pilot_v2_test')

    def test_rehearsal_rejects_unreconciled_wallets_before_connecting(self):
        with closing(core.connect(self.live)) as db, core.write(db):
            db.execute("INSERT INTO companies VALUES ('a','A')")
            db.execute("INSERT INTO users VALUES ('u','synthetic@example.test','hash',1)")
            db.execute("""INSERT INTO financial_allocations(company,id,source,destination,amount,actor,reason)
                          VALUES ('a','move','main','missing-wallet',100,'u','synthetic')""")
        self.snapshot()
        with self.assertRaisesRegex(ValueError, 'source finance and inventory reconciliation requires review'):
            v2.import_synthetic(self.backup, None, 'madar_pilot_v2_test')

    def test_candidate_covers_all_missing_table_names(self):
        migrations = Path(v2.__file__).with_name('postgres_migrations')
        previous = '\n'.join(p.read_text() for p in sorted(migrations.glob('0*.sql')) if p.name[:3] < '031')
        old = set(re.findall(r'CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(\w+)', previous, re.I))
        candidate = (migrations / '031_v2_relational_candidate.sql').read_text()
        created = set(re.findall(r'CREATE TABLE\s+(\w+)', candidate, re.I))
        with closing(storage.connect(self.live)) as db:
            expected = set(v2.source_catalog(db))
        self.assertEqual(expected-old, created)
        self.assertEqual(v2.CANDIDATE_TABLES, created)
        self.assertEqual(17, len(created))
        self.assertIn('ALTER TABLE quotations ADD COLUMN commercial_total', candidate)
        self.assertTrue(v2.require_schema('madar_pilot_v2_test') is None)

    def test_catalog_diff_reports_missing_columns_keys_and_type_conversion(self):
        a = {'table': {'columns': {'id': {'type':'TEXT','required':True}, 'money':{'type':'INTEGER','required':True}, 'old':{'type':'TEXT','required':False}}, 'primary_key':['id']}, 'missing': {'columns':{},'primary_key':[]}}
        b = {'table': {'columns': {'id': {'type':'text','required':False}, 'money':{'type':'bigint','required':True}, 'new':{'type':'text','required':False}}, 'primary_key':['money']}, 'extra': {'columns':{},'primary_key':[]}}
        result = v2.catalog_diff(a,b)
        self.assertEqual(['missing'], result['missing_tables'])
        self.assertEqual(['extra'], result['extra_tables'])
        diff = result['table_differences']['table']
        self.assertEqual(['old'],diff['missing_columns'])
        self.assertEqual(['new'],diff['extra_columns'])
        self.assertEqual(['id'],diff['nullability_differences'])
        self.assertTrue(diff['primary_key_differs'])
        self.assertEqual('money',diff['type_conversions'][0]['column'])
        self.assertFalse(result['operational_postgres_supported'])


@unittest.skipUnless(os.getenv('MADAR_TEST_POSTGRES_DSN'), 'Isolated PostgreSQL test DSN required')
class CandidateImportTests(SalesFixture, unittest.TestCase):
    def test_tracking_archive_retires_devices_without_cross_company_history(self):
        from madar import postgres_storage as pg
        from psycopg import errors, sql

        self.seed()
        snapshot = self.live.with_name('tracking-archive.sqlite3')
        with closing(core.connect(self.live)) as db, core.write(db):
            for company, customer, captured_at, ended_at in (
                (self.a, self.customer_a, 1250, None), (self.b, self.customer_b, 1750, 1800),
            ):
                rep = core.new_user(db, {'email': f'{company}@example.test', 'password': 'synthetic-tracking-only'})
                db.execute("INSERT INTO members VALUES (?,?,'rep')", (company, rep))
                db.execute("INSERT INTO location_policies VALUES (?,1,'{}')", (company,))
                db.execute("INSERT INTO location_devices VALUES (?,'same-device',?,'old-device-credential',?)",
                           (company, rep, None if company == self.a else 1900))
                db.execute("INSERT INTO tracking_sessions VALUES (?,'same-session',?,'same-device',1,1000,2000,?)",
                           (company, rep, ended_at))
                db.execute("""INSERT INTO location_events VALUES
                    (?,'same-event','same-session',?,?,NULL,'point',30.1,31.2,4.5,0)""",
                           (company, captured_at, captured_at + 5))
                db.execute("""INSERT INTO customer_tracking_sites VALUES
                    (?,?,'same-site',1,'Synthetic',30.1,31.2,1,?,1000,'test')""", (company, customer, rep))
        operations.snapshot(self.live, snapshot)
        before = hashlib.sha256(snapshot.read_bytes()).hexdigest()

        dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        schema = 'madar_pilot_v2_' + uuid4().hex
        role = 'madar_archive_login_' + uuid4().hex
        def drop():
            with closing(pg.connect(dsn, schema)) as db:
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
                db.execute(sql.SQL('DROP ROLE IF EXISTS {}').format(sql.Identifier(role)))
        self.addCleanup(drop)
        v2.initialize(dsn, schema)
        with closing(pg.connect(dsn, schema)) as db:
            db.execute('GRANT SELECT ON location_events TO PUBLIC')
        with self.assertRaisesRegex(ValueError, 'default-deny'):
            v2.import_synthetic(snapshot, dsn, schema, include_tracking=True)
        with closing(pg.connect(dsn, schema)) as db:
            self.assertEqual(0, pg.one(db, 'SELECT count(*) AS n FROM companies')['n'])
            db.execute('REVOKE SELECT ON location_events FROM PUBLIC')

        result = v2.import_synthetic(snapshot, dsn, schema, include_tracking=True)
        self.assertTrue(result['tracking_archived'])
        self.assertEqual(92, len(result['tables']))
        self.assertNotIn('old-device-credential', json.dumps(result))
        for table in legacy.FIELD_LOCATION_TABLES:
            self.assertEqual(2, result['tables'][table]['rows'])
        self.assertEqual('already_imported', v2.import_synthetic(
            snapshot, dsn, schema, include_tracking=True)['status'])
        self.assertEqual(before, hashlib.sha256(snapshot.read_bytes()).hexdigest())
        with closing(pg.connect(dsn, schema)) as db:
            self.assertEqual({self.a: 1251, self.b: 1800}, {
                row['company']: row['ended_at'] for row in pg.rows(db, 'SELECT company,ended_at FROM tracking_sessions')})
            self.assertEqual({self.a: 0, self.b: 1900}, {
                row['company']: row['revoked_at'] for row in pg.rows(db, 'SELECT company,revoked_at FROM location_devices')})
            self.assertEqual([{'credential_hash': 'archived:same-device'}],
                             pg.rows(db, 'SELECT DISTINCT credential_hash FROM location_devices'))
            self.assertEqual({self.a: 1250, self.b: 1750}, {
                row['company']: row['captured_at'] for row in pg.rows(db, 'SELECT company,captured_at FROM location_events')})
            db.execute(sql.SQL('CREATE ROLE {} NOLOGIN').format(sql.Identifier(role)))
            db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema), sql.Identifier(role)))
            db.execute(sql.SQL('SET ROLE {}').format(sql.Identifier(role)))
            try:
                with self.assertRaises(errors.InsufficientPrivilege):
                    db.execute('SELECT latitude FROM location_events')
                with self.assertRaises(errors.InsufficientPrivilege):
                    db.execute("UPDATE tracking_sessions SET ended_at = NULL WHERE id='same-session'")
            finally:
                db.execute('RESET ROLE')

    def test_transactional_rehearsal_preserves_two_companies_and_drops_sessions(self):
        from madar import postgres_storage as pg
        from psycopg import sql

        self.seed()
        snapshot = self.live.with_name('rehearsal.sqlite3')
        with closing(core.connect(self.live)) as db, core.write(db):
            owner = core.one(db, "SELECT id FROM users WHERE email='a@example.test'")
            wallet = financial_wallets.create(db, self.a, owner, 'owner',
                                              {'name': 'Rehearsal wallet', 'kind': 'bank'})['id']
            financial_wallets.receive(db, self.a, owner, 'owner',
                                      {'customer': self.customer_a, 'wallet': wallet, 'amount': 400})
            quote = quotations.create(db, self.a, owner, 'owner', {
                'customer': self.customer_a, 'product': self.product_a, 'qty': 2,
            }, commercial_total=1800)['id']
            db.execute("""INSERT INTO sales_documents(company,id,kind,number,customer,actor,source_quote)
                          VALUES (?,?,?,?,?,?,?)""",
                       (self.a, 'z-quote', 'quotations', 1, self.customer_a, owner['id'], None))
            db.execute("""INSERT INTO sales_documents(company,id,kind,number,customer,actor,source_quote)
                          VALUES (?,?,?,?,?,?,?)""",
                       (self.a, 'a-order', 'orders', 1, self.customer_a, owner['id'], 'z-quote'))
            db.execute("""INSERT INTO sales_document_lines(company,document,position,quote_id,list_price)
                          VALUES (?,?,?,?,?)""", (self.a, 'z-quote', 1, quote, 950))
            db.execute("""INSERT INTO sales_document_lines(company,document,position,order_id,list_price)
                          VALUES (?,?,?,?,?)""", (self.a, 'a-order', 1, self.order, 950))
            db.execute('INSERT INTO sessions VALUES (?,?,?)', ('synthetic-session', owner['id'], 9000))
        operations.snapshot(self.live, snapshot)
        before = hashlib.sha256(snapshot.read_bytes()).hexdigest()

        dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        schema = 'madar_pilot_v2_' + uuid4().hex
        def drop():
            with closing(pg.connect(dsn, schema)) as db:
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
        self.addCleanup(drop)
        v2.initialize(dsn, schema)
        with closing(pg.connect(dsn, schema)) as db:
            db.execute('ALTER TABLE financial_allocations ADD CONSTRAINT rehearsal_reject CHECK (amount < 400)')
        with self.assertRaisesRegex(ValueError, 'Candidate import failed'):
            v2.import_synthetic(snapshot, dsn, schema)
        with closing(pg.connect(dsn, schema)) as db:
            self.assertEqual(0, pg.one(db, 'SELECT count(*) AS n FROM companies')['n'])
            self.assertEqual(0, pg.one(db, 'SELECT count(*) AS n FROM sales_documents')['n'])
            db.execute('ALTER TABLE financial_allocations DROP CONSTRAINT rehearsal_reject')

        result = v2.import_synthetic(snapshot, dsn, schema)
        self.assertEqual('imported', result['status'])
        self.assertEqual({'status': 'consistent', 'companies': 2}, result['source_reconciliation'])
        self.assertEqual(87, len(result['tables']))
        self.assertEqual(2, result['tables']['companies']['rows'])
        self.assertNotIn('sessions', result['tables'])
        self.assertNotIn('synthetic-session', json.dumps(result))
        self.assertFalse(result['operational_postgres_supported'])
        self.assertEqual('already_imported', v2.import_synthetic(snapshot, dsn, schema)['status'])
        self.assertEqual(before, hashlib.sha256(snapshot.read_bytes()).hexdigest())
        with closing(pg.connect(dsn, schema)) as db:
            self.assertEqual(0, pg.one(db, 'SELECT count(*) AS n FROM sessions')['n'])
            self.assertEqual(1800, pg.one(db, 'SELECT commercial_total FROM quotations')['commercial_total'])
            self.assertEqual('z-quote', pg.one(db, "SELECT source_quote FROM sales_documents WHERE id='a-order'")['source_quote'])
            self.assertEqual(400, pg.one(db, 'SELECT amount FROM financial_allocations WHERE company=%s AND destination=%s',
                                         self.a, wallet)['amount'])
            self.assertEqual([], pg.rows(db, 'SELECT id FROM financial_wallets WHERE company=%s', self.b))
            self.assertEqual({self.a: 900, self.b: 300}, {
                row['company']: row['balance'] for row in pg.rows(db,
                    'SELECT company, sum(debit-credit) AS balance FROM sales_account_entries GROUP BY company')})
            self.assertEqual({self.a: (18, 3), self.b: (11, 0)}, {
                row['company']: (row['stock'], row['reserved']) for row in pg.rows(db,
                    'SELECT company,stock,reserved FROM sales_stock_check')})


@unittest.skipUnless(os.getenv('MADAR_TEST_POSTGRES_DSN'), 'Isolated PostgreSQL test DSN required')
class CandidateLiveTests(unittest.TestCase):
    def test_upgrade_catalog_and_constraints(self):
        import psycopg
        from psycopg import sql
        from madar import postgres_storage as pg
        dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        schema = 'madar_pilot_v2_' + uuid4().hex
        def drop():
            with psycopg.connect(dsn) as db:
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
        self.addCleanup(drop)
        self.assertEqual(30, pg.initialize_field_location(dsn, schema))
        role = 'madar_v2_test_' + uuid4().hex
        def drop_role():
            with psycopg.connect(dsn) as db:
                db.execute(sql.SQL('DROP OWNED BY {}').format(sql.Identifier(role)))
                db.execute(sql.SQL('DROP ROLE {}').format(sql.Identifier(role)))
        self.addCleanup(drop_role)
        with psycopg.connect(dsn) as db:
            db.execute(sql.SQL('CREATE ROLE {} NOLOGIN').format(sql.Identifier(role)))
            db.execute(sql.SQL('GRANT USAGE ON SCHEMA {} TO {}').format(sql.Identifier(schema),sql.Identifier(role)))
            db.execute(sql.SQL('ALTER DEFAULT PRIVILEGES IN SCHEMA {} GRANT ALL ON TABLES TO {}').format(sql.Identifier(schema),sql.Identifier(role)))
        self.assertEqual(31, v2.initialize(dsn, schema))
        self.assertEqual(31, v2.initialize(dsn, schema))
        with tempfile.TemporaryDirectory() as d:
            live, backup = Path(d)/'live.sqlite3', Path(d)/'backup.sqlite3'
            core.initialize(live); operations.snapshot(live,backup)
            result = v2.compare(backup,dsn,schema)
            self.assertEqual([], result['missing_tables'])
            self.assertFalse(result['operational_postgres_supported'])
            with closing(pg.connect(dsn,schema)) as db, pg.read(db):
                actual = v2.postgres_catalog(db,schema)
                for table in v2.TABLES:
                    self.assertEqual(set(table.columns),set(actual[table.name]['columns']),table.name)
                    self.assertEqual(list(table.key),actual[table.name]['primary_key'],table.name)
                for name in v2.CANDIDATE_TABLES:
                    r = pg.one(db, '''SELECT c.relrowsecurity, (SELECT count(*) FROM pg_catalog.pg_policy p WHERE p.polrelid=c.oid) policies
                        FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname=%s AND c.relname=%s''',schema,name)
                    self.assertTrue(r['relrowsecurity'],name)
                    self.assertEqual(0,r['policies'],name)
                    self.assertFalse(pg.one(db, '''SELECT EXISTS(SELECT 1 FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace CROSS JOIN LATERAL pg_catalog.aclexplode(c.relacl) a WHERE n.nspname=%s AND c.relname=%s AND a.grantee=0) granted''',schema,name)['granted'],name)
        with closing(pg.connect(dsn,schema)) as db:
            db.execute("INSERT INTO companies VALUES ('a','A'),('b','B')")
            db.execute("INSERT INTO users VALUES ('u','u@example.test','hash',0)")
            db.execute("INSERT INTO financial_wallets VALUES ('a','w','Cash','cash'),('b','w','cash','cash')")
            with self.assertRaises(psycopg.errors.UniqueViolation):
                db.execute("INSERT INTO financial_wallets VALUES ('a','w2','cASH','cash')")
            # SQLite NOCASE is ASCII-only, so non-ASCII case variants remain distinct.
            db.execute("INSERT INTO financial_wallets VALUES ('a','w3','Ä','cash'),('a','w4','ä','cash')")
            with self.assertRaises(psycopg.errors.CheckViolation):
                db.execute("INSERT INTO field_target_defaults VALUES ('a','2026-12-07',-1)")
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                db.execute("INSERT INTO field_target_overrides VALUES ('b','u','2026-12-07',40)")
            with self.assertRaises(psycopg.errors.CheckViolation):
                db.execute("INSERT INTO financial_allocations(company,id,source,destination,amount,actor,reason) VALUES ('a','x','main','main',100,'u','test')")
            self.assertEqual(0,pg.one(db,'SELECT count(*) n FROM sessions')['n'])
            for name in v2.CANDIDATE_TABLES:
                qualified = schema + '.' + name
                for privilege in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER'):
                    self.assertFalse(pg.one(db,'SELECT pg_catalog.has_table_privilege(%s,%s,%s) allowed',role,qualified,privilege)['allowed'], (name,privilege))
            # Even a deliberately granted SELECT/INSERT cannot bypass default-deny RLS.
            db.execute(sql.SQL('GRANT SELECT, INSERT ON financial_wallets TO {}').format(sql.Identifier(role)))
            db.execute(sql.SQL('SET ROLE {}').format(sql.Identifier(role)))
            try:
                self.assertEqual(0,pg.one(db,'SELECT count(*) n FROM financial_wallets')['n'])
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    db.execute("INSERT INTO financial_wallets VALUES ('a','blocked','Blocked','cash')")
            finally:
                db.execute('RESET ROLE')
