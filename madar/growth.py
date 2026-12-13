"""Tenant-scoped weekly target history and prospect pipeline (SQLite)."""
from madar import core, reports, customer_profiles, procurement_storage as st

DEFAULT_TARGET = 40

def targets(db, company, rep, week, *, postgres=False):
    default=st.one(db,'SELECT target FROM field_target_defaults WHERE company=? AND week<=? ORDER BY week DESC LIMIT 1',(company,week),postgres=postgres)
    default = default['target'] if default else DEFAULT_TARGET
    sql="""SELECT m.user_id AS id,u.email,(SELECT t.target FROM field_target_overrides t
      WHERE t.company=m.company AND t.rep=m.user_id AND t.week<=? ORDER BY t.week DESC LIMIT 1) AS override
      FROM members m JOIN users u ON u.id=m.user_id WHERE m.company=? AND m.role='rep' AND (? IS NULL OR m.user_id=?) ORDER BY u.email"""
    rows=st.rows(db,sql.replace('? IS NULL','CAST(? AS text) IS NULL') if postgres else sql,(week,company,rep,rep),postgres=postgres)
    return default, [{**dict(r),'target':default if r['override'] is None else r['override']} for r in rows]


def configure(db, company, user, role, data, *, postgres=False):
    from madar.fieldwork import week_start, today
    core.require_role(role,'owner')
    if set(data) != {'week','rep','target'}: raise core.Problem(400,'invalid_target_fields')
    try: week = week_start(reports.date_option(core.field(data,'week')))
    except (ValueError, OverflowError): raise core.Problem(400,'invalid_field_date') from None
    if week < week_start(today()): raise core.Problem(400,'past_target_week')
    rep,target = data['rep'],data['target']
    if rep is not None and (not isinstance(rep,str) or not st.one(db,"SELECT 1 FROM members WHERE company=? AND user_id=? AND role='rep'",(company,rep),postgres=postgres)):
        raise core.Problem(400,'invalid_rep')
    if not (target is None and rep is not None) and (type(target) is not int or not 0<=target<=10000): raise core.Problem(400,'invalid_target')
    week=week.isoformat()
    if rep is None:
        st.execute(db,'INSERT INTO field_target_defaults VALUES (?,?,?) ON CONFLICT(company,week) DO UPDATE SET target=excluded.target',(company,week,target),postgres=postgres)
    else:
        st.execute(db,'INSERT INTO field_target_overrides VALUES (?,?,?,?) ON CONFLICT(company,rep,week) DO UPDATE SET target=excluded.target',(company,rep,week,target),postgres=postgres)
    st.audit(db,company,user,'field.target_configured',rep or company,{'week':week,'rep':rep,'target':target},postgres=postgres)
    return {'week':week,'rep':rep,'target':target}


def prospects(db,company,user,role,*,postgres=False):
    import json
    from madar.fieldwork import today
    rep=user['id'] if role=='rep' else None
    query='''SELECT p.*,u.email,s.acquired_at,
      (SELECT COUNT(*) FROM quotations q WHERE q.company=p.company AND q.customer=p.customer) AS quotation_count
      FROM field_prospects p JOIN users u ON u.id=p.rep LEFT JOIN field_prospect_first_sale s ON s.company=p.company AND s.prospect=p.id
      WHERE p.company=? AND (? IS NULL OR p.rep=?) ORDER BY p.updated DESC,p.id'''
    records=st.rows(db,query.replace('? IS NULL','CAST(? AS text) IS NULL') if postgres else query,(company,rep,rep),postgres=postgres)
    by_id={r['id']:r for r in records}
    for r in records:
        r['stage']='acquired' if r['acquired_at'] else (r['phase'] or ('ready' if r['status']=='qualified' else r['status']))
        r['due']=bool(r['next_followup'] and r['next_followup']<=str(today()) and r['status'] not in ('lost','converted'))
        r['history']=[]
    query='''SELECT a.subject,a.action,a.created,u.email,o.payload FROM audit a JOIN field_prospects p ON p.company=a.company AND p.id=a.subject JOIN users u ON u.id=a.actor LEFT JOIN outbox o ON o.id=a.id WHERE a.company=? AND a.action LIKE ? AND (? IS NULL OR p.rep=?) ORDER BY a.id DESC'''
    for a in st.rows(db,query.replace('? IS NULL','CAST(? AS text) IS NULL') if postgres else query,(company,'prospect.%',rep,rep),postgres=postgres):
        h=by_id[a['subject']]['history']
        if len(h)<50:
            payload=json.loads(a['payload']) if a['payload'] else {}
            h.append({'action':a['action'],'created':a['created'],'email':a['email'],'note':payload.get('note',''),'next_followup':payload.get('next_followup')})
    return records


