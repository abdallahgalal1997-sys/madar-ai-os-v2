import json
import os
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from test_postgres_sales_migration import SalesFixture


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and
                     os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN'),
                     'Two isolated PostgreSQL cluster DSNs are required for the recovery drill')
class PostgreSQLRecoveryTests(SalesFixture, unittest.TestCase):
    def setUp(self):
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from madar import postgres_recovery, postgres_sales_migration, postgres_storage, postgres_tenant

        self.sql = sql
        self.make_conninfo = make_conninfo
        self.recovery = postgres_recovery
        self.pg = postgres_storage
        self.tenant = postgres_tenant
        self.source_dsn = os.environ['MADAR_TEST_POSTGRES_DSN']
        self.target_dsn = os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN']
        self.schema = 'madar_pilot_recovery_' + uuid4().hex
        self.seed()
        self.pg.initialize_sales_rls(self.source_dsn, self.schema)
        self.imported = postgres_sales_migration.apply_snapshot(self.snapshot, self.source_dsn, self.schema)
        self.source_roles = self.roles(self.source_dsn)
        self.target_roles = self.roles(self.target_dsn)
        for company, (role, _) in self.source_roles.items():
            self.tenant.bind_role(self.source_dsn, self.schema, role, company)
        self.bindings = {company: role for company, (role, _) in self.target_roles.items()}
        self.bundle = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'capture'
        self.assertEqual('backed_up', self.recovery.backup(self.source_dsn, self.schema, self.bundle)['status'])
        self.record = json.loads((self.bundle / 'manifest.json').read_text())

    def roles(self, dsn):
        roles = {}
        with closing(self.pg.connect(dsn, self.schema)) as admin, self.pg.write(admin):
            for company in (self.a, self.b):
                login = 'madar_recovery_' + uuid4().hex
                password = uuid4().hex
                admin.execute(self.sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(
                    self.sql.Identifier(login), self.sql.Literal(password)))
                roles[company] = login, self.make_conninfo(dsn, user=login, password=password)
        return roles

    def connect(self, dsn=None):
        return self.pg.connect(dsn or self.target_dsn, self.schema)

    def restore(self):
        return self.recovery.restore(self.target_dsn, self.schema, self.bundle)

    def activate(self, bindings=None):
        return self.recovery.activate(self.target_dsn, self.schema, self.bundle,
                                      self.bindings if bindings is None else bindings)

    def assert_target_not_visible(self):
        for _, dsn in self.target_roles.values():
            with closing(self.connect(dsn)) as login:
                with self.assertRaises(self.pg.DatabaseError) as rejected:
                    login.execute(self.sql.SQL('SELECT id FROM {}.orders').format(self.sql.Identifier(self.schema)))
                self.assertEqual('42501', rejected.exception.sqlstate)

    def test_matching_recovery_on_new_cluster_preserves_data_and_identity(self):
        self.assertEqual(self.imported['tables'], self.record['state']['tables'])
        self.assertEqual(self.imported['verification']['companies'], self.record['state']['companies'])
        self.assertEqual('restored', self.restore()['status'])
        self.assertEqual('already_restored', self.restore()['status'])
        with closing(self.connect()) as admin, self.pg.read(admin):
            self.assertEqual([], self.pg.rows(admin, 'SELECT * FROM tenant_bindings'))
            self.assertEqual(self.record['state']['sequence'],
                             self.pg.one(admin, 'SELECT last_value,is_called FROM audit_id_seq'))
        for login, _ in self.source_roles.values():
            with closing(self.connect()) as admin:
                self.assertIsNone(self.pg.one(admin, 'SELECT 1 FROM pg_roles WHERE rolname=%s', login))
        listing = subprocess.check_output(['pg_restore', '--list', self.bundle / 'sales.dump'], text=True)
        self.assertNotIn('TABLE DATA ' + self.schema + ' tenant_bindings', listing)
        self.assert_target_not_visible()
        with closing(self.connect(self.source_dsn)) as original, self.pg.read(original):
            self.assertEqual(2, self.pg.one(original, 'SELECT count(*) AS n FROM tenant_bindings')['n'])
            self.assertEqual(self.record['state'], self.recovery._state(original, self.schema))

    def test_activation_uses_target_logins_and_enforces_row_policies(self):
        self.restore()
        self.assert_target_not_visible()
        self.assertEqual('activated', self.activate()['status'])
        self.assertEqual('already_activated', self.activate()['status'])
        with self.assertRaisesRegex(ValueError, 'already shared'):
            self.restore()
        for company, other, balance, stock, reserved in ((self.a, self.b, 1300, 18, 3),
                                                          (self.b, self.a, 300, 11, 0)):
            _, dsn = self.target_roles[company]
            with closing(self.connect(dsn)) as login:
                self.assertEqual([], self.pg.rows(login, 'SELECT id FROM orders'))
                with self.tenant.tenant_transaction(login, self.schema, company):
                    self.assertEqual([{'id': company}], self.pg.rows(login, 'SELECT id FROM companies'))
                    self.assertEqual(balance, self.pg.one(login, 'SELECT sum(debit-credit) AS n '
                                                                 'FROM sales_account_entries')['n'])
                    self.assertEqual({'stock': stock, 'reserved': reserved}, self.pg.one(
                        login, 'SELECT stock,reserved FROM sales_stock_check'))
                with self.assertRaises(PermissionError), self.tenant.tenant_transaction(login, self.schema, other):
                    self.fail('Cross-company context was accepted.')
                with self.pg.write(login):
                    login.execute("SELECT set_config('madar.company',%s,true)", (other,))
                    self.assertEqual([], self.pg.rows(login, 'SELECT id FROM orders'))
                    self.assertEqual(0, login.execute('UPDATE order_delivery_details SET note=%s WHERE order_id=%s',
                                                      ('outside company scope', self.order)).rowcount)
        with closing(self.connect()) as admin, self.pg.read(admin):
            self.assertEqual(self.record['state'], self.recovery._state(admin, self.schema))

    def test_rejected_role_rolls_back_entire_activation_then_retry_works(self):
        self.restore()
        companies = sorted(self.bindings)
        bad = dict(self.bindings)
        bad[companies[-1]] = 'agent'
        with self.assertRaisesRegex(ValueError, 'unprivileged'):
            self.activate(bad)
        self.assert_target_not_visible()
        with closing(self.connect()) as admin, self.pg.read(admin):
            self.assertEqual([], self.pg.rows(admin, 'SELECT * FROM tenant_bindings'))
        self.assertEqual('activated', self.activate()['status'])

    def test_wrong_target_and_archive_checksum_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'separate PostgreSQL cluster'):
            self.recovery.restore(self.source_dsn, self.schema, self.bundle)
        with self.assertRaisesRegex(ValueError, 'schema name'):
            self.recovery.restore(self.target_dsn, self.schema + '_x', self.bundle)
        with (self.bundle / 'sales.dump').open('ab') as archive:
            archive.write(b'changed after capture')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.restore()
        self.assert_schema_absent()

    def assert_schema_absent(self):
        with closing(self.connect()) as admin:
            self.assertIsNone(self.pg.one(admin, 'SELECT 1 FROM pg_namespace WHERE nspname=%s', self.schema))

    def test_sql_failure_inside_native_restore_rolls_back_and_allows_retry(self):
        # A target-side database DDL failure after the transaction has created the schema and tables.
        name = 'stop_restore_' + uuid4().hex
        with closing(self.connect()) as admin:
            admin.execute(self.sql.SQL("""CREATE FUNCTION public.{}() RETURNS event_trigger LANGUAGE plpgsql AS
                          $$ BEGIN RAISE EXCEPTION 'synthetic restore failure'; END; $$""").format(
                              self.sql.Identifier(name)))
            try:
                admin.execute(self.sql.SQL("""CREATE EVENT TRIGGER {} ON ddl_command_end
                              WHEN TAG IN ('CREATE VIEW') EXECUTE FUNCTION public.{}()""").format(
                                  self.sql.Identifier(name), self.sql.Identifier(name)))
                try:
                    with self.assertRaisesRegex(RuntimeError, 'pg_restore failed'):
                        self.restore()
                    self.assert_schema_absent()
                finally:
                    admin.execute(self.sql.SQL('DROP EVENT TRIGGER {}').format(self.sql.Identifier(name)))
            finally:
                admin.execute(self.sql.SQL('DROP FUNCTION public.{}()').format(self.sql.Identifier(name)))
        self.assertEqual('restored', self.restore()['status'])

    def test_reconciled_difference_prevents_activation_and_preserves_source(self):
        self.restore()
        with closing(self.connect()) as admin, self.pg.write(admin):
            admin.execute("UPDATE journal SET amount=amount+1 WHERE company=%s AND kind='receipt'", (self.a,))
        with self.assertRaisesRegex(ValueError, 'differs from the capture'):
            self.activate()
        self.assert_target_not_visible()
        with closing(self.connect(self.source_dsn)) as original, self.pg.read(original):
            self.assertEqual(self.record['state'], self.recovery._state(original, self.schema))

    def test_backup_rejects_source_with_disabled_row_policy_and_removes_partial_bundle(self):
        with closing(self.connect(self.source_dsn)) as original, self.pg.write(original):
            original.execute('ALTER TABLE orders DISABLE ROW LEVEL SECURITY')
        rejected = self.bundle.parent / 'rejected'
        with self.assertRaisesRegex(ValueError, '003 row security'):
            self.recovery.backup(self.source_dsn, self.schema, rejected)
        self.assertFalse(rejected.exists())

    def test_global_data_role_membership_prevents_restore_to_destination(self):
        login, _ = self.target_roles[self.a]
        with closing(self.connect()) as admin:
            admin.execute(self.sql.SQL('GRANT pg_read_all_data TO {}').format(self.sql.Identifier(login)))
            try:
                with self.assertRaisesRegex(ValueError, 'global data roles'):
                    self.restore()
                self.assert_schema_absent()
            finally:
                admin.execute(self.sql.SQL('REVOKE pg_read_all_data FROM {}').format(self.sql.Identifier(login)))
        self.assertEqual('restored', self.restore()['status'])
