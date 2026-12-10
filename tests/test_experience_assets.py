"""Check HTTP asset routing and secure defaults (no database changes)."""
import unittest
from http.client import HTTPConnection
from test_workflows import FlowTests

class ExperienceAssets(unittest.TestCase):
    def test_static_assets(self):
        f=FlowTests();f.setUp();self.addCleanup(f.doCleanups)
        for url,kind,marker in [('/?ui=command','text/html',b'/experiences.css'),('/experiences.css','text/css',b'data-experience=command'),('/app.js','text/javascript',b'MadarExperiences')]:
            c=HTTPConnection('127.0.0.1',f.server.server_port,timeout=5)
            try:
                c.request('GET',url);r=c.getresponse();self.assertEqual(r.status,200);self.assertIn(kind,r.getheader('Content-Type'));self.assertIn(marker,r.read());self.assertIn("script-src 'self'",r.getheader('Content-Security-Policy'))
            finally:c.close()
