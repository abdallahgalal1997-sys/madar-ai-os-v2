"""TDD gate for company-bound PostgreSQL overdue dispatch worker launch.

This is a wiring regression only. The separate database acceptance must establish
company-bound roles, direct SQL denial, concurrency, idempotency and restore.
No database credentials, real data, network I/O or production connection are used.
"""
import os
import unittest
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import Mock, patch

from madar.server import MadarServer


class OverdueWorkerLaunchSecurity(unittest.TestCase):
    def server(self, worker=None):
        server = MadarServer.__new__(MadarServer)
        server.postgres_runtime = SimpleNamespace(
            dsn="SYNTHETIC_PRIVILEGED_STAGING_CONNECTION",
            schema="madar_pilot_c14_synthetic",
            dispatch_overdue_worker=worker,
        )
        server.native_push_transport = None
        server.blanca_pilot = None
        return server

    def test_enabled_worker_without_verified_scope_does_not_launch_shared_dsn(self):
        server = self.server()
        with patch.dict(os.environ, {"MADAR_STAGING_DISPATCH_OVERDUE": "1"}), \
                patch("madar.server.Thread") as threads, \
                patch.object(ThreadingHTTPServer, "serve_forever"):
            server.serve_forever()
        threads.assert_not_called()

    def test_enabled_worker_launches_explicit_company_bound_worker_only(self):
        scoped = Mock(spec=["run"])
        server = self.server(scoped)
        with patch.dict(os.environ, {"MADAR_STAGING_DISPATCH_OVERDUE": "1"}), \
                patch("madar.server.Thread") as threads, \
                patch.object(ThreadingHTTPServer, "serve_forever"):
            server.serve_forever()
        threads.assert_called_once()
        options = threads.call_args.kwargs
        self.assertEqual(scoped.run, options["target"])
        self.assertEqual(1, len(options["args"]))
        self.assertTrue(options["args"][0].is_set())

    def test_explicit_enable_still_required_with_bound_worker(self):
        server = self.server(Mock(spec=["run"]))
        with patch.dict(os.environ, {"MADAR_STAGING_DISPATCH_OVERDUE": "0"}), \
                patch("madar.server.Thread") as threads, \
                patch.object(ThreadingHTTPServer, "serve_forever"):
            server.serve_forever()
        threads.assert_not_called()
