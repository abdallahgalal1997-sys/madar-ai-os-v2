from madar import core, procurement, reports, treasury, procurement_storage as st

ENTRIES = """
WITH entries AS (
    SELECT 'supplier_invoice' AS kind,j.ref,j.rowid AS seq,
           COALESCE(j.posted_at,i.created) AS posted_at,i.invoice_ref AS note,j.amount AS signed_amount,r.supplier
      FROM supplier_receipts r JOIN supplier_invoices i ON i.company=r.company AND i.receipt=r.id
      JOIN journal j ON j.company=i.company AND j.kind='supplier_invoice' AND j.ref=i.receipt
     WHERE r.company=:company
    UNION ALL
    SELECT 'supplier_payment',j.ref,j.rowid,COALESCE(j.posted_at,p.created),p.note,-j.amount,p.supplier
      FROM supplier_payments p JOIN journal j ON j.company=p.company AND j.kind='supplier_payment' AND j.ref=p.id
     WHERE p.company=:company
    UNION ALL
    SELECT 'supplier_return',j.ref,j.rowid,COALESCE(j.posted_at,t.created),t.credit_ref,-j.amount,r.supplier
      FROM supplier_returns t JOIN supplier_receipts r ON r.company=t.company AND r.id=t.receipt
      JOIN journal j ON j.company=t.company AND j.kind='supplier_return' AND j.ref=t.id
     WHERE t.company=:company
    UNION ALL
    SELECT 'supplier_refund',j.ref,j.rowid,COALESCE(j.posted_at,r.created),r.note,j.amount,r.supplier
      FROM supplier_refunds r JOIN journal j ON j.company=r.company AND j.kind='supplier_refund' AND j.ref=r.id
     WHERE r.company=:company
)
"""


def supplier_details(db, company, supplier, *, postgres=False):
    current = st.one(db,'SELECT id,name FROM suppliers WHERE company=? AND id=?',(company,supplier),postgres=postgres)
    if current is None:
        raise core.Problem(404, 'supplier_not_found')
    return dict(current)


def balance(db, company, supplier, *, postgres=False):
    return st.scalar(db,ENTRIES+'SELECT COALESCE(SUM(signed_amount),0) FROM entries WHERE supplier=:supplier',
                      dict(company=company,supplier=supplier),postgres=postgres)


