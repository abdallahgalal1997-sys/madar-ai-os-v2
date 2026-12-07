from uuid import uuid4
from test_workflows import FlowTests

class UnifiedSalesTests(FlowTests):
    def make_lines(self,company,owner,rep=None):
        r=self.records(company,owner,rep,stock=8)
        p=self.request(company+'/products',owner,{'name':'Second product','price':1200,'stock':3})[0]['id']
        return r, p, {'customer':r['customer'],'lines':[{'product':r['product'],'qty':2,'expected_unit_price':4750,'discount_per_unit':250},{'product':p,'qty':3,'expected_unit_price':1200}]}
    def test_invoice_atomic_discount_receipt_and_print(self):
        c,o=self.direct,self.owner_a
        r,p,body=self.make_lines(c,o); url=c+'/sales-documents/orders'
        body['receipt_amount']=2000
        body['lines'][1]['qty']=4
        self.request(url,o,body,uuid4(),expected=409)
        state=self.request(c,o)[0];self.assertEqual([],state['sales_documents']);self.assertEqual([],state['orders'])
        body['lines'][1]['qty']=3
        key=uuid4(); doc=self.request(url,o,body,key)[0]
        self.assertEqual(doc,self.request(url,o,body,key)[0]);self.assertEqual(12600,doc['total']);self.assertEqual(2000,doc['receipt_amount'])
        self.assertEqual(10600,self.request(c+'/customers/'+r['customer']+'/statement',o)[0]['balance'])
        state=self.request(c,o)[0];self.assertEqual(1,len(state['sales_documents']));self.assertEqual(2,len(state['orders']))
        self.assertEqual({r['product']:6,p:0},{x['id']:x['stock'] for x in state['products']})
        status,html=self.print_page(c+'/sales-documents/'+doc['id'],o);self.assertEqual(200,status);self.assertIn('Second product',html);self.assertIn('126.00',html)
        status,html2=self.print_page(c+'/orders/'+doc['lines'][0]['id'],o);self.assertEqual(html,html2)
    def test_quote_group_conversion_and_approval(self):
        c,o=self.approval,self.owner_b
        r,p,body=self.make_lines(c,o,self.rep_id);url=c+'/sales-documents/quotations'
        self.request(url,self.rep,body,uuid4(),expected=403)
        doc=self.request(url,o,body,uuid4())[0]
        order=self.request(c+'/quotations/'+doc['lines'][1]['id']+'/convert',self.rep,{},uuid4())[0]
        self.assertEqual(doc['id'],order['source_quote']);self.assertEqual(12600,order['total'])
        self.assertEqual('waiting',order['status'])
        self.request(c+'/orders/'+order['lines'][1]['id']+'/approve',o,{},uuid4())
        state=self.request(c,o)[0];self.assertEqual(['invoiced','invoiced'],[x['status'] for x in state['orders']]);self.assertEqual(12600,self.request(c+'/customers/'+r['customer']+'/statement',o)[0]['balance'])
        self.request(c+'/quotations/'+doc['lines'][0]['id']+'/convert',self.rep,{},uuid4(),expected=409)
    def test_scope_and_pending_receipt(self):
        c,o=self.approval,self.owner_b
        r,p,body=self.make_lines(c,o,self.rep_id);body['receipt_amount']=100
        self.request(c+'/sales-documents/orders',o,body,uuid4(),expected=409)
        del body['receipt_amount'];other=self.request(c+'/customers',o,{'name':'other'})[0]['id'];body['customer']=other
        body['lines'][0]['discount_per_unit']=0
        self.request(c+'/sales-documents/orders',self.rep,body,uuid4(),expected=404)
        doc=self.request(c+'/sales-documents/orders',o,body,uuid4())[0]
        self.assertEqual([],self.request(c,self.rep)[0]['sales_documents'])
        self.assertEqual(404,self.print_page(c+'/sales-documents/'+doc['id'],self.rep)[0])
    def test_delivery_and_line_return(self):
        c,o=self.approval,self.owner_b
        ep='/master'+c+'/workflow'
        draft=self.request(ep+'/draft',self.master,{'expected_version':1,'approval':True,'fulfillment':True})[0]
        self.request(ep+'/publish',self.master,{'draft_id':draft['draft']['id']})
        r,p,body=self.make_lines(c,o,self.rep_id)
        doc=self.request(c+'/sales-documents/orders',o,body,uuid4())[0]
        route=c+'/orders/'+doc['lines'][0]['id']
        for action,actor in [('approve',self.accountant),('ready',o),('ship',o)]:
            self.request(route+'/'+action,actor,{},uuid4())
        self.request(route+'/deliver',self.rep,{'receipt_amount':1000,'recipient':'Test'},uuid4())
        st=self.request(c,o)[0]
        self.assertEqual(['delivered','delivered'],[x['stage'] for x in st['orders']])
        self.assertEqual(1000,st['sales_documents'][0]['receipt_amount'])
        ret=self.request(route+'/returns',self.rep,{'qty':1},uuid4())[0]
        self.assertEqual(4500,ret['amount'])
        self.request(c+'/returns/'+ret['id']+'/approve',self.accountant,{},uuid4())
        self.request(c+'/returns/'+ret['id']+'/receive',self.accountant,{},uuid4())
        self.assertEqual(7100,self.request(c+'/customers/'+r['customer']+'/statement',o)[0]['balance'])
        self.assertEqual(7,next(x['stock'] for x in self.request(c,o)[0]['products'] if x['id']==r['product']))

for name in dir(FlowTests):
    if name.startswith('test_'): setattr(UnifiedSalesTests,name,None)
del FlowTests
