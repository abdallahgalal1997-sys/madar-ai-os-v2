"""Restrictive access overlays. Never elevate the legacy role or widen tenant scope."""
import json
import re
from madar import core

MODULES=('procurement','analytics')
GROUPS=('sales','collections','field','inventory','finance','procurement','customers','notifications')
BASES=('rep','accountant')
READ_VIEWS=('customers','catalog','orders','receivables')

def defaults():
    return {'modules':{k:True for k in MODULES},'profiles':{},'assignments':{}}

def members(db,company):
    return core.rows(db,"SELECT u.id,u.email,m.role FROM members m JOIN users u ON u.id=m.user_id WHERE m.company=? AND m.role IN ('rep','accountant') ORDER BY u.email",company)

def active(db,company):
    if not core.one(db,'SELECT id FROM companies WHERE id=?',company): raise core.Problem(404,'company_not_found')
    row=core.one(db,'SELECT version,config FROM access_releases WHERE company=? ORDER BY version DESC LIMIT 1',company)
    return {'version':row['version'],'config':json.loads(row['config'])} if row else {'version':0,'config':defaults()}

def validate(db,company,c):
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
        # Opt-in restricted workspace is strictly read-only; old profiles retain legacy reads.
        read=v.get('read')
        if read is not None and (not isinstance(read,list) or not all(isinstance(x,str) and x in READ_VIEWS for x in read) or len(set(read))!=len(read) or w): invalid()
    known={r['id']:r['role'] for r in members(db,company)}
    for uid,k in a.items():
        if not isinstance(k,str) or k not in p or known.get(uid)!=p[k]['base']: invalid()
    return c

def state(db,company,user):
    core.require_master(user)
    cur=active(db,company)
    row=core.one(db,'SELECT id,base_version,config FROM access_drafts WHERE company=?',company)
    return {'active':cur,'draft':{'id':row['id'],'base_version':row['base_version'],'config':json.loads(row['config'])} if row else None,'members':members(db,company),'history':core.rows(db,'SELECT version,created FROM access_releases WHERE company=? ORDER BY version DESC',company)}

def save(db,company,user,data):
    s=state(db,company,user); v=s['active']['version']; draft=s['draft']
    if type(data.get('expected_version')) is not int or data['expected_version']!=v or 'expected_draft' not in data or data['expected_draft']!=(draft['id'] if draft else None): raise core.Problem(409,'access_changed')
    if 'from_version' in data:
        if 'config' in data: raise core.Problem(400,'invalid_access_config')
        previous=data['from_version']
        if type(previous) is not int or previous<0: raise core.Problem(400,'invalid_version')
        row=core.one(db,'SELECT config FROM access_releases WHERE company=? AND version=?',company,previous) if previous else None
        if previous and row is None: raise core.Problem(404,'version_not_found')
        # Revalidate historical assignments against current membership. Never
        # silently drop a restriction or publish a historical configuration.
        c=validate(db,company,json.loads(row['config']) if row else defaults())
    else:
        c=validate(db,company,data.get('config'))
    ident=core.identifier()
    db.execute('INSERT INTO access_drafts(company,id,base_version,config,actor) VALUES (?,?,?,?,?) ON CONFLICT(company) DO UPDATE SET id=excluded.id,base_version=excluded.base_version,config=excluded.config,actor=excluded.actor',(company,ident,v,json.dumps(c),user['id']))
    core.audit(db,company,user['id'],'access.draft_saved',ident)
    return state(db,company,user)

def publish(db,company,user,data):
    s=state(db,company,user); d=s['draft']; v=s['active']['version']
    if not d or data.get('draft_id')!=d['id'] or d['base_version']!=v: raise core.Problem(409,'access_changed')
    c=validate(db,company,d['config'])
    db.execute('INSERT INTO access_releases(company,version,config,actor) VALUES (?,?,?,?)',(company,v+1,json.dumps(c),user['id']))
    db.execute('DELETE FROM access_drafts WHERE company=?',(company,));core.audit(db,company,user['id'],'access.published',str(v+1))
    return state(db,company,user)

def effective(db,company,user,role):
    s=active(db,company); c=s['config']; key=c['assignments'].get(user['id']); p=c['profiles'].get(key) if key and role!='owner' else None
    # An unexpected stale assignment never expands permissions.
    if key and role!='owner' and (not p or p['base']!=role):
        return {'version':s['version'],'modules':c['modules'],'profile':'Inactive profile','write':[],'read':[]}
    return {'version':s['version'],'modules':c['modules'],'profile':p['name'] if p else None,'write':p['write'] if p else None,'read':p.get('read') if p else None}

def module_for(action):
    root=action.strip('/').split('/')[0]
    if root in ('procurement','suppliers','supplier-balances','supplier-receipts','purchase-documents','purchase-orders'): return 'procurement'
    if root=='business-intelligence': return 'analytics'

def write_group(action):
    root=action.strip('/').split('/')[0]
    if module_for(action)=='procurement': return 'procurement'
    if root=='customers':
        if action.endswith('/receipts') or action.endswith('/refunds'): return 'collections'
        if action.endswith('/tracking-sites'): return 'field'
        return 'customers'
    if root in ('orders','quotations','sales-documents','returns','commercial-policy','sales-teams','sales-team-members'): return 'sales'
    if root in ('visits','location','weekly-plans','weekly-plan-items','followups','missed-visit-followups','field-targets','field-prospects','field-performance-policy','field-territories'): return 'field'
    if root in ('stock-transfers','stock-transfer-settings','stock-custody','products','product-categories'): return 'inventory'
    if root in ('financial-wallets','cash-counts','expenses','expense-categories','handovers','posting-period','chart-of-accounts'): return 'finance'
    if root in ('notifications','push'): return 'notifications'
    return None

def guard(db,company,user,role,action,write=False):
    e=effective(db,company,user,role); m=module_for(action)
    if m and not e['modules'][m]: raise core.Problem(403,'module_disabled')
    if write and e['read'] is not None: raise core.Problem(403,'profile_write_denied')
    if write and e['write'] is not None and write_group(action) not in e['write']: raise core.Problem(403,'profile_write_denied')


def required_write_groups(action, data):
    """All groups required by a command, including transactional side effects."""
    groups = {write_group(action)}
    if action in ('/financial-wallets/receipts', '/financial-wallets/refunds') or (
        'receipt_amount' in data and (action == '/sales-documents/orders' or
        re.fullmatch(r'/orders/[a-f0-9-]+/deliver', action))
    ):
        groups.add('collections')
    return groups


def guard_command(db, company, user, role, action, data):
    e = effective(db, company, user, role)
    m = module_for(action)
    if m and not e['modules'][m]:
        raise core.Problem(403, 'module_disabled')
    if e['read'] is not None or (e['write'] is not None and
            not required_write_groups(action, data).issubset(e['write'])):
        raise core.Problem(403, 'profile_write_denied')


def allows_notification_read(db, company, user_id, role):
    # Background workers must enforce the same read overlay as HTTP. A legacy
    # write-only restriction does not change the base role's read privileges.
    return effective(db, company, {'id': user_id}, role)['read'] is None
