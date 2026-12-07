import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing, contextmanager
from email.message import Message
from pathlib import Path
from unittest.mock import patch

from madar import __version__, core, deployment_check, web_push
from madar.server import make_server


@contextmanager
def running(db, *, certificate=None, key=None):
    origin = 'https://localhost' if certificate else None
    with make_server(db, 0, public_origin=origin) as server:
        if certificate:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certificate,key)
            server.socket = context.wrap_socket(server.socket,server_side=True)
        worker = threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


class DeploymentCheckTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / 'live.sqlite3'

    def test_local_process_release_auth_and_readiness_are_checked(self):
        with running(self.db) as port:
            origin = f'http://127.0.0.1:{port}'
            with self.assertRaisesRegex(deployment_check.CheckError,'HTTPS origin'):
                deployment_check.origin_url(origin)
            accepted = deployment_check.origin_url(origin,allow_local_http=True)
            self.assertEqual(__version__,deployment_check.check(accepted))
            with self.assertRaisesRegex(deployment_check.CheckError,'Unexpected release'):
                deployment_check.check(accepted,expected='0.0.0')
            check = subprocess.run([sys.executable,'-m','madar.deployment_check',origin,'--allow-http-loopback'],
                                   capture_output=True,text=True,timeout=10,check=True)
            self.assertIn('passed deployment checks',check.stdout)
            with closing(core.connect(self.db)) as db:
                db.execute('PRAGMA user_version=1')
            with self.assertRaisesRegex(deployment_check.CheckError,'returned HTTP 503') as error:
                deployment_check.check(accepted)
            self.assertTrue(error.exception.retryable)

    @unittest.skipUnless(shutil.which('openssl'), 'OpenSSL is needed to make a local TLS fixture')
    def test_https_requires_a_trusted_certificate_for_the_requested_host(self):
        pem = self.root / 'test.pem'
        key = self.root / 'test.key'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
                        '-subj','/CN=localhost','-addext','subjectAltName=DNS:localhost',
                        '-keyout',str(key),'-out',str(pem)],capture_output=True,check=True,timeout=10)
        with running(self.db,certificate=pem,key=key) as port:
            good = f'https://localhost:{port}'
            self.assertEqual(__version__,deployment_check.check(good,ca_file=str(pem)))
            with patch.dict('os.environ',{'MADAR_WEB_PUSH_PUBLIC_KEY':''}):
                with self.assertRaisesRegex(deployment_check.CheckError,'Web Push is disabled'):
                    deployment_check.check(good,ca_file=str(pem),verify_push=True)
            advertised = web_push.b64(b'\x04'+b'x'*64)
            with patch.dict('os.environ',{'MADAR_WEB_PUSH_PUBLIC_KEY':advertised}):
                with self.assertRaisesRegex(deployment_check.CheckError,'worker is unavailable') as error:
                    deployment_check.check(good,ca_file=str(pem),verify_push=True)
                self.assertTrue(error.exception.retryable)
                with closing(core.connect(self.db)) as db:
                    web_push.record_heartbeat(db,core.digest(advertised),now=1)
                    self.assertEqual('worker_unavailable',web_push.worker_status(db,True))
                    web_push.record_heartbeat(db,core.digest('different key'))
                    self.assertEqual('worker_unavailable',web_push.worker_status(db,True))
                    web_push.record_heartbeat(db,core.digest(advertised))
                self.assertEqual(__version__,deployment_check.check(good,ca_file=str(pem),verify_push=True))
            with self.assertRaisesRegex(deployment_check.CheckError,'TLS certificate validation failed'):
                deployment_check.check(good)
            with self.assertRaisesRegex(deployment_check.CheckError,'TLS certificate validation failed'):
                deployment_check.check(f'https://127.0.0.1:{port}',ca_file=str(pem))

    def test_relative_redirect_is_not_an_https_upgrade(self):
        headers = Message()
        headers['Location'] = '/'
        with patch('madar.deployment_check.get',return_value=(308,headers,b'')) as request:
            with self.assertRaisesRegex(deployment_check.CheckError,'does not redirect'):
                deployment_check.check('https://madar.example.test',verify_redirect=True)
            self.assertEqual('http://madar.example.test/',request.call_args.args[1])
        self.assertEqual('https://madar.example.test',deployment_check.origin_url('https://MADAR.EXAMPLE.TEST:443/'))
