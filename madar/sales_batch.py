"""Atomic multi-product entry using the existing single-product document contracts."""
from madar import core, quotations, commercial


def create(db, company, user, role, data, kind):
    allowed = {'customer', 'lines', 'stock_source', 'expected_delivery_on'} if kind == 'orders' else {'customer', 'lines', 'valid_until'}
    if set(data) - allowed or not isinstance(data.get('lines'), list) or not 1 <= len(data['lines']) <= 30:
        raise core.Problem(400, 'invalid_sales_batch')
    common = {k:v for k,v in data.items() if k != 'lines'}
    core.permitted_customer(db, company, user, role, core.field(common, 'customer'))
    seen = set()
    lines = []
    for line in data['lines']:
        if not isinstance(line, dict) or set(line) != {'product','qty','expected_unit_price'}:
            raise core.Problem(400, 'invalid_sales_batch')
        product = core.sale_product(db, company, core.field(line, 'product'))
        qty = core.integer(line, 'qty', 10000)
        if product['id'] in seen:
            raise core.Problem(400, 'duplicate_sales_product')
        price = commercial.resolve_price(db,company,common['customer'],product)
        if type(line['expected_unit_price']) is not int or line['expected_unit_price'] != price:
            raise core.Problem(409, 'sales_price_changed')
        seen.add(product['id'])
        lines.append(({'product':product['id'], 'qty':qty}, price))
    # Caller owns the transaction and the command idempotency record. No partial commits.
    handler = core.create_order if kind == 'orders' else quotations.create
    documents = [handler(db, company, user, role, {**common, **line}) for line, price in lines]
    return {'documents':documents, 'count':len(documents), 'total':sum(line['qty']*price for line, price in lines)}