def optional(data,key,maxlen):
    value=data.get(key,'')
    if not isinstance(value,str) or len(value.strip())>maxlen: raise core.Problem(400,'invalid_'+key)
    return value.strip()


def followup_date(data):
    value=data.get('next_followup')
    if value in (None,''): return None
    try: return str(reports.date_option(value))
    except (ValueError,TypeError,OverflowError): raise core.Problem(400,'invalid_next_followup') from None


def fix(data):
    value=data.get('location')
    if value is None: return (None,)*4
    from time import time
    if not isinstance(value,dict) or set(value)!={'latitude','longitude','accuracy','captured_at'}: raise core.Problem(400,'invalid_visit_location')
    lat,lon,acc,ts=(value[k] for k in ('latitude','longitude','accuracy','captured_at'))
    if type(lat) not in (int,float) or type(lon) not in (int,float) or not -90<=lat<=90 or not -180<=lon<=180: raise core.Problem(400,'invalid_visit_location')
    if type(acc) not in (int,float) or not 0<acc<=50: raise core.Problem(400,'visit_location_inaccurate')
    now=time()*1000
    if type(ts) not in (int,float) or not now-120000<=ts<=now+15000: raise core.Problem(400,'visit_location_expired')
    return lat,lon,acc,int(ts)


def create(db,company,user,role,data,*,postgres=False):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    core.require_role(role,'owner','rep')
    if set(data)-{'name','region','phone','note','rep','location','next_followup','followup_note'}: raise core.Problem(400,'invalid_prospect_fields')
    rep=user['id'] if role=='rep' else data.get('rep')
    if role=='rep' and data.get('rep',rep)!=rep: raise core.Problem(403,'forbidden')
    if not isinstance(rep,str) or not one("SELECT 1 FROM members WHERE company=? AND user_id=? AND role='rep'",company,rep): raise core.Problem(400,'invalid_rep')
    name=core.field(data,'name'); region=core.field(data,'region'); phone=customer_profiles.normalize_phone(data.get('phone','')); note=optional(data,'note',250)
    pid=core.identifier(); due=followup_date(data); follow_note=optional(data,'followup_note',250)
    execute("""INSERT INTO field_prospects(company,id,rep,name,region,phone,note,status,next_followup,followup_note,latitude,longitude,accuracy,location_at) VALUES (?,?,?,?,?,?,?,'new',?,?,?,?,?,?)""",(company,pid,rep,name,region,phone,note,due,follow_note,*fix(data)))
    st.audit(db,company,user,'prospect.created',pid,{'note':note,'next_followup':due},postgres=postgres)
    return {'id':pid}


def permitted(db,company,user,role,pid,*,postgres=False):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    core.require_role(role,'owner','rep')
    p=one('SELECT * FROM field_prospects WHERE company=? AND id=?',company,pid)
    if p is None or (role=='rep' and p['rep']!=user['id']): raise core.Problem(404,'prospect_not_found')
    return p


