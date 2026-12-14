"""Native PostgreSQL and Chromium acceptance for restricted public projections."""
import json
from contextlib import closing
from uuid import uuid4
from psycopg.conninfo import make_conninfo
from madar import blanca_gateway, core, postgres_public_commerce as public, postgres_public_identity as identity, postgres_tenant
from test_postgres_commerce_identity import CommerceIdentityTests
import unittest,os

@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL required')
class ScopedCommerceTests(CommerceIdentityTests):
    def start(self):
        c=self.c
        if not hasattr(self,'public_config'):
            self.public_credentials=c.provision_company_writer(public.bind,self.company)
            self.public_config=c.database.parent/'public-commerce.json'
            self.public_config.touch(mode=0o600)
            self.public_config.write_text(json.dumps({self.company:self.public_credentials}))
            self.identity_credentials=c.provision_company_writer(identity.bind,self.company)
            self.identity_config=c.database.parent/'public-identity.json'
            self.identity_config.touch(mode=0o600)
            self.identity_config.write_text(json.dumps({self.company:self.identity_credentials}))
        gateway=blanca_gateway.BlancaGateway(c.dsn,c.schema,self.company,self.service,{},public_read_config=self.public_config,public_identity_config=self.identity_config)
        c.start(sales_write_config=self.config,blanca_pilot=gateway)

    def test_public_database_role_cannot_read_private_data_or_other_customer_history(self):
        c=self.c;owner=self.login('approval@example.test')
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        self.req('/management/products/'+self.product,{'published':True,'online_price':900,'collection':'TEST','description':'Synthetic','image_url':'','expected_revision':0},cookie=owner,key=uuid4())
        hidden=c.request(self.path+'/products',self.owner,data={'name':'Unpublished synthetic','price':1234,'stock':4},key=uuid4())[0]['id']
        foreign=c.request(c.company_a+'/products',c.login('direct'),data={'name':'Foreign synthetic','price':4567,'stock':9},key=uuid4())[0]['id']
        other_company=c.company_a.rsplit('/',1)[-1]
        # Publish under the other company's trusted management adapter.
        from madar import postgres_online_commerce as commerce
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            foreign_owner=c.pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='owner'",other_company)['user_id']
        commerce.publish(c.dsn,c.schema,other_company,foreign_owner,foreign,str(uuid4()),{'published':True,'online_price':4567,'collection':'TEST','description':'Synthetic','image_url':'','expected_revision':0})
        cookies=[]
        for email,phone in [('first-scope@example.test','01066661111'),('second-scope@example.test','01066662222')]:
            self.req('/register',self.registration(email,phone,'customer'))
            row=next(i for i in self.req('/management/identity',cookie=owner)[0]['identities'] if i['email']==email)
            self.req('/management/identity/'+row['user_id']+'/review',{'action':'approve_new','expected_revision':1,'confirm':True},cookie=owner)
            cookies.append(self.login(email))
        order=self.req('/checkout',{'lines':[{'product':self.product,'qty':1,'expected_unit_price':900}]},cookie=cookies[0],key=uuid4())[0]
        self.assertEqual([self.product],[p['id'] for p in self.req('/catalog')[0]['products']])
        self.assertEqual([order['id']],[p['id'] for p in self.req('/orders',cookie=cookies[0])[0]['orders']])
        self.assertEqual([],self.req('/orders',cookie=cookies[1])[0]['orders'])
        rows={r['email']:r for r in self.req('/management/identity',cookie=owner)[0]['identities']}
        first,second=rows['first-scope@example.test'],rows['second-scope@example.test']
        # A mismatched identity/customer cannot reach stock reservation even if
        # an internal caller supplies a valid foreign customer ID.
        with self.assertRaises(core.Problem) as denied:
            commerce.checkout(c.dsn,c.schema,self.company,self.service,second['customer'],str(uuid4()),
                              {'lines':[{'product':self.product,'qty':1,'expected_unit_price':900}]},public_actor=first['user_id'])
        self.assertEqual(403,denied.exception.status)
        self.assertEqual(7,self.req('/catalog')[0]['products'][0]['available'])

        dsn=make_conninfo(c.dsn,**self.public_credentials)
        for relation in ('users','sessions','customers','customer_contacts','journal','affiliate_partners','native_push_tokens','orders','online_products'):
            if relation=='native_push_tokens':continue # this fixture uses migration 037
            with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company):
                with self.assertRaises(c.pg.DatabaseError):db.execute('SELECT * FROM '+relation).fetchall()
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company):
            self.assertEqual([],c.pg.rows(db,'SELECT * FROM public_store_orders(%s,%s)',self.company,'0'*64))
            self.assertEqual([],c.pg.rows(db,'SELECT * FROM public_store_orders(%s,%s)',self.company,core.digest(cookies[1].split('=',1)[1])))
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company):
            db.execute("SELECT set_config('madar.company',%s,true)",(other_company,))
            with self.assertRaises(c.pg.DatabaseError):db.execute('SELECT * FROM public_store_catalog(%s)',(other_company,)).fetchall()
        self.req('/logout',{},cookie=cookies[0])
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company):
            self.assertEqual([],c.pg.rows(db,'SELECT * FROM public_store_orders(%s,%s)',self.company,core.digest(cookies[0].split('=',1)[1])))
        # Scoped HTTP must fail closed on privilege drift, not fall back to the trusted DSN.
        from psycopg import sql
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.write(db):
            db.execute(sql.SQL('GRANT SELECT ON users TO {}').format(sql.Identifier(self.public_credentials['user'])))
        self.req('/catalog',status=503)

    def test_identity_writer_has_no_general_write_or_credential_read(self):
        c=self.c;owner=self.login('approval@example.test')
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        dsn=make_conninfo(c.dsn,**self.identity_credentials)
        for query in ("SELECT password FROM users","DELETE FROM sessions","UPDATE commerce_identities SET status='active'",
                      "UPDATE products SET stock=10","SELECT * FROM journal"):
            with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company,writable=True):
                with self.assertRaises(c.pg.DatabaseError):db.execute(query)
        with closing(c.pg.connect(dsn,c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company,writable=True):
            with self.assertRaises(c.pg.DatabaseError):
                db.execute('SELECT * FROM public_identity_throttle(%s,%s,%s)',(c.company_a.rsplit('/',1)[-1],'a'*64,'b'*64))
        existing=self.registration('approval@example.test')
        self.req('/register',existing)
        self.assertEqual([],self.req('/management/identity',cookie=owner)[0]['identities'])
        self.req('/register',self.registration())
        self.assertEqual('pending',self.req('/account',cookie=self.login(self.registration()['email']))[0]['identity_status'])
        # No general identity or authentication privileges on read-only catalog role.
        with closing(c.pg.connect(make_conninfo(c.dsn,**self.public_credentials),c.schema)) as db,postgres_tenant.tenant_transaction(db,c.schema,self.company,writable=True):
            with self.assertRaises(c.pg.DatabaseError):
                db.execute('SELECT * FROM public_identity_throttle(%s,%s,%s)',(self.company,'a'*64,'b'*64))

    def test_reviewed_partner_rechecked_before_replay_and_payout(self):
        from madar import postgres_affiliate as partners
        c=self.c;owner=self.login('approval@example.test')
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        reg=self.registration(kind='partner')
        self.req('/register',reg)
        target=self.req('/management/identity',cookie=owner)[0]['identities'][0]['user_id']
        review='/management/identity/'+target+'/review'
        self.req(review,{'action':'approve_new','expected_revision':1,'confirm':True},cookie=owner)
        cookie=self.login(reg['email']);key=uuid4();data={'name':'Synthetic only'}
        result=self.req('/affiliate/apply',data,cookie=cookie,key=key)[0]
        self.assertEqual('pending',result['status'])
        self.req(review,{'action':'disable','expected_revision':2,'confirm':True},cookie=owner)
        base=(c.dsn,c.schema,self.company,target)
        for op in (lambda:partners.apply(*base,str(key),data,reviewed=True),
                   lambda:partners.request_payout(*base,str(uuid4()),{'amount':1},reviewed=True),
                   lambda:partners.dashboard(*base,reviewed=True)):
            with self.assertRaises(core.Problem) as error:op()
            self.assertEqual(403,error.exception.status)

    def test_scoped_snapshot_restore_keeps_routines_private(self):
        from madar import postgres_recovery
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from psycopg import sql
        c=self.c;owner=self.login('approval@example.test')
        self.req('/management/identity/policy',{'signup_enabled':True,'expected_revision':0},cookie=owner)
        self.req('/register',self.registration())
        self.login(self.registration()['email'])
        target=os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN'];schema=c.schema
        def cleanup():
            with closing(c.pg.connect(target,schema)) as db,c.pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
        self.addCleanup(cleanup)
        c.stop()
        with TemporaryDirectory() as directory:
            archive=Path(directory)/'scoped-public.dump'
            with closing(c.pg.connect(c.dsn,schema)) as db:
                identities=c.pg.rows(db,'SELECT company,user_id,kind,status,customer,revision FROM commerce_identities ORDER BY user_id')
                limits=c.pg.rows(db,'SELECT company,bucket,window_start,attempts FROM commerce_auth_limits ORDER BY company,bucket,window_start')
                extra=['--exclude-table-data='+schema+'.'+t for t in ('native_push_tokens','public_mutation_intents') if c.pg.one(db,'SELECT to_regclass(%s) IS NOT NULL AS present',t)['present']]
                postgres_recovery._native(db,'pg_dump','--format=custom','--no-owner','--no-privileges','--schema='+schema,
                    '--exclude-table-data='+schema+'.sessions','--exclude-table-data='+schema+'.tenant_bindings',*extra,'--file='+str(archive))
            self.assertGreater(postgres_recovery.restore_unbound_staging_snapshot(c.dsn,target,schema,archive),0)
            with closing(c.pg.connect(target,schema)) as db,c.pg.read(db):
                self.assertEqual(identities,c.pg.rows(db,'SELECT company,user_id,kind,status,customer,revision FROM commerce_identities ORDER BY user_id'))
                self.assertEqual(limits,c.pg.rows(db,'SELECT company,bucket,window_start,attempts FROM commerce_auth_limits ORDER BY company,bucket,window_start'))
                for table in ('sessions','tenant_bindings'):
                    self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM '+table)['n'])
                routines=c.pg.rows(db,"""SELECT p.proname,NOT EXISTS(
                    SELECT 1 FROM aclexplode(COALESCE(p.proacl,acldefault('f',p.proowner))) a
                    WHERE a.grantee=0 AND a.privilege_type='EXECUTE') AS private
                    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                    WHERE n.nspname=%s AND p.prosecdef""",schema)
                self.assertTrue((set(public.FUNCTIONS)|set(identity.FUNCTIONS)) <= {r['proname'] for r in routines})
                self.assertTrue(all(r['private'] for r in routines))
