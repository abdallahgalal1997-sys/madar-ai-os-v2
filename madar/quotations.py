from madar import core, fieldwork, paper, reports

QUOTE_FIELDS = """SELECT q.id,q.number,q.customer,q.product,q.qty,q.unit_price,
                          COALESCE(q.commercial_total,q.qty*q.unit_price) AS total,q.issued_date,q.valid_until,q.status,q.order_id,q.commercial_total,
                          c.name AS customer_name,p.name AS product_name,c.rep
                     FROM quotations q JOIN customers c ON c.company=q.company AND c.id=q.customer
                     JOIN products p ON p.company=q.company AND p.id=q.product"""


def lifecycle(quote):
    if quote['status'] == 'issued' and quote['valid_until'] and quote['valid_until'] < fieldwork.today().isoformat():
        return 'expired'
    return quote['status']


def workspace(db, company, user, role, customer=None, limit=-1):
    rep = user['id'] if role == 'rep' else None
    filters = """ WHERE q.company=? AND (? IS NULL OR c.rep=?)
                   AND (? IS NULL OR q.customer=?) ORDER BY q.number DESC LIMIT ?"""
    records = core.rows(db, QUOTE_FIELDS + filters, company, rep, rep, customer, customer, limit)
    for item in records:
        item.pop('rep')
        item['status'] = lifecycle(item)
    return records


def permitted_quote(db, company, user, role, quote_id):
    quote = core.one(db, QUOTE_FIELDS + ' WHERE q.company=? AND q.id=?', company, quote_id)
    if quote is None or (role == 'rep' and quote['rep'] != user['id']):
        raise core.Problem(404, 'quotation_not_found')
    return quote


def valid_until(expiry, today):
    if expiry is None or expiry == '':
        return None
    try:
        if not isinstance(expiry, str) or reports.date_option(expiry) < today:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_quotation_expiry') from None
    return expiry


def create(db, company, user, role, data, *, quoted_price=None, commercial_total=None):
    if set(data) - {'customer','product','qty','valid_until'}:
        raise core.Problem(400, 'invalid_quotation_fields')
    customer = core.field(data, 'customer')
    core.permitted_customer(db, company, user, role, customer)
    product = core.sale_product(db,company,core.field(data,'product'))
    qty = core.integer(data, 'qty', 10000)
    today = fieldwork.today()
    expiry = valid_until(data.get('valid_until'), today)
    from madar.commercial import resolve_price
    unit_price = resolve_price(db,company,customer,product) if quoted_price is None else quoted_price
    identifier = core.identifier()
    number = core.one(db, 'SELECT COALESCE(MAX(number),0)+1 AS next FROM quotations WHERE company=?', company)['next']
    db.execute("""INSERT INTO quotations(company,id,number,customer,product,actor,qty,unit_price,issued_date,valid_until,status,commercial_total)
                  VALUES (?,?,?,?,?,?,?,?,?,?,'issued',?)""",
               (company, identifier, number, customer, product['id'], user['id'], qty, unit_price,
                today.isoformat(), expiry, commercial_total))
    core.audit(db, company, user['id'], 'quotation.created', identifier, {'customer':customer})
    return {'id':identifier, 'number':number, 'total':qty * unit_price if commercial_total is None else commercial_total}


def advance(db, company, user, role, quote_id, action, data):
    allowed = {'stock_source','expected_delivery_on'} if action == 'convert' else set()
    if set(data) - allowed:
        raise core.Problem(400, 'invalid_quotation_fields')
    quote = permitted_quote(db, company, user, role, quote_id)
    status = lifecycle(quote)
    if action == 'convert' and status != 'issued':
        raise core.Problem(409, 'quotation_expired' if status == 'expired' else 'quotation_closed')
    if action == 'void' and status not in ('issued','expired'):
        raise core.Problem(409, 'quotation_closed')
    order_id = None
    if action == 'convert':
        fields = {key:quote[key] for key in ('customer', 'product', 'qty')}
        order = core.create_order(db, company, user, role, {**fields, **data}, quoted_price=quote['unit_price'],commercial_total=quote['commercial_total'])
        order_id = order['id']
    target = 'converted' if action == 'convert' else 'void'
    db.execute('UPDATE quotations SET status=?,order_id=? WHERE company=? AND id=?',
               (target, order_id, company, quote_id))
    core.audit(db, company, user['id'], 'quotation.' + target, quote_id, {'quotation':quote_id,'order':order_id})
    return {'id':quote_id, 'status':target, 'order_id':order_id}


def document(db, company, user, role, quote_id, *, check_branding=None, check_quote=None):
    quote = permitted_quote(db, company, user, role, quote_id)
    if check_quote is not None:
        quote = check_quote(dict(quote))
    status = {'issued':'ساري', 'converted':'تم تحويله لطلب', 'void':'ملغى', 'expired':'منتهي الصلاحية'}[lifecycle(quote)]
    details = [('العميل',quote['customer_name']),('التاريخ',quote['issued_date']),
               ('صالح حتى',quote['valid_until'] or '—'),('الحالة',status)]
    body = paper.table(('الصنف','الكمية','سعر الوحدة','الإجمالي'), [
        (quote['product_name'],quote['qty'],paper.money(quote['unit_price']),paper.money(quote['total']))
    ])
    return paper.document(db, company, f"عرض سعر رقم {quote['number']}", details, body, check_branding=check_branding)
