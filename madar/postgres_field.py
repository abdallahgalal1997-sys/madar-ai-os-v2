"""Staff field operations on the existing isolated PostgreSQL runtime."""
import re
from contextlib import closing
from madar import core, fieldwork, followups, growth, master_access, notifications, today, performance, reports, business_intelligence
from madar import postgres_storage as pg, postgres_transactions as tx, postgres_write as writer

PLAN=re.compile(r'/weekly-plans/([a-f0-9-]+)/(submit|approve|revise)')
REMOVE=re.compile(r'/weekly-plan-items/([a-f0-9-]+)/remove')
FOLLOWUP=re.compile(r'/followups/([a-f0-9-]+)/(complete|reschedule)')
MISSED=re.compile(r'/missed-visit-followups/([a-f0-9-]+)/complete')
PROSPECT=re.compile(r'/field-prospects/([a-f0-9-]+)/(followup|advance)')
NOTICE=re.compile(r'/notifications/([0-9]{1,18})')
MARK=re.compile(r'/notifications/(all|[0-9]{1,18})/read')
READS=('/fieldwork','/followups','/field-prospects','/notifications','/today','/delivery-overview','/delivery-performance','/delivery-performance/orders','/field-performance','/reports','/business-intelligence')
WRITES=('/weekly-plan-items','/visits','/field-targets','/followups','/field-prospects','/field-performance-policy','/field-territories')

def read_route(route):
    return route in READS or NOTICE.fullmatch(route or '') is not None

def read(db,company,user,role,route,query):
    if route=='/today':
        core.require_role(role,'rep')
        return today.workspace(db,company,user,postgres=True)
    if route=='/delivery-overview': return today.delivery_overview(db,company,role,postgres=True)
    if route=='/delivery-performance': return today.delivery_performance(db,company,role,query,postgres=True)
    if route=='/delivery-performance/orders': return today.delivery_performance_orders(db,company,role,query,postgres=True)
    if route=='/field-performance': return performance.workspace(db,company,user,role,query,postgres=True)
    if route=='/reports': return reports.report(db,company,user,role,query,postgres=True)
    if route=='/business-intelligence': return business_intelligence.workspace(db,company,user,role,query,postgres=True)
    if route=='/fieldwork': return fieldwork.workspace(db,company,user,role,query,postgres=True)
    if route=='/followups': return followups.workspace(db,company,user,role,query,postgres=True)
    if route=='/notifications': return notifications.workspace(db,company,user,role,query,postgres=True)
    notice=NOTICE.fullmatch(route)
    if notice: return notifications.event(db,company,user,role,int(notice[1]),postgres=True)
    return {'prospects':growth.prospects(db,company,user,role,postgres=True)}

def write_route(route):
    return route in WRITES or any(p.fullmatch(route or '') for p in (PLAN,REMOVE,FOLLOWUP,MISSED,PROSPECT,MARK))

def command(db,company,actor,key,route,data,*,scoped):
    role=writer._require_member(db,company,actor,'owner','accountant','rep')
    if not isinstance(data,dict): raise core.Problem(400,'invalid_field_fields')
    master_access.require_command(tx.effective_access(db,company,actor,role),route,data)
    mark=MARK.fullmatch(route)
    if mark:
        if data: raise core.Problem(400,'invalid_inbox_filter')
        db.execute("SELECT pg_catalog.set_config('madar.notification_user',%s,true)",(actor,))
        return notifications.mark(db,company,{'id':actor},role,None if mark[1]=='all' else int(mark[1]),postgres=True)
    user={'id':actor}; flags={'postgres':True,'scoped':scoped}
    plan=PLAN.fullmatch(route); remove=REMOVE.fullmatch(route); manual=FOLLOWUP.fullmatch(route)
    missed=MISSED.fullmatch(route); prospect=PROSPECT.fullmatch(route)
    if route in ('/weekly-plan-items','/visits') or remove or (plan and plan[2]=='submit'):
        core.require_role(role,'rep')
    elif plan: core.require_role(role,'owner','accountant')
    elif route in ('/field-targets','/field-performance-policy','/field-territories'): core.require_role(role,'owner')
    elif route=='/field-prospects' or prospect:
        core.require_role(role,'owner','rep')
        if prospect and prospect[2]=='advance' and data.get('status')=='converted':
            core.require_role(role,'owner')
    def apply():
        if route=='/weekly-plan-items': return fieldwork.add_item(db,company,user,data,**flags)
        if route=='/visits': return fieldwork.record_visit(db,company,user,data,**flags)
        if route=='/field-performance-policy': return performance.configure(db,company,user,role,data,postgres=True)
        if route=='/field-territories': return performance.territory(db,company,user,role,data,postgres=True)
        if route=='/field-targets': return growth.configure(db,company,user,role,data,postgres=True)
        if route=='/followups': return followups.create(db,company,user,role,data,postgres=True)
        if route=='/field-prospects': return growth.create(db,company,user,role,data,postgres=True)
        if plan: return fieldwork.transition(db,company,user,plan[1],plan[2],data,**flags)
        if remove:
            if data: raise core.Problem(400,'invalid_plan_fields')
            return fieldwork.remove_item(db,company,user,remove[1],**flags)
        if manual: return followups.update(db,company,user,role,manual[1],manual[2],data,postgres=True)
        if missed: return followups.complete_missed(db,company,user,role,missed[1],data,postgres=True)
        handler=growth.followup if prospect[2]=='followup' else growth.advance
        return handler(db,company,user,role,prospect[1],data,postgres=True)
    intent={k:v for k,v in data.items() if k!='location'} if route=='/visits' else data
    return core.command(db,company,user,key,route,intent,apply,backend=pg)

def write_staged(dsn,schema,company,actor,key,route,data):
    tx._test_scope(dsn,schema)
    with closing(pg.connect(dsn,schema)) as db,pg.write(db):
        tx._lock_runtime(db,schema)
        return command(db,company,actor,key,route,data,scoped=False)
