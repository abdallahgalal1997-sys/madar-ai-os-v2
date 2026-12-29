"""Authorized posted document projection, sharing legacy print rendering."""
from datetime import datetime

from madar import core, paper, postgres_storage as pg, postgres_statements, reports, sales_documents


def posted_day_summary(account, matched):
    """Full posted customer statement; Cairo dates, amounts in integer minor units."""
    labels = ('الرصيد بداية اليوم','فواتير اليوم','تحصيلات اليوم المسجلة',
              'مرتجعات اليوم','صافي حركات أخرى','الرصيد حتى آخر حركة في اليوم')
    unavailable = [(label,'غير متاح') for label in labels]
    def day(entry):
        stamp = entry.get('posted_at')
        if not isinstance(stamp, datetime) or stamp.tzinfo is None or stamp.utcoffset() is None:
            return None
        return stamp.astimezone(reports.CAIRO).date()
    invoice_days = {day(entry) for entry in matched}
    if len(invoice_days) != 1 or None in invoice_days:
        return unavailable
    invoice_day = invoice_days.pop()
    opening = invoices = receipts = returns = other = total = 0
    for entry in account['entries']:
        when = day(entry)
        debit, credit = entry['debit'], entry['credit']
        if when is None or type(debit) is not int or type(credit) is not int or min(debit,credit)<0:
            return unavailable
        net = debit-credit
        total += net
        if when < invoice_day:
            opening += net
        elif when == invoice_day:
            if entry['kind']=='invoice':
                invoices += net
            elif entry['kind']=='receipt':
                receipts -= net
            elif entry['kind'] in ('sale_return','return','sales_return'):
                returns -= net
            else:
                other += net
    if type(account['balance']) is not int or total != account['balance']:
        return unavailable
    closing = opening + invoices - receipts - returns + other
    values = (paper.balance(opening),paper.money(invoices),paper.money(receipts),
              paper.money(returns),paper.balance(other),paper.balance(closing))
    return list(zip(labels,values))


def read_order(db,company,document,rep):
    header=pg.one(db,'''SELECT d.id,d.number,d.customer,c.name AS customer_name,d.created,d.receipt_id
        FROM sales_documents d JOIN customers c ON c.company=d.company AND c.id=d.customer
        WHERE d.company=%s AND d.id=%s AND d.kind='orders' AND (%s::text IS NULL OR c.rep=%s)''',company,document,rep,rep)
    if not header:raise core.Problem(404,'sales_document_not_found')
    lines=pg.rows(db,'''SELECT o.id,o.customer,o.product,p.name,o.qty,o.total,o.status,o.stage,
        l.list_price,l.discount_per_unit,l.sale_unit AS unit,l.pack_size,
        COALESCE(l.paid_qty,o.qty) AS paid_qty,l.bonus_qty,l.allocated_discount,l.price_tier
        FROM sales_document_lines l JOIN orders o ON o.company=l.company AND o.id=l.order_id
        JOIN products p ON p.company=o.company AND p.id=o.product
        WHERE l.company=%s AND l.document=%s ORDER BY l.position''',company,document)
    if not lines or any(row['customer']!=header['customer'] for row in lines):
        raise core.Problem(409,'document_integrity_error')
    if any(row['status']!='invoiced' for row in lines):raise core.Problem(404,'document_not_posted')
    header['kind']='orders';header['status']='invoiced';header['lines']=lines
    header['created']=header['created'].isoformat()
    header['total']=sum(row['total'] for row in lines)
    header['receipt_amount']=0
    account=postgres_statements.statement(db,company,{'id':header['customer']})
    entries=account['entries']
    refs={row['id']:row['total'] for row in lines}
    matched=[row for row in entries if row['kind']=='invoice' and row['ref'] in refs]
    if len(matched)!=len(refs) or {row['ref']:row['debit'] for row in matched}!=refs:
        raise core.Problem(409,'document_integrity_error')
    if header['receipt_id']:
        receipts=[row for row in entries if row['kind']=='receipt' and row['ref']==header['receipt_id']]
        if len(receipts)!=1:raise core.Problem(409,'document_integrity_error')
        header['receipt_amount']=receipts[0]['credit']
    first=matched[0]
    previous=first['balance']-first['debit']
    details,body,summary=sales_documents.document_content(header)
    summary.extend([('الحساب السابق',paper.balance(previous)),('تحصيل مصاحب',paper.money(header['receipt_amount'])),
                    ('الرصيد بعد الإصدار والتحصيل المصاحب',paper.balance(previous+header['total']-header['receipt_amount']))])
    summary.extend(posted_day_summary(account, matched))
    summary.append(('الرصيد الحالي (قد يشمل أيامًا لاحقة)',paper.balance(account['balance'])))
    return 'فاتورة بيع موحدة M-'+str(header['number']),(details,body,summary)
