"""Actual isolated staff field HTTP, no SQLite fallback."""
import os
import unittest
from contextlib import closing
from datetime import timedelta
from time import time
from uuid import uuid4
import test_postgres_http_staging as fixtures
from madar import fieldwork

@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','independent disposable PostgreSQL staging clusters required')
class FieldRuntimeTests(unittest.TestCase):
    def setUp(self):
        c=fixtures.PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund')
        self.case=c;self.addCleanup(c.doCleanups);c.setUp(procurement_staff=True)
        self.path=c.company_b;self.company=self.path.rsplit('/',1)[-1]
        c.stop()
        self.assertEqual(36,c.pg.initialize_opening_balances(c.dsn,c.schema))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute('INSERT INTO visit_location_policies VALUES (%s,1) ON CONFLICT(company) DO UPDATE SET required=1',(self.company,))
            db.execute('INSERT INTO followup_policies VALUES (%s,1) ON CONFLICT(company) DO UPDATE SET enabled=1',(self.company,))
        c.start();c.configure_sales_writers()
        self.owner=c.login('approval');self.accountant=c.login('procurement-accountant');self.rep=c.login('rep');self.today=fieldwork.today()
    def post(self,route,body,actor=None,key=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,data=body,key=key or uuid4(),status=status)[0]
    def get(self,route,actor=None,status=200):
        return self.case.request(self.path+route,actor or self.owner,status=status)[0]
    def fix(self,lat=30.0,lon=31.0):
        return {'latitude':lat,'longitude':lon,'accuracy':12,'captured_at':int(time()*1000)}
    def test_plan_visit_target_and_followup_cycle(self):
        c=self.case;date=self.today.isoformat();customer=c.rep_customer
        self.post('/field-targets',{'week':date,'rep':None,'target':35})
        self.post('/field-targets',{'week':date,'rep':c.rep_id,'target':42})
        self.assertEqual(42,self.get('/fieldwork?week='+date,self.rep)['target'])
        self.post('/weekly-plan-items',{'customer':customer,'date':date},self.owner,status=403)
        self.post('/weekly-plan-items',{'customer':c.office_customer,'date':date},self.rep,status=404)
        item=self.post('/weekly-plan-items',{'customer':customer,'date':date},self.rep)
        self.post('/weekly-plan-items',{'customer':customer,'date':date},self.rep,status=409)
        self.post('/weekly-plan-items/'+item['id']+'/remove',{},self.rep)
        item=self.post('/weekly-plan-items',{'customer':customer,'date':date},self.rep)
        plan='/weekly-plans/'+item['plan']
        self.post(plan+'/submit',{},self.rep)
        self.post(plan+'/approve',{},self.rep,status=403)
        self.post(plan+'/revise',{'note':'Review'},self.accountant)
        self.post(plan+'/submit',{},self.rep)
        self.post(plan+'/approve',{},self.accountant)
        self.post('/visits',{'plan_item':item['id'],'notes':'Visit'},self.rep,status=400)
        key=uuid4();body={'plan_item':item['id'],'notes':'Visit','location':self.fix()}
        visit=self.post('/visits',body,self.rep,key)
        self.assertEqual(visit,self.post('/visits',{**body,'location':self.fix(30.01)},self.rep,key))
        self.post('/visits',{'customer':customer,'notes':'Outside','location':self.fix(30.01)},self.rep,status=409)
        self.post('/visits',{'customer':customer,'notes':'Second','location':self.fix(30.0001)},self.rep)
        view=self.get('/fieldwork?week='+date,self.rep)
        self.assertEqual(1,view['plans'][0]['completed']);self.assertEqual(2,len(view['visits']))
        task=self.post('/followups',{'customer':customer,'date':date,'reason':'collection','note':'Collect'},self.rep)
        self.post('/followups/'+task['id']+'/reschedule',{'date':(self.today+timedelta(days=2)).isoformat()},self.accountant)
        self.post('/followups/'+task['id']+'/complete',{'outcome':'Done'},self.rep)
        self.assertIn(task['id'],[x['id'] for x in self.get('/followups?status=completed',self.rep)['items']])
        self.post('/followups/'+task['id']+'/complete',{'outcome':'Again'},self.rep,status=409)
        other=c.login('direct');c.request(c.company_a+'/followups/'+task['id']+'/complete',other,data={'outcome':'Foreign'},key=uuid4(),status=404)
    def test_prospect_conversion_and_location_link(self):
        c=self.case;payload={'name':'Synthetic lead','region':'Synthetic territory','phone':'01012345678','note':'New','location':self.fix(),'rep':c.rep_id}
        lead=self.post('/field-prospects',payload,self.rep)['id']
        route='/field-prospects/'+lead
        self.post(route+'/advance',{'status':'contacted'},self.rep)
        self.post(route+'/followup',{'followup_note':'Call','next_followup':self.today.isoformat()},self.rep)
        for status in ('visited','negotiating','ready'):self.post(route+'/advance',{'status':status},self.rep)
        self.post(route+'/advance',{'status':'converted'},self.rep,status=403)
        customer=self.post(route+'/advance',{'status':'converted'},self.owner)['customer']
        self.assertIn(customer,[r['id'] for r in self.get('/customers',self.rep)])
        row=next(p for p in self.get('/field-prospects',self.rep)['prospects'] if p['id']==lead)
        self.assertEqual('converted',row['stage'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual({'latitude':30.0,'longitude':31.0},c.pg.one(db,'SELECT latitude,longitude FROM customer_tracking_sites WHERE company=%s AND customer=%s',self.company,customer))
        self.post(route+'/advance',{'status':'converted'},self.owner,status=409)
        order=self.post('/sales-documents/orders',{'customer':customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]},self.owner)
        for action in ('approve','ready','ship'):
            self.post('/orders/'+order['lines'][0]['id']+'/'+action,{})
        self.post('/orders/'+order['lines'][0]['id']+'/deliver',{'recipient':'Test recipient','delivery_note':'Verified'})
        row=next(p for p in self.get('/field-prospects',self.rep)['prospects'] if p['id']==lead)
        self.assertEqual('acquired',row['stage'])
