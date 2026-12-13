"""Shared GPS services on isolated PostgreSQL, never a production bypass."""
import re
from contextlib import closing
from madar import core,location,tracking_report,tracking_route,visit_intelligence,master_access
from madar import postgres_storage as pg,postgres_transactions as tx,postgres_write as writer

SITE=re.compile(r'/customers/([a-f0-9-]+)/tracking-sites')
EVIDENCE=re.compile(r'/customers/([a-f0-9-]+)/tracking-evidence')
DETAIL=re.compile(r'/location/sessions/([a-f0-9-]{36})/(route|analysis)')
REVOKE=re.compile(r'/location/devices/([a-f0-9-]{36})/revoke')
SESSION=re.compile(r'/location/sessions/([a-f0-9-]{36})/(events|stop)')

def read_route(route):
    return route=='/location/sessions' or any(p.fullmatch(route or '') for p in (SITE,EVIDENCE,DETAIL))

def read(db,company,user,role,route,query):
    if route=='/location/sessions':return tracking_report.sessions(db,company,role,query,postgres=True)
    if match:=SITE.fullmatch(route):return location.customer_sites(db,company,user,role,match[1],postgres=True)
    if match:=EVIDENCE.fullmatch(route):return visit_intelligence.current_customer_evidence(db,company,user,role,match[1],postgres=True)
    match=DETAIL.fullmatch(route)
    handler=tracking_route.read if match[2]=='route' else visit_intelligence.summary
    return handler(db,company,user,role,match[1],postgres=True)

def write_route(route):
    return route in ('/location/devices','/location/sessions') or any(p.fullmatch(route or '') for p in (REVOKE,SESSION,SITE))

def command(db,company,actor,route,data,credential):
    role=writer._require_member(db,company,actor,'owner','rep')
    if not isinstance(data,dict):raise core.Problem(400,'invalid_tracking_fields')
    master_access.require_command(tx.effective_access(db,company,actor,role),route,data)
    db.execute("SELECT pg_catalog.set_config('madar.tracking_actor',%s,true)",(actor,))
    user={'id':actor}
    if route=='/location/devices':return location.enroll(db,company,user,role,data,postgres=True)
    if route=='/location/sessions':return location.start(db,company,user,role,data,credential,postgres=True)
    if match:=REVOKE.fullmatch(route):return location.revoke(db,company,user,role,match[1],data,postgres=True)
    if match:=SITE.fullmatch(route):return location.save_site(db,company,user,role,match[1],data,postgres=True)
    match=SESSION.fullmatch(route)
    handler=location.ingest if match[2]=='events' else location.stop
    return handler(db,company,user,role,match[1],data,credential,postgres=True)

def write_staged(dsn,schema,company,actor,route,data,credential):
    tx._test_scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema)
        return command(db,company,actor,route,data,credential)
