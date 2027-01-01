"""Restrictive access overlays. Never elevate the legacy role or widen tenant scope."""
import json
import re
from madar import core, procurement_storage as st

MODULES=('procurement','analytics')
GROUPS=('sales','collections','field','inventory','finance','procurement','customers','notifications')
BASES=('rep','accountant')
READ_VIEWS=('customers','catalog','orders','receivables')
WAREHOUSE_VIEW='warehouse'

def defaults():
    return {'modules':{k:True for k in MODULES},'profiles':{},'assignments':{}}

MEMBERS_QUERY = """SELECT u.id,u.email,m.role FROM members m JOIN users u ON u.id=m.user_id
                   WHERE m.company={company} AND m.role IN ('rep','accountant') ORDER BY u.email"""

def members(db,company,*,postgres=False):
    return st.rows(db,MEMBERS_QUERY.format(company='?'),(company,),postgres=postgres)

def active(db,company,*,postgres=False):
    if not st.one(db,'SELECT id FROM companies WHERE id=?',(company,),postgres=postgres): raise core.Problem(404,'company_not_found')
    row=st.one(db,'SELECT version,config FROM access_releases WHERE company=? ORDER BY version DESC LIMIT 1',(company,),postgres=postgres)
    return {'version':row['version'],'config':json.loads(row['config'])} if row else {'version':0,'config':defaults()}

def validate(db,company,c,*,postgres=False):
    def invalid(): raise core.Problem(400,'invalid_access_config')
    if not isinstance(c,dict) or set(c)!={'modules','profiles','assignments'}: invalid()
    m,p,a=(c[k] for k in ('modules','profiles','assignments'))
    if not isinstance(m,dict) or set(m)!=set(MODULES) or any(type(v) is not bool for v in m.values()): invalid()
    if not isinstance(p,dict) or len(p)>40 or not isinstance(a,dict): invalid()
    for k,v in p.items():
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,40}',k) or not isinstance(v,dict) or set(v) not in ({'name','base','write'},{'name','base','write','read'}): invalid()
        if not isinstance(v['name'],str) or not 1<=len(v['name'].strip())<=80 or v['base'] not in BASES: invalid()
        w=v['write']
        if not isinstance(w,list) or not all(isinstance(x,str) and x in GROUPS for x in w) or len(set(w))!=len(w): invalid()
        # The warehouse contract is the only mixed read/command profile.
        # It is not a general inventory group grant and never allows other reads.
        read=v.get('read')
        if read is not None:
            if not isinstance(read,list) or not all(isinstance(x,str) and (x in READ_VIEWS or x==WAREHOUSE_VIEW) for x in read) or len(set(read))!=len(read): invalid()
            if 'warehouse' in read:
                if v['base']!='accountant' or read!=['warehouse'] or w not in ([],['inventory']): invalid()
            elif w: invalid()
    known={r['id']:r['role'] for r in members(db,company,postgres=postgres)}
    for uid,k in a.items():
        if not isinstance(k,str) or k not in p or known.get(uid)!=p[k]['base']: invalid()
    return c

def state(db,company,user,*,postgres=False,member_reader=None):
    core.require_master(user)
    cur=active(db,company,postgres=postgres)
    row=st.one(db,'SELECT id,base_version,config FROM access_drafts WHERE company=?',(company,),postgres=postgres)
    records = members(db,company,postgres=postgres) if member_reader is None else member_reader(db,company)
    return {'active':cur,'draft':{'id':row['id'],'base_version':row['base_version'],'config':json.loads(row['config'])} if row else None,'members':records,'history':st.rows(db,'SELECT version,created FROM access_releases WHERE company=? ORDER BY version DESC',(company,),postgres=postgres)}

def save(db,company,user,data,*,postgres=False):
    s=state(db,company,user,postgres=postgres); v=s['active']['version']; draft=s['draft']
    if type(data.get('expected_version')) is not int or data['expected_version']!=v or 'expected_draft' not in data or data['expected_draft']!=(draft['id'] if draft else None): raise core.Problem(409,'access_changed')
    c=validate(db,company,data.get('config'),postgres=postgres); ident=core.identifier()
    st.execute(db,'INSERT INTO access_drafts(company,id,base_version,config,actor) VALUES (?,?,?,?,?) ON CONFLICT(company) DO UPDATE SET id=excluded.id,base_version=excluded.base_version,config=excluded.config,actor=excluded.actor',(company,ident,v,json.dumps(c),user['id']),postgres=postgres)
    st.audit(db,company,user,'access.draft_saved',ident,postgres=postgres)
    return state(db,company,user,postgres=postgres)

