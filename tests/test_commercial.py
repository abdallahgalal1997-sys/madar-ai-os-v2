from uuid import uuid4
from test_workflows import FlowTests
from madar import core
from contextlib import closing
from pathlib import Path

class CommercialTests(FlowTests):
    def setup_commercial(self,c,o,rep=None):
        r=self.records(c,o,rep,stock=40)
        p=r['product']; customer=r['customer']
        self.request(c+'/products/'+p+'/commercial',o,{'pack_size':6,'wholesale_price':4000,'retail_price':5000,'revision':0},uuid4())
        self.request(c+'/customers/'+customer+'/commercial',o,{'price_tier':'wholesale'},uuid4())
        return r
    def test_pack_bonus_discount_and_receipt(self):
        c,o=self.direct,self.owner_a; r=self.setup_commercial(c,o)
        p=self.request(c+'/products',o,{'name':'Second','price':1000,'stock':3})[0]['id']
        self.request(c+'/products/'+r['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
        self.request(c+'/products/'+p+'/reference-cost',o,{'unit_cost':500,'revision':0},uuid4())
        body={'customer':r['customer'],'lines':[{'product':r['product'],'qty':2,'unit':'carton','expected_pack_size':6,'expected_unit_price':4000,'discount_per_unit':100,'bonus_qty':2},{'product':p,'qty':3,'expected_unit_price':1000}], 'document_discount':101,'receipt_amount':5000}
        doc=self.request(c+'/sales-documents/orders',o,body,uuid4())[0]
        self.assertEqual(49699,doc['total']); self.assertEqual(101,sum(l['allocated_discount'] for l in doc['lines']))
        margin=self.request(c+'/sales-margin',o)[0];self.assertEqual('15500',margin['reference_cost'])
        line=doc['lines'][0];self.assertEqual((12,2,14,6),(line['paid_qty'],line['bonus_qty'],line['qty'],line['pack_size']))
        report=self.request(c+'/reports',o)[0];self.assertEqual({'count':1,'amount':49699},report['totals']['invoice'])
        state=self.request(c,o)[0];self.assertEqual(26,next(p['stock'] for p in state['products'] if p['id']==r['product']))
        self.assertEqual(44699,self.request(c+'/customers/'+r['customer']+'/statement',o)[0]['balance'])
        st,html=self.print_page(c+'/sales-documents/'+doc['id'],o);self.assertEqual(200,st);self.assertIn('2 كرتونة',html);self.assertIn('بونص',html)
        # Return the first line in two installments; cumulative refund equals its exact posted amount.
        first=self.request(c+'/orders/'+line['id']+'/returns',o,{'qty':1},uuid4())[0]
        last=self.request(c+'/orders/'+line['id']+'/returns',o,{'qty':13},uuid4())[0]
        self.assertEqual(line['total'],first['amount']+last['amount'])
        for ret in [first,last]:
            for action in ['approve','receive']: self.request(c+'/returns/'+ret['id']+'/'+action,o,{},uuid4())
        self.assertEqual(40,next(p['stock'] for p in self.request(c,o)[0]['products'] if p['id']==r['product']))
    def test_limits_quote_conversion_and_price_snapshot(self):
        c,o=self.approval,self.owner_b;r=self.setup_commercial(c,o,self.rep_id)
        body={'customer':r['customer'],'lines':[{'product':r['product'],'qty':1,'unit':'carton','expected_pack_size':6,'expected_unit_price':4000,'discount_per_unit':200,'bonus_qty':1}], 'document_discount':100}
        url=c+'/sales-documents/quotations'
        self.request(url,self.rep,body,uuid4(),expected=403)
        self.request(c+'/commercial-policy',self.rep,{'rep_discount_bps':1000,'rep_bonus_bps':2000},uuid4(),expected=403)
        self.request(c+'/commercial-policy',o,{'rep_discount_bps':500,'rep_bonus_bps':2000},uuid4())
        self.request(url,self.rep,body,uuid4(),expected=403) # combined discounts >5%
        self.request(c+'/commercial-policy',o,{'rep_discount_bps':600,'rep_bonus_bps':2000},uuid4())
        doc=self.request(url,self.rep,body,uuid4())[0];self.assertEqual(22700,doc['total'])
        self.request(c+'/products/'+r['product']+'/commercial',o,{'pack_size':12,'wholesale_price':5000,'retail_price':None,'revision':1},uuid4())
        self.request(url,self.rep,body,uuid4(),expected=409)
        order=self.request(c+'/quotations/'+doc['lines'][0]['id']+'/convert',self.rep,{},uuid4())[0]
        self.assertEqual(22700,order['total']);self.assertEqual(6,order['lines'][0]['pack_size'])
        self.request(c+'/orders/'+order['lines'][0]['id']+'/approve',o,{},uuid4())
        self.assertEqual(22700,self.request(c+'/customers/'+r['customer']+'/statement',o)[0]['balance'])
        self.assertEqual(33,next(p['stock'] for p in self.request(c,o)[0]['products'] if p['id']==r['product']))
    def test_atomic_stock_and_tenant_scope(self):
        c,o=self.direct,self.owner_a;r=self.setup_commercial(c,o)
        body={'customer':r['customer'],'lines':[{'product':r['product'],'qty':6,'unit':'carton','expected_pack_size':6,'expected_unit_price':4000,'bonus_qty':5}]}
        self.request(c+'/sales-documents/orders',o,body,uuid4(),expected=409)
        state=self.request(c,o)[0];self.assertEqual([],state['orders']);self.assertEqual([],state['sales_documents']);self.assertEqual(40,state['products'][0]['stock'])
        self.request(self.approval+'/products/'+r['product']+'/commercial',self.owner_b,{'pack_size':1,'wholesale_price':None,'retail_price':None,'revision':0},uuid4(),expected=404)
        self.request(c+'/orders',o,{'customer':r['customer'],'product':r['product'],'qty':1},uuid4())
        self.assertEqual(4000,self.request(c+'/customers/'+r['customer']+'/statement',o)[0]['balance'])
    def test_migration_49_to_50(self):
        from madar import storage
        path=Path(self.temp.name)/'old.sqlite3'; migrations=tuple(Path(core.__file__).with_name(n) for n in core.MIGRATIONS)
        storage.migrate(path,migrations[:49]);core.initialize(path)
        with closing(core.connect(path)) as db:
            self.assertEqual(len(migrations),storage.schema_version(db));self.assertEqual([],db.execute('PRAGMA foreign_key_check').fetchall())

for name in dir(FlowTests):
    if name.startswith('test_'): setattr(CommercialTests,name,None)
del FlowTests
