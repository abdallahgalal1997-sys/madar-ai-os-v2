"""C10 contracts and isolated HTTP transport; optional real PostgreSQL flow."""
import os, json, tempfile, threading, unittest
from contextlib import closing
from http.client import HTTPConnection
from unittest.mock import patch
from uuid import uuid4
from pathlib import Path
from madar import blanca_gateway as b, core
from madar.server import make_server
import test_v102_checkpoint07 as previous


class GatewayContracts(unittest.TestCase):
    def test_payload_cannot_select_customer_or_tenant_or_rate(self):
        line={'product':'p','qty':1,'expected_unit_price':750}
        for extra in ({'company':'b'},{'customer':'other'},{'actor':'owner'},{'rate_bps':5000},{'source':'AFFILIATE'}):
            with self.assertRaises(core.Problem): b.checkout_intent({'lines':[line],**extra})
        self.assertEqual(b.checkout_intent({'lines':[line],'referral':'a'*32}),({'lines':[line]},'a'*32))
        with self.assertRaises(core.Problem): b.checkout_intent({'lines':[line],'referral':'invalid'})
    def test_test_scope_and_customer_binding(self):
        with patch.dict(os.environ,{'MADAR_ENV':'development','MADAR_TEST_POSTGRES_DSN':'fixture'}):
            with self.assertRaises(ValueError): b.BlancaGateway('fixture','madar_pilot_c07_test','a','owner',{})
        with patch.dict(os.environ,{'MADAR_ENV':'test','MADAR_TEST_POSTGRES_DSN':'fixture'}):
            with self.assertRaises(ValueError): b.BlancaGateway('wrong','madar_pilot_c07_test','a','owner',{})
            with self.assertRaises(ValueError): b.BlancaGateway('fixture','public','a','owner',{})
            bindings={'user':'c'};g=b.BlancaGateway('fixture','madar_pilot_c07_test','a','owner',bindings);bindings['user']='other'
            self.assertEqual(g._customer('user'),'c')
            with self.assertRaises(core.Problem): g._customer('other')
    def test_server_loopback_gate(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'MADAR_ENV':'test'}):
            for kwargs in ({'bind':'0.0.0.0'},{'public_origin':'https://example.invalid'}):
                with self.assertRaises(ValueError): make_server(Path(tmp)/'db',0,blanca_pilot=object(),**kwargs)
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'MADAR_ENV':'development'}):
            with self.assertRaises(ValueError): make_server(Path(tmp)/'db',0,blanca_pilot=object())


class HttpHarness:
    def start(self,pilot=None):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        with patch.dict(os.environ,{'MADAR_ENV':'test'}): self.server=make_server(Path(tmp.name)/'dev.sqlite3',0,blanca_pilot=pilot)
        thread=threading.Thread(target=self.server.serve_forever,daemon=True);thread.start()
        def stop(): self.server.shutdown();self.server.server_close();thread.join()
        self.addCleanup(stop)
    def req(self,path,data=None,cookie='',origin=None,key=None):
        conn=HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        headers={'Cookie':cookie}
        if data is not None: headers.update({'Content-Type':'application/json','Origin':self.server.origin if origin is None else origin})
        if key: headers['Idempotency-Key']=key
        try:
            conn.request('GET' if data is None else 'POST',path,None if data is None else json.dumps(data),headers)
            r=conn.getresponse();body=r.read();return r.status,dict(r.getheaders()),body
        finally: conn.close()
    def jsonreq(self,path,**kwargs):
        status,headers,body=self.req(b.PREFIX+path,**kwargs);return status,headers,json.loads(body)


class FakeGateway:
    """Transport double only, no claim about SQL."""
    def __init__(self): self.calls=[];self.revoked=False
    def login(self,data): return 'fixture-session'
    def logout(self,token): self.revoked=True
    def dispatch(self,method,path,token,key,data):
        self.calls.append((method,path,token,key,data))
        if path=='/catalog': return {'mode':'TEST_ONLY','products':[],'offers':[]}
        if token!='fixture-session' or self.revoked: raise core.Problem(401,'login_required')
        return {'ok':True}


