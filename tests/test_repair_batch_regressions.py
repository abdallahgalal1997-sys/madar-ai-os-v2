"""Synthetic regression cases for staged PostgreSQL bindings and the SQLite CLI."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from madar import automation_worker, core, postgres_account_reader as accounts
from madar import postgres_activation as activation, postgres_auth as auth, storage


class ConfigTests(unittest.TestCase):
    company = '00000000-0000-0000-0000-000000000001'
    other = '00000000-0000-0000-0000-000000000002'
    dsn = 'dbname=synthetic'
    record = '{"user":"first","password":"example"}'

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'synthetic.json'
        self.path.touch(mode=0o600)

    def test_company_map_rejects_duplicates(self):
        # JSON member names must be compared after decoding, at every level.
        for entries in [
            f'"{self.company}":{self.record},"{self.company}":{self.record}',
            f'"{self.company}":' + r'{"user":"one","\u0075ser":"two","password":"example"}',
        ]:
            self.path.write_text('{' + entries + '}')
            try:
                accounts.load_company_dsns(self.dsn, self.path)
            except ValueError as exc:
                self.assertNotIn(self.company, str(exc))
                self.assertNotIn('example', str(exc))
            else:
                self.fail('MADAR-PG-MAP-DUPLICATES')

    def test_auth_rejects_duplicate_before_connection(self):
        self.path.write_text('{"user":"one","user":"two","password":"example"}')
        with patch.object(auth.Authentication, 'connection', return_value=contextlib.nullcontext()) as connect:
            try:
                auth.Authentication(self.dsn, 'synthetic', self.path)
            except ValueError as exc:
                self.assertNotIn('example', str(exc))
                connect.assert_not_called()
            else:
                self.fail('MADAR-PG-AUTH-DUPLICATES')

    def test_activation_rejects_duplicates(self):
        self.path.write_text('{"user":"one","password":"first","password":"second"}')
        try:
            activation._read(self.path)
        except ValueError as exc:
            self.assertNotIn('first', str(exc))
            self.assertNotIn('second', str(exc))
        else:
            self.fail('MADAR-PG-ACTIVATION-DUPLICATES')

    def test_valid_independent_bindings_and_private_file_check(self):
        mapping = {self.company: json.loads(self.record),
                   self.other: {'user': 'second', 'password': 'example'}}
        self.path.write_text(json.dumps(mapping))
        dsns = accounts.load_company_dsns(self.dsn, self.path)
        self.assertEqual(set(dsns), set(mapping))
        self.assertNotEqual(dsns[self.company], dsns[self.other])
        self.assertEqual(activation._read(self.path), mapping)
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):
            activation._read(self.path)

    def test_valid_auth_still_checks_connection(self):
        self.path.write_text(self.record)
        with patch.object(auth.Authentication, 'connection', return_value=contextlib.nullcontext()) as connect:
            self.assertTrue(auth.Authentication(self.dsn, 'synthetic', self.path).restricted)
            connect.assert_called_once()


class WorkerTests(unittest.TestCase):
    def invoke(self, failure):
        argv = ['worker', '--sqlite-primary', '--database', 'synthetic', '--company', 'test',
                '--master-email', 'synthetic@example.test']
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch('sys.argv', argv), patch.object(automation_worker, 'tick', side_effect=failure), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr), \
                self.assertRaises(SystemExit) as stop:
            automation_worker.main()
        self.assertEqual(stop.exception.code, 1)
        self.assertFalse(stdout.getvalue())
        return stderr.getvalue()

    def test_sqlite_error_redacted(self):
        diagnostic = 'SYNTHETIC_PRIVATE_DIAGNOSTIC'
        stderr = self.invoke(storage.DatabaseError(diagnostic))
        if diagnostic in stderr:
            self.fail('MADAR-WORKER-SQLITE-REDACT')
        self.assertEqual(stderr, 'Automation failed: database operation failed\n')

    def test_preserve_business_error_and_unexpected_failure(self):
        self.assertIn('company_not_found', self.invoke(core.Problem(404, 'company_not_found')))
        with self.assertRaises(RuntimeError):
            self.invoke(RuntimeError('unrelated problem'))


class OverdueLogTests(unittest.TestCase):
    """Synthetic database diagnostics and isolated retry behavior."""
    diagnostic = 'SYNTHETIC_OVERDUE_DB_DETAIL'

    def one_pass(self, module, target, failure, args, task_id, safe_message):
        from unittest.mock import Mock
        from madar import dispatch_overdue
        stop = Mock()
        stop.is_set.side_effect = [False, True]
        with self.assertLogs(level='ERROR') as capture, patch.object(module, target, side_effect=failure) as invoke:
            args[0](*args[1:], stop)
        invoke.assert_called_once()
        stop.wait.assert_called_once_with(dispatch_overdue.CHECK_INTERVAL)
        if self.diagnostic in '\n'.join(capture.output):
            self.fail(task_id)
        self.assertEqual([entry.getMessage() for entry in capture.records], [safe_message])
        self.assertIsNone(capture.records[0].exc_info)

    def test_postgres_log_does_not_expose_database_detail(self):
        from madar import postgres_dispatch_overdue as worker, postgres_storage as pg
        for exc in (pg.DatabaseError(self.diagnostic), RuntimeError(self.diagnostic)):
            self.one_pass(worker, 'collect', exc, (worker.run, 'synthetic', 'synthetic'),
                          'MADAR-PG-OVERDUE-LOG', 'Isolated PostgreSQL overdue worker failed')

    def test_sqlite_log_does_not_expose_database_detail(self):
        from madar import dispatch_overdue as worker
        self.one_pass(worker.core, 'connect', storage.DatabaseError(self.diagnostic),
                      (worker.run, 'synthetic'), 'MADAR-SQLITE-OVERDUE-LOG',
                      'Could not check overdue stock dispatches')

    def test_scoped_failure_does_not_block_other_company(self):
        from unittest.mock import Mock
        from madar import postgres_dispatch_overdue as worker, postgres_storage as pg, dispatch_overdue
        scoped = object.__new__(worker.ScopedOverdueWorker)
        first, second = Mock(), Mock()
        first.collect.side_effect = pg.DatabaseError(self.diagnostic)
        second.collect.return_value = dispatch_overdue.BATCH_SIZE
        scoped.workers = (first, second)
        stop = Mock()
        stop.is_set.side_effect = [False, False, False, True]
        with self.assertLogs(worker.__name__, level='WARNING') as capture:
            scoped.run(stop)
        first.collect.assert_called_once_with()
        second.collect.assert_called_once_with()
        self.assertNotIn(self.diagnostic, '\n'.join(capture.output))
        stop.wait.assert_called_once_with(0.1)


class BindingPreflightTests(unittest.TestCase):
    company = ConfigTests.company
    other = ConfigTests.other
    dsn = ConfigTests.dsn
    record = ConfigTests.record
    setUp = ConfigTests.setUp

    def test_reused_login_rejected_before_building_conninfo(self):
        self.path.write_text(json.dumps({
            self.company: {'user': 'shared', 'password': 'one'},
            self.other: {'user': 'shared', 'password': 'two'},
        }))
        with patch.object(accounts, 'make_conninfo', side_effect=AssertionError('MADAR-PG-REUSED-LOGIN')) as make:
            with self.assertRaises(ValueError):
                accounts.load_company_dsns(self.dsn, self.path)
            make.assert_not_called()

    def test_activation_rejects_malformed_existing_map_before_connection(self):
        credentials = self.path.with_name('credentials.json')
        credentials.touch(mode=0o600)
        credentials.write_text(self.record)
        self.path.write_text(json.dumps({self.other: {'user': 'second'}}))
        with patch('tools.run_staging_acceptance.preflight'), \
                patch.dict('os.environ', {'MADAR_TEST_POSTGRES_DSN': self.dsn}), \
                patch.object(activation.pg, 'connect', side_effect=AssertionError('MADAR-PG-ACTIVATION-INVALID-MAP')) as connect:
            with self.assertRaises(ValueError):
                activation.bind_configured_writer(self.dsn, 'madar_pilot_c14_' + '0' * 32,
                                                  self.company, credentials, self.path)
            connect.assert_not_called()


class PrivateConfigTests(unittest.TestCase):
    company = ConfigTests.company
    dsn = ConfigTests.dsn
    record = ConfigTests.record
    setUp = ConfigTests.setUp

    def test_company_map_rejects_public_or_linked_file_before_conninfo(self):
        self.path.write_text(json.dumps({self.company: json.loads(self.record)}))
        self.path.chmod(0o644)
        with patch.object(accounts, 'make_conninfo', side_effect=AssertionError('MADAR-PG-PRIVATE-COMPANY-MAP')) as make:
            with self.assertRaises(ValueError):
                accounts.load_company_dsns(self.dsn, self.path)
            self.path.chmod(0o600)
            link = self.path.with_name('linked-map.json')
            link.symlink_to(self.path)
            with self.assertRaises(ValueError):
                accounts.load_company_dsns(self.dsn, link)
            make.assert_not_called()

    def test_auth_rejects_public_or_linked_file_before_conninfo(self):
        self.path.write_text(self.record)
        self.path.chmod(0o644)
        with patch.object(auth, 'make_conninfo', side_effect=AssertionError('MADAR-PG-PRIVATE-AUTH-CONFIG')) as make:
            with self.assertRaises(ValueError):
                auth.Authentication(self.dsn, 'synthetic', self.path)
            self.path.chmod(0o600)
            link = self.path.with_name('linked-auth.json')
            link.symlink_to(self.path)
            with self.assertRaises(ValueError):
                auth.Authentication(self.dsn, 'synthetic', link)
            make.assert_not_called()
