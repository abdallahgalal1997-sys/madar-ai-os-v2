import json
import tempfile
import sqlite3
import threading
import unittest
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path

from madar import core, operations
from madar.server import make_server


@contextmanager
def running(db, **settings):
    with make_server(db, 0, **settings) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


def request(port, method, path, body=None, **headers):
    conn = HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        payload = json.dumps(body) if body is not None else None
        if payload is not None:
            headers['Content-Type'] = 'application/json'
        conn.request(method, path, payload, headers)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), json.loads(response.read())
    finally:
        conn.close()


class HostingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / 'live.sqlite3'
        self.login = {'email':'master@example.test', 'password':'hosting-test-password'}
        core.initialize(self.db)
        with closing(core.connect(self.db)) as db, core.write(db):
            core.new_user(db, self.login, master=True)

    def test_public_origin_limits_write_origin_and_marks_cookies_secure(self):
        origin = 'https://madar.example.test'
        with running(self.db, bind='0.0.0.0', public_origin=origin + '/') as port:
            self.assertEqual((200, {'status':'ready'}), request(port, 'GET', '/readyz')[::2])
            self.assertEqual((200, {'status':'ok'}), request(port, 'GET', '/healthz')[::2])
            rejected = request(port, 'POST', '/api/v1/login', self.login,
                               Origin='http://madar.example.test', **{'X-Forwarded-Proto':'https'})
            self.assertEqual(403, rejected[0])
            status, headers, _ = request(port, 'POST', '/api/v1/login', self.login, Origin=origin)
            self.assertEqual(200, status)
            self.assertIn('; Secure', headers['Set-Cookie'])
            self.assertIn('; HttpOnly', headers['Set-Cookie'])
            self.assertIn('; SameSite=Strict', headers['Set-Cookie'])
            self.assertIn('Strict-Transport-Security', headers)
            cookie = headers['Set-Cookie'].split(';')[0]
            self.assertEqual(200, request(port, 'GET', '/api/v1/me', Cookie=cookie)[0])
            status, headers, _ = request(port, 'POST', '/api/v1/logout', {}, Origin=origin, Cookie=cookie)
            self.assertEqual(200, status)
            self.assertIn('; Secure', headers['Set-Cookie'])
            self.assertEqual(401, request(port, 'GET', '/api/v1/me', Cookie=cookie)[0])

    def test_non_loopback_bind_requires_clean_https_origin(self):
        for origin in (None, 'http://madar.example.test', 'https://madar.example.test/app',
                       'https://bad.example.test@madar.example.test', 'https://madar.example.test:0'):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                make_server(self.db, 0, bind='0.0.0.0', public_origin=origin)
        with running(self.db) as local:
            self.assertNotIn('; Secure', request(local, 'POST', '/api/v1/login', self.login)[1]['Set-Cookie'])
            with closing(core.connect(self.db)) as conn:
                conn.execute('PRAGMA user_version=1')
            self.assertEqual((503, {'status':'unavailable'}), request(local, 'GET', '/readyz')[::2])

    def test_live_backup_and_restore_preserve_data_without_reviving_sessions(self):
        backup = self.root / 'backup.sqlite3'
        restored = self.root / 'restored.sqlite3'
        with running(self.db) as port:
            headers = request(port, 'POST', '/api/v1/login', self.login)[1]
            cookie = headers['Set-Cookie'].split(';')[0]
            status, _, company = request(port, 'POST', '/api/v1/master/companies',
                                         {'name':'Test Company','email':'owner@example.test','password':'test-password-only',
                                          'approval':False}, Cookie=cookie)
            self.assertEqual(200, status)
            self.assertEqual(len(core.MIGRATIONS), operations.snapshot(self.db, backup))
            self.assertEqual(len(core.MIGRATIONS), operations.verify(backup))
            self.assertEqual(0o600, backup.stat().st_mode & 0o777)
            with self.assertRaises(FileExistsError):
                operations.snapshot(backup, self.db, restore=True)
            operations.snapshot(backup, restored, restore=True)
            with running(restored) as new_port:
                self.assertEqual(401, request(new_port, 'GET', '/api/v1/me', Cookie=cookie)[0])
                fresh = request(new_port, 'POST', '/api/v1/login', self.login)[1]['Set-Cookie'].split(';')[0]
                companies = request(new_port, 'GET', '/api/v1/master/companies', Cookie=fresh)[2]
                self.assertEqual(company['id'], companies[0]['id'])
                self.assertEqual('Test Company', companies[0]['name'])
        with self.assertRaises(sqlite3.OperationalError):
            operations.verify(self.root / 'missing.sqlite3')
        self.assertFalse((self.root / 'missing.sqlite3').exists())