def followup(db,company,user,role,pid,data,*,postgres=False):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    p=permitted(db,company,user,role,pid,postgres=postgres)
    if p['status'] in ('lost','converted'): raise core.Problem(409,'invalid_prospect_stage')
    if not data or set(data)-{'next_followup','followup_note','location','proposal'}: raise core.Problem(400,'invalid_prospect_fields')
    due=followup_date(data) if 'next_followup' in data else p['next_followup']
    note=optional(data,'followup_note',250) if 'followup_note' in data else p['followup_note']
    proposal=optional(data,'proposal',1000) if 'proposal' in data else p['proposal']
    loc=fix(data) if data.get('location') is not None else tuple(p[k] for k in ('latitude','longitude','accuracy','location_at'))
    execute('UPDATE field_prospects SET next_followup=?,followup_note=?,proposal=?,latitude=?,longitude=?,accuracy=?,location_at=?,updated=CURRENT_TIMESTAMP WHERE company=? AND id=?',(due,note,proposal,*loc,company,pid))
    st.audit(db,company,user,'prospect.followup',pid,{'note':note,'next_followup':due},postgres=postgres)
    return {'id':pid,'next_followup':due}


def advance(db,company,user,role,pid,data,*,postgres=False):
    def one(sql,*params): return st.one(db,sql,params,postgres=postgres)
    def execute(sql,params): return st.execute(db,sql,params,postgres=postgres)
    p=permitted(db,company,user,role,pid,postgres=postgres)
    if set(data)-{'status','note','next_followup','loss_reason'} or data.get('status') not in ('contacted','qualified','visited','negotiating','ready','lost','converted'): raise core.Problem(400,'invalid_prospect_fields')
    status=data['status']; old=p['phase'] or p['status']
    transitions={'new':('contacted','lost'),'contacted':('qualified','visited','lost'),'visited':('negotiating','lost'),'negotiating':('ready','lost'),'ready':('converted','lost'),'qualified':('converted','lost'),'lost':(),'converted':()}
    if status not in transitions[old]: raise core.Problem(409,'invalid_prospect_stage')
    note=optional(data,'note',250); loss=optional(data,'loss_reason',250)
    if status=='lost' and not loss: raise core.Problem(400,'invalid_loss_reason')
    if status!='lost' and loss: raise core.Problem(400,'invalid_prospect_fields')
    due=followup_date(data) if 'next_followup' in data else p['next_followup']
    customer=None
    if status=='converted':
        core.require_role(role,'owner')
        if one('''SELECT c.id FROM customers c LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id WHERE c.company=? AND (lower(trim(c.name))=lower(trim(?)) OR (?<>'' AND d.phone=?))''',company,p['name'],p['phone'],p['phone']): raise core.Problem(409,'prospect_duplicate_customer')
        customer=core.add_customer(db,company,user,{'name':p['name'],'rep':p['rep'],'phone':p['phone'],'address':p['region']},postgres=postgres)['id']
        if p['latitude'] is not None:
            from madar import location
            location.save_site(db,company,user,role,customer,{'id':core.identifier(),'version':0,'label':'موقع العميل المحتمل','latitude':p['latitude'],'longitude':p['longitude'],'active':True,'reason':'تحويل العميل المحتمل بواسطة المالك'},postgres=postgres)
    phase=status if status in ('visited','negotiating','ready') else None
    legacy='qualified' if phase else status
    if status in ('lost','converted'): due=None
    execute('UPDATE field_prospects SET status=?,phase=?,customer=?,next_followup=?,followup_note=?,loss_reason=?,updated=CURRENT_TIMESTAMP WHERE company=? AND id=?',(legacy,phase,customer,due,note or p['followup_note'],loss,company,pid))
    st.audit(db,company,user,'prospect.'+status,pid,{'note':loss or note,'next_followup':due},postgres=postgres)
    return {'id':pid,'status':legacy,'stage':phase or legacy,'customer':customer}
