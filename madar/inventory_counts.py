from madar import core, inventory_ledger, reports, stock_custody


# Counts at each location supersede earlier counts of the same product at that location.
LATEST = """c.rowid=(SELECT MAX(prior.rowid) FROM inventory_counts prior
                       WHERE prior.company=c.company AND prior.product=c.product AND prior.stock_rep IS c.stock_rep)"""


def custody_scope(db, company, user, role, rep):
    return stock_custody.validate_location(db, company, rep, user['id'] if role == 'rep' else None)


def position(db, company, product, rep=None):
    if rep is not None:
        if core.one(db, 'SELECT 1 FROM products WHERE company=? AND id=?', company, product) is None:
            raise core.Problem(404, 'product_not_found')
        balance = stock_custody.position(db, company, product, rep)
        revision = db.execute(inventory_ledger.TIMELINE + 'SELECT COUNT(*) FROM timeline',
                              dict(company=company, product=product, rep=rep, location=rep, seed=0, created=None)).fetchone()[0]
        return {'expected': balance['stock'], 'reserved': balance['reserved'], 'movement_revision': revision}

    row = core.one(db, """SELECT main.stock AS expected,main.reserved,
        (SELECT COUNT(*) FROM orders o JOIN moves m ON m.company=o.company AND m.order_id=o.id
          WHERE o.company=p.company AND o.product=p.id)
        + (SELECT COUNT(*) FROM orders o JOIN sales_returns r ON r.company=o.company AND r.order_id=o.id
          WHERE o.company=p.company AND o.product=p.id AND r.status='received')
        + (SELECT COUNT(*) FROM inventory_counts c JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
          WHERE c.company=p.company AND c.product=p.id AND c.stock_rep IS NULL AND r.decision='adjust')
        + (SELECT COUNT(*) FROM supplier_receipts r
          WHERE r.company=p.company AND r.product=p.id)
        + (SELECT COUNT(*) FROM supplier_returns t JOIN supplier_receipts r ON r.company=t.company AND r.id=t.receipt
          WHERE r.company=p.company AND r.product=p.id)
        + (SELECT COUNT(*) FROM unbilled_supplier_returns t JOIN supplier_receipts r ON r.company=t.company AND r.id=t.receipt
          WHERE r.company=p.company AND r.product=p.id) + (SELECT COUNT(*) FROM stock_transfers t
          WHERE t.company=p.company AND t.product=p.id AND t.status='posted')
        + (SELECT COUNT(*) FROM stock_dispatch_movements m
              JOIN stock_transfers t ON t.company=m.company AND t.id=m.transfer
            WHERE t.company=p.company AND t.product=p.id AND m.kind='recover') AS movement_revision
        FROM products p JOIN main_stock main ON main.company=p.company AND main.product=p.id WHERE p.company=? AND p.id=?""", company, product)
    if row is None:
        raise core.Problem(404, 'product_not_found')
    return dict(row)


def adjustment_block(count, snapshot):
    if not count['latest'] or (count['movement_revision'], count['expected']) != (
            snapshot['movement_revision'], snapshot['expected']):
        return 'inventory_count_stale'
    if count['counted'] < snapshot['reserved']:
        return 'inventory_count_reserved'
    return None


def page_number(query):
    try:
        fields = reports.query_fields(query, ('page',))
        page = int(fields.get('page', '1'))
        if not 1 <= page <= 1_000_000:
            raise ValueError()
    except ValueError:
        raise core.Problem(400, 'invalid_report_filter') from None
    return page


def workspace(db, company, role, product, query, rep=None):
    if rep is None:
        core.require_role(role, 'owner', 'accountant')
    page = page_number(query)
    snapshot = position(db, company, product, rep)
    items = core.rows(db, f"""SELECT c.id,c.expected,c.counted,c.counted-c.expected AS difference,
                                   c.note,c.created,u.email,c.movement_revision,
                                   {LATEST} AS latest,
                                   r.decision,r.reason AS review_reason,r.created AS reviewed_at,reviewer.email AS reviewer
                              FROM inventory_counts c JOIN users u ON u.id=c.actor
                              LEFT JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
                              LEFT JOIN users reviewer ON reviewer.id=r.reviewer
                             WHERE c.company=? AND c.product=? AND c.stock_rep IS ?
                             ORDER BY c.rowid DESC LIMIT ? OFFSET ?""",
                      company, product, rep, reports.PAGE_SIZE, (page-1)*reports.PAGE_SIZE)
    count = db.execute('SELECT COUNT(*) FROM inventory_counts WHERE company=? AND product=? AND stock_rep IS ?',
                       (company, product, rep)).fetchone()[0]
    for item in items:
        if (role == 'owner' or rep is not None) and item['difference'] and item['decision'] is None:
            item['adjustment_block'] = adjustment_block(item, snapshot)
        item.pop('latest')
        item.pop('movement_revision')
    return {'position': snapshot,'items': items,'count': count,'page': page,'page_size': reports.PAGE_SIZE}


