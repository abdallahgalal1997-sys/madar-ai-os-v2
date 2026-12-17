"""Trusted identity-only c07 services. No public authentication or disbursement."""
from contextlib import closing
from secrets import token_hex
from madar import affiliate, core, postgres_storage as pg, postgres_transactions as tx, postgres_write


def _scope(dsn,schema):
    tx._test_scope(dsn,schema)
    if not schema.startswith(('madar_pilot_c07_','madar_pilot_c14_')):
        raise RuntimeError('Affiliate services require isolated test schema')
    if schema.startswith('madar_pilot_c14_'):
        from madar.postgres_online_commerce import _scope as commerce_scope
        commerce_scope(dsn,schema)


def _require_reviewed_partner(db,company,actor):
    if not pg.commerce_identity_available(db) or not pg.one(db,"""SELECT 1 FROM commerce_identities i
         JOIN users u ON u.id=i.user_id WHERE i.company=%s AND i.user_id=%s
           AND i.kind IN ('partner','both') AND i.status='active' AND u.master=0
           AND NOT EXISTS(SELECT 1 FROM members m WHERE m.user_id=i.user_id)""",company,actor):
        raise core.Problem(403,'blanca_identity_unavailable')


def _run(dsn,schema,company,actor,key,route,data,op,*,staff=False,reviewed=False,admission_token=None,executor=None,owner_db=None):
    if owner_db is None:_scope(dsn,schema)
    from madar.postgres_online_commerce import _execution,owner_connection
    connection=owner_connection(dsn,schema,company,actor,owner_db) if owner_db is not None else _execution(dsn,schema,company,admission_token,executor)
    with connection as db:
        scoped=executor is not None
        if pg.public_intents_available(db) and route in ('/affiliate/apply','/affiliate/payouts') and (admission_token is None or not scoped):
            raise core.Problem(403,'public_mutation_admission_required')
        if admission_token is not None:
            from madar import postgres_public_mutations as admission
            operation={'/affiliate/apply':'affiliate.apply','/affiliate/payouts':'affiliate.payout'}[route]
            admission.authorize(db,company,actor,None,key,operation,data,admission_token,scoped=scoped)
        if staff:
            from madar.postgres_online_commerce import _owner
            _owner(db,company,actor)
        elif not scoped and (not pg.one(db,'SELECT id FROM users WHERE id=%s',actor) or not pg.one(db,'SELECT id FROM companies WHERE id=%s',company)):
            raise core.Problem(404,'affiliate_identity_not_found')
        if reviewed and not scoped:_require_reviewed_partner(db,company,actor)
        result=core.command(db,company,{'id':actor},key,route,data,lambda:op(db),backend=pg)
        if admission_token is not None:admission.complete(db,company,key,scoped=scoped)
        return result


def apply(dsn,schema,company,actor,key,data,*,reviewed=False,admission_token=None,executor=None):
    if not isinstance(data,dict) or set(data)!={'name'}:
        raise core.Problem(400,'invalid_affiliate_application')
    name=core.field(data,'name',120)
    def op(db):
        if pg.one(db,'SELECT partner FROM affiliate_partners WHERE company=%s AND partner=%s',company,actor):
            raise core.Problem(409,'affiliate_already_registered')
        db.execute("INSERT INTO affiliate_partners(company,partner,name,code,status) VALUES (%s,%s,%s,%s,'pending')",(company,actor,name,token_hex(16)))
        core.audit(db,company,actor,'affiliate.applied',actor,{'partner':actor},backend=pg)
        return {'status':'pending','revision':1}
    return _run(dsn,schema,company,actor,key,'/affiliate/apply',data,op,reviewed=reviewed,admission_token=admission_token,executor=executor)


def configure(dsn,schema,company,actor,partner,key,data,*,owner_db=None):
    data=affiliate.partner_policy(data)
    def op(db):
        if data['status']=='active' and pg.commerce_identity_available(db):
            identity=pg.one(db,'SELECT kind,status FROM commerce_identities WHERE company=%s AND user_id=%s',company,partner)
            if identity and (identity['status']!='active' or identity['kind'] not in ('partner','both')):raise core.Problem(409,'commerce_identity_unavailable')
        if db.execute('UPDATE affiliate_partners SET status=%s,rate_bps=%s,revision=revision+1 WHERE company=%s AND partner=%s AND revision=%s',
                      (data['status'],data['rate_bps'],company,partner,data['expected_revision'])).rowcount!=1:
            raise core.Problem(409,'affiliate_policy_changed')
        core.audit(db,company,actor,'affiliate.policy.updated',partner,{'partner':partner},backend=pg)
        return {'status':data['status'],'revision':data['expected_revision']+1}
    return _run(dsn,schema,company,actor,key,f'/affiliate/{partner}/policy',data,op,staff=True,owner_db=owner_db)


