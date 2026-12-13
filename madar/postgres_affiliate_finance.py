"""Explicit staged commission booking and confirmation of manual CASH payouts.
No payment provider, automatic cash disbursement or production entitlement.
"""
from datetime import datetime,timezone,timedelta
from madar import core, postgres_storage as pg, postgres_write, postgres_affiliate as affiliate, financial_wallets


def policy(db,company):
    auto=pg.affiliate_automation_available(db)
    fields='enabled,review_days,revision'+(',automatic_reconciliation' if auto else '')
    defaults={'enabled':False,'review_days':0,'revision':0}
    if auto:defaults['automatic_reconciliation']=False
    return pg.one(db,'SELECT '+fields+' FROM affiliate_finance_policies WHERE company=%s',company) or defaults


def _require(db,company):
    if not pg.affiliate_finance_available(db) or not policy(db,company)['enabled']:
        raise core.Problem(403,'affiliate_finance_disabled')


def _run(writer,company,actor,key,route,data,op):
    if writer is None:
        raise core.Problem(503,"postgres_staging_unavailable")
    with writer.locked_company(company) as db:
        from madar.postgres_online_commerce import _owner
        _owner(db,company,actor)
        db.execute("SELECT pg_catalog.set_config('madar.affiliate_actor',%s,true)",(actor,))
        return core.command(db,company,{"id":actor},key,route,data,lambda:op(db),backend=pg)


def configure(dsn,schema,company,actor,key,data,*,writer=None):
    if (not isinstance(data,dict) or set(data) not in ({'enabled','review_days','expected_revision'},{'enabled','review_days','expected_revision','automatic_reconciliation'}) or type(data['enabled']) is not bool
        or type(data['review_days']) is not int or not 0<=data['review_days']<=365 or type(data['expected_revision']) is not int or ('automatic_reconciliation' in data and (type(data['automatic_reconciliation']) is not bool or (data['automatic_reconciliation'] and not data['enabled'])))):
        raise core.Problem(400,'invalid_affiliate_finance_policy')
    def op(db):
        if not pg.affiliate_finance_available(db):raise core.Problem(503,'affiliate_finance_unavailable')
        prior=policy(db,company)
        if prior['revision']!=data['expected_revision']:raise core.Problem(409,'affiliate_finance_policy_changed')
        if pg.affiliate_automation_available(db):
            db.execute("""INSERT INTO affiliate_finance_policies(company,enabled,review_days,revision,actor,automatic_reconciliation)
              VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(company) DO UPDATE SET enabled=EXCLUDED.enabled,
              review_days=EXCLUDED.review_days,revision=EXCLUDED.revision,actor=EXCLUDED.actor,
              automatic_reconciliation=EXCLUDED.automatic_reconciliation""",
              (company,data['enabled'],data['review_days'],prior['revision']+1,actor,data.get('automatic_reconciliation',False)))
        else:
            if 'automatic_reconciliation' in data:raise core.Problem(409,'affiliate_automation_unavailable')
            db.execute("""INSERT INTO affiliate_finance_policies(company,enabled,review_days,revision,actor)
              VALUES (%s,%s,%s,%s,%s) ON CONFLICT(company) DO UPDATE SET enabled=EXCLUDED.enabled,
              review_days=EXCLUDED.review_days,revision=EXCLUDED.revision,actor=EXCLUDED.actor""",
              (company,data['enabled'],data['review_days'],prior['revision']+1,actor))
        core.audit(db,company,actor,'affiliate.finance.policy',company,backend=pg)
        return policy(db,company)
    return _run(writer,company,actor,key,'/affiliate/finance/policy',data,op)


def _desired(db,company,document,booked,days):
    estimate=affiliate._statement(db,company,document)
    if estimate['refund_hold']:return booked,True
    # Only invoices and receipts actually attributed to this document qualify.
    latest=pg.one(db,'''SELECT MAX(posted_at) AS at FROM journal j WHERE j.company=%s AND
       ((j.kind='invoice' AND EXISTS(SELECT 1 FROM sales_document_lines l WHERE l.company=j.company AND l.document=%s AND l.order_id=j.ref))
        OR (j.kind='receipt' AND (EXISTS(SELECT 1 FROM sales_documents d WHERE d.company=j.company AND d.id=%s AND d.receipt_id=j.ref)
          OR EXISTS(SELECT 1 FROM affiliate_order_receipts r WHERE r.company=j.company AND r.document=%s AND r.receipt=j.ref))))''',
        company,document,document,document)['at']
    matured=latest is not None and latest+timedelta(days=days)<=datetime.now(timezone.utc)
    target=estimate['commission'] if matured else min(booked,estimate['commission'])
    return target,False


