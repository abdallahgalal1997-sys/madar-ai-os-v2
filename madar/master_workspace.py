"""Central presentation configuration. Never grants or revokes permissions."""
import json
from madar import core, branding, procurement_storage as st

ROLES = ('owner','accountant','rep')
BASE = ('today','reports','customers','sales','field','finance','notifications','inventory','procurement','settings')

def available(role):
    return [x for x in BASE if role != 'rep' or x not in ('procurement','settings')]

def defaults():
    return {role:{'home':'today','order':available(role)} for role in ROLES}

def settings_defaults():
    return {'required_contact':[], 'invoice_title':'', 'quote_title':'', 'statement_title':''}


def settings(db,company,*,postgres=False):
    return active(db,company,postgres=postgres)['config'].get('_settings',settings_defaults())


def contact_policy(db,company,phone,address,*,postgres=False):
    required=settings(db,company,postgres=postgres)['required_contact']
    if ('phone' in required and not phone) or ('address' in required and not address.strip()):
        raise core.Problem(400,'required_customer_contact')


def document_title(db,company,title):
    return format_document_title(settings(db,company),title)


def format_document_title(cfg,title):
    for prefix,key in [('فاتورة بيع موحدة','invoice_title'),('فاتورة بيع','invoice_title'),('عرض سعر موحد','quote_title'),('عرض سعر','quote_title'),('كشف حساب عميل','statement_title')]:
        if title==prefix or title.startswith(prefix+' '):
            return cfg[key]+title[len(prefix):] if cfg[key] else title
    return title


def validate(config):
    if not isinstance(config,dict) or not set(ROLES)<=set(config)<=set(ROLES)|{'_settings'}:
        raise core.Problem(400,'invalid_workspace_config')
    if '_settings' in config:
        cfg=config['_settings']
        if not isinstance(cfg,dict) or set(cfg)!=set(settings_defaults()): raise core.Problem(400,'invalid_workspace_config')
        required=cfg['required_contact']
        if not isinstance(required,list) or not all(isinstance(x,str) and x in ('phone','address') for x in required) or len(set(required))!=len(required): raise core.Problem(400,'invalid_workspace_config')
        if any(not isinstance(cfg[k],str) or len(cfg[k])>80 or any(ord(c)<32 for c in cfg[k]) for k in ('invoice_title','quote_title','statement_title')): raise core.Problem(400,'invalid_workspace_config')
    for role in ROLES:
        entry=config[role]
        if not isinstance(entry,dict) or not {'home','order'}<=set(entry)<={'home','order','mobile'}:
            raise core.Problem(400,'invalid_workspace_config')
        order=entry['order']
        if not isinstance(order,list) or not all(isinstance(x,str) for x in order) or sorted(order)!=sorted(available(role)) or entry['home'] not in order:
            raise core.Problem(400,'invalid_workspace_config')
        if 'mobile' in entry:
            mobile=entry['mobile']
            if not isinstance(mobile,list) or not 1<=len(mobile)<=4 or not all(isinstance(k,str) and k in order for k in mobile) or len(set(mobile))!=len(mobile): raise core.Problem(400,'invalid_workspace_config')
    return config

def active(db, company, *, postgres=False):
    from madar import procurement_storage as st
    # PostgreSQL callers have already checked company membership and use tenant-scoped grants.
    if not postgres and not core.one(db,'SELECT id FROM companies WHERE id=?',company):
        raise core.Problem(404,'company_not_found')
    row=st.one(db,'SELECT version,config FROM workspace_releases WHERE company=? ORDER BY version DESC LIMIT 1',(company,),postgres=postgres)
    return {'version':row['version'],'config':json.loads(row['config'])} if row else {'version':0,'config':defaults()}

def for_role(db,company,role, *, postgres=False):
    state=active(db,company,postgres=postgres)
    return {'version':state['version'],**state['config'][role], 'settings':state['config'].get('_settings',settings_defaults())}