def resolve(db,company,code):
    affiliate.referral_code(code)
    row=pg.one(db,"SELECT partner,rate_bps FROM affiliate_partners WHERE company=%s AND code=%s AND status='active' AND rate_bps>0",company,code)
    if not row:
        raise core.Problem(404,'affiliate_code_not_found')
    if pg.commerce_identity_available(db):
        identity=pg.one(db,'SELECT kind,status FROM commerce_identities WHERE company=%s AND user_id=%s',company,row['partner'])
        if identity and (identity['status']!='active' or identity['kind'] not in ('partner','both')):
            raise core.Problem(404,'affiliate_code_not_found')
    return row


def _statement(db,company,document):
    a=pg.one(db,'''SELECT a.partner,a.rate_bps,d.customer,d.receipt_id FROM affiliate_attributions a
                   JOIN sales_documents d ON d.company=a.company AND d.id=a.document
                   WHERE a.company=%s AND a.document=%s''',company,document)
    if not a:
        raise core.Problem(404,'affiliate_order_not_found')
    totals=pg.one(db,'''SELECT COALESCE(SUM(j.amount),0) AS amount FROM sales_document_lines l
        JOIN journal j ON j.company=l.company AND j.ref=l.order_id AND j.kind='invoice'
        WHERE l.company=%s AND l.document=%s''',company,document)
    returns=pg.one(db,'''SELECT COALESCE(SUM(j.amount),0) AS amount FROM sales_document_lines l
        JOIN sales_returns r ON r.company=l.company AND r.order_id=l.order_id
        JOIN journal j ON j.company=r.company AND j.ref=r.id AND j.kind='sale_return'
        WHERE l.company=%s AND l.document=%s AND r.status='received' ''',company,document)
    paid=pg.one(db,'''SELECT COALESCE(SUM(j.amount),0) AS amount FROM receipts r JOIN journal j
        ON j.company=r.company AND j.ref=r.id AND j.kind='receipt' AND j.credit='AR' AND j.debit='CASH'
        WHERE r.company=%s AND r.customer=%s AND (r.id=%s OR EXISTS (SELECT 1 FROM affiliate_order_receipts x
        WHERE x.company=r.company AND x.receipt=r.id AND x.document=%s))''',company,a['customer'],a['receipt_id'],document)
    # Customer-level refunds lack document attribution. Fail closed rather than assume allocation.
    hold=bool(pg.one(db,"SELECT 1 FROM customer_refunds WHERE company=%s AND customer=%s LIMIT 1",company,a['customer']))
    return {'document':document,'rate_bps':a['rate_bps'],**affiliate.commission(rate_bps=a['rate_bps'],
        delivered=int(totals['amount']),returned=int(returns['amount']),collected=int(paid['amount']),refund_hold=hold)}


def changed(db,company,actor,document):
    a=pg.one(db,'SELECT partner FROM affiliate_attributions WHERE company=%s AND document=%s',company,document)
    if a:
        core.audit(db,company,actor,'affiliate.commission.updated',document,{'document':document,'partner':a['partner']},backend=pg)


def receive_order(dsn,schema,company,actor,document,key,data):
    """New cash receipt specifically allocated to the document; never reuse an unrelated receipt."""
    if not isinstance(data,dict) or set(data)!={'amount'}:
        raise core.Problem(400,'invalid_receipt_fields')
    amount=core.receipt_amount(data)
    def op(db):
        statement=_statement(db,company,document)
        if statement['refund_hold'] or amount>statement['net_sales']-statement['collected']:
            raise core.Problem(409,'affiliate_receipt_not_eligible')
        customer=pg.one(db,'SELECT customer FROM sales_documents WHERE company=%s AND id=%s',company,document)['customer']
        receipt=postgres_write._post_receipt(db,company,actor,customer,amount,'CASH')
        db.execute('INSERT INTO affiliate_order_receipts(company,document,receipt) VALUES (%s,%s,%s)',(company,document,receipt['id']))
        changed(db,company,actor,document)
        return receipt
    return _run(dsn,schema,company,actor,key,f'/affiliate/orders/{document}/receipt',data,op,staff=True)


