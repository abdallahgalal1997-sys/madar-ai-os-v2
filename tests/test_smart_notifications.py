"""Candidate 15: notification metadata, routing targets, and security, real HTTP."""
import os, unittest
from contextlib import closing
from unittest.mock import patch
from uuid import uuid4
from madar import core, master_access, web_push
import test_workflows

class SmartNotifications(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=self.f.approval;self.url=self.c+'/notifications';self.rec=self.f.records(self.c,self.f.owner_b,self.f.rep_id,stock=40)
    def test_categories_priority_counts_and_targets(self):
        f=self.f;c=self.c;u=self.url
        order=f.request(c+'/orders',f.rep,self.rec,uuid4())[0]['id']
        f.request(c+'/customers/'+self.rec['customer']+'/receipts',f.rep,{'amount':10000},uuid4())
        hand=f.request(c+'/handovers',f.rep,{'amount':3000},uuid4())[0]['id']
        n=f.request(u+'?category=sales&priority=high&status=unread',f.accountant)[0]
        self.assertEqual((n['count'],n['total'],n['unread'],n['high_unread']),(1,2,2,2))
        row=n['items'][0];self.assertEqual((row['subject'],row['category'],row['priority']),(order,'sales','high'))
        self.assertEqual(row,f.request(u+'/'+str(row['id']),f.accountant)[0]);f.request(u+'/'+str(row['id'])+'/read',f.accountant,{})
        n=f.request(u+'?category=finance',f.accountant)[0];self.assertEqual((n['count'],n['unread'],n['high_unread']),(1,1,1));self.assertEqual(n['items'][0]['subject'],hand)
        self.assertEqual(f.request(u,f.owner_b)[0]['unread'],2)
        for query in ('?category=bad','?priority=urgent','?page=0','?priority=high&priority=normal'):
            f.request(u+query,f.accountant,expected=400)
        f.request(c+'/orders/'+order+'/approve',f.accountant,{},uuid4());f.request(u+'/'+str(row['id']),f.accountant,expected=404)
        notice=f.request(u,f.rep)[0]['items'][0];self.assertEqual((notice['subject'],notice['priority']),(order,'normal'))
        f.request(f.direct+'/notifications/'+str(notice['id']),f.owner_a,expected=404)
    def test_automation_notifications_scoped_and_completed(self):
        f=self.f;c=self.c;u=self.url;ep='/master'+c+'/event-automation'
        peer=f.member(c,f.owner_b,'peer-notice','rep');peer_cookie=f.login('peer-notice')
        f.request(ep+'/rules',f.master,{'event':'receipt.posted','assigned_only':True,'due_days':2,'reason':'general','note':'مراجعة آلية'})
        f.request(c+'/customers/'+self.rec['customer']+'/receipts',f.rep,{'amount':300},uuid4())
        f.request(ep+'/run',f.master,{'confirm':True});f.request(ep+'/run',f.master,{'confirm':True})
        item,=f.request(u+'?category=field',f.rep)[0]['items']
        self.assertEqual((item['kind'],item['customer_id'],item['priority']),('automation.followup',self.rec['customer'],'normal'))
        self.assertEqual(f.request(c+'/followups',f.rep)[0]['items'][0]['id'],item['subject'])
        f.request(u+'/'+str(item['id']),peer_cookie,expected=404)
        self.assertEqual(f.request(u,f.owner_b)[0]['items'],[])
        f.request(c+'/followups/'+item['subject']+'/complete',f.rep,{'outcome':'تم'},uuid4())
        self.assertEqual(f.request(u,f.rep)[0]['items'],[])
    def test_restricted_reader_cannot_receive_push(self):
        f=self.f;c=self.c;f.server.secure_cookies=True
        key=web_push.b64(b'\x04'+b'x'*64)
        with patch.dict(os.environ,{'MADAR_WEB_PUSH_PUBLIC_KEY':key}):
            f.request(c+'/push',f.rep,{'endpoint':'https://fcm.googleapis.com/fcm/send/candidate15','keys':{'p256dh':key,'auth':web_push.b64(b'x'*16)}})
        order=f.request(c+'/orders',f.rep,self.rec,uuid4())[0]['id'];f.request(c+'/orders/'+order+'/approve',f.accountant,{},uuid4())
        p='/master'+c+'/access';cfg=master_access.defaults();cfg['profiles']={'read':{'name':'reader','base':'rep','write':[],'read':['customers']}};cfg['assignments']={f.rep_id:'read'}
        draft=f.request(p+'/draft',f.master,{'expected_version':0,'expected_draft':None,'config':cfg})[0]['draft'];f.request(p+'/publish',f.master,{'draft_id':draft['id']})
        f.request(self.url,f.rep,expected=403)
        with closing(core.connect(f.database)) as db:
            self.assertEqual(web_push.deliver(db,lambda *_:self.fail('restricted notification delivered')),0)
