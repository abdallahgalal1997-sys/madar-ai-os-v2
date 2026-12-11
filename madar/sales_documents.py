"""Unified commercial documents over legacy line-level accounting contracts.
All commands run inside the server's existing atomic/idempotent transaction.
"""
from madar import core, quotations, paper, print_documents, commercial


def _header(db, company, user, kind, customer, source=None):
    ident = core.identifier()
    number = core.one(db, 'SELECT COALESCE(MAX(number),0)+1 AS n FROM sales_documents WHERE company=? AND kind=?',company,kind)['n']
    db.execute('INSERT INTO sales_documents(company,id,kind,number,customer,actor,source_quote) VALUES (?,?,?,?,?,?,?)',
               (company,ident,kind,number,customer,user['id'],source))
    return ident


def _line(db, company, ident, position, kind, child, line):
    db.execute('''INSERT INTO sales_document_lines (company,document,position,order_id,quote_id,list_price,discount_per_unit,sale_unit,pack_size,paid_qty,bonus_qty,allocated_discount,price_tier) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
               (company,ident,position,child if kind=='orders' else None,child if kind=='quotations' else None,
                line['list_price'],line['discount_per_unit'],line['unit'],line['pack_size'],line['paid_qty'],line['bonus_qty'],line['allocated_discount'],line['price_tier']))


def _receipt(db, company, user, role, ident, customer, amount):
    if amount is not None:
        result=core.receive(db,company,user,role,customer,{'amount':amount})
        db.execute('UPDATE sales_documents SET receipt_id=? WHERE company=? AND id=?',(result['id'],company,ident))


def create(db, company, user, role, data, kind):
    allowed={'customer','lines','stock_source','expected_delivery_on','receipt_amount'} if kind=='orders' else {'customer','lines','valid_until'}
    allowed.add('document_discount')
    if set(data)-allowed or not isinstance(data.get('lines'),list) or not 1<=len(data['lines'])<=30:
        raise core.Problem(400,'invalid_sales_batch')
    customer=core.permitted_customer(db,company,user,role,core.field(data,'customer'))['id']
    common={k:v for k,v in data.items() if k not in ('lines','receipt_amount','document_discount')}
    flow=core.current_flow(db,company)
    if 'receipt_amount' in data and (flow['approval'] or flow['fulfillment']):
        raise core.Problem(409,'sales_receipt_requires_invoice')
    ident=_header(db,company,user,kind,customer)
    prepared=commercial.prepare(db,company,customer,role,data['lines'],data.get('document_discount',0))
    for pos,line in enumerate(prepared,1):
        fields={**common,'product':line['product'],'qty':line['qty']}
        price=line['list_price']-line['discount_per_unit']
        result=(core.create_order(db,company,user,role,fields,quoted_price=price,commercial_total=line['total']) if kind=='orders' else
                quotations.create(db,company,user,role,fields,quoted_price=price,commercial_total=line['total']))
        _line(db,company,ident,pos,kind,result['id'],line)
    _receipt(db,company,user,role,ident,customer,data.get('receipt_amount'))
    core.audit(db,company,user['id'],'sales_document.created',ident)
    return read(db,company,user,role,ident)


def read(db,company,user,role,ident):
    h=core.one(db,'SELECT * FROM sales_documents WHERE company=? AND id=?',company,ident)
    if h is None: raise core.Problem(404,'sales_document_not_found')
    customer=core.permitted_customer(db,company,user,role,h['customer'])
    lines=[]
    for link in core.rows(db,'SELECT * FROM sales_document_lines WHERE company=? AND document=? ORDER BY position',company,ident):
        child=link['order_id'] or link['quote_id']
        if h['kind']=='orders':
            item=core.permitted_order(db,company,user,role,child)
            state=item['stage'] if item['status']=='waiting' and item['stage'] else item['status']
        else:
            item=quotations.permitted_quote(db,company,user,role,child)
            state=quotations.lifecycle(item)
        name=core.one(db,'SELECT name FROM products WHERE company=? AND id=?',company,item['product'])['name']
        lines.append({'id':child,'product':item['product'],'name':name,'qty':item['qty'],'total':item['total'],
                      'list_price':link['list_price'],'discount_per_unit':link['discount_per_unit'],'unit':link['sale_unit'],'pack_size':link['pack_size'],
                      'paid_qty':link['paid_qty'] if link['paid_qty'] is not None else item['qty'],'bonus_qty':link['bonus_qty'],
                      'allocated_discount':link['allocated_discount'],'price_tier':link['price_tier'],'status':state})
    states={l['status'] for l in lines}
    receipt=core.one(db,'SELECT amount FROM receipts WHERE company=? AND id=?',company,h['receipt_id']) if h['receipt_id'] else None
    return {'id':ident,'number':h['number'],'kind':h['kind'],'customer':h['customer'],'customer_name':customer['name'],
            'created':h['created'],'source_quote':h['source_quote'],'receipt_id':h['receipt_id'],'receipt_amount':receipt['amount'] if receipt else 0,
            'status':next(iter(states)) if len(states)==1 else 'mixed','lines':lines,'total':sum(l['total'] for l in lines)}


def workspace(db,company,user,role):
    rep=user['id'] if role=='rep' else None
    docs=core.rows(db,'''SELECT d.id FROM sales_documents d JOIN customers c ON c.company=d.company AND c.id=d.customer
                        WHERE d.company=? AND (? IS NULL OR c.rep=?) ORDER BY d.rowid DESC''',company,rep,rep)
    return [read(db,company,user,role,d['id']) for d in docs]


def for_child(db,company,kind,child):
    col='order_id' if kind=='orders' else 'quote_id'
    row=core.one(db,f'SELECT document FROM sales_document_lines WHERE company=? AND {col}=?',company,child)
    return row['document'] if row else None


def advance(db,company,user,role,ident,action,data):
    doc=read(db,company,user,role,ident)
    if doc['kind']=='quotations':
        if action not in ('convert','void'): raise core.Problem(400,'invalid_sales_action')
        new=_header(db,company,user,'orders',doc['customer'],ident) if action=='convert' else None
        for pos,line in enumerate(doc['lines'],1):
            result=quotations.advance(db,company,user,role,line['id'],action,data)
            if new: _line(db,company,new,pos,'orders',result['order_id'],line)
        return read(db,company,user,role,new or ident)
    if action not in ('approve','ready','ship','deliver','cancel','delivery-schedule'): raise core.Problem(400,'invalid_sales_action')
    if action not in ('deliver','delivery-schedule') and data: raise core.Problem(400,'invalid_sales_action')
    for line in doc['lines']:
        child=line['id']; order=core.permitted_order(db,company,user,role,child)
        if action=='approve': core.approve_order(db,company,user,role,child)
        elif action=='delivery-schedule': core.reschedule_delivery(db,company,user,role,order,data)
        elif action=='deliver': core.deliver_order(db,company,user,role,order,{k:v for k,v in data.items() if k!='receipt_amount'})
        else: core.advance_order(db,company,user,role,child,action)
    if action=='deliver': _receipt(db,company,user,role,ident,doc['customer'],data.get('receipt_amount'))
    core.audit(db,company,user['id'],'sales_document.'+action,ident)
    return read(db,company,user,role,ident)


def document(db,company,user,role,ident,*,check_branding=None,with_day_summary=False):
    doc=read(db,company,user,role,ident)
    quote=doc['kind']=='quotations'
    if not quote and doc['status']!='invoiced': raise core.Problem(404,'document_not_posted')
    title=('عرض سعر موحد' if quote else 'فاتورة بيع موحدة')+' M-'+str(doc['number'])
    expiry = quotations.permitted_quote(db,company,user,role,doc['lines'][0]['id'])['valid_until'] if quote else None
    details, body, summary = document_content(doc, expiry)
    if not quote:
        first=print_documents.balances_at_entry(db,company,doc['customer'],'invoice',doc['lines'][0]['id'])
        summary.extend([('الحساب السابق',paper.balance(first['previous'])),('تحصيل مصاحب',paper.money(doc['receipt_amount'])),('الرصيد بعد الإصدار والتحصيل المصاحب',paper.balance(first['previous']+doc['total']-doc['receipt_amount']))])
        if with_day_summary: summary.extend(print_documents.invoice_day_summary(db,company,doc['customer'],first['posted_at']))
    return paper.document(db,company,title,details,body,summary,check_branding=check_branding)


def document_content(doc, expiry=None):
    details=[('العميل',doc['customer_name']),('المرجع',doc['id']),('تاريخ الإنشاء',paper.dated(doc['created']))]
    if doc['kind']=='quotations':
        states = {'issued':'ساري','expired':'منتهي','void':'ملغى','converted':'محول'}
        details.extend([('صالح حتى',expiry or '—'),('الحالة',states.get(doc['status'],doc['status']))])
    body=paper.table(('الصنف','الكمية المدفوعة','بونص (قطعة)','سعر القطعة','خصم القطعة','خصم المستند','الصافي'),[(l['name'],str(l['paid_qty']//l['pack_size'])+(' كرتونة' if l['unit']=='carton' else ' قطعة'),l['bonus_qty'],paper.money(l['list_price']),paper.money(l['discount_per_unit']),paper.money(l['allocated_discount']),paper.money(l['total'])) for l in doc['lines']])
    return details,body,[('إجمالي المستند',paper.money(doc['total']))]
