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
        c.start();c.configure_sales_writers()
        master=c.login('master')
        c.request('/master'+self.path+'/visit-location',master,data={'required':True})
        c.request('/master'+self.path+'/automatic-followups',master,data={'enabled':True})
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

    def test_notification_assignment_plan_and_read_scope(self):
        c=self.case; date=self.today.isoformat()
        task=self.post('/followups',{'customer':c.rep_customer,'date':date,'reason':'general','note':'Assigned'},self.owner)
        item=self.post('/weekly-plan-items',{'customer':c.rep_customer,'date':date},self.rep)
        self.post('/weekly-plans/'+item['plan']+'/submit',{},self.rep)
        inbox=self.get('/notifications?category=field',self.accountant)
        notice=next(n for n in inbox['items'] if n['kind']=='plan.submit')
        self.assertEqual(item['plan'],notice['subject'])
        self.get('/notifications/'+str(notice['id']),self.rep,status=404)
        self.post('/notifications/'+str(notice['id'])+'/read',{},self.rep,status=404)
        self.post('/notifications/'+str(notice['id'])+'/read',{},self.accountant)
        self.assertTrue(self.get('/notifications/'+str(notice['id']),self.accountant)['read_at'])
        self.assertIsNone(self.get('/notifications/'+str(notice['id']),self.owner)['read_at'])
        self.post('/weekly-plans/'+item['plan']+'/approve',{},self.accountant)
        notices=self.get('/notifications?status=unread&category=field',self.rep)['items']
        self.assertIn('plan.approve',[n['kind'] for n in notices])
        assign=next(n for n in notices if n['kind']=='followup.assigned')
        self.assertEqual(task['id'],assign['subject'])
        self.assertEqual(c.rep_customer,assign['customer_id'])
        self.post('/notifications/all/read',{},self.rep)
        self.assertEqual(0,self.get('/notifications?status=unread',self.rep)['count'])
        self.post('/notifications/all/read',{},self.rep)
        other=c.login('direct')
        c.request(c.company_a+'/notifications/'+str(assign['id']),other,status=404)

    def test_browser_field(self):
        from playwright.sync_api import sync_playwright
        from test_postgres_http_staging import PASSWORD
        c=self.case
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            def login(name):
                ctx=browser.new_context(geolocation={'latitude':30.0,'longitude':31.0,'accuracy':12},permissions=['geolocation'])
                page=ctx.new_page()
                page.goto(f'http://127.0.0.1:{c.server.server_port}/')
                page.locator('input[name=email]').fill(name+'@example.test')
                page.locator('input[name=password]').fill(PASSWORD)
                page.get_by_role('button',name='دخول',exact=True).click()
                return page
            rep=login('rep')
            rep.locator('.v2-daily').wait_for()
            rep.locator('[data-day-metric=collection]').wait_for()
            rep.get_by_role('heading',name='مركز ذكاء الأعمال',exact=True).wait_for()
            box=rep.locator('details').filter(has=rep.get_by_text('إضافة زيارة للخطة',exact=True)).last
            box.locator('summary').click()
            box.locator('select[name=customer]').select_option(c.rep_customer)
            with rep.expect_response(lambda r:r.url.endswith('/weekly-plan-items') and r.request.method=='POST') as response:
                box.get_by_role('button',name='إضافة للخطة',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            with rep.expect_response(lambda r:r.url.endswith('/submit') and r.request.method=='POST') as response:
                rep.get_by_role('button',name='إرسال الخطة للاعتماد',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            owner=login('approval')
            owner.get_by_text('تخصيص المستهدفات والحوافز',exact=True).wait_for()
            with owner.expect_response(lambda r:r.url.endswith('/approve') and '/weekly-plans/' in r.url and r.request.method=='POST') as response:
                owner.get_by_role('button',name='اعتماد الخطة',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            rep.reload()
            rep.get_by_text('تم اعتماد خطة الزيارات',exact=True).wait_for()
            box=rep.locator('details').filter(has=rep.get_by_text('تسجيل الزيارة المخططة',exact=True)).last
            box.locator('summary').click()
            box.locator('input[name=notes]').fill('Synthetic browser visit')
            with rep.expect_response(lambda r:r.url.endswith('/visits') and r.request.method=='POST') as response:
                box.get_by_role('button',name='تأكيد الزيارة',exact=True).click()
            self.assertTrue(response.value.ok,response.value.text())
            self.assertEqual(1,self.get('/fieldwork?week='+self.today.isoformat(),self.rep)['plans'][0]['completed'])
            browser.close()

    def test_missed_visit_completion_and_scope(self):
        c=self.case; day=self.today-timedelta(days=8)
        plan,item=str(uuid4()),str(uuid4())
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("INSERT INTO weekly_plans(company,id,rep,week,status) VALUES (%s,%s,%s,%s,'approved')",(self.company,plan,c.rep_id,fieldwork.week_start(day)))
            db.execute("INSERT INTO plan_items(company,id,plan,customer,visit_date) VALUES (%s,%s,%s,%s,%s)",(self.company,item,plan,c.rep_customer,day))
        missed=next(x for x in self.get('/followups?status=open',self.rep)['items'] if x['id']==item)
        self.assertEqual('missed_visit',missed['source'])
        self.assertEqual((day+timedelta(days=1)).isoformat(),missed['due_date'])
        result=self.post('/missed-visit-followups/'+item+'/complete',{'outcome':'Followed up'},self.rep)
        self.assertIn(result['id'],[x['id'] for x in self.get('/followups?status=completed',self.rep)['items']])
        self.post('/missed-visit-followups/'+item+'/complete',{'outcome':'Duplicate'},self.rep,status=404)

    def test_today_reporting_and_performance(self):
        c=self.case;day=self.today.isoformat();query='?from='+day+'&to='+day
        base=self.get('/today',self.rep)
        self.get('/today',self.owner,status=403)
        self.get('/delivery-overview',self.rep,status=403)
        payload={'week':day,'rep':None,'policy':{'sales':0,'collections':1000,'customers':0,'commission_bps':300,'bonus':500}}
        self.post('/field-performance-policy',payload,self.rep,status=403)
        key=uuid4()
        self.assertEqual(self.post('/field-performance-policy',payload,key=key),self.post('/field-performance-policy',payload,key=key))
        territory=self.post('/field-territories',{'name':'Delta','rep':c.rep_id})
        self.assertEqual(territory['id'],self.post('/field-territories',{'name':'delta','rep':c.rep_id})['id'])
        prior=self.get('/field-performance?week='+day,self.rep)['reps'][0]['actual']
        before=self.get('/reports'+query,self.rep)
        before_bi=self.get('/business-intelligence'+query+'&dimension=customer',self.rep)
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':1200},self.rep)
        self.post('/visits',{'customer':c.rep_customer,'notes':'Performance','location':self.fix()},self.rep)
        task=self.post('/followups',{'customer':c.rep_customer,'date':day,'reason':'collection','note':'Due'},self.owner)
        current=self.get('/today',self.rep)
        self.assertEqual(base['collected']+1200,current['collected'])
        self.assertEqual(base['visits']+1,current['visits'])
        self.assertIn(task['id'],[x['id'] for x in current['followup_preview']])
        perf=self.get('/field-performance?week='+day+'&period=day',self.rep)
        self.assertEqual([c.rep_id],[r['id'] for r in perf['reps']])
        r=perf['reps'][0];self.assertEqual(prior['collections']+1200,r['actual']['collections'])
        self.assertEqual((r['actual']['collections']*300+5000)//10000,r['commission'])
        self.assertEqual(territory['id'],perf['territories'][0]['id'])
        after=self.get('/reports'+query,self.rep)
        self.assertEqual(before['totals']['receipt']['amount']+1200,after['totals']['receipt']['amount'])
        bi=self.get('/business-intelligence'+query+'&dimension=customer',self.rep)
        self.assertEqual(before_bi['current']['collections']+1200,bi['current']['collections'])
        self.assertNotIn('margin',bi['current'])
        self.assertTrue(all(x['customer_id'] in (None,c.rep_customer) for x in bi['items']))
        admin=self.get('/business-intelligence'+query+'&dimension=territory',self.owner)
        self.assertIn('margin',admin['current'])
        order=self.post('/sales-documents/orders',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':2,'expected_unit_price':4750}]},self.rep)
        line='/orders/'+order['lines'][0]['id']
        for action in ('approve','ready','ship'): self.post(line+'/'+action,{})
        self.post(line+'/deliver',{'recipient':'Synthetic recipient'},self.rep)
        returned=self.post(line+'/returns',{'qty':1},self.rep)
        self.post('/returns/'+returned['id']+'/approve',{})
        self.post('/returns/'+returned['id']+'/receive',{'sellable_qty':1})
        sales=self.get('/reports'+query,self.rep)
        self.assertEqual(after['net_sales']+4750,sales['net_sales'])
        bi_after=self.get('/business-intelligence'+query+'&dimension=product',self.rep)
        self.assertEqual(bi['current']['net_sales']+4750,bi_after['current']['net_sales'])
        self.assertEqual(r['actual']['sales']+4750,self.get('/field-performance?week='+day,self.rep)['reps'][0]['actual']['sales'])
        self.assertIn(order['lines'][0]['id'],[x['id'] for x in self.get('/today',self.rep)['delivered_today']])
        deliveries=self.get('/delivery-performance'+query,self.owner)
        self.assertGreater(sum(sum(x[k] for k in ('on_time','late','unscheduled')) for x in deliveries['items']),0)
        self.get('/delivery-overview',self.owner)
        self.get('/field-performance?period=unknown',self.rep,status=400)
        self.get('/business-intelligence?dimension=unknown',self.rep,status=400)
        self.post('/field-performance-policy',{**payload,'rep':c.rep_id,'policy':None})
        self.assertEqual(payload['policy'],self.get('/field-performance?week='+day,self.rep)['reps'][0]['policy'])

    def test_master_automation_drain_and_scope(self):
        from concurrent.futures import ThreadPoolExecutor
        c=self.case;master=c.login('master');ep='/master'+self.path+'/event-automation'
        req=lambda suffix,data=None,status=200:c.request(ep+suffix,master,data=data,status=status)[0]
        c.request(ep,self.owner,status=403)
        config='/master'+self.path
        c.request(config+'/visit-location',self.owner,data={'required':False},status=403)
        c.request(config+'/automatic-followups',master,data={'enabled':False})
        self.assertFalse(self.get('/followups',self.rep)['automatic'])
        c.request(config+'/automatic-followups',master,data={'enabled':True})
        self.assertTrue(self.get('/followups',self.rep)['automatic'])
        c.request(config+'/visit-location',master,data={'required':False})
        self.assertFalse(self.get('/fieldwork',self.rep)['location_required'])
        c.request(config+'/visit-location',master,data={'required':True})
        self.assertTrue(self.get('/fieldwork',self.rep)['location_required'])
        c.request(ep+'/run',self.rep,data={'confirm':True},status=403)
        rule=req('/rules',{'event':'receipt.posted','assigned_only':True,'due_days':0,'reason':'collection','note':'Synthetic automatic task'})['id']
        self.assertEqual(0,req('')['pending'])
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':1500},self.rep)
        self.assertEqual(1,req('')['pending'])
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows=list(pool.map(lambda _:req('/run',{'confirm':True}),range(2)))
        self.assertEqual(1,sum(x['created'] for x in rows))
        self.assertEqual(1,len(req('')['runs']))
        followup=req('')['runs'][0]['followup']
        self.assertIn(followup,[x['id'] for x in self.get('/followups',self.rep)['items']])
        self.assertIn('automation.followup',[x['kind'] for x in self.get('/notifications?category=field',self.rep)['items']])
        self.post('/customers/'+c.office_customer+'/receipts',{'amount':1200},self.owner)
        self.assertEqual(1,req('/run',{'confirm':True})['skipped'])
        self.assertEqual('automation_unassigned_customer',req('')['runs'][0]['detail'])
        from madar import automation_worker
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':1300},self.rep)
        self.assertEqual(1,automation_worker.tick_postgres(c.schema,self.company,'master@example.test')['created'])
        self.assertEqual(0,automation_worker.tick_postgres(c.schema,self.company,'master@example.test')['processed'])
        req('/rules/'+rule+'/disable',{'confirm':True})
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':1200},self.rep)
        self.assertEqual(0,req('/run',{'confirm':True})['processed'])
        c.request('/master'+c.company_a+'/event-automation/rules/'+rule+'/disable',master,data={'confirm':True},status=404)
        from playwright.sync_api import sync_playwright
        from test_postgres_http_staging import PASSWORD
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('master@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            company=next(x['name'] for x in c.request('/master/automation-companies',master)[0] if x['id']==self.company)
            page.get_by_role('button',name=company,exact=True).click()
            page.get_by_text('Synthetic automatic task',exact=True).wait_for()
            browser.close()

    def test_tracking_device_session_events_scope_and_recovery(self):
        from madar import location
        from unittest.mock import patch
        c=self.case;master=c.login('master');policy='/master'+self.path+'/location-policy'
        active={'enabled':True,'work_days':list(range(7)),'work_start_minute':0,'work_end_minute':1440}
        c.request(policy,self.owner,status=403)
        c.request(policy,master,data=active)
        self.post('/location/devices',{},self.owner,status=403)
        d=self.post('/location/devices',{},self.rep)
        self.assertEqual(43,len(d['credential']))
        self.post('/customers/'+c.rep_customer+'/tracking-sites',{'id':str(uuid4()),'version':0,'label':'Synthetic site','latitude':30.0,'longitude':31.0,'active':True,'reason':'Test'})
        session=str(uuid4())
        route='/location/sessions'
        req=lambda suffix,data,actor=self.rep,device=d['credential'],status=200:c.request(self.path+route+suffix,actor,data=data,device=device,status=status)[0]
        data={'device':d['id'],'session':session}
        req('',data,device='invalid',status=403)
        now=location.now_ms()
        with patch('madar.location.now_ms',return_value=now):
            started=req('',data)
            self.assertEqual(started,req('',data))
            req('',{**data,'session':str(uuid4())},status=409)
        point={'kind':'point','id':str(uuid4()),'captured_at':now+1000,'elapsed_ms':1000,'latitude':30.0,'longitude':31.0,'accuracy':12,'mock':False}
        event_route='/'+session+'/events';batch={'device':d['id'],'events':[point]}
        with patch('madar.location.now_ms',return_value=now+2000):
            self.assertEqual('accepted',req(event_route,batch)['events'][0]['status'])
            self.assertEqual('duplicate',req(event_route,batch)['events'][0]['status'])
            req(event_route,{**batch,'events':[{**point,'latitude':31.0}]},status=409)
            req(event_route,{**batch,'events':[{**point,'id':str(uuid4()),'captured_at':now-1}]},status=400)
            req(event_route,batch,actor=self.owner,status=403)
            self.assertEqual(1,self.get(route+'/'+session+'/analysis',self.rep)['event_count'])
            self.get(route+'/'+session+'/route',self.rep,status=403)
            self.assertEqual(1,self.get(route+'/'+session+'/route',self.owner)['source_points'])
            self.assertEqual(session,self.get(route,self.owner)['items'][0]['id'])
            self.get(route,self.rep,status=403)
            self.assertEqual(1,len(self.get('/customers/'+c.rep_customer+'/tracking-sites',self.rep)['sites']))
            self.assertEqual(0,len(self.get('/customers/'+c.rep_customer+'/tracking-sites',self.rep)['history']))
            self.get('/customers/'+c.office_customer+'/tracking-sites',self.rep,status=404)
        with patch('madar.location.now_ms',return_value=now+3000):
            self.assertEqual(now+3000,req('/'+session+'/stop',{'device':d['id']})['ended_at'])
        late={**point,'id':str(uuid4()),'captured_at':now+2500,'elapsed_ms':2500}
        with patch('madar.location.now_ms',return_value=now+4000):
            self.assertEqual('accepted',req(event_route,{'device':d['id'],'events':[late]})['events'][0]['status'])
            req(event_route,{'device':d['id'],'events':[{**late,'id':str(uuid4()),'captured_at':now+3500}]},status=400)
        self.post('/location/devices/'+d['id']+'/revoke',{},self.rep)
        req(event_route,batch,status=403)
        other=c.login('direct')
        c.request(c.company_a+route+'/'+session+'/analysis',other,status=404)
        d2=self.post('/location/devices',{},self.rep)
        c.request(policy,master,data={'work_days':[(location.datetime.fromtimestamp(now/1000,location.CAIRO).weekday()+1)%7]})
        req('',{'device':d2['id'],'session':str(uuid4())},device=d2['credential'],status=403)
        c.request(policy,master,data=active)
        s2=str(uuid4())
        req('',{'device':d2['id'],'session':s2},device=d2['credential'])
        c.request(policy,master,data={'enabled':False})
        self.assertFalse(self.get(route+'/'+s2+'/analysis',self.rep)['active'])
        self.post('/location/devices',{},self.rep,status=403)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(2,c.pg.one(db,'SELECT COUNT(*) AS n FROM location_events WHERE company=%s AND session=%s',self.company,session)['n'])
        from playwright.sync_api import sync_playwright
        from test_postgres_http_staging import PASSWORD
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            box=page.locator('details').filter(has=page.get_by_text('متابعة الجلسات الميدانية',exact=True)).last
            box.locator('summary').click()
            # Two sessions, most recent is empty; the earlier actual two-point route is second.
            box.get_by_role('button',name='عرض التحليل',exact=True).last.wait_for()
            with page.expect_response(lambda r:r.url.endswith('/'+session+'/analysis')) as response:
                box.get_by_role('button',name='عرض التحليل',exact=True).last.click()
            self.assertTrue(response.value.ok)
            with page.expect_response(lambda r:r.url.endswith('/'+session+'/route')) as response:
                page.get_by_text('عرض المسار المسجل',exact=True).click()
            self.assertTrue(response.value.ok)
            self.assertEqual(2,response.value.json()['source_points'])
            browser.close()

    def test_unified_invoice_print_scope_and_ledger(self):
        c=self.case
        body={'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':2,'expected_unit_price':4750}]}
        doc=self.post('/sales-documents/orders',body,self.rep)
        path=self.path+'/sales-documents/'+doc['id']+'/print'
        c.request(path,self.rep,api=False,status=404)
        line='/orders/'+doc['lines'][0]['id']
        for action in ('approve','ready','ship'):self.post(line+'/'+action,{})
        self.post(line+'/deliver',{'recipient':'Synthetic recipient'},self.rep)
        html=c.request(path,self.rep,api=False)[0]
        self.assertIn('فاتورة بيع موحدة',html)
        self.assertIn('95.00',html)
        self.assertIn('الحساب السابق',html)
        self.assertIn('الرصيد بعد الإصدار والتحصيل المصاحب',html)
        c.request(path,api=False,status=401)
        c.request(c.company_a+'/sales-documents/'+doc['id']+'/print',c.login('direct'),api=False,status=404)
        other=self.post('/sales-documents/orders',{'customer':c.office_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]})
        c.request(self.path+'/sales-documents/'+other['id']+'/print',self.rep,api=False,status=404)

    def test_live_reconciliation_and_published_access(self):
        from madar import master_access
        c=self.case; master=c.login('master')
        self.assertEqual('postgresql_test',c.request('/connectivity',self.rep)[0]['database_runtime'])
        mobile=c.request('/mobile/status',self.rep)[0]
        self.assertEqual([self.company],[x['id'] for x in mobile['companies']])
        self.assertTrue(mobile['companies'][0]['field_allowed'])
        r0=self.get('/live-state',self.rep);o0=self.get('/live-state')
        self.assertEqual('staff_snapshot',r0['scope']);self.assertNotIn('counts',r0)
        self.assertEqual('owner_snapshot',o0['scope'])
        self.assertEqual(r0['revisions'],self.get('',self.rep)['live_revisions'])
        self.assertEqual(r0['revisions'],self.get('/live-state',self.rep)['revisions'])
        self.assertNotEqual(r0['revisions'],self.get('/live-state',c.login('rep'))['revisions'])
        self.get('/outbox-revisions',self.rep,status=403);self.get('/outbox-revisions',self.owner)
        c.request(c.company_a+'/live-state',self.rep,status=404)
        self.post('/customers/'+c.office_customer+'/receipts',{'amount':500},self.owner)
        self.assertNotEqual(o0['revisions']['all'],self.get('/live-state')['revisions']['all'])
        self.assertEqual(r0['revisions'],self.get('/live-state',self.rep)['revisions'])
        owner_current=self.get('/live-state')
        other=c.login('direct')
        c.request(c.company_a+'/customers/'+c.customer+'/receipts',other,data={'amount':500},key=uuid4())
        self.assertEqual(owner_current['revisions'],self.get('/live-state')['revisions'])
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':700},self.rep)
        r1=self.get('/live-state',self.rep)
        self.assertNotEqual(r0['revisions']['finance'],r1['revisions']['finance'])
        order=self.post('/sales-documents/orders',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]},self.rep)
        self.assertIn(order['id'],[x['id'] for x in self.get('/live-summary',self.rep)['orders']])
        self.assertNotEqual(r1['revisions']['orders'],self.get('/live-state',self.rep)['revisions']['orders'])
        config=master_access.defaults()
        config['profiles']['read_customers']={'name':'Customers only','base':'rep','write':[],'read':['customers']}
        config['assignments'][c.rep_id]='read_customers';config['modules']['analytics']=False;config['modules']['procurement']=False
        ep='/master'+self.path+'/access';c.request(ep,self.owner,status=403)
        original=c.request(ep,master)[0]
        payload={'expected_version':original['active']['version'],'expected_draft':None,'config':config}
        draft=c.request(ep+'/draft',master,data=payload)[0]['draft']
        c.request(ep+'/draft',master,data=payload,status=409)
        self.assertEqual('staff_snapshot',self.get('/live-state',self.rep)['scope'])
        updated=c.request(ep+'/publish',master,data={'draft_id':draft['id']})[0]
        self.assertEqual(original['active']['version']+1,updated['active']['version'])
        c.request(ep+'/publish',master,data={'draft_id':draft['id']},status=409)
        restricted=self.get('/live-state',self.rep)
        self.assertEqual('access_only',restricted['scope']);self.assertNotIn('revisions',restricted)
        self.assertFalse(self.get('/mobile/field-access',self.rep)['field_allowed'])
        self.assertTrue(self.get('',self.rep)['restricted'])
        view=self.get('/restricted-view/customers?page=1',self.rep)
        self.assertEqual(1,len(view['items']));self.assertEqual({'name','phone','address'},set(view['items'][0]))
        self.get('/restricted-view/orders',self.rep,status=403);self.get('/live-summary',self.rep,status=403)
        self.get('/customers',self.rep,status=403)
        self.post('/customers/'+c.rep_customer+'/receipts',{'amount':300},self.rep,status=403)
        self.get('/business-intelligence',self.owner,status=403);self.get('/procurement',self.owner,status=403)
        restored=c.request(ep+'/draft',master,data={'expected_version':updated['active']['version'],'expected_draft':None,'config':master_access.defaults()})[0]
        c.request(ep+'/publish',master,data={'draft_id':restored['draft']['id']})
        self.assertTrue(self.get('/mobile/field-access',self.rep)['field_allowed'])

    def test_live_browser_reconnect_preserves_unsaved_form_and_access(self):
        from playwright.sync_api import sync_playwright,expect
        from test_postgres_http_staging import PASSWORD
        from madar import master_access
        c=self.case;master=c.login('master')
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            ctx=browser.new_context();page=ctx.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('rep@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('[data-live-summary=true]')
            panel.get_by_text('آخر قراءة ناجحة:',exact=False).wait_for()
            expect(page.locator('#madar-connectivity')).to_have_attribute('data-connection','ONLINE',timeout=20000)
            field=page.locator('input[name=amount]:visible').first
            field.fill('17.25');field.evaluate("(node)=>node.dataset.unsavedProof='kept'")
            ctx.set_offline(True)
            expect(page.locator('#madar-connectivity')).to_have_attribute('data-connection','OFFLINE')
            order=self.post('/sales-documents/orders',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]},self.owner)
            ctx.set_offline(False)
            expect(panel.locator('[data-live-order="'+order['id']+'"]')).to_be_visible(timeout=25000)
            expect(page.locator('[data-unsaved-proof=kept]')).to_have_value('17.25')
            ep='/master'+self.path+'/access';state=c.request(ep,master)[0]
            cfg=master_access.defaults();cfg['profiles']['readonly']={'name':'Only customers','base':'rep','read':['customers'],'write':[]};cfg['assignments'][c.rep_id]='readonly'
            draft=c.request(ep+'/draft',master,data={'expected_version':state['active']['version'],'expected_draft':None,'config':cfg})[0]['draft']
            c.request(ep+'/publish',master,data={'draft_id':draft['id']})
            expect(panel).to_have_count(0,timeout=25000)
            expect(page.locator('[data-unsaved-proof=kept]')).to_have_count(0)
            browser.close()

    def test_master_versioned_workflow_workspace_and_branding(self):
        from madar import master_workspace
        c=self.case;master=c.login('master')
        base='/master'+self.path
        for suffix in ('workflow','workspace','branding'):
            c.request(base+'/'+suffix,self.owner,status=403)
        old=c.request(base+'/workflow',master)[0]
        order=self.post('/sales-documents/orders',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]},self.rep)
        draft=c.request(base+'/workflow/draft',master,data={'expected_version':old['active']['version'],'expected_draft':old['draft']['id'] if old['draft'] else None,'approval':False,'fulfillment':False})[0]
        self.assertEqual(old['active'],draft['active'])
        published=c.request(base+'/workflow/publish',master,data={'draft_id':draft['draft']['id']})[0]
        self.assertEqual(old['active']['version']+1,published['version'])
        c.request(base+'/workflow/publish',master,data={'draft_id':draft['draft']['id']},status=409)
        new=self.post('/sales-documents/orders',{'customer':c.rep_customer,'lines':[{'product':c.rep_product,'qty':1,'expected_unit_price':4750}]})
        self.post('/orders/'+order['lines'][0]['id']+'/approve',{})
        c.request(self.path+'/sales-documents/'+new['id']+'/print',self.owner,api=False)
        current=c.request(base+'/workspace',master)[0]
        cfg=master_workspace.defaults()
        cfg['_settings']={'required_contact':['phone','address'],'invoice_title':'Synthetic invoice','quote_title':'','statement_title':''}
        body={'expected_version':current['active']['version'],'expected_draft':current['draft']['id'] if current['draft'] else None,'config':cfg}
        state=c.request(base+'/workspace/draft',master,data=body)[0]
        self.assertEqual(current['active'],state['active'])
        c.request(base+'/workspace/publish',master,data={'draft_id':state['draft']['id']})
        self.post('/customers',{'name':'Missing contact','rep':c.rep_id},status=400)
        self.post('/customers',{'name':'Contact supplied','phone':'01012345678','address':'Synthetic','rep':c.rep_id})
        brand=c.request(base+'/branding',master)[0]
        data={'display_name':'Synthetic brand','footer':'Synthetic footer','accent':'teal','revision':brand['revision']}
        c.request(base+'/branding',master,data=data)
        c.request(base+'/branding',master,data=data,status=409)
        html=c.request(self.path+'/sales-documents/'+new['id']+'/print',self.owner,api=False)[0]
        for expected in ('Synthetic invoice','Synthetic brand','Synthetic footer','47.50'):
            self.assertIn(expected,html)
        from playwright.sync_api import sync_playwright,expect
        from test_postgres_http_staging import PASSWORD
        company=next(x['name'] for x in c.request('/master/automation-companies',master)[0] if x['id']==self.company)
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('master@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            company_panel=page.locator('section').filter(has=page.get_by_role('heading',name=company,exact=True)).last
            company_panel.get_by_role('button',name='دورة البيع',exact=True).click()
            expect(page.get_by_role('heading',name='دورة البيع · '+company)).to_be_visible()
            page.get_by_role('button',name='رجوع لإعدادات الشركة').click()
            company_panel.get_by_role('button',name='هوية الشركة',exact=True).click()
            expect(page.locator('input[name=display_name]')).to_have_value('Synthetic brand')
            page.locator('input[name=footer]').fill('Browser footer')
            page.get_by_role('button',name='حفظ الهوية').click()
            expect(page.get_by_text('Browser footer',exact=True)).to_be_visible()
            page.get_by_role('button',name='رجوع لإعدادات الشركة').click()
            company_panel.get_by_role('button',name='حقول العملاء والمطبوعات').click()
            expect(page.locator('input[name=invoice_title]')).to_have_value('Synthetic invoice')
            expect(page.get_by_text('تخصيص التنقل',exact=True)).to_have_count(0)
            browser.close()

    def test_member_creation_and_personal_appearance(self):
        from concurrent.futures import ThreadPoolExecutor
        from test_postgres_http_staging import PASSWORD
        from madar import appearance
        c=self.case
        body={'email':'new-rep@example.test','password':PASSWORD,'role':'rep'}
        c.request(self.path+'/members',self.rep,data=body,status=403)
        c.request(c.company_a+'/members',self.owner,data=body,status=404)
        self.post('/members',{**body,'role':'owner'},status=403)
        self.post('/members',{**body,'master':True},status=400)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(c.request,self.path+'/members',self.owner,data=body,status=(200,409)) for _ in range(2)]
        replies=[x.result()[0] for x in futures]
        self.assertEqual(1,sum('id' in x for x in replies))
        self.assertEqual(1,sum(x.get('error')=='email_exists' for x in replies))
        uid=next(x['id'] for x in replies if 'id' in x)
        members=self.get('/members')
        self.assertIn({'id':uid,'email':body['email'],'role':'rep'},members)
        self.get('/members',self.rep,status=403)
        new=c.login('new-rep')
        me=c.request('/me',new)[0]
        self.assertFalse(me['master'])
        self.assertEqual([self.company],[x['id'] for x in me['companies']])
        self.assertEqual([],self.get('/customers',new))
        c.request(c.company_a,new,status=404)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            hashed=c.pg.one(db,'SELECT password FROM users WHERE id=%s',uid)['password']
            self.assertNotEqual(PASSWORD,hashed)
            self.assertNotIn(PASSWORD,hashed)
            self.assertEqual(1,c.pg.one(db,"SELECT count(*) AS n FROM audit WHERE company=%s AND action='member.created' AND subject=%s",self.company,uid)['n'])
        pref=me['appearance']
        chosen={**pref,'mode':'dark','dark_theme':'graphite','font_size':'large'}
        updated=c.request('/me/appearance',new,data=chosen)[0]
        self.assertEqual(pref['revision']+1,updated['revision'])
        self.assertEqual(updated,c.request('/me',c.login('new-rep'))[0]['appearance'])
        self.assertEqual(pref,c.request('/me',self.rep)[0]['appearance'])
        c.request('/me/appearance',new,data={**chosen,'mode':'light'},status=409)
        c.request('/me/appearance',new,data={**updated,'user_id':c.rep_id},status=400)
        c.request('/me/appearance',data=chosen,status=401)
        from playwright.sync_api import sync_playwright,expect
        owner_pref=c.request('/me',self.owner)[0]['appearance']
        next_mode='dark' if owner_pref['mode']=='light' else 'light'
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('approval@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            panel=page.locator('section').filter(has=page.get_by_role('heading',name='حسابات الموظفين',exact=True)).last
            panel.locator('input[name=email]').fill('browser-accountant@example.test')
            panel.locator('input[name=password]').fill(PASSWORD)
            panel.locator('select[name=role]').select_option('accountant')
            panel.get_by_role('button',name='إضافة مستخدم',exact=True).click()
            expect(panel.get_by_text('browser-accountant@example.test',exact=True)).to_be_visible()
            toggle=page.get_by_role('button',name='الوضع الداكن' if next_mode=='dark' else 'الوضع الفاتح',exact=True)
            toggle.click()
            expect(page.locator('html')).to_have_attribute('data-theme',owner_pref[next_mode+'_theme'])
            self.assertEqual(next_mode,c.request('/me',self.owner)[0]['appearance']['mode'])
            self.assertEqual('accountant',c.request('/me',c.login('browser-accountant'))[0]['companies'][0]['role'])
            browser.close()

    def test_staging_company_activation_and_bound_financial_cycle(self):
        import json
        from pathlib import Path
        from psycopg import sql
        from psycopg.conninfo import make_conninfo
        from playwright.sync_api import sync_playwright,expect
        from test_postgres_http_staging import PASSWORD
        from madar import postgres_activation,postgres_tenant
        c=self.case; master=c.login('master')
        body={'name':'Synthetic activation company','email':'activation-owner@example.test','password':PASSWORD,'approval':False,'fulfillment':False}
        c.request('/master/companies',self.owner,data=body,status=403)
        c.request('/master/companies',master,data={**body,'master':True},status=400)
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill('master@example.test')
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            create=page.locator('section').filter(has=page.get_by_role('heading',name='تأسيس شركة جديدة',exact=True)).last
            create.locator('input[name=name]').fill(body['name'])
            create.locator('input[name=email]').fill(body['email'])
            create.locator('input[name=password]').fill(PASSWORD)
            create.get_by_role('button',name='تأسيس شركة',exact=True).click()
            expect(page.get_by_role('heading',name=body['name'],exact=True)).to_be_visible()
            browser.close()
        created=next(x for x in c.request('/master/companies',master)[0] if x['name']==body['name'])
        cid=created['id'];path='/companies/'+cid
        self.assertEqual('PENDING_WRITER',created['activation_state'])
        c.request('/master/companies',master,data=body,status=409)
        owner=c.login('activation-owner')
        self.assertEqual('PENDING_WRITER',c.request('/me',owner)[0]['companies'][0]['activation_state'])
        self.assertFalse(c.request('/mobile/status',owner)[0]['companies'][0]['field_allowed'])
        for route in ('','/customers','/products','/live-state','/mobile/field-access'):
            c.request(path+route,owner,status=503)
        c.request(path+'/customers',owner,data={'name':'Pending'},key=uuid4(),status=503)
        c.request(path,self.owner,status=404)
        c.request(self.path,owner,status=404)
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            page=browser.new_page()
            page.goto(f'http://127.0.0.1:{c.server.server_port}/')
            page.locator('input[name=email]').fill(body['email'])
            page.locator('input[name=password]').fill(PASSWORD)
            page.get_by_role('button',name='دخول',exact=True).click()
            expect(page.get_by_role('heading',name='الشركة بانتظار التفعيل',exact=True)).to_be_visible()
            browser.close()
        config=c.database.parent/'company-sales.json'
        before=json.loads(config.read_text())
        credentials={'user':'madar_activation_'+uuid4().hex,'password':uuid4().hex}
        ident=sql.Identifier(credentials['user'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('CREATE ROLE {} LOGIN PASSWORD {}').format(ident,sql.Literal(credentials['password'])))
        def cleanup():
            with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
                db.execute(sql.SQL('DROP OWNED BY {} CASCADE').format(ident))
                db.execute(sql.SQL('DROP ROLE {}').format(ident))
        c.addCleanup(cleanup)
        secret=c.database.parent/'activation-private.json'
        secret.touch(mode=0o600);secret.write_text(json.dumps(credentials))
        secret.chmod(0o644)
        with self.assertRaises(ValueError):
            postgres_activation.bind_configured_writer(c.dsn,c.schema,cid,secret,config)
        secret.chmod(0o600)
        self.assertEqual(before,json.loads(config.read_text()))
        wrong=c.database.parent/'wrong-activation-private.json'
        wrong.touch(mode=0o600)
        wrong.write_text(json.dumps(before[self.company]))
        with self.assertRaises(ValueError):
            postgres_activation.bind_configured_writer(c.dsn,c.schema,cid,wrong,config)
        result=postgres_activation.bind_configured_writer(c.dsn,c.schema,cid,secret,config)
        self.assertEqual('WRITER_CONFIGURED_RESTART_REQUIRED',result['state'])
        self.assertEqual(result,postgres_activation.bind_configured_writer(c.dsn,c.schema,cid,secret,config))
        after=json.loads(config.read_text())
        self.assertEqual(before,{k:v for k,v in after.items() if k!=cid})
        self.assertEqual(credentials,after[cid])
        # HTTP runtime has not yet loaded the new verified binding.
        c.request(path,owner,status=503)
        c.stop();c.start(sales_write_config=config)
        self.assertEqual('WRITER_CONFIGURED',c.request('/me',owner)[0]['companies'][0]['activation_state'])
        self.assertEqual([],c.request(path+'/customers',owner)[0])
        self.assertEqual([],c.request(path+'/products',owner)[0]['products'])
        def post(route,body,key=None,actor=owner,status=200):
            return c.request(path+route,actor,data=body,key=key or uuid4(),status=status)[0]
        customer=post('/customers',{'name':'Activation customer','phone':'01012345678','address':'Synthetic'})['id']
        product=post('/products',{'name':'Activation item','price':1200,'stock':5})['id']
        order=post('/sales-documents/orders',{'customer':customer,'lines':[{'product':product,'qty':2,'expected_unit_price':1200}]})
        self.assertEqual(2400,order['total'])
        key=uuid4()
        receipt=post('/customers/'+customer+'/receipts',{'amount':500},key=key)
        self.assertEqual(receipt,post('/customers/'+customer+'/receipts',{'amount':500},key=key))
        self.assertEqual(1900,receipt['balance'])
        self.assertEqual(1900,c.request(path+'/customers/'+customer+'/statement',owner)[0]['balance'])
        self.assertEqual(3,c.request(path+'/products',owner)[0]['products'][0]['stock'])
        c.request(path+'/customers/'+c.rep_customer+'/receipts',owner,data={'amount':100},key=uuid4(),status=404)
        c.request(path+'/customers/'+customer+'/statement',self.owner,status=404)
        with closing(c.pg.connect(make_conninfo(c.dsn,**credentials),c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,cid):
            self.assertEqual([customer],[x['id'] for x in c.pg.rows(db,'SELECT id FROM customers')])
            self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM customers WHERE company<>%s',cid)['n'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('REVOKE INSERT (amount) ON {} FROM {}').format(sql.Identifier(c.schema,'receipts'),ident))
        post('/customers/'+customer+'/receipts',{'amount':100},status=503)
        self.assertEqual(1900,c.request(path+'/customers/'+customer+'/statement',owner)[0]['balance'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('GRANT INSERT (amount) ON {} TO {}').format(sql.Identifier(c.schema,'receipts'),ident))
        c.stop();c.start()
        c.request(path,owner,status=503)
        post('/customers/'+customer+'/receipts',{'amount':100},status=503)
        c.stop();c.start(sales_write_config=config)
        self.assertEqual(1900,c.request(path+'/customers/'+customer+'/statement',owner)[0]['balance'])

    def test_admin_employee_session_revocation_and_concurrent_login(self):
        from concurrent.futures import ThreadPoolExecutor
        from time import monotonic,sleep
        from test_postgres_http_staging import PASSWORD
        from madar import core
        c=self.case;master=c.login('master');target=c.rep_id
        path=self.path+'/members/'+target+'/revoke-sessions'
        second=c.login('rep')
        c.request(path,self.rep,data={'confirm':True},status=403)
        c.request(path,self.owner,data={'confirm':False},status=400)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            foreign=c.pg.one(db,'SELECT user_id FROM members WHERE company=%s AND role=%s',c.company_a.rsplit('/',1)[-1],'owner')['user_id']
            own=c.pg.one(db,'SELECT user_id FROM members WHERE company=%s AND role=%s',self.company,'owner')['user_id']
        c.request(self.path+'/members/'+foreign+'/revoke-sessions',self.owner,data={'confirm':True},status=404)
        c.request(self.path+'/members/'+own+'/revoke-sessions',self.owner,data={'confirm':True},status=403)
        c.request('/master'+path,self.owner,data={'confirm':True},status=403)
        receipt_path=self.path+'/customers/'+c.rep_customer+'/receipts'
        key=uuid4()
        issued=c.request(receipt_path,self.rep,data={'amount':500},key=key)[0]
        def waiters(n):
            deadline=monotonic()+8
            while monotonic()<deadline:
                with closing(c.pg.connect(c.dsn,c.schema)) as db:
                    if c.pg.one(db,"SELECT count(*) AS n FROM pg_locks WHERE locktype='advisory' AND NOT granted")['n']>=n:return
                sleep(.05)
            self.fail('Expected serialized session operation.')
        with ThreadPoolExecutor(max_workers=2) as pool:
            # Hold the same shared lock as an in-flight authenticated command.
            with c.server.postgres_runtime.auth.command_actor(self.rep.split('=',1)[1]):
                revoke=pool.submit(c.request,path,self.owner,data={'confirm':True})
                waiters(1)
                login=pool.submit(c.login,'rep')
                waiters(2)
                self.assertFalse(revoke.done());self.assertFalse(login.done())
            revoked=revoke.result(timeout=10)[0]
            fresh=login.result(timeout=10)
        self.assertEqual(2,revoked['revoked_sessions'])
        for old in (self.rep,second):
            c.request('/me',old,status=401)
            c.request(receipt_path,old,data={'amount':500},key=key,status=401)
        self.assertEqual(issued,c.request(receipt_path,fresh,data={'amount':500},key=key)[0])
        c.request('/me',self.owner);c.request('/me',self.accountant)
        # A company-scoped administrator must not terminate a shared identity.
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute('INSERT INTO members(company,user_id,role) VALUES (%s,%s,%s)',(c.company_a.rsplit('/',1)[-1],target,'rep'))
        c.request(path,self.owner,data={'confirm':True},status=409)
        c.request('/me',fresh)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute('DELETE FROM members WHERE company=%s AND user_id=%s',(c.company_a.rsplit('/',1)[-1],target))
        self.assertEqual(1,c.request('/master'+path,master,data={'confirm':True})[0]['revoked_sessions'])
        c.request('/me',fresh,status=401)
        final=c.login('rep')
        self.assertEqual('rep@example.test',c.request('/me',final)[0]['email'])
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            events=c.pg.rows(db,"SELECT actor,subject FROM audit WHERE company=%s AND action='member.sessions_revoked' ORDER BY id",self.company)
            self.assertEqual(2,len(events));self.assertTrue(all(x['subject']==target for x in events))
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM receipts WHERE company=%s AND id=%s',self.company,issued['id'])['n'])
        from playwright.sync_api import sync_playwright,expect
        with sync_playwright() as p:
            browser=p.chromium.launch(executable_path=os.environ['CHROMIUM_PATH'],args=['--no-sandbox','--no-proxy-server'])
            owner_page=browser.new_page(); employee_page=browser.new_page()
            url=f'http://127.0.0.1:{c.server.server_port}/'
            for page,email in ((owner_page,'approval@example.test'),(employee_page,'rep@example.test')):
                page.goto(url);page.locator('input[name=email]').fill(email)
                page.locator('input[name=password]').fill(PASSWORD)
                page.get_by_role('button',name='دخول',exact=True).click()
            expect(employee_page.locator('[data-live-summary=true]')).to_be_visible()
            owner_page.on('dialog',lambda dialog:dialog.accept())
            panel=owner_page.locator('section').filter(has=owner_page.get_by_role('heading',name='حسابات الموظفين',exact=True)).last
            row=panel.get_by_role('row').filter(has_text='rep@example.test')
            row.get_by_role('button',name='إنهاء الجلسات',exact=True).click()
            expect(owner_page.get_by_text('تم إنهاء الجلسات: 2',exact=True)).to_be_visible()
            expect(employee_page.get_by_role('heading',name='تسجيل الدخول',exact=True)).to_be_visible(timeout=25000)
            expect(employee_page.locator('[data-live-summary=true]')).to_have_count(0)
            c.request('/me',final,status=401)
            browser.close()