def state(db,company,user, *, postgres=False):
    core.require_master(user)
    if postgres and not st.one(db,'SELECT id FROM companies WHERE id=?',(company,),postgres=True): raise core.Problem(404,'company_not_found')
    current=active(db,company,postgres=postgres)
    draft=st.one(db,'SELECT id,base_version,config FROM workspace_drafts WHERE company=?',(company,),postgres=postgres)
    history=st.rows(db,'SELECT version,created FROM workspace_releases WHERE company=? ORDER BY version DESC',(company,),postgres=postgres)
    return {'active':current,'draft':{'id':draft['id'],'base_version':draft['base_version'],'config':json.loads(draft['config'])} if draft else None,'history':history}

def save(db,company,user,data, *, postgres=False):
    info=state(db,company,user,postgres=postgres)
    current=info['active']['version']
    if type(data.get('expected_version')) is not int or data['expected_version']!=current or 'expected_draft' not in data or data['expected_draft']!=(info['draft']['id'] if info['draft'] else None):
        raise core.Problem(409,'workspace_changed')
    if 'from_version' in data:
        v=data['from_version']
        if type(v) is not int or v<0: raise core.Problem(400,'invalid_version')
        row=st.one(db,'SELECT config FROM workspace_releases WHERE company=? AND version=?',(company,v),postgres=postgres) if v else None
        if v and not row: raise core.Problem(404,'version_not_found')
        config=json.loads(row['config']) if row else defaults()
    else: config=validate(data.get('config'))
    id=core.identifier()
    st.execute(db,'INSERT INTO workspace_drafts(company,id,base_version,config,actor) VALUES (?,?,?,?,?) ON CONFLICT(company) DO UPDATE SET id=excluded.id,base_version=excluded.base_version,config=excluded.config,actor=excluded.actor',(company,id,current,json.dumps(config),user['id']),postgres=postgres)
    st.audit(db,company,user,'workspace.draft_saved',id,postgres=postgres)
    return state(db,company,user,postgres=postgres)

def publish(db,company,user,data, *, postgres=False):
    info=state(db,company,user,postgres=postgres); draft=info['draft']
    if not draft or data.get('draft_id')!=draft['id'] or draft['base_version']!=info['active']['version']:
        raise core.Problem(409,'workspace_changed')
    version=draft['base_version']+1
    st.execute(db,'INSERT INTO workspace_releases(company,version,config,actor) VALUES (?,?,?,?)',(company,version,json.dumps(validate(draft['config'])),user['id']),postgres=postgres)
    st.execute(db,'DELETE FROM workspace_drafts WHERE company=?',(company,),postgres=postgres)
    st.audit(db,company,user,'workspace.published',str(version),postgres=postgres)
    return state(db,company,user,postgres=postgres)

def overview(db,company,user):
    core.require_master(user)
    current=active(db,company)
    counts={r:0 for r in ROLES}
    for row in core.rows(db,'SELECT role,COUNT(*) AS total FROM members WHERE company=? GROUP BY role',company): counts[row['role']]=row['total']
    return {'company':dict(core.one(db,'SELECT id,name FROM companies WHERE id=?',company)), 'branding':branding.settings(db,company),'roles':counts,'workflow':core.workflow_state(db,company),'workspace_version':current['version'], 'workspace_draft':bool(core.one(db,'SELECT id FROM workspace_drafts WHERE company=?',company)), 'audit':core.rows(db,"SELECT action,subject,created FROM audit WHERE company=? AND (action LIKE 'workspace.%' OR action LIKE 'access.%' OR action LIKE 'workflow.%' OR action='company.created') ORDER BY id DESC LIMIT 20",company)}


def health(db,company,user):
    core.require_master(user)
    current=active(db,company)
    from madar import storage, master_access, __version__
    return {'application_version':__version__,'sqlite_schema':storage.schema_version(db),'workspace_version':current['version'],'access_version':master_access.active(db,company)['version'],'workspace_draft':bool(core.one(db,'SELECT id FROM workspace_drafts WHERE company=?',company)),'access_draft':bool(core.one(db,'SELECT id FROM access_drafts WHERE company=?',company)),'workflow_version':core.current_flow(db,company)['version']}