def position(db,company,partner):
    cfg=policy(db,company)
    r=pg.one(db,'''SELECT COALESCE(SUM(CASE kind WHEN 'affiliate_accrual' THEN amount WHEN 'affiliate_reversal' THEN -amount ELSE 0 END),0) AS booked,
          COALESCE(SUM(CASE WHEN kind='affiliate_payout' THEN amount ELSE 0 END),0) AS paid
          FROM affiliate_financial_entries WHERE company=%s AND partner=%s''',company,partner)
    booked,paid=int(r['booked']),int(r['paid'])
    reserved=int(pg.one(db,"SELECT COALESCE(SUM(amount),0) AS n FROM affiliate_payout_requests WHERE company=%s AND partner=%s AND status IN ('pending','approved')",company,partner)['n'])
    p=pg.one(db,'SELECT status FROM affiliate_partners WHERE company=%s AND partner=%s',company,partner)
    if not p:raise core.Problem(404,'affiliate_not_found')
    identity=pg.one(db,'SELECT status FROM commerce_identities WHERE company=%s AND user_id=%s',company,partner)
    documents=[];hold=False;stale=False
    for row in pg.rows(db,'''SELECT a.document,COALESCE(SUM(CASE e.kind WHEN 'affiliate_accrual' THEN e.amount WHEN 'affiliate_reversal' THEN -e.amount ELSE 0 END),0) AS booked
         FROM affiliate_attributions a LEFT JOIN affiliate_financial_entries e ON e.company=a.company AND e.document=a.document AND e.partner=a.partner
         WHERE a.company=%s AND a.partner=%s GROUP BY a.document ORDER BY a.document''',company,partner):
        amount=int(row['booked']);desired,blocked=_desired(db,company,row['document'],amount,cfg['review_days'])
        hold=hold or blocked;stale=stale or desired!=amount
        documents.append({'document':row['document'],'booked':amount,'target':desired,'refund_hold':blocked})
    payable=max(0,booked-paid);recoverable=max(0,paid-booked)
    ready=cfg['enabled'] and p['status']=='active' and (not identity or identity['status']=='active') and not hold and not stale
    return {'booked':booked,'paid':paid,'payable':payable,'recoverable':recoverable,'reserved':reserved,
            'available':max(0,payable-reserved) if ready else 0,'ready':ready,'refund_hold':hold,'reconciliation_required':stale,
            'documents':documents}


