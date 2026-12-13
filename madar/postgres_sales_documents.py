"""Authorized posted document projection, sharing legacy print rendering."""
from madar import core, paper, postgres_storage as pg, postgres_statements, sales_documents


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
    return 'فاتورة بيع موحدة M-'+str(header['number']),(details,body,summary)
