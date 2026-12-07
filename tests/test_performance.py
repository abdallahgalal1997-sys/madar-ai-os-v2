import unittest
from datetime import timedelta
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from madar import core, fieldwork, performance, storage
import test_workflows

class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.f=test_workflows.FlowTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.c=self.f.approval;self.o=self.f.owner_b;self.r=self.f.rep_id;self.rep=self.f.rep
        self.week=fieldwork.week_start(fieldwork.today())
        self.policy={'sales':9000,'collections':5000,'customers':1,'commission_bps':300,'bonus':1000}
    def configure(self,policy,rep=None,week=None,cookie=None,expected=200):
        return self.f.request(self.c+'/field-performance-policy',cookie or self.o,{'week':str(week or self.week),'rep':rep,'policy':policy},uuid4(),expected)[0]
    def get(self,cookie=None,week=None,company=None):
        return self.f.request((company or self.c)+'/field-performance?week='+str(week or self.week),cookie or self.o)[0]
    def test_policy_history_and_permissions(self):
        self.configure(self.policy);self.configure({**self.policy,'sales':20000},self.r)
        self.assertEqual(self.get(self.rep)['reps'][0]['targets']['sales'],20000)
        self.configure(None,self.r,self.week+timedelta(days=7))
        self.assertEqual(self.get(self.rep,self.week+timedelta(days=7))['reps'][0]['targets']['sales'],9000)
        self.assertEqual(self.get(self.rep)['reps'][0]['targets']['sales'],20000)
        self.assertEqual(self.get(self.rep,self.week-timedelta(days=7))['reps'][0]['targets']['sales'],0)
        self.configure(self.policy,week=self.week-timedelta(days=7),expected=400)
        self.configure(self.policy,cookie=self.rep,expected=403)
        self.configure(self.policy,cookie=self.f.accountant,expected=403)
        self.configure({**self.policy,'commission_bps':10001},expected=400)
        self.configure({**self.policy,'sales':True},expected=400)
        other=self.f.member(self.f.direct,self.f.owner_a,'other','rep');self.configure(self.policy,other,expected=400)
        self.assertEqual(self.get(self.f.owner_a,company=self.f.direct)['default_policy']['sales'],0)
    def test_actuals_and_incentive(self):
        f=self.f; rec=f.records(self.c,self.o,self.r,stock=20)
        self.configure(self.policy)
        f.request(self.c+'/field-targets',self.o,{'week':str(self.week),'rep':self.r,'target':1},uuid4())
        order=f.request(self.c+'/orders',self.rep,rec,uuid4())[0]
        self.assertEqual(self.get(self.rep)['reps'][0]['actual']['sales'],0)
        f.request(self.c+'/orders/'+order['id']+'/approve',self.o,{},uuid4())
        f.request(self.c+'/customers/'+rec['customer']+'/receipts',self.rep,{'amount':5000},uuid4())
        f.request(self.c+'/customers/'+rec['customer']+'/receipts',f.accountant,{'amount':700},uuid4())
        f.request(self.c+'/visits',self.rep,{'customer':rec['customer'],'notes':'visit'},uuid4())
        p=f.request(self.c+'/field-prospects',self.rep,{'name':'new','region':'west','phone':'','note':''},uuid4())[0]['id']
        for stage in ('contacted','qualified','converted'):
            f.request(self.c+'/field-prospects/'+p+'/advance',self.o,{'status':stage},uuid4())
        r=self.get(self.rep)['reps'][0]
        self.assertEqual(r['actual'],{'sales':9500,'collections':5000,'visits':1,'customers':1})
        self.assertEqual((r['commission'],r['bonus'],r['total']),(150,1000,1150))
        ret=f.request(self.c+'/orders/'+order['id']+'/returns',self.o,{'qty':1},uuid4())[0]['id']
        f.request(self.c+'/returns/'+ret+'/approve',self.o,{},uuid4())
        f.request(self.c+'/returns/'+ret+'/receive',self.o,{},uuid4())
        r=self.get(self.rep)['reps'][0]
        self.assertEqual(r['actual']['sales'],4750);self.assertEqual(r['total'],150)
    def test_territory_scope_and_assignment(self):
        f=self.f;url=self.c+'/field-territories';r2=f.member(self.c,self.o,'second','rep'); second=f.login('second')
        first=f.request(url,self.o,{'name':'المحلة','rep':self.r},uuid4())[0]
        f.request(url,self.rep,{'name':'طنطا','rep':self.r},uuid4(),403)
        f.request(self.c+'/field-prospects',self.rep,{'name':'new','region':'المحلة','phone':'','note':''},uuid4())
        self.assertEqual(self.get(self.rep)['territories'][0]['prospects'],1)
        self.assertEqual(self.get(second)['territories'],[])
        self.assertEqual(len(self.get(second)['reps']),1)
        updated=f.request(url,self.o,{'name':'المحلة','rep':r2},uuid4())[0]
        self.assertEqual(first['id'],updated['id']);self.assertEqual(self.get(self.rep)['territories'],[])
        self.assertEqual(self.get(second)['territories'][0]['prospects'],0)
        self.assertEqual(self.get(f.owner_a,company=f.direct)['territories'],[])
    def test_rounding_and_no_enabled_targets(self):
        p={**performance.ZERO,'commission_bps':333,'bonus':100}
        r=performance.calculate({'sales':0,'collections':15,'customers':0,'visits':0},p,0)
        self.assertEqual((r['commission'],r['bonus']),(0,0))
        self.assertEqual(performance.calculate({'sales':0,'collections':16,'customers':0,'visits':1},p,1)['total'],101)
    def test_upgrade_preserves_data(self):
        path=Path(self.f.temp.name)/'old.sqlite3'
        storage.migrate(path,tuple(Path(core.__file__).with_name(n) for n in core.MIGRATIONS[:51]))
        with closing(core.connect(path)) as db,core.write(db):
            db.execute("INSERT INTO companies VALUES ('old','old')")
            db.execute("INSERT INTO field_target_defaults VALUES ('old','2026-01-03',70)")
        core.initialize(path)
        with closing(core.connect(path)) as db:
            self.assertEqual(storage.schema_version(db),len(core.MIGRATIONS))
            self.assertEqual(db.execute('SELECT target FROM field_target_defaults').fetchone()[0],70)
            storage.verify_integrity(db)