def _entry(db,company,actor,partner,kind,amount,debit,credit,document=None,request=None,*,automatic=False):
    if not amount:return
    ident=core.identifier()
    db.execute('''INSERT INTO affiliate_financial_entries(company,id,partner,document,request,kind,amount,debit,credit,actor)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',(company,ident,partner,document,request,kind,amount,debit,credit,actor))
    from madar.postgres_transactions import _sale_sequence
    postgres_write._post_journal(db,company,kind,ident,debit,credit,amount,sequence=_sale_sequence(db,company,"journal",True))
    core.audit(db,company,actor,kind,ident,{'partner':partner,'document':document,'request':request,'automatic':automatic},backend=pg)


def reconcile(dsn,schema,company,actor,partner,key,data,*,writer=None):
    if data!={'confirm':True} or data.get('confirm') is not True:raise core.Problem(400,'affiliate_confirmation_required')
    def op(db):
        return _reconcile(db,company,actor,partner)
    return _run(writer,company,actor,key,f'/affiliate/finance/{partner}/reconcile',data,op)



def _reconcile(db,company,actor,partner,*,automatic=False):
    _require(db,company);pos=position(db,company,partner)
    if pos['refund_hold']:raise core.Problem(409,'affiliate_refund_allocation_required')
    net=pos['booked']-pos['paid']
    for row in pos['documents']:
        delta=row['target']-row['booked'];d=row['document']
        if delta>0:
            offset=min(delta,max(-net,0))
            _entry(db,company,actor,partner,'affiliate_accrual',offset,'AFFILIATE_EXPENSE','AFFILIATE_RECOVERABLE',d,automatic=automatic)
            _entry(db,company,actor,partner,'affiliate_accrual',delta-offset,'AFFILIATE_EXPENSE','AFFILIATE_PAYABLE',d,automatic=automatic)
        elif delta<0:
            reverse=min(-delta,max(net,0))
            _entry(db,company,actor,partner,'affiliate_reversal',reverse,'AFFILIATE_PAYABLE','AFFILIATE_EXPENSE',d,automatic=automatic)
            _entry(db,company,actor,partner,'affiliate_reversal',-delta-reverse,'AFFILIATE_RECOVERABLE','AFFILIATE_EXPENSE',d,automatic=automatic)
        net+=delta
    return position(db,company,partner)


def collect_due(writer,company):
    """One bounded staged pass using the owner delegation and current policy.
    No payout is ever initiated by the automation.
    """
    from madar.postgres_online_commerce import _owner
    with writer.locked_company(company) as db:
        if not pg.affiliate_automation_available(db):return 0
        cfg=policy(db,company)
        if not cfg['enabled'] or not cfg['automatic_reconciliation']:return 0
        actor=pg.one(db,'SELECT actor FROM affiliate_finance_policies WHERE company=%s',company)['actor']
        _owner(db,company,actor)  # re-evaluate active owner permission each pass
        db.execute("SELECT pg_catalog.set_config('madar.affiliate_actor',%s,true)",(actor,))
        count=0
        for row in pg.rows(db,'SELECT partner FROM affiliate_partners WHERE company=%s ORDER BY partner',company):
            partner=row['partner'];pos=position(db,company,partner)
            if pos['refund_hold'] or not pos['reconciliation_required']:continue
            _reconcile(db,company,actor,partner,automatic=True)
            count+=1
            if count>=20:break
        return count


def run_automatic(writer,company,stop):
    import logging
    while not stop.is_set():
        try:
            collect_due(writer,company)
        except (core.Problem,pg.DatabaseError,RuntimeError):
            logging.warning('Isolated affiliate reconciliation blocked; will retry.')
        stop.wait(5)


def transition(dsn,schema,company,actor,request,key,data,action,*,writer=None):
    if data!={'confirm':True} or data.get('confirm') is not True or action not in ('approve','pay','reject'):
        raise core.Problem(400,'affiliate_confirmation_required')
    def op(db):
        _require(db,company)
        row=pg.one(db,'SELECT partner,amount,status FROM affiliate_payout_requests WHERE company=%s AND id=%s',company,request)
        if not row:raise core.Problem(404,'affiliate_request_not_found')
        expected='pending' if action=='approve' else 'approved'
        if action=='reject':
            if row['status'] not in ('pending','approved'):raise core.Problem(409,'affiliate_request_changed')
            status='rejected'
        else:
            if row['status']!=expected:raise core.Problem(409,'affiliate_request_changed')
            pos=position(db,company,row['partner'])
            if not pos['ready'] or pos['reserved']>pos['payable'] or row['amount']>pos['payable']:
                raise core.Problem(409,'affiliate_finance_reconciliation_required')
            status='approved' if action=='approve' else 'paid'
            if action=='pay':
                if postgres_write._cash_balance(db,company)<row['amount']:raise core.Problem(409,'cash_insufficient')
                financial_wallets.guard_cash_credit(db,company,row['amount'],postgres=True)
                _entry(db,company,actor,row['partner'],'affiliate_payout',row['amount'],'AFFILIATE_PAYABLE','CASH',request=request)
        db.execute('UPDATE affiliate_payout_requests SET status=%s WHERE company=%s AND id=%s',(status,company,request))
        core.audit(db,company,actor,'affiliate.payout.'+status,request,{'partner':row['partner'],'request':request,'status':status},backend=pg)
        return {'id':request,'status':status,'amount':row['amount']}
    return _run(writer,company,actor,key,f'/affiliate/finance/payout/{request}/{action}',data,op)


def management(dsn,schema,company,actor,*,writer=None):
    affiliate._scope(dsn,schema)
    if writer is None:raise core.Problem(503,"postgres_staging_unavailable")
    with writer.locked_company(company) as db:
        from madar.postgres_online_commerce import _owner
        _owner(db,company,actor)
        if not pg.affiliate_finance_available(db):raise core.Problem(503,'affiliate_finance_unavailable')
        partners=[]
        for p in pg.rows(db,'SELECT partner,name FROM affiliate_partners WHERE company=%s ORDER BY name,partner',company):
            partners.append({**p,**position(db,company,p['partner']),
                'requests':pg.rows(db,'SELECT id,amount,status FROM affiliate_payout_requests WHERE company=%s AND partner=%s ORDER BY created,id',company,p['partner'])})
        return {'policy':policy(db,company),'partners':partners}
