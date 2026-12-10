"""Reconcile sale and return documents with the customer ledger and stock location."""
from collections import defaultdict
from sqlite3 import Row


def source_returns(db):
    documents = defaultdict(dict)
    quantities = defaultdict(int)
    rows = db.execute("""
        SELECT r.company,r.id,r.order_id,o.customer,o.product,r.qty,r.sellable_qty,
               r.qty-r.sellable_qty AS damaged_qty,r.amount,j.amount AS journal_amount,r.status,r.stock_rep,
               r.received_at,o.qty AS ordered,o.total AS order_total,o.status AS order_status,
               m.role AS rep_role
        FROM sales_returns r JOIN orders o ON o.company=r.company AND o.id=r.order_id
        LEFT JOIN journal j ON j.company=r.company AND j.kind='sale_return' AND j.ref=r.id
        LEFT JOIN members m ON m.company=r.company AND m.user_id=r.stock_rep
    """)
    rows.row_factory = Row
    for row in rows:
        receipt = dict(row)
        company,identifier = receipt.pop('company'),receipt.pop('id')
        ordered,total,status = (receipt.pop(k) for k in ('ordered','order_total','order_status'))
        qty = receipt['qty']
        if (status!='invoiced' or not 0 < qty <= ordered or receipt['amount'] != total*qty//ordered
                or receipt['stock_rep'] is not None and receipt['rep_role']!='rep'):
            raise ValueError('Return amount, sale reference or custody destination is invalid.')
        received_at = receipt.pop('received_at')
        receipt.pop('rep_role')
        sellable = receipt['sellable_qty']
        if receipt['status']=='received':
            if (received_at is None or type(sellable) is not int or not 0 <= sellable <= qty
                    or receipt['journal_amount']!=receipt['amount']):
                raise ValueError('Received return stock or journal amount is invalid.')
        elif any(receipt[k] is not None for k in ('sellable_qty','stock_rep','journal_amount')) or received_at is not None:
            raise ValueError('An unreceived return cannot affect stock or the customer account.')
        if receipt['status']!='rejected':
            key = company,receipt['order_id']
            quantities[key] += qty
            if quantities[key]>ordered:
                raise ValueError('Cumulative return quantity exceeds the original sale.')
        documents[company][identifier] = receipt
    return documents


def validate_custody_orders(db):
    if db.execute("""
        SELECT 1 FROM orders o LEFT JOIN members m ON m.company=o.company AND m.user_id=o.stock_rep
        WHERE o.stock_rep IS NOT NULL AND (m.role IS NULL OR m.role<>'rep')
        LIMIT 1
    """).fetchone():
        raise ValueError('A custody sale requires a representative in the same company.')
