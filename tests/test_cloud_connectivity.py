import os
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4

from madar import cloud_connectivity, core, master_access
from madar.server import make_server
import test_workflows


class CloudConnectivityTests(unittest.TestCase):
    def setUp(self):
        self.f = test_workflows.FlowTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)

    def test_connectivity_requires_session(self):
        f = self.f
        f.request('/connectivity', expected=401)
        result, _ = f.request('/connectivity', f.rep)
        self.assertEqual('ONLINE', result['status'])
        self.assertEqual('sqlite_development', result['database_runtime'])
        self.assertIn('+00:00', result['server_time'])

    def test_outbox_revision_scope_and_idempotency(self):
        f = self.f
        def revision(path, owner):
            return f.request(path + '/outbox-revisions', owner)[0]['revisions']
        before = revision(f.direct, f.owner_a)
        other = revision(f.approval, f.owner_b)
        data = f.records(f.direct, f.owner_a)
        key = uuid4()
        f.request(f.direct + '/orders', f.owner_a, data, key)
        after = revision(f.direct, f.owner_a)
        self.assertNotEqual(before['all'], after['all'])
        self.assertNotEqual(before['orders'], after['orders'])
        self.assertEqual(other, revision(f.approval, f.owner_b))
        f.request(f.direct + '/orders', f.owner_a, data, key)
        self.assertEqual(after, revision(f.direct, f.owner_a))
        f.request(f.direct + '/outbox-revisions', f.owner_b, expected=404)
        f.request(f.approval + '/outbox-revisions', f.rep, expected=403)
        f.request(f.approval + '/outbox-revisions', f.accountant, expected=403)
        f.request(f.direct + '/outbox-revisions', expected=401)
        # Committed outbox rows are the only source. Rolled back events do not advance it.
        with closing(core.connect(f.database)) as db:
            with self.assertRaises(RuntimeError), core.write(db):
                owner = core.identity(db, f.owner_a.split('=',1)[1])
                core.audit(db, f.direct.rsplit('/',1)[1], owner['id'], 'order.created', 'fake', {'id':'fake'})
                raise RuntimeError('rollback')
        self.assertEqual(after, revision(f.direct, f.owner_a))

    def test_disabled_module_denies_event_metadata(self):
        f = self.f
        cfg = master_access.defaults()
        cfg['modules']['procurement'] = False
        path = '/master' + f.direct + '/access'
        d = f.request(path + '/draft', f.master, {'expected_version':0,'expected_draft':None,'config':cfg})[0]['draft']
        f.request(path + '/publish', f.master, {'draft_id':d['id']})
        f.request(f.direct + '/outbox-revisions', f.owner_a, expected=403)


class ProductionGuardTests(unittest.TestCase):
    def test_fail_closed_before_database_creation(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'MADAR_ENV':'production','MADAR_POSTGRES_DSN':'not-a-real-dsn'}):
            path = Path(tmp) / 'must-not-exist.sqlite3'
            with self.assertRaisesRegex(ValueError, 'M280'):
                make_server(path, 0)
            self.assertFalse(path.exists())

    def test_invalid_environment(self):
        with self.assertRaisesRegex(ValueError, 'MADAR_ENV'):
            cloud_connectivity.require_runtime('prodution')
