"""Internal CASH subledger. Allocations never create revenue or new assets."""
from madar import core, treasury, procurement_storage as st

MAIN = 'main'


def balances(db, company, *, postgres=False):
    statement = '''SELECT w.id,w.name,w.kind,
      COALESCE((SELECT SUM(a.amount) FROM financial_allocations a WHERE a.company=w.company AND a.destination=w.id),0)
      - COALESCE((SELECT SUM(a.amount) FROM financial_allocations a WHERE a.company=w.company AND a.source=w.id),0) AS balance
      FROM financial_wallets w WHERE w.company=? ORDER BY w.name'''
    if postgres:
        from madar import postgres_storage as pg, postgres_write
        named = pg.rows(db,statement.replace('?','%s'),company)
        for wallet in named:
            wallet['balance']=int(wallet['balance'])
        total=int(postgres_write._cash_balance(db,company))
    else:
        named=core.rows(db,statement,company)
        total=treasury.cash_balance(db,company)
    return [{'id':MAIN,'name':'الخزينة الرئيسية (غير موزع)','kind':'cash','balance':total-sum(w['balance'] for w in named)}, *named]


def workspace(db, company, role, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    wallets = balances(db,company,postgres=postgres)
    return {'wallets':wallets,'total':sum(w['balance'] for w in wallets),
            'transfers':st.rows(db, '''SELECT a.*,u.email FROM financial_allocations a JOIN users u ON u.id=a.actor
              WHERE a.company=? ORDER BY a.rowid DESC LIMIT 100''',(company,),postgres=postgres)}


def create(db, company, user, role, data, *, postgres=False, scoped=False):
    core.require_role(role,'owner')
    if set(data) != {'name','kind'}: raise core.Problem(400,'invalid_wallet_fields')
    name=core.field(data,'name',80); kind=data['kind']
    if kind not in ('cash','bank','wallet'): raise core.Problem(400,'invalid_wallet_kind')
    predicate=("translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')=translate(?,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')" if postgres else 'name=? COLLATE NOCASE')
    if name.casefold() == 'الخزينة الرئيسية (غير موزع)'.casefold() or st.one(db,'SELECT id FROM financial_wallets WHERE company=? AND '+predicate,(company,name),postgres=postgres):
        raise core.Problem(409,'wallet_name_exists')
    wallet=core.identifier()
    st.insert(db,'financial_wallets',('company','id','name','kind'),(company,wallet,name,kind),postgres=postgres)
    st.audit(db,company,user,'wallet.created',wallet,postgres=postgres)
    return {'id':wallet}


def allocate(db,company,user,source,destination,amount,reason,receipt=None,*,postgres=False,scoped=False):
    current={w['id']:w['balance'] for w in balances(db,company,postgres=postgres)}
    if source not in current or destination not in current: raise core.Problem(404,'wallet_not_found')
    if source==destination: raise core.Problem(400,'wallet_same_account')
    if amount>current[source]: raise core.Problem(409,'wallet_insufficient_balance')
    key=core.identifier()
    st.insert(db,'financial_allocations',('company','id','source','destination','amount','actor','reason','receipt'),
              (company,key,source,destination,amount,user['id'],reason,receipt),postgres=postgres)
    st.audit(db,company,user,'wallet.allocated',key,{'source':source,'destination':destination,'amount':amount},postgres=postgres)
    return {'id':key}


def transfer(db, company, user, role, data, *, postgres=False, scoped=False):
    core.require_role(role,'owner','accountant')
    if set(data)!={'source','destination','amount','reason'}: raise core.Problem(400,'invalid_wallet_fields')
    return allocate(db,company,user,core.field(data,'source'),core.field(data,'destination'),core.integer(data,'amount',10**13),core.field(data,'reason',250),postgres=postgres,scoped=scoped)


def receive(db, company, user, role, data, *, postgres=False, scoped=False):
    core.require_role(role,'owner','accountant')
    if set(data)!={'customer','wallet','amount'}: raise core.Problem(400,'invalid_wallet_fields')
    customer=core.field(data,'customer'); wallet=core.field(data,'wallet'); amount=core.integer(data,'amount',10**13)
    if wallet not in {w['id'] for w in balances(db,company,postgres=postgres)}: raise core.Problem(404,'wallet_not_found')
    if postgres:
        from madar import postgres_transactions as tx
        if not st.one(db,'SELECT id FROM customers WHERE company=? AND id=?',(company,customer),postgres=True):
            raise core.Problem(404,'customer_not_found')
        result=tx._sale_receipt(db,company,user['id'],role,customer,amount,scoped=scoped)
    else:
        result=core.receive(db,company,user,role,customer,{'amount':amount})
    if wallet != MAIN:
        allocate(db,company,user,MAIN,wallet,amount,'تحصيل عميل',result['id'],postgres=postgres,scoped=scoped)
    return result | {'wallet':wallet}


def refund(db, company, user, role, data, *, postgres=False, scoped=False):
    """Fund the existing customer refund from a selected wallet atomically."""
    core.require_role(role, 'owner', 'accountant')
    if set(data) != {'customer', 'wallet', 'amount', 'reason'}:
        raise core.Problem(400, 'invalid_wallet_fields')
    customer = core.field(data, 'customer')
    wallet = core.field(data, 'wallet')
    amount, reason = treasury.refund_details({'amount': data['amount'], 'reason': data['reason']})
    if postgres:
        if not st.one(db,'SELECT id FROM customers WHERE company=? AND id=?',(company,customer),postgres=True):
            raise core.Problem(404,'customer_not_found')
    else:
        core.permitted_customer(db, company, user, role, customer)
    current = {w['id']: w['balance'] for w in balances(db, company,postgres=postgres)}
    if wallet not in current:
        raise core.Problem(404, 'wallet_not_found')
    if amount > current[wallet]:
        raise core.Problem(409, 'wallet_insufficient_balance')
    allocation = None
    if wallet != MAIN:
        allocation = allocate(db, company, user, wallet, MAIN, amount, 'تمويل رد رصيد عميل',postgres=postgres,scoped=scoped)['id']
    if postgres:
        from madar import postgres_transactions as tx, postgres_write
        sequences=tuple(tx._sale_sequence(db,company,t,True) for t in ('customer_refunds','journal')) if scoped else None
        result=postgres_write._post_refund(db,company,user['id'],customer,amount,reason,sequences=sequences,wallet_guard=True)
    else:
        result=treasury.refund_customer(db,company,user,customer,{'amount':amount,'reason':reason})
    st.audit(db,company,user,'wallet.customer_refund',result['id'],
             {'customer':customer,'wallet':wallet,'amount':amount,'allocation':allocation},postgres=postgres)
    return result | {'wallet': wallet}


def guard_cash_credit(db,company,amount,*,postgres=False):
    # Keep the legacy CASH account, but don't allow its default bucket to spend
    # money allocated to another wallet. No behaviour change before allocation.
    if postgres:
        from madar import postgres_storage as pg
        exists=pg.one(db,'SELECT 1 FROM financial_allocations WHERE company=%s LIMIT 1',company)
    else:
        exists=core.one(db,'SELECT id FROM financial_allocations WHERE company=? LIMIT 1',company)
    if not exists: return
    wallets=balances(db,company,postgres=postgres)
    if any(w['balance']>0 for w in wallets[1:]) and wallets[0]['balance']<amount:
        raise core.Problem(409,'wallet_main_insufficient')


def approve_handover(db, company, user, role, data, *, postgres=False, scoped=False):
    core.require_role(role,'owner','accountant')
    if set(data)!={'handover','wallet'}: raise core.Problem(400,'invalid_wallet_fields')
    handover=core.field(data,'handover'); wallet=core.field(data,'wallet')
    if wallet not in {w['id'] for w in balances(db,company,postgres=postgres)}: raise core.Problem(404,'wallet_not_found')
    record=st.one(db,'SELECT amount FROM cash_handovers WHERE company=? AND id=?',(company,handover),postgres=postgres)
    if record is None: raise core.Problem(404,'handover_not_found')
    if postgres:
        from madar import postgres_write
        result=postgres_write._review_handover(db,company,user['id'],handover,'approved',staging=True,scoped=scoped)
    else:
        result=treasury.review_handover(db,company,user,handover,'approved')
    if wallet!=MAIN:
        allocate(db,company,user,MAIN,wallet,record['amount'],'تسليم عهدة '+handover,postgres=postgres,scoped=scoped)
    return result | {'wallet':wallet}


def movements(db, company, role, wallet, query, *, postgres=False):
    """Account-scoped allocation history; not an independent bank statement."""
    from madar import reports
    core.require_role(role, 'owner', 'accountant')
    if wallet not in {w['id'] for w in balances(db, company,postgres=postgres)}:
        raise core.Problem(404, 'wallet_not_found')
    try:
        fields = reports.query_fields(query, ('page', 'direction'))
        page = int(fields.get('page', '1'))
        direction = fields.get('direction', 'all')
        if not 1 <= page <= 1000000 or direction not in ('all', 'in', 'out'):
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    condition = {'all':'(a.source=? OR a.destination=?)', 'in':'a.destination=?', 'out':'a.source=?'}[direction]
    params = (company, wallet, wallet) if direction == 'all' else (company, wallet)
    where = ' FROM financial_allocations a WHERE a.company=? AND '+condition
    summary = st.one(db, 'SELECT COUNT(*) AS count, COALESCE(SUM(CASE WHEN a.destination=? THEN a.amount ELSE 0 END),0) AS incoming, COALESCE(SUM(CASE WHEN a.source=? THEN a.amount ELSE 0 END),0) AS outgoing'+where,(wallet,wallet,*params),postgres=postgres)
    items = st.rows(db,'SELECT a.*,u.email FROM financial_allocations a JOIN users u ON u.id=a.actor WHERE a.company=? AND '+condition+' ORDER BY a.rowid DESC LIMIT ? OFFSET ?',(*params,reports.PAGE_SIZE,(page-1)*reports.PAGE_SIZE),postgres=postgres)
    return {'items':items, 'count':summary.pop('count'), 'summary':summary, 'page':page, 'page_size':reports.PAGE_SIZE}
