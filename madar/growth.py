"""Tenant-scoped weekly target history and prospect pipeline (SQLite)."""
from madar import core, reports, customer_profiles

DEFAULT_TARGET = 40

def targets(db, company, rep, week):
    default = core.one(db, 'SELECT target FROM field_target_defaults WHERE company=? AND week<=? ORDER BY week DESC LIMIT 1', company,week)
    default = default['target'] if default else DEFAULT_TARGET
    rows = db.execute("""SELECT m.user_id AS id,u.email,(SELECT t.target FROM field_target_overrides t
      WHERE t.company=m.company AND t.rep=m.user_id AND t.week<=? ORDER BY t.week DESC LIMIT 1) AS override
      FROM members m JOIN users u ON u.id=m.user_id WHERE m.company=? AND m.role='rep' AND (? IS NULL OR m.user_id=?) ORDER BY u.email""",(week,company,rep,rep))
    return default, [{**dict(r),'target':default if r['override'] is None else r['override']} for r in rows]


def configure(db, company, user, role, data):
    from madar.fieldwork import week_start, today
    core.require_role(role,'owner')
    if set(data) != {'week','rep','target'}: raise core.Problem(400,'invalid_target_fields')
    try: week = week_start(reports.date_option(core.field(data,'week')))
    except (ValueError, OverflowError): raise core.Problem(400,'invalid_field_date') from None
    if week < week_start(today()): raise core.Problem(400,'past_target_week')
    rep,target = data['rep'],data['target']
    if rep is not None and (not isinstance(rep,str) or not core.one(db,"SELECT 1 FROM members WHERE company=? AND user_id=? AND role='rep'",company,rep)):
        raise core.Problem(400,'invalid_rep')
    if not (target is None and rep is not None) and (type(target) is not int or not 0<=target<=10000): raise core.Problem(400,'invalid_target')
    week=week.isoformat()
    if rep is None:
        db.execute('INSERT INTO field_target_defaults VALUES (?,?,?) ON CONFLICT(company,week) DO UPDATE SET target=excluded.target',(company,week,target))
    else:
        db.execute('INSERT INTO field_target_overrides VALUES (?,?,?,?) ON CONFLICT(company,rep,week) DO UPDATE SET target=excluded.target',(company,rep,week,target))
    core.audit(db,company,user['id'],'field.target_configured',rep or company,{'week':week,'rep':rep,'target':target})
    return {'week':week,'rep':rep,'target':target}


def prospects(db,company,user,role):
    rep=user['id'] if role=='rep' else None
    return [dict(r) for r in db.execute('''SELECT p.*,u.email FROM field_prospects p JOIN users u ON u.id=p.rep
        WHERE p.company=? AND (? IS NULL OR p.rep=?) ORDER BY p.updated DESC,p.id''',(company,rep,rep))]


def optional(data,key,maxlen):
    value=data.get(key,'')
    if not isinstance(value,str) or len(value.strip())>maxlen: raise core.Problem(400,'invalid_'+key)
    return value.strip()


def create(db,company,user,role,data):
    core.require_role(role,'owner','rep')
    if set(data)-{'name','region','phone','note','rep'}: raise core.Problem(400,'invalid_prospect_fields')
    rep=user['id'] if role=='rep' else data.get('rep')
    if role=='rep' and data.get('rep',rep)!=rep: raise core.Problem(403,'forbidden')
    if not isinstance(rep,str) or not core.one(db,"SELECT 1 FROM members WHERE company=? AND user_id=? AND role='rep'",company,rep): raise core.Problem(400,'invalid_rep')
    name=core.field(data,'name'); region=core.field(data,'region'); phone=customer_profiles.normalize_phone(data.get('phone','')); note=optional(data,'note',250)
    pid=core.identifier()
    db.execute("INSERT INTO field_prospects(company,id,rep,name,region,phone,note,status) VALUES (?,?,?,?,?,?,?,'new')",(company,pid,rep,name,region,phone,note))
    core.audit(db,company,user['id'],'prospect.created',pid)
    return {'id':pid}


def advance(db,company,user,role,pid,data):
    core.require_role(role,'owner','rep')
    if set(data)!={'status'} or not isinstance(data['status'],str) or data['status'] not in ('contacted','qualified','lost','converted'): raise core.Problem(400,'invalid_prospect_fields')
    p=core.one(db,'SELECT * FROM field_prospects WHERE company=? AND id=?',company,pid)
    if p is None or (role=='rep' and p['rep']!=user['id']): raise core.Problem(404,'prospect_not_found')
    status=data['status']; old=p['status']
    if status not in {'new':('contacted','lost'),'contacted':('qualified','lost'),'qualified':('converted','lost'),'lost':(),'converted':()}[old]: raise core.Problem(409,'invalid_prospect_stage')
    customer=None
    if status=='converted':
        core.require_role(role,'owner')
        # No automatic merge of customer identities. Reject exact name or phone matches for owner review.
        if core.one(db,'''SELECT c.id FROM customers c LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id
             WHERE c.company=? AND (lower(trim(c.name))=lower(trim(?)) OR (?<>'' AND d.phone=?))''',company,p['name'],p['phone'],p['phone']): raise core.Problem(409,'prospect_duplicate_customer')
        customer=core.add_customer(db,company,user,{'name':p['name'],'rep':p['rep'],'phone':p['phone'],'address':p['region']})['id']
    db.execute('UPDATE field_prospects SET status=?,customer=?,updated=CURRENT_TIMESTAMP WHERE company=? AND id=?',(status,customer,company,pid))
    core.audit(db,company,user['id'],'prospect.'+status,pid)
    return {'id':pid,'status':status,'customer':customer}
