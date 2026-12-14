"""Native 041 ingress, shared checkout and finance acceptance."""
import json,os,unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from psycopg import sql
from psycopg.conninfo import make_conninfo
from madar import blanca_gateway,core,postgres_online_commerce as commerce,postgres_public_commerce as public
from madar import postgres_public_identity as identity,postgres_public_mutations as mutation,postgres_tenant
from test_postgres_public_commerce import ScopedCommerceTests
from test_postgres_affiliate_finance import AffiliateAutomationTests


def scoped_start(self):
    c=self.c
    if not hasattr(self,'scoped_configs'):
        self.scoped_configs={}
        for name,binder in (('public',public.bind),('identity',identity.bind),('mutation',mutation.bind)):
            credentials=c.provision_company_writer(binder,self.company)
            setattr(self,name+'_credentials',credentials)
            config=c.database.parent/('scoped-'+name+'.json')
            config.touch(mode=0o600);config.write_text(json.dumps({self.company:credentials}))
            self.scoped_configs[name]=config
    gateway=blanca_gateway.BlancaGateway(c.dsn,c.schema,self.company,self.service,{},
        public_read_config=self.scoped_configs['public'],public_identity_config=self.scoped_configs['identity'],
        public_mutation_config=self.scoped_configs['mutation'])
    c.start(sales_write_config=self.config,blanca_pilot=gateway)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL required')