def statement(db, company, role, supplier, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    details = supplier_details(db, company, supplier,postgres=postgres)
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page','1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    params = dict(company=company,supplier=supplier,size=reports.PAGE_SIZE,offset=(page-1)*reports.PAGE_SIZE)
    summary = st.one(db,ENTRIES+'SELECT COUNT(*) AS count,COALESCE(SUM(signed_amount),0) AS due FROM entries WHERE supplier=:supplier',params,postgres=postgres)
    count,due=summary['count'],summary['due']
    entries = st.rows(db,ENTRIES+"""
        SELECT kind,ref,posted_at,note,signed_amount,SUM(signed_amount) OVER (ORDER BY seq) AS balance
          FROM entries WHERE supplier=:supplier ORDER BY seq DESC LIMIT :size OFFSET :offset""",params,postgres=postgres)
    for row in entries:
        row['signed_amount'] = str(row['signed_amount'])
        row['balance'] = str(row['balance'])
    return {'supplier':details,'entries':entries,'balance':str(due),'count':count,'page':page,'page_size':reports.PAGE_SIZE}


def invoice(db, company, user, receipt, data, *, postgres=False, scoped=False):
    if set(data) != {'amount','invoice_ref'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    return post_invoice(db,company,user,[receipt],data,postgres=postgres,scoped=scoped)


def consolidated_invoice(db, company, user, supplier, data, *, postgres=False, scoped=False):
    if set(data) != {'amount','invoice_ref','receipts'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    selected = data['receipts']
    if (not isinstance(selected,list) or not 1 <= len(selected) <= 30
            or any(not isinstance(item,str) or not 1 <= len(item) <= 120 for item in selected)
            or len(set(selected)) != len(selected)):
        raise core.Problem(400, 'invalid_invoice_receipts')
    supplier_details(db,company,supplier,postgres=postgres)
    return post_invoice(db,company,user,selected,data,supplier=supplier,postgres=postgres,scoped=scoped)


def post_invoice(db, company, user, selected, data, *, supplier=None, postgres=False, scoped=False):
    amount = core.integer(data,'amount',10**13)
    reference = core.field(data,'invoice_ref')
    slots = ','.join('?' for _ in selected)
    rows = st.rows(db, f"""SELECT r.id,r.supplier,l.invoice_receipt,q.invoiceable_qty
                             FROM supplier_receipts r LEFT JOIN supplier_invoice_receipts l
                               ON l.company=r.company AND l.receipt=r.id
                             JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
                            WHERE r.company=? AND r.id IN ({slots})""",(company,*selected),postgres=postgres)
    if len(rows) != len(selected) or (supplier is not None and any(row['supplier'] != supplier for row in rows)):
        raise core.Problem(404, 'supplier_receipt_not_found')
    if any(row['invoice_receipt'] is not None for row in rows):
        raise core.Problem(409, 'supplier_invoice_exists')
    if any(row['invoiceable_qty'] <= 0 for row in rows):
        raise core.Problem(409,'supplier_receipt_fully_returned')
    receipt = selected[0]
    st.insert(db,'supplier_invoices',('company','receipt','actor','amount','invoice_ref'),
              (company,receipt,user['id'],amount,reference),postgres=postgres,scoped=scoped)
    for item in selected:
        st.insert(db,'supplier_invoice_receipts',('company','receipt','invoice_receipt'),
                  (company,item,receipt),postgres=postgres,scoped=scoped)
    st.post_journal(db,company,'supplier_invoice',receipt,'PURCHASES_CLEARING','AP',amount,postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'supplier_invoice.posted',receipt,postgres=postgres)
    return {'id':receipt,'amount':amount}


def pay(db, company, user, supplier, data, *, postgres=False, scoped=False):
    if set(data) - {'amount','note'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    supplier_details(db, company, supplier,postgres=postgres)
    amount = core.integer(data,'amount',10**13)
    note = procurement.optional_text(data,'note',250)
    due = balance(db,company,supplier,postgres=postgres)
    if amount > due:
        raise core.Problem(409, 'supplier_payment_exceeds_balance')
    if postgres:
        from madar import postgres_write
        cash=postgres_write._cash_balance(db,company)
    else:
        cash=treasury.cash_balance(db,company)
    if amount > cash:
        raise core.Problem(409, 'insufficient_cash')
    payment = core.identifier()
    st.insert(db,'supplier_payments',('company','id','supplier','actor','amount','note'),
              (company,payment,supplier,user['id'],amount,note),postgres=postgres,scoped=scoped)
    st.post_journal(db,company,'supplier_payment',payment,'AP','CASH',amount,postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'supplier_payment.posted',payment,postgres=postgres)
    return {'id':payment,'balance':str(due-amount)}


def refund(db, company, user, supplier, data, *, postgres=False, scoped=False):
    if set(data) - {'amount','note'}:
        raise core.Problem(400, 'invalid_procurement_fields')
    supplier_details(db,company,supplier,postgres=postgres)
    amount = core.integer(data,'amount',10**13)
    note = procurement.optional_text(data,'note',250)
    due = balance(db,company,supplier,postgres=postgres)
    if amount > -due:
        raise core.Problem(409, 'supplier_refund_exceeds_credit')
    refund_id = core.identifier()
    st.insert(db,'supplier_refunds',('company','id','supplier','actor','amount','note'),
              (company,refund_id,supplier,user['id'],amount,note),postgres=postgres,scoped=scoped)
    st.post_journal(db,company,'supplier_refund',refund_id,'CASH','AP',amount,postgres=postgres,scoped=scoped)
    st.audit(db,company,user,'supplier_refund.posted',refund_id,postgres=postgres)
    return {'id':refund_id,'balance':str(due+amount)}


def overview(db, company, role, query, *, postgres=False):
    core.require_role(role, 'owner', 'accountant')
    try:
        fields = reports.query_fields(query, ('page','search','state'))
        page = int(fields.get('page','1'))
        search = fields.get('search','').strip()
        state = fields.get('state','all')
        if not 1 <= page <= 1_000_000 or len(search) > 120 or state not in ('all','due','credit','uninvoiced'):
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    params = dict(company=company,search=search)
    suppliers = {
        row['id']: dict(row) | {'uninvoiced_count':0,'uninvoiced_value':0}
        for row in st.rows(db,ENTRIES+"""
          , sums AS (
              SELECT supplier,SUM(CASE WHEN kind='supplier_invoice' THEN signed_amount ELSE 0 END) AS invoiced,
                     SUM(CASE WHEN kind='supplier_payment' THEN -signed_amount ELSE 0 END) AS paid,
                     SUM(CASE WHEN kind='supplier_return' THEN -signed_amount ELSE 0 END) AS credits,
                     SUM(CASE WHEN kind='supplier_refund' THEN signed_amount ELSE 0 END) AS refunded,
                     SUM(signed_amount) AS due
                FROM entries GROUP BY supplier
          )
          SELECT s.id,s.name,COALESCE(v.invoiced,0) AS invoiced,COALESCE(v.paid,0) AS paid,COALESCE(v.credits,0) AS credits,COALESCE(v.refunded,0) AS refunded,COALESCE(v.due,0) AS due
            FROM suppliers s LEFT JOIN sums v ON v.supplier=s.id
           WHERE s.company=:company AND instr(lower(s.name),lower(:search))>0
           ORDER BY due DESC,s.name,s.id""",params,postgres=postgres)
    }
    for receipt in st.rows(db,"""
        SELECT r.supplier,q.invoiceable_qty AS qty,r.unit_cost FROM supplier_receipts r
        JOIN suppliers s ON s.company=r.company AND s.id=r.supplier
        JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
        LEFT JOIN supplier_invoice_receipts i ON i.company=r.company AND i.receipt=r.id
        WHERE r.company=:company AND instr(lower(s.name),lower(:search))>0 AND i.receipt IS NULL AND q.invoiceable_qty>0""",params,postgres=postgres):
        row = suppliers[receipt['supplier']]
        row['uninvoiced_count'] += 1
        row['uninvoiced_value'] += receipt['qty']*receipt['unit_cost']
    rows = list(suppliers.values())
    if state == 'due':
        rows = [row for row in rows if row['due']>0]
    elif state == 'credit':
        rows = [row for row in rows if row['due']<0]
    elif state == 'uninvoiced':
        rows = [row for row in rows if row['uninvoiced_count']]
    totals = {
        'invoiced':str(sum(row['invoiced'] for row in rows)),
        'paid':str(sum(row['paid'] for row in rows)),
        'credits':str(sum(row['credits'] for row in rows)),
        'refunded':str(sum(row['refunded'] for row in rows)),
        'supplier_credit':str(sum(max(-row['due'],0) for row in rows)),
        'due':str(sum(max(row['due'],0) for row in rows)),
        'uninvoiced_count':sum(row['uninvoiced_count'] for row in rows),
        'uninvoiced_value':str(sum(row['uninvoiced_value'] for row in rows)),
    }
    first = (page-1)*reports.PAGE_SIZE
    items = rows[first:first+reports.PAGE_SIZE]
    for item in items:
        for field in ('invoiced','paid','credits','refunded','due','uninvoiced_value'):
            item[field] = str(item[field])
    return {'items':items,'totals':totals,'count':len(rows),'page':page,'page_size':reports.PAGE_SIZE}


def uninvoiced_receipts(db, company, role, supplier, query, *, postgres=False):
    core.require_role(role, 'owner','accountant')
    supplier_details(db,company,supplier,postgres=postgres)
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page','1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400,'invalid_report_filter') from None
    scope = """
      FROM supplier_receipts r JOIN products p ON p.company=r.company AND p.id=r.product
      JOIN supplier_receipt_quantities q ON q.company=r.company AND q.id=r.id
      LEFT JOIN supplier_invoice_receipts i ON i.company=r.company AND i.receipt=r.id
      WHERE r.company=? AND r.supplier=? AND i.receipt IS NULL AND q.invoiceable_qty>0
    """
    count = st.scalar(db,'SELECT COUNT(*) '+scope,(company,supplier),postgres=postgres)
    rows = st.rows(db,'SELECT r.id,q.invoiceable_qty AS qty,r.unit_cost,r.created,r.supplier_ref,p.name AS product '+scope+
                     ' ORDER BY r.rowid DESC LIMIT ? OFFSET ?',(company,supplier,reports.PAGE_SIZE,(page-1)*reports.PAGE_SIZE),postgres=postgres)
    for row in rows:
        row['total_cost'] = str(row['qty']*row['unit_cost'])
    return {'items':rows,'count':count,'page':page,'page_size':reports.PAGE_SIZE}
