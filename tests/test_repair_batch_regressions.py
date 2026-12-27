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
