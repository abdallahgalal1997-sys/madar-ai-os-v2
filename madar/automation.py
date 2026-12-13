"""Bounded event replay. Only typed, committed audit events and follow-ups.
Configuration and drain require platform master; action uses original actor's current
company membership, customer scope and field permission. Call within a serialized write transaction.
"""
from datetime import timedelta
from madar import core, fieldwork, followups, master_access, procurement_storage as st

EVENTS = {'invoice.posted': 'orders', 'receipt.posted': 'receipts', 'visit.recorded': 'visits'}
LIMIT = 20


def authorize(db, company, user, *, postgres=False):
    core.require_master(user)
    if not st.one(db, 'SELECT id FROM companies WHERE id=?', (company,),postgres=postgres):
        raise core.Problem(404, 'company_not_found')


def state(db, company, user, *, postgres=False):
    authorize(db, company, user,postgres=postgres)
    order='r.created DESC,r.event_id DESC,r.rule DESC' if postgres else 'r.rowid DESC'
    return {'rules': st.rows(db, 'SELECT * FROM automation_rules WHERE company=? ORDER BY created DESC,id DESC', (company,),postgres=postgres),
            'runs': st.rows(db, '''SELECT r.*,a.action AS event,a.subject FROM automation_runs r
                   JOIN audit a ON a.id=r.event_id AND a.company=r.company
                   WHERE r.company=? ORDER BY '''+order+' LIMIT 100', (company,),postgres=postgres),
            'pending': st.one(db, '''SELECT COUNT(*) AS n FROM automation_rules r JOIN audit a
                 ON a.company=r.company AND a.action=r.event AND a.id>r.cursor
                 WHERE r.company=? AND r.enabled=1''', (company,),postgres=postgres)['n']}


def create(db, company, user, data, *, postgres=False):
    authorize(db, company, user,postgres=postgres)
    if set(data) != {'event','assigned_only','due_days','reason','note'}:
        raise core.Problem(400, 'invalid_automation_rule')
    event, assigned, days, reason = (data[k] for k in ('event','assigned_only','due_days','reason'))
    if not isinstance(event,str) or event not in EVENTS or type(assigned) is not bool or type(days) is not int or not 0<=days<=30 or not isinstance(reason,str) or reason not in followups.REASONS:
        raise core.Problem(400, 'invalid_automation_rule')
    note = core.field(data,'note',200)
    if st.one(db,'SELECT id FROM automation_rules WHERE company=? AND event=? AND enabled=1',(company,event),postgres=postgres):
        raise core.Problem(409,'automation_rule_exists')
    cursor = st.one(db,'SELECT COALESCE(MAX(id),0) AS n FROM audit WHERE company=?',(company,),postgres=postgres)['n']
    rule = core.identifier()
    st.execute(db,'INSERT INTO automation_rules(company,id,event,assigned_only,due_days,reason,note,cursor,actor) VALUES (?,?,?,?,?,?,?,?,?)',
               (company,rule,event,int(assigned),days,reason,note,cursor,user['id']),postgres=postgres)
    st.audit(db,company,user,'automation.rule_created',rule,postgres=postgres)
    return {'id':rule}


def disable(db, company, user, rule, data, *, postgres=False):
    authorize(db, company, user,postgres=postgres)
    if data != {'confirm':True} or data.get('confirm') is not True:
        raise core.Problem(400,'invalid_automation_rule')
    row = st.one(db,'SELECT enabled FROM automation_rules WHERE company=? AND id=?',(company,rule),postgres=postgres)
    if not row: raise core.Problem(404,'automation_rule_not_found')
    if row['enabled']:
        st.execute(db,'UPDATE automation_rules SET enabled=0 WHERE company=? AND id=?',(company,rule),postgres=postgres)
        st.audit(db,company,user,'automation.rule_disabled',rule,postgres=postgres)
    return {'id':rule,'enabled':False}


def run(db, company, user, data, *, postgres=False):
    authorize(db, company, user,postgres=postgres)
    if data != {'confirm':True} or data.get('confirm') is not True:
        raise core.Problem(400,'invalid_automation_rule')
    events = st.rows(db, '''SELECT r.*,a.id AS event_id,a.subject,a.actor AS event_actor FROM automation_rules r
                 JOIN audit a ON a.company=r.company AND a.action=r.event AND a.id>r.cursor
                 WHERE r.company=? AND r.enabled=1 ORDER BY a.id LIMIT ?''', (company,LIMIT),postgres=postgres)
    counts = {'created':0,'skipped':0}
    for e in events:
        followup = None
        try:
            # Table identifier is selected only from a closed constant map.
            target = st.one(db,'SELECT customer FROM '+EVENTS[e['event']]+' WHERE company=? AND id=?',(company,e['subject']),postgres=postgres)
            actor = st.one(db,'SELECT id,email,master FROM users WHERE id=?',(e['event_actor'],),postgres=postgres)
            if not target or not actor: raise core.Problem(404,'automation_source_missing')
            if postgres:
                from madar import postgres_write, postgres_transactions
                role=postgres_write._require_member(db,company,actor['id'],'owner','accountant','rep')
                master_access.require_command(postgres_transactions.effective_access(db,company,actor['id'],role),'/followups',{})
            else:
                role = core.role_for(db,company,actor)
                master_access.guard(db,company,actor,role,'/followups',write=True)
            customer = core.permitted_customer(db,company,actor,role,target['customer'],postgres=postgres)
            if e['assigned_only'] and not customer['rep']: raise core.Problem(409,'automation_unassigned_customer')
            # Use the same validated domain operation, not direct business-table writes.
            date = (fieldwork.today()+timedelta(days=e['due_days'])).isoformat()
            followup = followups.create(db,company,actor,role,{'customer':customer['id'],'date':date,'reason':e['reason'],'note':e['note']},postgres=postgres)['id']
            result,detail = 'created','followup_created'
        except core.Problem as ex:
            if ex.status not in (403,404,409): raise
            result,detail = 'skipped',ex.code
        st.execute(db,'INSERT INTO automation_runs(company,rule,event_id,result,detail,followup) VALUES (?,?,?,?,?,?)',
                   (company,e['id'],e['event_id'],result,detail,followup),postgres=postgres)
        st.execute(db,'UPDATE automation_rules SET cursor=? WHERE company=? AND id=?',(e['event_id'],company,e['id']),postgres=postgres)
        counts[result]+=1
    if events: st.audit(db,company,user,'automation.drained',company,counts,postgres=postgres)
    return {**counts,'processed':len(events)}
