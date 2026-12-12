"""Internal CASH subledger. Allocations never create revenue or new assets."""
from madar import core, treasury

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


def workspace(db, company, role):
    core.require_role(role, 'owner', 'accountant')
    wallets = balances(db,company)
    return {'wallets':wallets,'total':sum(w['balance'] for w in wallets),
            'transfers':core.rows(db, '''SELECT a.*,u.email FROM financial_allocations a JOIN users u ON u.id=a.actor
              WHERE a.company=? ORDER BY a.rowid DESC LIMIT 100''',company)}


def create(db,company,user,role,data):
    core.require_role(role,'owner')
    if set(data) != {'name','kind'}: raise core.Problem(400,'invalid_wallet_fields')
    name=core.field(data,'name',80); kind=data['kind']
    if kind not in ('cash','bank','wallet'): raise core.Problem(400,'invalid_wallet_kind')
    if name.casefold() == 'الخزينة الرئيسية (غير موزع)'.casefold() or core.one(db,'SELECT id FROM financial_wallets WHERE company=? AND name=? COLLATE NOCASE',company,name):
        raise core.Problem(409,'wallet_name_exists')
    wallet=core.identifier()
    db.execute('INSERT INTO financial_wallets VALUES (?,?,?,?)',(company,wallet,name,kind))
    core.audit(db,company,user['id'],'wallet.created',wallet)
    return {'id':wallet}


def allocate(db,company,user,source,destination,amount,reason,receipt=None):
    current={w['id']:w['balance'] for w in balances(db,company)}
    if source not in current or destination not in current: raise core.Problem(404,'wallet_not_found')
    if source==destination: raise core.Problem(400,'wallet_same_account')
    if amount>current[source]: raise core.Problem(409,'wallet_insufficient_balance')
    key=core.identifier()
    db.execute('''INSERT INTO financial_allocations(company,id,source,destination,amount,actor,reason,receipt)
      VALUES (?,?,?,?,?,?,?,?)''',(company,key,source,destination,amount,user['id'],reason,receipt))
    core.audit(db,company,user['id'],'wallet.allocated',key,{'source':source,'destination':destination,'amount':amount})
    return {'id':key}


def transfer(db,company,user,role,data):
    core.require_role(role,'owner','accountant')
    if set(data)!={'source','destination','amount','reason'}: raise core.Problem(400,'invalid_wallet_fields')
    return allocate(db,company,user,core.field(data,'source'),core.field(data,'destination'),core.integer(data,'amount',10**13),core.field(data,'reason',250))


def receive(db,company,user,role,data):
    core.require_role(role,'owner','accountant')
    if set(data)!={'customer','wallet','amount'}: raise core.Problem(400,'invalid_wallet_fields')
    customer=core.field(data,'customer'); wallet=core.field(data,'wallet'); amount=core.integer(data,'amount',10**13)
    if wallet not in {w['id'] for w in balances(db,company)}: raise core.Problem(404,'wallet_not_found')
    result=core.receive(db,company,user,role,customer,{'amount':amount})
    if wallet != MAIN:
        allocate(db,company,user,MAIN,wallet,amount,'تحصيل عميل',result['id'])
    return result | {'wallet':wallet}


def refund(db, company, user, role, data):
    """Fund the existing customer refund from a selected wallet atomically."""
    core.require_role(role, 'owner', 'accountant')
    if set(data) != {'customer', 'wallet', 'amount', 'reason'}:
        raise core.Problem(400, 'invalid_wallet_fields')
    customer = core.field(data, 'customer')
    wallet = core.field(data, 'wallet')
    amount, reason = treasury.refund_details({'amount': data['amount'], 'reason': data['reason']})
    core.permitted_customer(db, company, user, role, customer)
    current = {w['id']: w['balance'] for w in balances(db, company)}
    if wallet not in current:
        raise core.Problem(404, 'wallet_not_found')
    if amount > current[wallet]:
        raise core.Problem(409, 'wallet_insufficient_balance')
    allocation = None
    if wallet != MAIN:
        allocation = allocate(db, company, user, wallet, MAIN, amount, 'تمويل رد رصيد عميل')['id']
    result = treasury.refund_customer(db, company, user, customer, {'amount': amount, 'reason': reason})
    core.audit(db, company, user['id'], 'wallet.customer_refund', result['id'],
               {'customer': customer, 'wallet': wallet, 'amount': amount, 'allocation': allocation})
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


def approve_handover(db,company,user,role,data):
    core.require_role(role,'owner','accountant')
    if set(data)!={'handover','wallet'}: raise core.Problem(400,'invalid_wallet_fields')
    handover=core.field(data,'handover'); wallet=core.field(data,'wallet')
    if wallet not in {w['id'] for w in balances(db,company)}: raise core.Problem(404,'wallet_not_found')
    record=core.one(db,'SELECT amount FROM cash_handovers WHERE company=? AND id=?',company,handover)
    if record is None: raise core.Problem(404,'handover_not_found')
    result=treasury.review_handover(db,company,user,handover,'approved')
    if wallet!=MAIN:
        allocate(db,company,user,MAIN,wallet,record['amount'],'تسليم عهدة '+handover)
    return result | {'wallet':wallet}


def movements(db, company, role, wallet, query):
    """Account-scoped allocation history; not an independent bank statement."""
    from madar import reports
    core.require_role(role, 'owner', 'accountant')
    if wallet not in {w['id'] for w in balances(db, company)}:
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
    summary = dict(core.one(db, 'SELECT COUNT(*) AS count, COALESCE(SUM(CASE WHEN a.destination=? THEN a.amount ELSE 0 END),0) AS incoming, COALESCE(SUM(CASE WHEN a.source=? THEN a.amount ELSE 0 END),0) AS outgoing'+where, wallet, wallet, *params))
    items = core.rows(db, 'SELECT a.*,u.email FROM financial_allocations a JOIN users u ON u.id=a.actor WHERE a.company=? AND '+condition+' ORDER BY a.rowid DESC LIMIT ? OFFSET ?', *params, reports.PAGE_SIZE, (page-1)*reports.PAGE_SIZE)
    return {'items':items, 'count':summary.pop('count'), 'summary':summary, 'page':page, 'page_size':reports.PAGE_SIZE}
