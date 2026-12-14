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
        self.assertCountEqual(['order','collection','followup','prospect'],context['operations'])
        c.request(self.path+'/mobile/business-context',self.owner,status=403)
        def body(kind,data):return {'operation_id':str(uuid4()),'account_id':c.rep_id,'kind':kind,'data':data}
        def send(envelope,token=None,status=200):
            return c.request(route,token or self.rep,data=envelope,key=envelope['operation_id'],status=status)[0]
        second=c.request(self.path+'/products',self.owner,data={'name':'Offline second item','price':1200,'stock':8},key=uuid4())[0]['id']
        order=body('order',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750},{'product':second,'qty':2,'expected_unit_price':1200}]})
        receipt=body('collection',{'customer':c.rep_customer,'amount':1775})
        followup=body('followup',{'customer':c.rep_customer,'date':fieldwork.today().isoformat(),'reason':'collection','note':'Offline draft'})
        self.assertEqual('mobile_account_mismatch',send(order,self.owner,403)['error'])
        c.request(route,self.rep,data=receipt,key=uuid4(),status=400)
        foreign=body('collection',{'customer':c.office_customer,'amount':100})
        send(foreign,status=404)
        send(body('order',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':1}]}),status=409)
        send(body('visit',{}),status=400)
        prospect=body('prospect',{'name':'Offline lead','region':'Synthetic','phone':'01012345678','note':'Offline draft'})
        lead=send(prospect);self.assertEqual(lead,send(prospect))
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
            self.assertEqual(2,c.pg.one(db,'SELECT count(*) AS n FROM sales_document_lines WHERE company=%s AND document=%s',self.company,a['result_id'])['n'])
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM receipts WHERE company=%s AND id=%s',self.company,one['result_id'])['n'])
            journal=c.pg.rows(db,'SELECT debit,credit,amount FROM journal WHERE company=%s AND ref=%s',self.company,one['result_id'])
            self.assertEqual([{'debit':'REP_CUSTODY','credit':'AR','amount':1775}],journal)
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM field_prospects WHERE company=%s AND id=%s AND rep=%s',self.company,lead['result_id'],c.rep_id)['n'])
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM customer_followups WHERE company=%s AND id=%s',self.company,follow['result_id'])['n'])
        # A permission change must deny even a replay, not just new operations.
        ep='/master'+self.path+'/access';state=c.request(ep,self.master)[0]
        cfg=master_access.defaults();cfg['profiles']['readonly']={'name':'Only customers','base':'rep','read':['customers'],'write':[]};cfg['assignments'][c.rep_id]='readonly'
        draft=c.request(ep+'/draft',self.master,data={'expected_version':state['active']['version'],'expected_draft':None,'config':cfg})[0]['draft']
        c.request(ep+'/publish',self.master,data={'draft_id':draft['id']})
        send(receipt,status=403)
        send(body('collection',{'customer':c.rep_customer,'amount':1900}),status=403)
        c.request(self.path+'/mobile/business-context',self.rep,status=403)

    def test_verified_offline_visit_dependency_and_scope(self):
        from madar import location
        from unittest.mock import patch
        c=self.c
        def post(route,data,**kw):return c.request(self.path+route,self.rep,data=data,**kw)[0]
        c.request('/master'+self.path+'/location-policy',self.master,data={'enabled':True,'work_days':list(range(7)),'work_start_minute':0,'work_end_minute':1440})
        c.request('/master'+self.path+'/visit-location',self.master,data={'required':True})
        now=location.now_ms()
        # Known visit anchor is created only by the original online flow.
        post('/visits',{'customer':c.rep_customer,'notes':'Anchor','location':{'latitude':30.0,'longitude':31.0,'accuracy':12,'captured_at':now}},key=uuid4())
        now=location.now_ms()
        unanchored=c.request(self.path+'/customers',self.owner,data={'name':'Unanchored synthetic','rep':c.rep_id,'phone':'01098765432','address':'Test'},key=uuid4())[0]['id']
        d=post('/location/devices',{})
        session=str(uuid4());base='/location/sessions'
        with patch('madar.location.now_ms',return_value=now+1000):
            post(base,{'device':d['id'],'session':session},device=d['credential'])
        point={'kind':'point','id':str(uuid4()),'captured_at':now+2000,'elapsed_ms':2000,'latitude':30.0,'longitude':31.0,'accuracy':12,'mock':False}
        def envelope(p,customer=c.rep_customer):
            return {'operation_id':p['id'],'account_id':c.rep_id,'kind':'visit','data':{'customer':customer,'session':session,'event':p['id'],'captured_at':p['captured_at'],'notes':'Offline'}}
        def send(e,status=200):return post('/mobile/business-command',e,key=e['operation_id'],status=status)
        e=envelope(point)
        with patch('madar.location.now_ms',return_value=now+300000):
            self.assertEqual('tracking_event_pending',send(e,425)['error'])
            post(base+'/'+session+'/events',{'device':d['id'],'events':[point]},device=d['credential'])
            ack=send(e);self.assertEqual(ack,send(e))
            send({**e,'data':{**e['data'],'notes':'Changed'}},409)
            send(envelope(point,c.office_customer),404)
            for altered in ({'mock':True},{'latitude':30.01},{'accuracy':80}):
                bad={**point,'id':str(uuid4()),**altered}
                post(base+'/'+session+'/events',{'device':d['id'],'events':[bad]},device=d['credential'])
                send(envelope(bad),409)
            send({**e,'operation_id':str(uuid4())},400)
            missing={**point,'id':str(uuid4())}
            post(base+'/'+session+'/events',{'device':d['id'],'events':[missing]},device=d['credential'])
            self.assertEqual('visit_reference_required',send(envelope(missing,unanchored),409)['error'])
            old={**point,'id':str(uuid4())}
            post(base+'/'+session+'/events',{'device':d['id'],'events':[old]},device=d['credential'])
        with patch('madar.location.now_ms',return_value=now+8*24*3600000):
            self.assertEqual('location_offline_window_expired',send(envelope(old),409)['error'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM visits WHERE company=%s AND id=%s',self.company,ack['result_id'])['n'])
            self.assertEqual(0,c.pg.one(db,'SELECT distance FROM visit_location_checks WHERE company=%s AND visit=%s',self.company,ack['result_id'])['distance'])
        # Approved planned visits use the captured Cairo day and the original plan uniqueness guard.
        item=post('/weekly-plan-items',{'customer':c.rep_customer,'date':fieldwork.today().isoformat()},key=uuid4())
        post('/weekly-plans/'+item['plan']+'/submit',{},key=uuid4())
        c.request(self.path+'/weekly-plans/'+item['plan']+'/approve',self.owner,data={},key=uuid4())
        ctx=c.request(self.path+'/mobile/business-context',self.rep)[0]
        self.assertIn('visit',ctx['operations'])
        self.assertIn(item['id'],[p['id'] for p in ctx['planned_visits']])
        with patch('madar.location.now_ms',return_value=now+300000):
            planned={**point,'id':str(uuid4())}
            post(base+'/'+session+'/events',{'device':d['id'],'events':[planned]},device=d['credential'])
            pe=envelope(planned);pe['data'].pop('customer');pe['data']['plan_item']=item['id']
            pa=send(pe);self.assertEqual(pa,send(pe))
            duplicate={**point,'id':str(uuid4())}
            post(base+'/'+session+'/events',{'device':d['id'],'events':[duplicate]},device=d['credential'])
            de=envelope(duplicate);de['data'].pop('customer');de['data']['plan_item']=item['id']
            self.assertEqual('planned_visit_completed',send(de,409)['error'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(item['id'],c.pg.one(db,'SELECT plan_item FROM visits WHERE company=%s AND id=%s',self.company,pa['result_id'])['plan_item'])
        self.assertNotIn(item['id'],[p['id'] for p in c.request(self.path+'/mobile/business-context',self.rep)[0]['planned_visits']])
        post('/location/devices/'+d['id']+'/revoke',{})
        send(e,404)
