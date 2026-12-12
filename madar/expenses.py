from madar import core, treasury, procurement_storage as st


def workspace(db, company, user, role, *, postgres=False):
    scope = ' AND e.actor=?' if role == 'rep' else ''
    params = (company, user['id']) if role == 'rep' else (company,)
    return {
        'categories': st.rows(db, """WITH RECURSIVE tree(id,name,parent,path) AS (
              SELECT id,name,parent,name FROM expense_categories WHERE company=? AND parent IS NULL
              UNION ALL
              SELECT c.id,c.name,c.parent,t.path || ' / ' || c.name FROM expense_categories c
                JOIN tree t ON c.parent=t.id WHERE c.company=?
            ) SELECT id,name,parent,path FROM tree ORDER BY path""",(company,company),postgres=postgres),
        'items': st.rows(db, """SELECT e.id,e.category,e.source,e.amount,e.note,e.status,e.created,
                                   u.email, reviewer.email AS reviewer
                           FROM expenses e JOIN users u ON u.id=e.actor
                           LEFT JOIN users reviewer ON reviewer.id=e.reviewed_by
                           WHERE e.company=?""" + scope + ' ORDER BY e.rowid DESC',params,postgres=postgres),
    }


def add_category(db, company, user, data, *, postgres=False):
    if set(data) - {'name','parent'}:
        raise core.Problem(400, 'invalid_expense_fields')
    name = core.field(data, 'name', 100)
    parent = data.get('parent')
    if parent is not None:
        if not isinstance(parent, str) or not st.one(
                db,'SELECT id FROM expense_categories WHERE company=? AND id=?',(company,parent),postgres=postgres):
            raise core.Problem(404, 'expense_category_not_found')
    statement='SELECT id FROM expense_categories WHERE company=? AND parent IS ? AND name=?'
    if postgres:
        statement=("SELECT id FROM expense_categories WHERE company=? AND parent IS NOT DISTINCT FROM ? AND "
                   "translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')=translate(?,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')")
    if st.one(db,statement,(company,parent,name),postgres=postgres):
        raise core.Problem(409, 'expense_category_exists')
    category = core.identifier()
    st.insert(db,'expense_categories',('company','id','name','parent'),(company,category,name,parent),postgres=postgres)
    st.audit(db,company,user,'expense_category.created',category,postgres=postgres)
    return {'id':category}


def expense_category(data):
    if set(data) != {'category','amount','note'}:
        raise core.Problem(400, 'invalid_expense_fields')
    return core.field(data, 'category')


def expense_details(data):
    return core.integer(data, 'amount', 10**13), core.field(data, 'note', 250)


def create(db, company, user, role, data):
    category = expense_category(data)
    if not core.one(db, 'SELECT id FROM expense_categories WHERE company=? AND id=?', company, category):
        raise core.Problem(404, 'expense_category_not_found')
    amount, note = expense_details(data)
    expense = core.identifier()
    if role == 'rep':
        balance, = treasury.balances(db, company, user['id'])
        if amount > balance['custody'] - balance['pending']:
            raise core.Problem(409, 'insufficient_custody')
        source, status = 'custody', 'pending'
        db.execute("""INSERT INTO expenses(company,id,category,actor,source,amount,note,status)
                      VALUES (?,?,?,?,?,?,?,?)""",
                   (company, expense, category, user['id'], source, amount, note, status))
    else:
        if amount > treasury.cash_balance(db, company):
            raise core.Problem(409, 'insufficient_cash')
        source, status = 'cash', 'approved'
        db.execute("""INSERT INTO expenses(company,id,category,actor,source,amount,note,status,reviewed_by,reviewed_at)
                      VALUES (?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)""",
                   (company, expense, category, user['id'], source, amount, note, status, user['id']))
        core.post_journal(db, company, 'expense', expense, 'OPERATING_EXPENSE', 'CASH', amount)
    core.audit(db, company, user['id'], 'expense.' + status, expense, {'expense':expense})
    return {'id':expense, 'status':status}


def review(db, company, user, expense, decision):
    record = core.one(db, 'SELECT source,status,actor,amount FROM expenses WHERE company=? AND id=?',
                      company, expense)
    if record is None:
        raise core.Problem(404, 'expense_not_found')
    if record['status'] != 'pending':
        raise core.Problem(409, 'expense_reviewed')
    if decision == 'approved':
        balance, = treasury.balances(db, company, record['actor'])
        if record['amount'] > balance['custody']:
            raise core.Problem(409, 'insufficient_custody')
        core.post_journal(db, company, 'expense', expense, 'OPERATING_EXPENSE', 'REP_CUSTODY', record['amount'])
    db.execute("""UPDATE expenses SET status=?,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP
                  WHERE company=? AND id=?""", (decision, user['id'], company, expense))
    core.audit(db, company, user['id'], 'expense.' + decision, expense, {'expense':expense})
    return {'id':expense, 'status':decision}