def _summary(db,company,actor):
    p=pg.one(db,'SELECT status,code,rate_bps,revision FROM affiliate_partners WHERE company=%s AND partner=%s',company,actor)
    if not p:
        raise core.Problem(404,'affiliate_not_found')
    orders=[_statement(db,company,r['document']) for r in pg.rows(db,'SELECT document FROM affiliate_attributions WHERE company=%s AND partner=%s ORDER BY document',company,actor)]
    requests=pg.rows(db,'SELECT id,amount,status FROM affiliate_payout_requests WHERE company=%s AND partner=%s ORDER BY created,id',company,actor)
    earned=sum(o['commission'] for o in orders); reserved=sum(r['amount'] for r in requests if r['status']=='pending')
    result={'status':p['status'],'code':p['code'] if p['status']=='active' else None,'rate_bps':p['rate_bps'],'revision':p['revision'],
            'orders':orders,'requests':requests,'estimated_commission':earned,'reserved_requests':reserved,
            'available_to_request':max(0,earned-reserved) if p['status']=='active' else 0,'disbursement_enabled':False}
    if pg.affiliate_finance_available(db):
        from madar import postgres_affiliate_finance as finance
        position=finance.position(db,company,actor)
        result.update(financial_position={k:v for k,v in position.items() if k!='documents'},available_to_request=position['available'],reserved_requests=position['reserved'])
    return result


def dashboard(dsn,schema,company,actor,*,reviewed=False,executor=None,token=None):
    _scope(dsn,schema)
    if executor is not None:
        if executor.company!=company or executor.schema!=schema or token is None:raise core.Problem(403,'blanca_identity_unavailable')
        with executor.transaction(writable=False) as db:
            pg.lock_session(db,core.digest(token),shared=True)
            row=pg.one(db,'SELECT * FROM public_exec_authorize(%s,%s,%s,%s,%s)',company,core.digest(token),'','affiliate.dashboard','')
            if row['status']=='login':raise core.Problem(401,'login_required')
            if row['status']!='accepted' or (actor is not None and row['actor']!=actor):raise core.Problem(403,'blanca_identity_unavailable')
            return _summary(db,company,row['actor'])
    with closing(pg.connect(dsn,schema)) as db,pg.read(db):
        if reviewed:_require_reviewed_partner(db,company,actor)
        return _summary(db,company,actor)


def request_payout(dsn,schema,company,actor,key,data,*,reviewed=False,admission_token=None,executor=None):
    if not isinstance(data,dict) or set(data)!={'amount'}:
        raise core.Problem(400,'invalid_payout_request')
    amount=core.receipt_amount(data)
    def op(db):
        if amount>_summary(db,company,actor)['available_to_request']:
            raise core.Problem(409,'affiliate_insufficient_available')
        ident=core.identifier()
        db.execute("INSERT INTO affiliate_payout_requests(company,id,partner,amount,status) VALUES (%s,%s,%s,%s,'pending')",(company,ident,actor,amount))
        core.audit(db,company,actor,'affiliate.payout.requested',ident,{'partner':actor},backend=pg)
        return {'id':ident,'status':'pending','amount':amount}
    return _run(dsn,schema,company,actor,key,'/affiliate/payouts',data,op,reviewed=reviewed,admission_token=admission_token,executor=executor)


def reject_payout(dsn,schema,company,actor,request,key,*,owner_db=None):
    def op(db):
        if db.execute("UPDATE affiliate_payout_requests SET status='rejected' WHERE company=%s AND id=%s AND status='pending'",(company,request)).rowcount!=1:
            raise core.Problem(409,'affiliate_payout_not_pending')
        core.audit(db,company,actor,'affiliate.payout.rejected',request,{'request':request},backend=pg)
        return {'id':request,'status':'rejected'}
    return _run(dsn,schema,company,actor,key,f'/affiliate/payouts/{request}/reject',{},op,staff=True,owner_db=owner_db)


def management(dsn,schema,company,actor,*,owner_db=None):
    """Owner-only review projection; no partner customer data or payout execution."""
    if owner_db is None:_scope(dsn,schema)
    from madar.postgres_online_commerce import owner_read
    with owner_read(dsn,schema,owner_db) as db:
        from madar.postgres_online_commerce import _owner
        _owner(db,company,actor)
        result=[]
        for p in pg.rows(db,'SELECT partner,name FROM affiliate_partners WHERE company=%s ORDER BY name,partner',company):
            summary=_summary(db,company,p['partner'])
            result.append({**p,**{k:summary[k] for k in ('status','rate_bps','revision','estimated_commission','reserved_requests','available_to_request','requests')},
                           'request_shortfall':max(0,summary['reserved_requests']-summary['estimated_commission'])})
        return result
