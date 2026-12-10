"""Bounded SQLite event replay. Only typed, committed audit events and follow-ups.
Configuration and drain require platform master; action uses original actor's current
company membership, customer scope and field permission. Call within storage.write.
"""
from datetime import timedelta
from madar import core, fieldwork, followups, master_access

EVENTS = {'invoice.posted': 'orders', 'receipt.posted': 'receipts', 'visit.recorded': 'visits'}
LIMIT = 20


def authorize(db, company, user):
    core.require_master(user)
    if not core.one(db, 'SELECT id FROM companies WHERE id=?', company):
        raise core.Problem(404, 'company_not_found')


def state(db, company, user):
    authorize(db, company, user)
    return {'rules': core.rows(db, 'SELECT * FROM automation_rules WHERE company=? ORDER BY created DESC,id DESC', company),
            'runs': core.rows(db, '''SELECT r.*,a.action AS event,a.subject FROM automation_runs r
                   JOIN audit a ON a.id=r.event_id AND a.company=r.company
                   WHERE r.company=? ORDER BY r.rowid DESC LIMIT 100''', company),
            'pending': core.one(db, '''SELECT COUNT(*) AS n FROM automation_rules r JOIN audit a
                 ON a.company=r.company AND a.action=r.event AND a.id>r.cursor
                 WHERE r.company=? AND r.enabled=1''', company)['n']}


def create(db, company, user, data):
    authorize(db, company, user)
    if set(data) != {'event','assigned_only','due_days','reason','note'}:
        raise core.Problem(400, 'invalid_automation_rule')
    event, assigned, days, reason = (data[k] for k in ('event','assigned_only','due_days','reason'))
    if not isinstance(event,str) or event not in EVENTS or type(assigned) is not bool or type(days) is not int or not 0<=days<=30 or not isinstance(reason,str) or reason not in followups.REASONS:
        raise core.Problem(400, 'invalid_automation_rule')
    note = core.field(data,'note',200)
    if core.one(db,'SELECT id FROM automation_rules WHERE company=? AND event=? AND enabled=1',company,event):
        raise core.Problem(409,'automation_rule_exists')
    cursor = core.one(db,'SELECT COALESCE(MAX(id),0) AS n FROM audit WHERE company=?',company)['n']
    rule = core.identifier()
    db.execute('INSERT INTO automation_rules(company,id,event,assigned_only,due_days,reason,note,cursor,actor) VALUES (?,?,?,?,?,?,?,?,?)',
               (company,rule,event,assigned,days,reason,note,cursor,user['id']))
    core.audit(db,company,user['id'],'automation.rule_created',rule)
    return {'id':rule}


def disable(db, company, user, rule, data):
    authorize(db, company, user)
    if data != {'confirm':True} or data.get('confirm') is not True:
        raise core.Problem(400,'invalid_automation_rule')
    row = core.one(db,'SELECT enabled FROM automation_rules WHERE company=? AND id=?',company,rule)
    if not row: raise core.Problem(404,'automation_rule_not_found')
    if row['enabled']:
        db.execute('UPDATE automation_rules SET enabled=0 WHERE company=? AND id=?',(company,rule))
        core.audit(db,company,user['id'],'automation.rule_disabled',rule)
    return {'id':rule,'enabled':False}


def run(db, company, user, data):
    authorize(db, company, user)
    if data != {'confirm':True} or data.get('confirm') is not True:
        raise core.Problem(400,'invalid_automation_rule')
    events = core.rows(db, '''SELECT r.*,a.id AS event_id,a.subject,a.actor AS event_actor FROM automation_rules r
                 JOIN audit a ON a.company=r.company AND a.action=r.event AND a.id>r.cursor
                 WHERE r.company=? AND r.enabled=1 ORDER BY a.id LIMIT ?''', company,LIMIT)
    counts = {'created':0,'skipped':0}
    for e in events:
        followup = None
        try:
            # Table identifier is selected only from a closed constant map.
            target = core.one(db,'SELECT customer FROM '+EVENTS[e['event']]+' WHERE company=? AND id=?',company,e['subject'])
            actor = core.one(db,'SELECT id,email,master FROM users WHERE id=?',e['event_actor'])
            if not target or not actor: raise core.Problem(404,'automation_source_missing')
            role = core.role_for(db,company,actor)
            master_access.guard(db,company,actor,role,'/followups',write=True)
            customer = core.permitted_customer(db,company,actor,role,target['customer'])
            if e['assigned_only'] and not customer['rep']: raise core.Problem(409,'automation_unassigned_customer')
            # Use the same validated domain operation, not direct business-table writes.
            date = (fieldwork.today()+timedelta(days=e['due_days'])).isoformat()
            followup = followups.create(db,company,actor,role,{'customer':customer['id'],'date':date,'reason':e['reason'],'note':e['note']})['id']
            result,detail = 'created','followup_created'
        except core.Problem as ex:
            if ex.status not in (403,404,409): raise
            result,detail = 'skipped',ex.code
        db.execute('INSERT INTO automation_runs(company,rule,event_id,result,detail,followup) VALUES (?,?,?,?,?,?)',
                   (company,e['id'],e['event_id'],result,detail,followup))
        db.execute('UPDATE automation_rules SET cursor=? WHERE company=? AND id=?',(e['event_id'],company,e['id']))
        counts[result]+=1
    if events: core.audit(db,company,user['id'],'automation.drained',company,counts)
    return {**counts,'processed':len(events)}
