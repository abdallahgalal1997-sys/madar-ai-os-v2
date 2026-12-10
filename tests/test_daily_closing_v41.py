from uuid import uuid4
from datetime import timedelta
from madar import fieldwork
from test_workflows import FlowTests

def seed(f):
    c,o=f.approval,f.owner_b
    item=f.records(c,o,f.rep_id,stock=30)
    second=f.member(c,o,'other-rep','rep');other=f.login('other-rep')
    other_customer=f.request(c+'/customers',o,{'name':'other private customer','rep':second})[0]['id']
    f.request(c+'/customers/'+other_customer+'/receipts',other,{'amount':9000},uuid4())
    f.request(c+'/customers/'+item['customer']+'/receipts',f.rep,{'amount':20000},uuid4())
    category=f.request(c+'/expense-categories',o,{'name':'تنقلات'},uuid4())[0]['id']
    f.request(c+'/expenses',f.rep,{'category':category,'amount':1000,'note':'وقود'},uuid4())
    f.request(c+'/stock-transfer-settings',o,{'approval':False},uuid4())
    t=f.request(c+'/stock-transfers',f.accountant,{'rep':f.rep_id,'product':item['product'],'qty':12,'direction':'issue'},uuid4())[0]
    f.request(c+'/stock-transfers/'+t['id']+'/receive',f.rep,{'qty':10},uuid4())
    count=c+'/stock-custody/'+f.rep_id+'/products/'+item['product']+'/counts'
    p=f.request(count,f.rep)[0]['position']
    count_id=f.request(count,f.rep,{'expected':p['expected'],'movement_revision':p['movement_revision'],'counted':9,'note':'جرد'},uuid4())[0]['id']
    hand=f.request(c+'/handovers',f.rep,{'amount':5000},uuid4())[0]['id']
    return item,second,other,count,count_id,hand

def check(f):
    item,second,other,count,cid,hand=seed(f)
    c,o=f.approval,f.owner_b;url=c+'/daily-closing'
    r=f.request(url,f.rep)[0]
    assert r['metrics']['receipt']['amount']==20000 and r['balances'][0]['custody']==20000 and r['balances'][0]['pending']==6000
    assert [(s['stock'],s['transit']) for s in r['stock']]==[(10,2)] and r['counts'][0]['difference']==-1
    x=f.request(url,other)[0];assert x['metrics']['receipt']['amount']==9000 and not x['counts'] and not x['stock'] and not x['handovers']
    assert f.request(url,o)[0]['metrics']['receipt']['amount']==29000
    assert f.request(url+'?rep='+f.rep_id,f.accountant)[0]['metrics']['receipt']['amount']==20000
    f.request(url+'?rep='+second,f.rep,expected=404);f.request(f.direct+'/daily-closing',f.rep,expected=404)
    f.request(url+'?date=bad',o,expected=400)
    old=f.request(url+'?date='+str(fieldwork.today()-timedelta(days=1)),f.rep)[0]
    assert old['metrics']['receipt']['amount']==0 and old['balances'][0]['custody']==20000 and old['handovers'][0]['id']==hand
    f.request(c+'/handovers/'+hand+'/approve',f.rep,{},uuid4(),expected=403)
    f.request(c+'/handovers/'+hand+'/approve',f.accountant,{},uuid4())
    f.request(count+'/'+cid+'/adjust',f.accountant,{'reason':'مراجعة'},uuid4(),expected=403)
    f.request(count+'/'+cid+'/adjust',o,{'reason':'مراجعة'},uuid4())
    r=f.request(url,f.rep)[0];assert r['balances'][0]['custody']==15000 and r['balances'][0]['pending']==1000 and not r['counts'] and r['stock'][0]['stock']==9 and r['metrics']['handover']['amount']==5000
    print('PASS day scope, current custody, cross-tenant/rep denial, handover and stock adjustment',flush=True)

if __name__=='__main__':
    f=FlowTests();f.setUp()
    try:check(f)
    finally:f.doCleanups()
