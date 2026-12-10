import unittest
from contextlib import closing
from datetime import timedelta
from uuid import uuid4
from madar import core,fieldwork
import test_workflows

def seed(f):
    c,o=f.approval,f.owner_b
    current=f.records(c,o,f.rep_id,stock=50)
    old=f.records(c,o,f.rep_id,stock=50)
    never=f.request(c+'/customers',o,{'name':'New prospect customer','rep':f.rep_id})[0]['id']
    rep2=f.member(c,o,'v42-other','rep');other=f.login('v42-other')
    private=f.records(c,o,rep2,stock=50)
    for item,actor in [(current,f.rep),(old,f.rep),(private,other)]:
        order=f.request(c+'/orders',actor,item,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4());item['order']=order['id']
    region=str(uuid4());company=c.rsplit('/',1)[1]
    today=fieldwork.today();last=today-timedelta(days=40)
    with closing(core.connect(f.database)) as db,core.write(db):
        db.execute('INSERT INTO field_territories(company,id,name,rep) VALUES(?,?,?,?)',(company,region,'Tanta',f.rep_id))
        for item in (current,old):
            db.execute('INSERT INTO customer_contacts(company,customer,phone,address,revision) VALUES(?,?,?,?,?)',(company,item['customer'],'','Tanta',1))
        db.execute('UPDATE journal SET posted_at=? WHERE company=? AND ref=?',(str(last)+' 12:00:00',company,old['order']))
    return current,old,never,private,region,other,last

class BI42Tests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.data=seed(self.f)
    def test_regions_and_scope(self):
        f=self.f;current,old,never,private,region,other,last=self.data;c=f.approval;url=c+'/business-intelligence'
        r=f.request(url+'?dimension=territory',f.rep)[0];self.assertEqual([(g['id'],g['net_sales']) for g in r['groups']],[(region,9500)])
        d=f.request(url+'?dimension=territory&group='+region,f.rep)[0];self.assertEqual(d['items'][0]['ref'],current['order'])
        office=f.request(url+'?dimension=territory',f.accountant)[0];self.assertEqual(sum(g['net_sales'] for g in office['groups']),19000)
        self.assertEqual({g['id'] for g in office['groups']},{region,'unassigned'})
        self.assertNotIn('margin',r['groups'][0]['previous']);f.request(f.direct+'/business-intelligence',f.rep,expected=404)
    def test_opportunities_and_previous_groups(self):
        f=self.f;current,old,never,private,region,other,last=self.data;url=f.approval+'/business-intelligence';today=fieldwork.today()
        r=f.request(url,f.rep)[0]['opportunities'];self.assertEqual(r['active_count'],1);self.assertEqual([(x['id'],x['days']) for x in r['dormant']],[(old['customer'],40)]);self.assertEqual([x['id'] for x in r['never']],[never])
        self.assertNotIn(private['customer'],str(r));self.assertEqual(f.request(url,other)[0]['opportunities']['dormant_count'],0)
        first=today-timedelta(days=20)
        r=f.request(url+'?dimension=customer&from='+str(first)+'&to='+str(today),f.rep)[0]
        by={x['id']:x for x in r['groups']};self.assertEqual(by[old['customer']]['net_sales'],0);self.assertEqual(by[old['customer']]['previous']['net_sales'],9500)
        self.assertEqual(by[current['customer']]['net_sales'],9500);self.assertEqual(by[current['customer']]['previous']['net_sales'],0)
        past=f.request(url+'?from='+str(last)+'&to='+str(last),f.rep)[0]['opportunities'];self.assertEqual(past['active_count'],1);self.assertEqual(past['dormant_count'],0)
