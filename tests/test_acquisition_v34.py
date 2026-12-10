import unittest
from time import time
from uuid import uuid4
from contextlib import closing
from madar import core, fieldwork, storage
import test_workflows

class AcquisitionV34(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=self.f.approval;self.o=self.f.owner_b;self.rep=self.f.rep;self.url=self.c+'/field-prospects'
    def post(self,path,data,cookie=None,expected=200):
        return self.f.request(path,cookie or self.rep,data,uuid4(),expected)[0]
    def read(self,p):
        return next(r for r in self.f.request(self.url,self.rep)[0]['prospects'] if r['id']==p)
    def test_end_to_end(self):
        f=self.f;rec=f.records(self.c,self.o,f.rep_id,stock=30)
        loc={'latitude':30.8,'longitude':31.0,'accuracy':12,'captured_at':int(time()*1000)}
        p=self.post(self.url,{'name':'فرصة 34','region':'طنطا','phone':'01012345678','location':loc,'next_followup':str(fieldwork.today())})['id'];ep=self.url+'/'+p
        self.assertTrue(self.read(p)['due']);self.assertEqual(self.read(p)['latitude'],30.8)
        self.post(ep+'/advance',{'status':'negotiating'},expected=409)
        peer=f.member(self.c,self.o,'peer34','rep');cookie=f.login('peer34')
        self.post(ep+'/followup',{'proposal':'x'},cookie,404)
        self.assertEqual(f.request(self.url,cookie)[0]['prospects'],[])
        self.post(ep+'/followup',{'proposal':'مسودة 100 جنيه','followup_note':'تم التفاوض'})
        for stage in ('contacted','visited','negotiating','ready'):
            self.post(ep+'/advance',{'status':stage});self.assertEqual(self.read(p)['stage'],stage)
        self.post(ep+'/advance',{'status':'converted'},expected=403)
        cid=self.post(ep+'/advance',{'status':'converted'},self.o)['customer']
        self.assertEqual(self.read(p)['stage'],'converted');self.assertFalse(self.read(p)['due']);self.assertGreaterEqual(len(self.read(p)['history']),7)
        with closing(core.connect(f.database)) as db:
            self.assertEqual(db.execute('SELECT latitude FROM customer_tracking_sites WHERE customer=?',(cid,)).fetchone()[0],30.8);storage.verify_integrity(db)
        def count():return f.request(self.c+'/field-performance',self.rep)[0]['reps'][0]['actual']['customers']
        self.assertEqual(count(),0)
        order=self.post(self.c+'/orders',{**rec,'customer':cid})['id'];self.assertEqual(count(),0)
        self.post(self.c+'/orders/'+order+'/approve',{},self.o)
        self.assertEqual(count(),1);self.assertEqual(self.read(p)['stage'],'acquired')
        another=self.post(self.c+'/orders',{**rec,'customer':cid})['id'];self.post(self.c+'/orders/'+another+'/approve',{},self.o);self.assertEqual(count(),1)
        quote=self.post(self.c+'/quotations',{'customer':cid,'product':rec['product'],'qty':1});self.assertTrue(quote['id']);self.assertEqual(self.read(p)['quotation_count'],1)
    def test_loss_validation_and_scope(self):
        p=self.post(self.url,{'name':'Lost 34','region':'west'})['id'];ep=self.url+'/'+p
        self.post(ep+'/advance',{'status':'lost'},expected=400)
        self.post(ep+'/advance',{'status':'lost','loss_reason':'رفض السعر'})
        self.assertEqual(self.read(p)['loss_reason'],'رفض السعر');self.assertEqual(self.read(p)['stage'],'lost')
        self.post(ep+'/followup',{'followup_note':'x'},expected=409)
        self.assertEqual(self.f.request(self.f.direct+'/field-prospects',self.f.owner_a)[0]['prospects'],[])
        self.post(self.url,{'name':'bad','region':'west','next_followup':'wrong'},expected=400)
        self.post(self.url,{'name':'bad','region':'west','location':{'latitude':30,'longitude':31,'accuracy':100,'captured_at':int(time()*1000)}},expected=400)
