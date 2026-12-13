from madar import core, customer_statements, paper, reports

ENTRY_LABELS = {
    'invoice':'فاتورة بيع',
    'receipt':'تحصيل',
    'sale_return':'مرتجع بيع',
    'customer_refund':'رد نقدي للعميل', 'opening_balance':'رصيد افتتاحي / تصحيح',
}


def balances_at_entry(db, company, customer, kind, reference):
    entry = core.one(db, """SELECT a.debit,a.credit,a.posted_at,
                                (SELECT COALESCE(SUM(b.debit-b.credit),0) FROM account_entries b
                                  WHERE b.company=a.company AND b.customer=a.customer AND b.sequence<a.sequence) AS previous
                             FROM account_entries a
                            WHERE a.company=? AND a.customer=? AND a.kind=? AND a.ref=?""",
                     company, customer, kind, reference)
    if entry is None:
        raise core.Problem(404, 'document_not_posted')
    return entry


def line_table(product, quantity, amount):
    return paper.table(('الصنف','الكمية','سعر الوحدة','الإجمالي'),
                       [(product,quantity,paper.money(amount // quantity),paper.money(amount))])


def invoice_day_summary(db, company, customer, posted_at):
    if not posted_at:
        raise core.Problem(409, 'invoice_date_unavailable')
    day = paper.dated(posted_at).split(' ', 1)[0]
    _, _, start, end = reports.cairo_period({'from': day})
    row = core.one(db, """SELECT COALESCE(SUM(CASE WHEN kind='receipt' AND posted_at>=? AND posted_at<?
                                                 THEN credit END),0) AS collected,
                                 COALESCE(SUM(CASE WHEN posted_at<? THEN debit-credit END),0) AS balance,
                                 COUNT(CASE WHEN posted_at IS NULL THEN 1 END) AS undated
                            FROM account_entries WHERE company=? AND customer=?""",
                   start, end, end, company, customer)
    balance = 'التاريخ ناقص لبعض الحركات' if row['undated'] else paper.balance(row['balance'])
    return [('تحصيلات العميل في يوم الفاتورة',paper.money(row['collected'])),
            ('رصيد حساب العميل حتى آخر حركة في يوم الفاتورة',balance)]


def invoice(db, company, user, role, order_id, *, with_day_summary=False, check_branding=None):
    order = core.permitted_order(db, company, user, role, order_id)
    entry = balances_at_entry(db, company, order['customer'], 'invoice', order_id)
    customer = core.permitted_customer(db, company, user, role, order['customer'])
    product = core.one(db, 'SELECT name FROM products WHERE company=? AND id=?', company, order['product'])
    details = [('مرجع الطلب',order_id),('العميل',customer['name']),('وقت إصدار الفاتورة',paper.dated(entry['posted_at']))]
    summary = [('إجمالي الفاتورة',paper.money(entry['debit'])),
               ('رصيد العميل قبل الفاتورة',paper.balance(entry['previous'])),
               ('رصيد العميل بعد الفاتورة وقت الإصدار',paper.balance(entry['previous'] + entry['debit']))]
    if with_day_summary:
        summary.extend(invoice_day_summary(db, company, order['customer'], entry['posted_at']))
    return paper.document(db, company, 'فاتورة بيع', details,
                          line_table(product['name'],order['qty'],entry['debit']), summary, check_branding=check_branding)


def sale_return(db, company, user, role, return_id, *, check_branding=None):
    returned = core.one(db, """SELECT order_id,qty,status,sellable_qty FROM sales_returns
                               WHERE company=? AND id=?""", company, return_id)
    if returned is None:
        raise core.Problem(404, 'document_not_posted')
    order = core.permitted_order(db, company, user, role, returned['order_id'])
    if returned['status'] != 'received':
        raise core.Problem(404, 'document_not_posted')
    entry = balances_at_entry(db, company, order['customer'], 'sale_return', return_id)
    customer = core.permitted_customer(db, company, user, role, order['customer'])
    product = core.one(db, 'SELECT name FROM products WHERE company=? AND id=?', company, order['product'])
    return paper.document(db, company, 'مرتجع بيع',
                          *return_content(return_id, returned, customer['name'], product['name'], entry),
                          check_branding=check_branding)


def return_content(return_id, returned, customer, product, entry):
    details = [('مرجع المرتجع',return_id),('مرجع الطلب الأصلي',returned['order_id']),('العميل',customer),
               ('وقت الاستلام',paper.dated(entry['posted_at'])),
               ('صالح للبيع',returned['sellable_qty']),('تالف',returned['qty']-returned['sellable_qty'])]
    summary = [('قيمة المرتجع',paper.money(entry['credit'])),
               ('رصيد العميل قبل المرتجع',paper.balance(entry['previous'])),
               ('رصيد العميل بعد استلام المرتجع',paper.balance(entry['previous']-entry['credit']))]
    return details, line_table(product,returned['qty'],entry['credit']), summary


def statement(db, company, user, role, customer_id, *, query='', check_branding=None):
    account = customer_statements.read(db, company, user, role, customer_id, query)
    details, body, summary = statement_content(account)
    return paper.document(db, company, 'كشف حساب عميل', details, body, summary, check_branding=check_branding)


def statement_content(account):
    entries = account['entries']
    period = account.get('period')

    def dated_balance(value):
        return paper.balance(value) if value is not None else '—'
    if entries:
        body = paper.table(('الوقت','الحركة','المرجع','مدين','دائن','الرصيد بعد الحركة'), [
            (paper.dated(entry['posted_at']), ENTRY_LABELS[entry['kind']], entry['ref'],
             paper.money(entry['debit']) if entry['debit'] else '—',
             paper.money(entry['credit']) if entry['credit'] else '—', dated_balance(entry['balance']))
            for entry in entries
        ])
    else:
        body = '<p>مفيش حركات مسجّلة في الفترة.</p>' if period else '<p>مفيش حركات مسجّلة على الحساب.</p>'
    details = [('العميل',account['customer']['name'])]
    summary = [('إجمالي المدين',paper.money(sum(entry['debit'] for entry in entries))),
               ('إجمالي الدائن',paper.money(sum(entry['credit'] for entry in entries)))]
    if period:
        details.extend([('من تاريخ',period['from']),('إلى تاريخ',period['to'])])
        summary.insert(0, ('رصيد أول الفترة',dated_balance(period['opening'])))
        summary.append(('رصيد آخر الفترة',dated_balance(account['balance'])))
        if period['undated']:
            details.append(('حركات دون تاريخ ترحيل',period['undated']))
    else:
        summary.append(('رصيد العميل الحالي',paper.balance(account['balance'])))
    return details, body, summary
