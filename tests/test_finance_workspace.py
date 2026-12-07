from datetime import date, timedelta
from uuid import uuid4
from madar.finance_workspace import age_balance
from madar import fieldwork
import test_workflows
import unittest

class AgeTests(unittest.TestCase):
    def test_fifo_age_and_unknown(self):
        day=date(2026,12,6)
        def entry(days, debit=0, credit=0):
            return {'posted_at':str(day-timedelta(days=days))+' 12:00:00','debit':debit,'credit':credit}
        a=[entry(100,10000),entry(45,7000),entry(5,5000),entry(0,credit=12000)]
        self.assertEqual(age_balance(a,day),{'0_30':5000,'31_60':5000,'61_90':0,'over_90':0,'unknown':0})
        a[0]['posted_at']=None
        self.assertEqual(age_balance(a,day)['unknown'],10000)
        self.assertEqual(sum(age_balance([entry(1,credit=800)],day).values()),0)
    def test_credit_before_sale_and_boundary(self):
        day=date(2026,12,6)
        e=lambda days,d,c:{'posted_at':str(day-timedelta(days=days))+' 12:00:00','debit':d,'credit':c}
        a=[e(200,0,300),e(91,500,0),e(90,100,0),e(60,200,0),e(30,400,0)]
        self.assertEqual(age_balance(a,day),{'0_30':400,'31_60':200,'61_90':100,'over_90':200,'unknown':0})

    def test_offset_aware_posting_keeps_original_instant(self):
        day=date(2026,12,7)
        entries=[{'posted_at':'2026-12-07T23:00:00+02:00','debit':500,'credit':0}]
        self.assertEqual(age_balance(entries,day)['0_30'],500)
        self.assertEqual(age_balance(entries,day)['unknown'],0)
        entries[0]['posted_at']='2026-12-07T23:00:00+00:00'
        self.assertEqual(age_balance(entries,day)['unknown'],500)

class FinanceTests(unittest.TestCase):
    def test_finance_summary_scope_and_reconciliation(self):
        f=test_workflows.FlowTests(); f.setUp(); self.addCleanup(f.doCleanups)
        c=f.approval;o=f.owner_b
        a=f.records(c,o,f.rep_id)
        f.request(c+'/orders/'+f.request(c+'/orders',f.rep,a,uuid4())[0]['id']+'/approve',f.accountant,{},uuid4())
        f.request(c+'/customers/'+a['customer']+'/receipts',f.rep,{'amount':500},uuid4())
        b=f.records(c,o)
        f.request(c+'/orders/'+f.request(c+'/orders',o,b,uuid4())[0]['id']+'/approve',f.accountant,{},uuid4())
        f.request(c+'/followups',f.rep,{'customer':a['customer'],'date':fieldwork.today().isoformat(),'reason':'collection','note':'test'},uuid4())
        admin=f.request(c+'/finance-receivables',o)[0];rep=f.request(c+'/finance-receivables',f.rep)[0]
        actual=f.request(c+'/receivables',o)[0]['summary']
        self.assertEqual(admin['due'],actual['due']); self.assertEqual(admin['due'],sum(admin['ageing'].values()));self.assertEqual(admin['due_count'],sum(admin['followups'].values()));self.assertEqual(admin['due'],sum(x['due'] for x in admin['reps']))
        self.assertEqual(rep['due'],f.request(c+'/receivables',f.rep)[0]['summary']['due']); self.assertLess(rep['due'],admin['due']);self.assertEqual(rep['due_count'],1)
        f.request(f.direct+'/finance-receivables',f.rep,expected=404)
        self.assertEqual(f.request(c+'/receivables?followup=today',f.rep)[0]['count'],1)
        self.assertEqual(f.request(c+'/receivables?followup=unscheduled',o)[0]['count'],1)
        f.request(c+'/receivables?followup=invalid',o,expected=400)
