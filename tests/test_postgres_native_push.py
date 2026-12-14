"""Real disposable PostgreSQL acceptance; synthetic transport only."""
import os,unittest,base64,tempfile
from contextlib import closing
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch
from time import time
from psycopg import sql
from madar import postgres_native_push as push,fieldwork,postgres_recovery,master_access
import test_postgres_http_staging as fixtures


@unittest.skipUnless(os.environ.get('MADAR_TEST_POSTGRES_DSN') and os.environ.get('MADAR_TEST_POSTGRES_RESTORE_DSN') and os.environ.get('MADAR_ENV')=='test','isolated PostgreSQL required')
class NativePushTests(unittest.TestCase):
    def setUp(self):
        c=fixtures.PostgresHTTPTests('test_company_bound_partial_return_and_cash_refund');self.c=c
        self.addCleanup(c.doCleanups);c.setUp(procurement_staff=True)
        c.stop()
        for version,fn in [(36,c.pg.initialize_opening_balances),(37,c.pg.initialize_commerce_identity),
                           (38,c.pg.initialize_affiliate_finance),(39,c.pg.initialize_affiliate_automation),(40,c.pg.initialize_native_push)]:
            self.assertEqual(version,fn(c.dsn,c.schema))
        self.assertEqual(40,c.pg.initialize_native_push(c.dsn,c.schema))
        c.start();c.configure_sales_writers()
        self.path=c.company_b;self.company=self.path.rsplit('/',1)[-1]
        self.rep=c.login('rep');self.owner=c.login('approval');self.master=c.login('master')
        key=base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('=')
        env=patch.dict(os.environ,{'MADAR_NATIVE_PUSH_KEY':key});env.start();self.addCleanup(env.stop)

    def test_registration_recipient_retry_ack_rotation_revoke_and_restore(self):
        c=self.c;base=self.path+'/mobile/native-push'
        def request(suffix='',data=None,actor=None,status=200):
            return c.request(base+suffix,actor or self.rep,data=data,status=status)[0]
        install=str(uuid4());token='synthetic:'+uuid4().hex
        registration={'installation':install,'token':token}
        with patch.dict(os.environ,{'MADAR_NATIVE_PUSH_KEY':''}):request('/register',registration,status=503)
        device=request('/register',registration)
        self.assertEqual(device,request('/register',registration))
        self.assertNotIn('token',device)
        request('/register',{'installation':str(uuid4()),'token':token},self.owner,status=409)
        foreign=c.login('direct');c.request(base+'/register',foreign,data=registration,status=404)
        other=request('/register',{'installation':str(uuid4()),'token':'synthetic:'+uuid4().hex},self.owner)
        with closing(c.pg.connect(c.dsn,c.schema)) as db,c.pg.read(db):
            encrypted=c.pg.one(db,'SELECT token_cipher FROM native_push_tokens WHERE company=%s AND device=%s',self.company,device['device'])['token_cipher']
            self.assertNotIn(token.encode(),bytes(encrypted))
        # Staff writer must not read device credentials even with its correct tenant scope.
        with self.assertRaises(c.pg.DatabaseError),c.server.postgres_runtime.sales_writer.locked_company(self.company) as db:
            db.execute('SELECT token_cipher FROM native_push_tokens').fetchone()
        def assign(note):
            return c.request(self.path+'/followups',self.owner,data={'customer':c.rep_customer,'date':fieldwork.today().isoformat(),'reason':'general','note':note},key=uuid4())[0]['id']
        task=assign('Synthetic device alert')
        calls=[];now=int(time())
        def retry(tok,payload):
            calls.append((tok,dict(payload)));return {'status':'retry'}
        def accept(tok,payload):
            calls.append((tok,dict(payload)));return {'status':'accepted','id':'synthetic/accepted'}
        def run(send,when=now):return push.collect_due(c.dsn,c.schema,send,clock=lambda:when)
        self.assertEqual(1,run(retry)['retried']);self.assertEqual(1,len(calls))
        self.assertEqual(token,calls[0][0]);self.assertEqual({'company','device','revision','event_id'},set(calls[0][1]))
        self.assertEqual(device['device'],calls[0][1]['device']);event=int(calls[0][1]['event_id'])
        self.assertEqual(0,run(accept)['accepted']);self.assertEqual(1,len(calls))
        self.assertEqual(1,run(accept,now+31)['accepted']);self.assertEqual(2,len(calls))
        self.assertEqual(0,run(accept,now+65)['accepted'])
        status=request();delivery=status['deliveries'][0]
        self.assertEqual(('accepted',2),(delivery['status'],delivery['attempts']))
        self.assertIsNone(delivery['acknowledged_at']);self.assertNotIn('token',str(status))
        ack={'device':device['device'],'revision':device['revision'],'event_id':event}
        request('/ack',ack,self.owner,status=404);self.assertEqual({'status':'acknowledged'},request('/ack',ack))
        self.assertEqual({'status':'acknowledged'},request('/ack',ack))
        assign('Rotation cancels prior work');run(retry,now+90)
        rotated=request('/register',{'installation':install,'token':'synthetic:'+uuid4().hex})
        self.assertEqual(device['device'],rotated['device']);self.assertEqual(2,rotated['revision'])
        request('/ack',ack,status=409)
        self.assertEqual(0,run(accept,now+200)['accepted'])
        assign('After token rotation')
        self.assertEqual(1,run(accept,now+201)['accepted'])
        request('/revoke',{'device':rotated['device']},self.owner,status=404)
        self.assertEqual({'status':'revoked'},request('/revoke',{'device':rotated['device']}))
        assign('After revocation');self.assertEqual(0,run(accept,now+202)['accepted'])
        # Session invalidation must suppress delivery without destroying history.
        replacement=request('/register',{'installation':install,'token':'synthetic:'+uuid4().hex})
        assign('Before logout')
        c.request('/logout',self.rep,data={})
        self.assertEqual(0,run(accept,now+203)['accepted'])
        request(status=401)
        rep=c.login('rep');request('/ack',ack,rep,status=404)
        # Still no token or session data in backup archive; preserve device/delivery history.
        target=os.environ['MADAR_TEST_POSTGRES_RESTORE_DSN'];schema=c.schema
        def cleanup():
            with closing(c.pg.connect(target,schema)) as db,c.pg.write(db):
                db.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
        self.addCleanup(cleanup)
        c.stop()
        with tempfile.TemporaryDirectory() as directory:
            archive=Path(directory)/'native040.dump'
            with closing(c.pg.connect(c.dsn,schema)) as db:
                expected=c.pg.rows(db,'SELECT company,device,revision,event_id,status,attempts FROM native_push_deliveries ORDER BY company,device,revision,event_id')
                postgres_recovery._native(db,'pg_dump','--format=custom','--no-owner','--no-privileges','--schema='+schema,
                    '--exclude-table-data='+schema+'.sessions','--exclude-table-data='+schema+'.tenant_bindings',
                    '--exclude-table-data='+schema+'.native_push_tokens','--file='+str(archive))
            self.assertGreater(postgres_recovery.restore_unbound_staging_snapshot(c.dsn,target,schema,archive),0)
            with closing(c.pg.connect(target,schema)) as db:
                self.assertEqual(expected,c.pg.rows(db,'SELECT company,device,revision,event_id,status,attempts FROM native_push_deliveries ORDER BY company,device,revision,event_id'))
                self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM native_push_tokens')['n'])
                self.assertEqual(0,c.pg.one(db,'SELECT count(*) AS n FROM sessions')['n'])
