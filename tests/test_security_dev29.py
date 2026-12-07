"""Regression coverage for background access and composite command authorization."""
import os
import unittest
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4

from madar import core, master_access, push_tests, treasury, web_push
import test_workflows


class SecurityDev29Tests(unittest.TestCase):
    def setUp(self):
        self.f = test_workflows.FlowTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.c = self.f.approval
        self.company = self.c.rsplit('/', 1)[1]

    def publish(self, uid, base, write, read=None):
        f = self.f
        path = '/master' + self.c + '/access'
        state = f.request(path, f.master)[0]
        config = master_access.defaults()
        config['profiles']['limited'] = {'name': 'Limited', 'base': base, 'write': write}
        if read is not None:
            config['profiles']['limited']['read'] = read
        config['assignments'][uid] = 'limited'
        draft = f.request(path+'/draft', f.master, {'expected_version': state['active']['version'],
                          'expected_draft': None, 'config': config})[0]['draft']
        f.request(path+'/publish', f.master, {'draft_id': draft['id']})

    def test_background_push_respects_new_read_restrictions(self):
        f = self.f
        f.server.secure_cookies = True
        key = web_push.b64(b'\x04'+b'x'*64)
        device = {'endpoint':'https://fcm.googleapis.com/fcm/send/limited',
                  'keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}}
        peer_id = f.member(self.c, f.owner_b, 'peer-security', 'rep')
        peer = f.login('peer-security')
        records = f.records(self.c, f.owner_b, f.rep_id)
        other = f.records(self.c, f.owner_b, peer_id)
        with patch.dict(os.environ, {'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            f.request(self.c+'/push', f.rep, device)
            f.request(self.c+'/push', peer, {**device, 'endpoint':'https://fcm.googleapis.com/fcm/send/peer-security'})
            with closing(core.connect(f.database)) as db:
                web_push.record_heartbeat(db, core.digest(key))
            test = f.request(self.c+'/push/test', f.rep, {'endpoint':device['endpoint']})[0]
        for item, actor in ((records, f.rep), (other, peer)):
            order = f.request(self.c+'/orders', actor, item, uuid4())[0]['id']
            f.request(self.c+'/orders/'+order+'/approve', f.accountant, {}, uuid4())
        self.publish(f.rep_id, 'rep', [], ['customers'])
        f.request(self.c+'/notifications', f.rep, expected=403)
        f.request(self.c+'/push/test/'+test['id'], f.rep, expected=403)
        business, diagnostics = [], []
        def send(sub, event):
            business.append(sub['user_id']); return 201
        def diagnostic(sub, event, **kwargs):
            diagnostics.append(sub['user_id']); return 201
        with closing(core.connect(f.database)) as db:
            created = db.execute('SELECT created FROM web_push_tests WHERE id=?', (test['id'],)).fetchone()[0]
            self.assertEqual(1, web_push.deliver(db, send))
            push_tests.deliver(db, diagnostic, clock=lambda: created+15)
            self.assertEqual([peer_id], business)
            self.assertEqual([], diagnostics)
        # Restore the legacy read scope without deleting the subscription.
        self.publish(f.rep_id, 'rep', ['sales'])
        f.request(self.c+'/notifications', f.rep)
        with closing(core.connect(f.database)) as db:
            self.assertEqual(1, web_push.deliver(db, send))
            push_tests.deliver(db, diagnostic, clock=lambda: created+16)
            self.assertEqual([peer_id, f.rep_id], business)
            self.assertEqual([f.rep_id], diagnostics)

    def test_wallet_receipt_requires_both_permissions_even_on_replay(self):
        f = self.f
        customer = f.records(self.c, f.owner_b, f.rep_id)['customer']
        wallet = f.request(self.c+'/financial-wallets', f.owner_b, {'name':'Bank','kind':'bank'}, uuid4())[0]['id']
        with closing(core.connect(f.database)) as db:
            uid = core.one(db, "SELECT user_id FROM members WHERE company=? AND role='accountant'", self.company)['user_id']
        route = self.c+'/financial-wallets/receipts'
        body = {'customer':customer, 'wallet':wallet, 'amount':5000}
        key = uuid4()
        for groups in (['finance'], ['collections']):
            self.publish(uid, 'accountant', groups)
            f.request(route, f.accountant, body, key, expected=403)
        with closing(core.connect(f.database)) as db:
            self.assertEqual(0, core.customer_balance(db, self.company, customer))
            self.assertEqual(0, treasury.cash_balance(db, self.company))
        self.publish(uid, 'accountant', ['finance','collections'])
        result = f.request(route, f.accountant, body, key)[0]
        self.assertEqual(result, f.request(route, f.accountant, body, key)[0])
        self.publish(uid, 'accountant', ['finance'])
        f.request(route, f.accountant, body, key, expected=403)
        with closing(core.connect(f.database)) as db:
            self.assertEqual(-5000, core.customer_balance(db, self.company, customer))
            self.assertEqual(5000, treasury.cash_balance(db, self.company))
            self.assertEqual(1, core.one(db, 'SELECT COUNT(*) n FROM journal WHERE company=?', self.company)['n'])

    def test_command_groups_and_unknown_route_fail_closed(self):
        self.assertEqual({'sales','collections'}, master_access.required_write_groups('/orders/abc/deliver', {'receipt_amount': 1}))
        self.assertEqual({'sales'}, master_access.required_write_groups('/orders/abc/deliver', {}))
        self.assertEqual({'finance','collections'}, master_access.required_write_groups('/financial-wallets/receipts', {}))
        self.assertEqual({'sales'}, master_access.required_write_groups('/sales-teams', {}))
        f = self.f
        self.publish(f.rep_id, 'rep', list(master_access.GROUPS))
        f.request(self.c+'/unknown-command', f.rep, {}, uuid4(), expected=403)
        f.request(self.c+'/sales-teams', f.rep, {'name':'blocked'}, uuid4(), expected=403)
