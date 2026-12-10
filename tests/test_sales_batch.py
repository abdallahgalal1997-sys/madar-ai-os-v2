import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from madar import core, sales_batch, quotations
from test_workflows import FlowTests

class SalesBatchTests(FlowTests):
    # Reuse the fixture and HTTP helpers without re-running inherited tests in this module.
    def test_batch_orders_atomic_and_idempotent(self):
        company=self.direct; owner=self.owner_a
        rec=self.records(company,owner,stock=8)
        second=self.request(company+'/products',owner,{'name':'ثاني','price':1200,'stock':3})[0]['id']
        body={'customer':rec['customer'],'stock_source':'main','lines':[{'product':rec['product'],'qty':2,'expected_unit_price':4750},{'product':second,'qty':4,'expected_unit_price':1200}]}
        url=company+'/orders/batch'
        self.request(url,owner,body,uuid4(),expected=409)
        state=self.request(company,owner)[0]
        self.assertEqual([],state['orders'])
        self.assertEqual({rec['product']:8,second:3},{p['id']:p['stock'] for p in state['products']})
        statement=company+'/customers/'+rec['customer']+'/statement'
        self.assertEqual(0,self.request(statement,owner)[0]['balance'])
        body['lines'][1]['qty']=3
        key=uuid4(); result=self.request(url,owner,body,key)[0]
        self.assertEqual(13100,result['total'])
        self.assertEqual(2,result['count'])
        self.assertEqual(result,self.request(url,owner,body,key)[0])
        self.assertEqual(13100,self.request(statement,owner)[0]['balance'])
        state=self.request(company,owner)[0]
        self.assertEqual(2,len(state['orders']))
        self.assertEqual({rec['product']:6,second:0},{p['id']:p['stock'] for p in state['products']})
    def test_batch_quotes_scope_price_and_conversion(self):
        company=self.approval; owner=self.owner_b
        rec=self.records(company,owner,self.rep_id)
        second=self.request(company+'/products',owner,{'name':'ثاني','price':1200,'stock':3})[0]['id']
        body={'customer':rec['customer'],'lines':[{'product':rec['product'],'qty':2,'expected_unit_price':4750},{'product':second,'qty':1,'expected_unit_price':1201}]}
        url=company+'/quotations/batch'
        self.request(url,self.rep,body,uuid4(),expected=409)
        self.assertEqual([],self.request(company,owner)[0]['quotations'])
        body['lines'][1]['expected_unit_price']=1200
        body['lines'].append(dict(body['lines'][0]))
        self.request(url,self.rep,body,uuid4(),expected=400)
        body['lines'].pop()
        other=self.request(company+'/customers',owner,{'name':'غير متاح'})[0]['id']
        self.request(url,self.rep,{**body,'customer':other},uuid4(),expected=404)
        key=uuid4(); result=self.request(url,self.rep,body,key)[0]
        self.assertEqual(10700,result['total'])
        self.assertEqual(result,self.request(url,self.rep,body,key)[0])
        state=self.request(company,owner)[0]
        self.assertEqual(2,len(state['quotations']));self.assertEqual([],state['orders'])
        self.request(company+'/quotations/'+result['documents'][0]['id']+'/convert',self.rep,{},uuid4())
        self.assertEqual(1,len(self.request(company,owner)[0]['orders']))

# Keep only this class's two test methods discoverable, while sharing fixture helpers.
for name in dir(FlowTests):
    if name.startswith('test_'):
        setattr(SalesBatchTests,name,None)
del FlowTests
