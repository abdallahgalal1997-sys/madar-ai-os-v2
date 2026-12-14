"""Native PostgreSQL and Chromium acceptance for restricted public projections."""
import json
from contextlib import closing
from uuid import uuid4
from psycopg.conninfo import make_conninfo
from madar import blanca_gateway, core, postgres_public_commerce as public, postgres_tenant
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
        gateway=blanca_gateway.BlancaGateway(c.dsn,c.schema,self.company,self.service,{},public_read_config=self.public_config)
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
