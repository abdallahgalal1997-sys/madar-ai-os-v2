"""Local demonstration fixtures only, never use with production data."""
import sys
from pathlib import Path
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_workflows import FlowTests

def seed(f):
    c,o=f.approval,f.owner_b
    rec=f.records(c,o,f.rep_id,stock=60);cid=rec['customer']
    foreign=f.records(f.direct,f.owner_a)['customer']
    f.request(c+'/products/'+rec['product']+'/reference-cost',o,{'unit_cost':1000,'revision':0},uuid4())
    order=f.request(c+'/orders',f.rep,rec,uuid4())[0];f.request(c+'/orders/'+order['id']+'/approve',o,{},uuid4())
    f.request(c+'/customers/'+cid+'/receipts',f.rep,{'amount':3000},uuid4())
    # Isolated throwaway test DB only. Transactions created through real API;
    # journal dates shifted only in the fixture to populate a historical chart.
    from contextlib import closing
    from datetime import timedelta
    from madar import core,fieldwork
    product=f.request(c+'/products',o,{'name':'منتج تجريبي','price':125000,'stock':5000})[0]['id']
    clients=[cid]+[f.request(c+'/customers',o,{'name':name,'rep':f.rep_id,'address':region,'phone':'01000000000'})[0]['id'] for name,region in [('صيدلية الأمل','المحلة الكبرى'),('مركز النور الطبي','طنطا'),('صيدلية الحياة','المنصورة'),('مركز الشفاء','كفر الشيخ'),('صيدلية السلام','الإسكندرية')]]
    day=fieldwork.today();company=c.rsplit('/',1)[1]
    for i,qty in enumerate([8,11,9,14,12,15,13,17,16,19,18,21,20,24,22,27]):
        client=clients[i%len(clients)];d=day-timedelta(days=29-i*2 if i<15 else 0)
        doc=f.request(c+'/orders',f.rep,{'customer':client,'product':product,'qty':qty},uuid4())[0]
        f.request(c+'/orders/'+doc['id']+'/approve',o,{},uuid4())
        with closing(core.connect(f.database)) as db,core.write(db):
            db.execute('UPDATE journal SET posted_at=? WHERE company=? AND ref=?',(str(d)+' 12:00:00',company,doc['id']))
        f.request(c+'/customers/'+client+'/receipts',f.rep,{'amount':qty*70000},uuid4())
        with closing(core.connect(f.database)) as db,core.write(db):
            db.execute('UPDATE journal SET posted_at=? WHERE rowid=(SELECT MAX(rowid) FROM journal WHERE company=? AND kind=?)',(str(d)+' 12:00:00',company,'receipt'))
    old=f.request(c+'/orders',f.rep,{'customer':cid,'product':product,'qty':200},uuid4())[0]
    f.request(c+'/orders/'+old['id']+'/approve',o,{},uuid4())
    with closing(core.connect(f.database)) as db,core.write(db):
        db.execute('UPDATE journal SET posted_at=? WHERE company=? AND ref=?',(str(day-timedelta(days=35))+' 12:00:00',company,old['id']))
    f.request(c+'/field-performance-policy',o,{'week':str(day),'rep':None,'policy':{'sales':7000000,'collections':5000000,'customers':0,'commission_bps':300,'bonus':0}},uuid4())
    from madar import fieldwork
    f.request(c+'/suppliers',o,{'name':'شركة التوريد التجريبية','phone':''},uuid4())
    f.request(c+'/orders',f.rep,rec,uuid4())
    plan_item=f.request(c+'/weekly-plan-items',f.rep,{'customer':cid,'date':fieldwork.today().isoformat()},uuid4())[0]
    plan=c+'/weekly-plans/'+plan_item['plan'];f.request(plan+'/submit',f.rep,{},uuid4());f.request(plan+'/approve',o,{},uuid4())
    return c,o,cid

if __name__=='__main__':
    f=FlowTests();f.setUp()
    try:
        seed(f)
        print(f'Open http://127.0.0.1:{f.server.server_port}/?ui=luxe',flush=True)
        print('Demo accounts: approval@example.test (owner), rep@example.test, accountant@example.test',flush=True)
        print('Password: test-password-only. Temporary synthetic DB; Ctrl+C deletes it.',flush=True)
        import threading
        threading.Event().wait()
    except KeyboardInterrupt: pass
    finally: f.doCleanups()