def count_details(data):
    if set(data) != {'counted', 'expected', 'movement_revision', 'note'}:
        raise core.Problem(400, 'invalid_inventory_count')
    counted, expected, revision, note = (data[key] for key in ('counted','expected','movement_revision','note'))
    if (type(counted) is not int or not 0 <= counted <= 1_000_000_000
            or type(expected) is not int or expected < 0 or type(revision) is not int or revision < 0
            or not isinstance(note, str) or len(note.strip()) > 250):
        raise core.Problem(400, 'invalid_inventory_count')
    return counted, expected, revision, note.strip()


def record(db, company, user, product, data, rep=None):
    counted, expected, revision, note = count_details(data)
    snapshot = position(db, company, product, rep)
    if (snapshot['movement_revision'], snapshot['expected']) != (revision, expected):
        raise core.Problem(409, 'inventory_count_changed')
    count_id = core.identifier()
    db.execute("""INSERT INTO inventory_counts (company,id,product,actor,expected,counted,movement_revision,note,stock_rep)
                  VALUES (?,?,?,?,?,?,?,?,?)""", (company,count_id,product,user['id'],expected,counted,revision,note.strip(),rep))
    core.audit(db, company, user['id'], 'inventory_count.recorded', count_id)
    return {'id': count_id,'expected': expected,'counted': counted,'difference': counted-expected}


def review_reason(data):
    if set(data) != {'reason'}:
        raise core.Problem(400, 'invalid_inventory_count_review')
    return core.field(data, 'reason', 250)


def review(db, company, user, product, count_id, decision, data, rep=None):
    reason = review_reason(data)
    count = core.one(db, f"""SELECT c.expected,c.counted,c.movement_revision,r.decision,
                                   {LATEST} AS latest
                              FROM inventory_counts c LEFT JOIN inventory_count_reviews r
                                ON r.company=c.company AND r.count_id=c.id
                             WHERE c.company=? AND c.product=? AND c.id=? AND c.stock_rep IS ?""", company, product, count_id, rep)
    if count is None:
        raise core.Problem(404, 'inventory_count_not_found')
    difference = count['counted'] - count['expected']
    if not difference or count['decision'] is not None:
        raise core.Problem(409, 'inventory_count_reviewed')
    if decision == 'adjust':
        blocked = adjustment_block(count, position(db, company, product, rep))
        if blocked:
            raise core.Problem(409, blocked)
        if difference > 0:
            stock_custody.receive(db, company, product, rep, difference)
        else:
            stock_custody.change(db, company, product, rep, stock=difference)
        db.execute('UPDATE products SET stock=stock+? WHERE company=? AND id=?', (difference,company,product))
    db.execute("""INSERT INTO inventory_count_reviews (company,count_id,reviewer,decision,reason)
                  VALUES (?,?,?,?,?)""", (company,count_id,user['id'],decision,reason))
    event = 'inventory_count.adjusted' if decision == 'adjust' else 'inventory_count.closed'
    core.audit(db, company, user['id'], event, count_id,
               {'product':product,'reason':reason,'difference':difference})
    return {'id':count_id,'decision':decision,'difference':difference}


def pending_custody(db, company, role, query):
    core.require_role(role, 'owner', 'accountant')
    page = page_number(query)
    pending = f""" FROM inventory_counts c
                    LEFT JOIN inventory_count_reviews r ON r.company=c.company AND r.count_id=c.id
                    JOIN products p ON p.company=c.company AND p.id=c.product
                    JOIN users rep ON rep.id=c.stock_rep
                   WHERE c.company=? AND c.expected<>c.counted AND r.decision IS NULL AND {LATEST}"""
    items = core.rows(db, """SELECT c.product,c.stock_rep,c.created,c.expected,c.counted,
                                    c.counted-c.expected AS difference,p.name AS product_name,rep.email AS rep_email"""
                      + pending + ' ORDER BY c.rowid DESC LIMIT ? OFFSET ?',
                      company, reports.PAGE_SIZE, (page-1)*reports.PAGE_SIZE)
    count = db.execute('SELECT COUNT(*)' + pending, (company,)).fetchone()[0]
    return {'items': items, 'count': count, 'page': page, 'page_size': reports.PAGE_SIZE}
