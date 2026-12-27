"""Regression: PostgreSQL worker operational errors must fail closed without raw diagnostics."""
import contextlib
import io
import unittest
from unittest.mock import patch

from madar import automation_worker
from madar import postgres_storage as pg


class PostgresWorkerErrorTests(unittest.TestCase):
    def test_cli_redacts_postgres_failure(self):
        # A database error can include connection or SQL details. The CLI must
        # return a nonzero exit with a safe error rather than leaking a traceback.
        marker = "SYNTHETIC_PRIVATE_DATABASE_DIAGNOSTIC"
        argv = [
            "automation_worker", "--postgres-staging-schema", "madar_pilot_error",
            "--company", "synthetic-company", "--master-email", "master@example.test",
        ]
        stderr, stdout = io.StringIO(), io.StringIO()
        with patch("sys.argv", argv), patch.object(
            automation_worker, "tick_postgres", side_effect=pg.DatabaseError(marker)
        ), contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as stopped:
                automation_worker.main()
        self.assertEqual(stopped.exception.code, 1)
        self.assertIn("Automation failed:", stderr.getvalue())
        self.assertNotIn(marker, stderr.getvalue())
        self.assertNotIn("Traceback", stderr.getvalue())
        self.assertEqual(stdout.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
