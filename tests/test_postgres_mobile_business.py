"""Native HTTP acceptance of offline business envelopes on disposable PostgreSQL."""
import os
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from madar import master_access,fieldwork
import test_postgres_http_staging as fixtures


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL required')
class MobileBusinessTests(unittest.TestCase):
    def setUp(self):
        self.c=c=fixtures.PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.addCleanup(c.doCleanups);c.setUp(procurement_staff=True);c.configure_sales_writers()
        self.company=c.company_b.rsplit('/',1)[-1];self.path=c.company_b
        self.rep=c.login('rep');self.owner=c.login('approval');self.master=c.login('master')

    def test_mobile_scope_replay_conflicts_and_reconnect(self):
        c=self.c;route=self.path+'/mobile/business-command'
        context=c.request(self.path+'/mobile/business-context',self.rep)[0]
        self.assertEqual(c.rep_id,context['account_id']);self.assertEqual(self.company,context['company'])
        self.assertIn(c.rep_customer,[x['id'] for x in context['customers']])
        self.assertNotIn(c.office_customer,[x['id'] for x in context['customers']])
        self.assertCountEqual(['order','collection','followup'],context['operations'])
        c.request(self.path+'/mobile/business-context',self.owner,status=403)
        def body(kind,data):return {'operation_id':str(uuid4()),'account_id':c.rep_id,'kind':kind,'data':data}
        def send(envelope,token=None,status=200):
            return c.request(route,token or self.rep,data=envelope,key=envelope['operation_id'],status=status)[0]
        order=body('order',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]})
        receipt=body('collection',{'customer':c.rep_customer,'amount':1775})
        followup=body('followup',{'customer':c.rep_customer,'date':fieldwork.today().isoformat(),'reason':'collection','note':'Offline draft'})
        self.assertEqual('mobile_account_mismatch',send(order,self.owner,403)['error'])
        c.request(route,self.rep,data=receipt,key=uuid4(),status=400)
        foreign=body('collection',{'customer':c.office_customer,'amount':100})
        send(foreign,status=404)
        send(body('order',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':1}]}),status=409)
        send(body('visit',{}),status=400)
        # Simulate lost responses and duplicate concurrent resend of the same immutable intent.
        a=send(order)
        with ThreadPoolExecutor(max_workers=2) as pool:
            one,two=[f.result() for f in [pool.submit(send,receipt),pool.submit(send,receipt)]]
        self.assertEqual(one,two)
        follow=send(followup)
        self.assertEqual(a,send(order));self.assertEqual(follow,send(followup))
        self.assertEqual('idempotency_conflict',send({**receipt,'data':{**receipt['data'],'amount':2000}},status=409)['error'])
        # Normal staff API shares the same command ID and cannot post a second receipt.
        direct=c.request(self.path+'/customers/'+c.rep_customer+'/receipts',self.rep,data={'amount':1775},key=receipt['operation_id'])[0]
        self.assertEqual(one['result_id'],direct['id'])
        c.stop();c.start(sales_write_config=c.database.parent/'company-sales.json')
        self.rep=c.login('rep')
        self.assertEqual(one,send(receipt));self.assertEqual(a,send(order))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM sales_documents WHERE company=%s AND id=%s',self.company,a['result_id'])['n'])
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM receipts WHERE company=%s AND id=%s',self.company,one['result_id'])['n'])
            journal=c.pg.rows(db,'SELECT debit,credit,amount FROM journal WHERE company=%s AND ref=%s',self.company,one['result_id'])
            self.assertEqual([{'debit':'REP_CUSTODY','credit':'AR','amount':1775}],journal)
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM customer_followups WHERE company=%s AND id=%s',self.company,follow['result_id'])['n'])
        # A permission change must deny even a replay, not just new operations.
        ep='/master'+self.path+'/access';state=c.request(ep,self.master)[0]
        cfg=master_access.defaults();cfg['profiles']['readonly']={'name':'Only customers','base':'rep','read':['customers'],'write':[]};cfg['assignments'][c.rep_id]='readonly'
        draft=c.request(ep+'/draft',self.master,data={'expected_version':state['active']['version'],'expected_draft':None,'config':cfg})[0]['draft']
        c.request(ep+'/publish',self.master,data={'draft_id':draft['id']})
        send(receipt,status=403)
        send(body('collection',{'customer':c.rep_customer,'amount':1900}),status=403)
        c.request(self.path+'/mobile/business-context',self.rep,status=403)
