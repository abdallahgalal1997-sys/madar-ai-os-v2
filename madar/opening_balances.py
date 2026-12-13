"""Versioned customer opening balance: immutable additive entries, never receipts."""
from datetime import date, datetime, time, timezone
from madar import core, reports, postgres_storage as pg, postgres_transactions as tx, postgres_write as writer

MAX_AMOUNT=1_000_000_000_000


def validate(data, current, today):
    if set(data)!={'amount','revision','effective_on','source','reason'} or type(data['revision']) is not int:
        raise core.Problem(400,'invalid_opening_balance')
    amount=data['amount']
    if type(amount) is not int or abs(amount)>MAX_AMOUNT:
        raise core.Problem(400,'invalid_opening_balance')
    if data['revision']!=current['revision']:
        raise core.Problem(409,'opening_changed')
    try:
        effective=date.fromisoformat(data['effective_on'])
        if effective.isoformat()!=data['effective_on'] or effective>today or (
            current.get('effective_on') and effective<current['effective_on']):
            raise ValueError()
    except (ValueError,TypeError,OverflowError):
        raise core.Problem(400,'invalid_opening_date') from None
    if current['revision'] and amount==current['amount']:
        raise core.Problem(409,'opening_unchanged')
    return amount,effective,core.field(data,'source',250),core.field(data,'reason',250)


def _lookup(db,company,customer):
    if not pg.opening_balances_available(db):
        raise core.Problem(503,'opening_migration_required')
    if not pg.one(db,'SELECT id FROM customers WHERE company=%s AND id=%s',company,customer):
        raise core.Problem(404,'customer_not_found')
    return pg.one(db,'''SELECT revision,amount,effective_on FROM customer_opening_entries
                          WHERE company=%s AND customer=%s ORDER BY revision DESC LIMIT 1''',company,customer) or {
                              'revision':0,'amount':0,'effective_on':None}


def read(db,company,role,customer):
    from madar.procurement_storage import normalize
    core.require_role(role,'owner','accountant')
    current=_lookup(db,company,customer)
    # A bounded history plus explicit total; all prior entries remain immutable.
    items=pg.rows(db,'''SELECT id,revision,previous_amount,amount,effective_on,source,reason,created
        FROM customer_opening_entries WHERE company=%s AND customer=%s
        ORDER BY revision DESC LIMIT 100''',company,customer)
    return {**normalize(current),'known':bool(current['revision']),'items':[normalize(i) for i in items]}


def prepare(db,company,customer,data):
    current=_lookup(db,company,customer)
    today=datetime.now(reports.CAIRO).date()
    amount,effective,source,reason=validate(data,current,today)
    # Effective opening day begins at midnight Cairo, never substitute UTC midnight.
    at=datetime.combine(effective,time.min,reports.CAIRO).astimezone(timezone.utc)
    period=pg.one(db,'SELECT cutoff_utc FROM posting_period_locks WHERE company=%s',company)
    if period and period['cutoff_utc'] and at<period['cutoff_utc']:
        raise core.Problem(409,'posting_period_closed')
    return current,amount,effective,at,source,reason


def post(db,company,user,role,customer,data,*,scoped):
    core.require_role(role,'owner')
    current,amount,effective,at,source,reason=prepare(db,company,customer,data)
    ref=core.identifier()
    revision=current['revision']+1
    delta=amount-current['amount']
    db.execute('''INSERT INTO customer_opening_entries(company,id,customer,actor,revision,previous_amount,amount,
                  effective_on,effective_at,source,reason) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
               (company,ref,customer,user['id'],revision,current['amount'],amount,effective,at,source,reason))
    if delta:
        debit,credit=('AR','OPENING_EQUITY') if delta>0 else ('OPENING_EQUITY','AR')
        writer._post_journal(db,company,'opening_balance',ref,debit,credit,abs(delta),
                             sequence=tx._sale_sequence(db,company,'journal',scoped),effective_at=at)
    core.audit(db,company,user['id'],'customer.opening_balance',ref,
               {'customer':customer,'revision':revision,'delta':delta},backend=pg)
    return {'id':ref,'revision':revision,'amount':amount,'delta':delta,'effective_on':effective.isoformat()}


def batch_preview(db,company,role,data):
    core.require_role(role,'owner')
    if not pg.opening_balances_available(db): raise core.Problem(503,'opening_migration_required')
    if set(data)!={'items'} or not isinstance(data['items'],list) or not 1<=len(data['items'])<=100:
        raise core.Problem(400,'invalid_opening_batch')
    seen=set();rows=[];errors=[]
    for index,item in enumerate(data['items']):
        try:
            if not isinstance(item,dict) or 'customer' not in item:
                raise core.Problem(400,'invalid_opening_batch')
            customer=core.field(item,'customer')
            if customer in seen:
                raise core.Problem(409,'duplicate_opening_customer')
            seen.add(customer)
            fields={k:v for k,v in item.items() if k!='customer'}
            current,amount,effective,_,_,_=prepare(db,company,customer,fields)
            name=pg.one(db,'SELECT name FROM customers WHERE company=%s AND id=%s',company,customer)['name']
            rows.append({'index':index,'customer':customer,'name':name,'before':current['amount'],'after':amount,
                         'delta':amount-current['amount'],'revision':current['revision'],'effective_on':effective.isoformat()})
        except core.Problem as e:
            errors.append({'index':index,'error':e.code,'status':e.status})
    return {'count':len(data['items']),'valid_count':len(rows),'items':rows,'errors':errors,
            'debit_delta':sum(max(0,r['delta']) for r in rows),'credit_delta':sum(max(0,-r['delta']) for r in rows)}


def batch_post(db,company,user,role,data,*,scoped):
    plan=batch_preview(db,company,role,data)
    if plan['errors']:
        error=plan['errors'][0]
        raise core.Problem(error['status'],error['error'])
    results=[]
    for item in data['items']:
        results.append(post(db,company,user,role,core.field(item,'customer'),{k:v for k,v in item.items() if k!='customer'},scoped=scoped))
    return {'count':len(results),'items':results,'debit_delta':plan['debit_delta'],'credit_delta':plan['credit_delta']}