class ScopedMutationTests(ScopedCommerceTests):
    finance_schema=True;automation_schema=True;mutation_schema=True
    start=scoped_start

    def buyer(self,owner,email,phone,kind='customer'):
        reg=self.registration(email,phone,kind)
        self.req('/register',reg)
        row=next(r for r in self.req('/management/identity',cookie=owner)[0]['identities'] if r['email']==email)
        row=self.req('/management/identity/'+row['user_id']+'/review',{'action':'approve_new','expected_revision':1,'confirm':True},cookie=owner)[0]
        # Review response shape is not the identity listing; load canonical association.
        row=next(r for r in self.req('/management/identity',cookie=owner)[0]['identities'] if r['email']==email)
        return self.login(email),row

    def publish(self,owner):
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        self.req('/management/products/'+self.product,{'published':True,'online_price':900,'collection':'TEST','description':'Synthetic','image_url':'','expected_revision':0},cookie=owner,key=uuid4())

    def test_scoped_last_stock_replay_price_and_role_denial(self):
        c=self.c;owner=self.login('approval@example.test');self.publish(owner)
        with self.assertRaises(ValueError):
            blanca_gateway.BlancaGateway(c.dsn,c.schema,self.company,self.service,{})
        first,a=self.buyer(owner,'one@example.test','01011112222')
        second,b=self.buyer(owner,'two@example.test','01011113333')
        payload={'lines':[{'product':self.product,'qty':8,'expected_unit_price':900}]}
        stale={'lines':[{'product':self.product,'qty':1,'expected_unit_price':901}]}
        stale_result=self.req('/checkout',stale,cookie=first,key=uuid4(),status=409)[0]
        self.assertEqual('sales_price_changed',stale_result['error'])
        key_a,key_b=uuid4(),uuid4()
        def buy(cookie,key):
            try:return self.req('/checkout',payload,cookie=cookie,key=key)[0]
            except AssertionError as e:
                if '409' not in str(e) or 'stock_short' not in str(e):raise
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1=pool.submit(buy,first,key_a);f2=pool.submit(buy,second,key_b)
            results=[f1.result(),f2.result()]
        self.assertEqual(1,sum(x is not None for x in results))
        winner=0 if results[0] else 1;cookie=(first,second)[winner];key=(key_a,key_b)[winner]
        self.assertEqual(results[winner],self.req('/checkout',payload,cookie=cookie,key=key)[0])
        self.req('/checkout',payload,cookie=(second,first)[winner],key=key,status=409)
        self.assertEqual(0,self.req('/catalog')[0]['products'][0]['available'])
        c.stop();self.start()
        self.assertEqual(results[winner],self.req('/checkout',payload,cookie=cookie,key=key)[0])
        dsn=make_conninfo(c.dsn,**self.mutation_credentials)
        for query in ('SELECT * FROM users','SELECT * FROM sessions','SELECT * FROM public_mutation_intents',
                      'SELECT * FROM commands','SELECT * FROM orders','UPDATE products SET reserved=0','DELETE FROM journal',
                      'UPDATE affiliate_payout_requests SET amount=1'):
            with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company,writable=True):
                with self.assertRaises(c.pg.DatabaseError):db.execute(query)
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company,writable=True):
            db.execute("SELECT set_config('madar.company',%s,true)",(c.company_a.rsplit('/',1)[-1],))
            with self.assertRaises(c.pg.DatabaseError):db.execute('SELECT * FROM public_admit_mutation(%s,%s,%s,%s,%s)',
                (c.company_a.rsplit('/',1)[-1],core.digest(cookie.split('=',1)[1]),str(uuid4()),'checkout','a'*64))
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(1,c.pg.one(db,'SELECT count(*) AS n FROM online_orders WHERE company=%s',self.company)['n'])
            self.assertEqual(1,c.pg.one(db,"SELECT count(*) AS n FROM public_mutation_intents WHERE company=%s AND completed_at IS NOT NULL",self.company)['n'])
            self.assertEqual(8,c.pg.one(db,'SELECT reserved FROM products WHERE company=%s AND id=%s',self.company,self.product)['reserved'])
        # Grant drift fails closed; no trusted fallback.
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('GRANT SELECT ON users TO {}').format(sql.Identifier(self.mutation_credentials['user'])))
        self.req('/checkout',payload,cookie=cookie,key=key,status=503)

    def test_admission_without_execution_and_revocation(self):
        c=self.c;owner=self.login('approval@example.test');self.publish(owner)
        cookie,buyer=self.buyer(owner,'revoked@example.test','01011114444','both')
        token=cookie.split('=',1)[1];key=str(uuid4());payload={'lines':[{'product':self.product,'qty':1,'expected_unit_price':900}]}
        writer=c.server.blanca_pilot.intent_writer
        writer.admit(token,key,'checkout',{'payload':payload,'referral':None})
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM online_orders WHERE company=%s',self.company)['n'])
        def execute(k=key,p=payload):
            return commerce.checkout(c.dsn,c.schema,self.company,self.service,buyer['customer'],k,p,public_actor=buyer['user_id'],admission_token=token)
        for k,p in ((str(uuid4()),payload),(key,{'lines':[{'product':self.product,'qty':2,'expected_unit_price':900}]})):
            with self.assertRaises(core.Problem) as error:execute(k,p)
            self.assertEqual(409,error.exception.status)
        second_token=self.login('revoked@example.test').split('=',1)[1]
        with self.assertRaises(core.Problem) as other_session:
            commerce.checkout(c.dsn,c.schema,self.company,self.service,buyer['customer'],key,payload,
                public_actor=buyer['user_id'],admission_token=second_token)
        self.assertEqual(409,other_session.exception.status)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute("UPDATE public_mutation_intents SET expires_at=clock_timestamp()-interval '1 second' WHERE company=%s AND command_key=%s",(self.company,key))
        with self.assertRaises(core.Problem) as expired:execute()
        self.assertEqual(409,expired.exception.status)
        writer.admit(token,key,'checkout',{'payload':payload,'referral':None})
        self.req('/affiliate/apply',{'name':'Self partner'},cookie=cookie,key=uuid4())
        self.req('/management/partners/'+buyer['user_id'],{'status':'active','rate_bps':2000,'expected_revision':1},cookie=owner,key=uuid4())
        code=self.req('/affiliate',cookie=cookie)[0]['code']
        self.req('/checkout',{**payload,'referral':code},cookie=cookie,key=uuid4(),status=409)
        self.req('/management/identity/'+buyer['user_id']+'/review',{'action':'disable','expected_revision':2,'confirm':True},cookie=owner)
        with self.assertRaises(core.Problem) as revoked:execute()
        self.assertEqual(401,revoked.exception.status)
        self.req('/checkout',payload,cookie=cookie,key=key,status=401)
        self.assertEqual(8,self.req('/catalog')[0]['products'][0]['available'])



    def test_atomic_rollback_after_command_and_successful_replay(self):
        from unittest.mock import patch
        c=self.c;owner=self.login('approval@example.test');self.publish(owner)
        cookie,buyer=self.buyer(owner,'rollback@example.test','01011115555')
        token=cookie.split('=',1)[1];key=str(uuid4())
        payload={'lines':[{'product':self.product,'qty':2,'expected_unit_price':900}]}
        writer=c.server.blanca_pilot.intent_writer
        writer.admit(token,key,'checkout',{'payload':payload,'referral':None})
        def execute(**kw):
            return commerce.checkout(c.dsn,c.schema,self.company,self.service,buyer['customer'],key,payload,
                public_actor=buyer['user_id'],admission_token=token,**kw)
        with self.assertRaises(core.Problem) as denied:
            execute(source='DIRECT_REFERRAL',referral='synthetic')
        self.assertEqual(400,denied.exception.status)
        def counts():
            with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
                return tuple(c.pg.one(db,q,self.company)['n'] for q in (
                    'SELECT count(*) AS n FROM online_orders WHERE company=%s',
                    'SELECT count(*) AS n FROM sales_documents WHERE company=%s',
                    'SELECT count(*) AS n FROM commands WHERE company=%s',
                    'SELECT count(*) AS n FROM audit WHERE company=%s',
                    'SELECT count(*) AS n FROM outbox o JOIN audit a ON a.id=o.id WHERE a.company=%s',
                    'SELECT COALESCE(sum(reserved),0) AS n FROM products WHERE company=%s'))
        before=counts()
        with patch('madar.postgres_public_mutations.complete',side_effect=RuntimeError('synthetic completion failure')):
            with self.assertRaisesRegex(RuntimeError,'synthetic completion failure'):execute()
        self.assertEqual(before,counts())
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            self.assertIsNone(c.pg.one(db,'SELECT completed_at FROM public_mutation_intents WHERE company=%s AND command_key=%s',self.company,key)['completed_at'])
        result=execute()
        self.assertEqual(result,execute())
        after=counts()
        self.assertEqual((1,1,1,2),(after[0]-before[0],after[1]-before[1],after[2]-before[2],after[5]-before[5]))
        self.assertGreater(after[3],before[3]);self.assertGreater(after[4],before[4])


class ScopedMutationFinanceTests(AffiliateAutomationTests):
    mutation_schema=True
    start=scoped_start