def publish(db,company,user,data,*,postgres=False):
    s=state(db,company,user,postgres=postgres); d=s['draft']; v=s['active']['version']
    if not d or data.get('draft_id')!=d['id'] or d['base_version']!=v: raise core.Problem(409,'access_changed')
    c=validate(db,company,d['config'],postgres=postgres)
    st.execute(db,'INSERT INTO access_releases(company,version,config,actor) VALUES (?,?,?,?)',(company,v+1,json.dumps(c),user['id']),postgres=postgres)
    st.execute(db,'DELETE FROM access_drafts WHERE company=?',(company,),postgres=postgres);st.audit(db,company,user,'access.published',str(v+1),postgres=postgres)
    return state(db,company,user,postgres=postgres)

def effective(db,company,user,role):
    return effective_release(active(db,company),user['id'],role)


def effective_release(s, actor, role):
    c=s['config']; key=c['assignments'].get(actor); p=c['profiles'].get(key) if key and role!='owner' else None
    # An unexpected stale assignment never expands permissions.
    if key and role!='owner' and (not p or p['base']!=role or
            ('warehouse' in (p.get('read') or []) and
             (role!='accountant' or p.get('read')!=['warehouse'] or p.get('write') not in ([],['inventory'])))):
        return {'version':s['version'],'modules':c['modules'],'profile':'Inactive profile','write':[],'read':[]}
    return {'version':s['version'],'modules':c['modules'],'profile':p['name'] if p else None,'write':p['write'] if p else None,'read':p.get('read') if p else None}

def warehouse_only(role, access):
    return role=='accountant' and access['read']==[WAREHOUSE_VIEW] and access['write'] in ([],['inventory'])

def mark_native_workspace(member, access):
    # Keep the persisted base role intact; only a positively verified overlay
    # gets the dedicated native route. Older clients can continue using role.
    if warehouse_only(member['role'],access):
        member['workspace']='warehouse'


def module_for(action):
    root=action.strip('/').split('/')[0]
    if root in ('procurement','suppliers','supplier-balances','supplier-receipts','purchase-documents','purchase-orders'): return 'procurement'
    if root=='business-intelligence': return 'analytics'

def write_group(action):
    root=action.strip('/').split('/')[0]
    if module_for(action)=='procurement': return 'procurement'
    if root=='customers':
        if action.endswith('/opening-balance'): return 'finance'
        if action.endswith('/receipts') or action.endswith('/refunds'): return 'collections'
        if action.endswith('/tracking-sites'): return 'field'
        return 'customers'
    if root in ('orders','quotations','sales-documents','returns'): return 'sales'
    if root in ('visits','location','weekly-plans','weekly-plan-items','followups','missed-visit-followups','field-targets','field-prospects','field-performance-policy','field-territories'): return 'field'
    if root in ('stock-transfers','stock-transfer-settings','stock-custody','products','product-categories'): return 'inventory'
    if root in ('financial-wallets','cash-counts','expenses','expense-categories','handovers','posting-period','chart-of-accounts','opening-balances'): return 'finance'
    if root in ('notifications','push'): return 'notifications'
    return None

def guard(db,company,user,role,action,write=False):
    e=effective(db,company,user,role); m=module_for(action)
    if m and not e['modules'][m]: raise core.Problem(403,'module_disabled')
    if write: require_command(e,action,{})


def required_write_groups(action, data):
    """All groups required by a command, including transactional side effects."""
    groups = {write_group(action)}
    if action in ('/financial-wallets/receipts', '/financial-wallets/refunds') or (
        'receipt_amount' in data and (action == '/sales-documents/orders' or
        re.fullmatch(r'/(?:orders|sales-documents)/[a-f0-9-]+/deliver', action))
    ):
        groups.add('collections')
    return groups


def guard_command(db, company, user, role, action, data):
    require_command(effective(db, company, user, role), action, data)


def require_command(e, action, data):
    m = module_for(action)
    if m and not e['modules'][m]:
        raise core.Problem(403, 'module_disabled')
    if e['read'] is not None:
        if (e['read']==['warehouse'] and e['write']==['inventory'] and
                ((action=='/stock-transfers' and data.get('direction')=='issue') or re.fullmatch(r'/stock-transfers/[a-f0-9-]+/(approve|reject)',action))):
            return
        raise core.Problem(403,'profile_write_denied')
    if e['write'] is not None and not required_write_groups(action, data).issubset(e['write']):
        raise core.Problem(403, 'profile_write_denied')