class GatewayHTTP(HttpHarness,unittest.TestCase):
    def test_default_closed_and_static_pages(self):
        self.start()
        for path in ('/catalog','/account','/management','/affiliate','/orders'):
            status,_,data=self.jsonreq(path);self.assertEqual((status,data['error']),(503,'blanca_not_ready'))
        self.assertEqual(self.jsonreq('/checkout',data={'lines':[]})[0],503)
        for path,kind in (('/blanca','text/html'),('/blanca/affiliate','text/html'),('/blanca/manage','text/html'),('/blanca.js','text/javascript'),('/blanca.css','text/css')):
            status,headers,body=self.req(path);self.assertEqual(status,200);self.assertIn(kind,headers['Content-Type']);self.assertIn("script-src 'self'",headers['Content-Security-Policy']);self.assertTrue(body)
    def test_cookie_origin_and_command_forwarding(self):
        fake=FakeGateway();self.start(fake)
        self.assertEqual(self.jsonreq('/account',cookie='madar=fixture-session')[0],401)
        self.assertEqual(self.jsonreq('/login',data={'email':'x','password':'x'},origin='https://evil.invalid')[0],403)
        self.assertEqual(self.jsonreq('/login',data={},origin='')[0],403)
        status,headers,_=self.jsonreq('/login',data={'email':'x','password':'x'});self.assertEqual(status,200)
        cookie=headers['Set-Cookie'];self.assertIn('HttpOnly',cookie);self.assertIn('SameSite=Strict',cookie);self.assertIn('Path='+b.PREFIX,cookie)
        cookie=cookie.split(';')[0];key=str(uuid4());data={'lines':[]}
        self.assertEqual(self.jsonreq('/checkout',data=data,key=key,cookie=cookie)[0],200)
        self.assertEqual(fake.calls[-1],('POST','/checkout','fixture-session',key,data))
        self.assertEqual(self.jsonreq('/catalog?company=b')[0],400)
        self.assertEqual(self.jsonreq('/logout',data={},cookie=cookie)[0],200)
        self.assertEqual(self.jsonreq('/account',cookie=cookie)[0],401)


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL test DSN required')
class GatewayPostgres(HttpHarness,unittest.TestCase):
    schema_prefix='madar_pilot_c07_';schema_initializer='initialize_affiliate'
    read=previous.AffiliatePostgres.read;publish=previous.AffiliatePostgres.publish;checkout=previous.AffiliatePostgres.checkout
    def setUp(self):
        previous.AffiliatePostgres.setUp(self)
        salt=b'0123456789abcdef';password='test-only-password';stored=salt.hex()+':'+core.password_digest(password,salt)
        with closing(self.pg.connect(self.dsn,self.schema)) as db,self.pg.write(db):
            db.execute("UPDATE users SET password=%s",(stored,))
            db.execute("INSERT INTO users(id,email,password) VALUES ('buyer','buyer@example.invalid',%s),('otherbuyer','otherbuyer@example.invalid',%s)",(stored,stored))
        self.start(b.BlancaGateway(self.dsn,self.schema,'a','owner',{'buyer':'c','otherbuyer':'other'}))
    def session(self,email):
        status,headers,_=self.jsonreq('/login',data={'email':email,'password':'test-only-password'});self.assertEqual(status,200);return headers['Set-Cookie'].split(';')[0]
    def test_store_order_visibility_and_owner_management(self):
        self.assertEqual(self.jsonreq('/catalog')[0],200)
        buyer=self.session('buyer@example.invalid');other=self.session('otherbuyer@example.invalid');owner=self.session('o@example.invalid')
        payload={'lines':[{'product':'p','qty':1,'expected_unit_price':750}]};key=str(uuid4())
        one=self.jsonreq('/checkout',data=payload,cookie=buyer,key=key);self.assertEqual(one[0],200);self.assertEqual(one[2],self.jsonreq('/checkout',data=payload,cookie=buyer,key=key)[2]);self.assertEqual(one[2]['channel'],'ONLINE_STORE')
        self.assertEqual(self.jsonreq('/orders',cookie=other)[2]['orders'],[])
        self.assertEqual(self.jsonreq('/orders',cookie=buyer)[2]['orders'][0]['id'],one[2]['id'])
        self.assertNotEqual(self.jsonreq('/management',cookie=buyer)[0],200)
        self.assertEqual(self.jsonreq('/management',cookie=owner)[2]['orders'][0]['channel'],'ONLINE_STORE')
    def test_affiliate_privacy_and_owner_policy(self):
        partner=self.session('partner@example.invalid');other=self.session('otherpartner@example.invalid');owner=self.session('o@example.invalid')
        self.assertEqual(self.jsonreq('/affiliate',cookie=partner)[2]['status'],'pending')
        self.assertEqual(self.jsonreq('/affiliate',cookie=other)[0],404)
        policy={'status':'active','rate_bps':2000,'expected_revision':1}
        self.assertNotEqual(self.jsonreq('/management/partners/partner',cookie=other,data=policy,key=str(uuid4()))[0],200)
        self.assertEqual(self.jsonreq('/management/partners/partner',cookie=owner,data=policy,key=str(uuid4()))[0],200)
        code=self.jsonreq('/affiliate',cookie=partner)[2]['code'];self.assertEqual(len(code),32)
        buyer=self.session('buyer@example.invalid');payload={'lines':[{'product':'p','qty':1,'expected_unit_price':750}],'referral':code}
        self.assertEqual(self.jsonreq('/checkout',data=payload,cookie=buyer,key=str(uuid4()))[2]['acquisition_source'],'AFFILIATE')
        self.assertEqual(self.jsonreq('/affiliate',cookie=partner)[2]['orders'][0]['commission'],0)
