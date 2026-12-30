import hashlib
import hmac
import json
import secrets
import time
from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

from madar import stock_custody, storage
from madar.storage import connect, one, rows, write


MIGRATIONS = ('schema.sql', 'migration_002.sql', 'migration_003.sql', 'migration_004.sql', 'migration_005.sql', 'migration_006.sql', 'migration_007.sql', 'migration_008.sql', 'migration_009.sql', 'migration_010.sql', 'migration_011.sql', 'migration_012.sql', 'migration_013.sql', 'migration_014.sql', 'migration_015.sql', 'migration_016.sql', 'migration_017.sql', 'migration_018.sql', 'migration_019.sql', 'migration_020.sql', 'migration_021.sql', 'migration_022.sql', 'migration_023.sql', 'migration_024.sql', 'migration_025.sql', 'migration_026.sql', 'migration_027.sql', 'migration_028.sql', 'migration_029.sql', 'migration_030.sql', 'migration_031.sql', 'migration_032.sql', 'migration_033.sql', 'migration_034.sql', 'migration_035.sql', 'migration_036.sql', 'migration_037.sql', 'migration_038.sql', 'migration_039.sql', 'migration_040.sql', 'migration_041.sql', 'migration_042.sql', 'migration_043.sql', 'migration_044.sql', 'migration_045.sql', 'migration_046.sql', 'migration_047.sql', 'migration_048.sql', 'migration_049.sql', 'migration_050.sql', 'migration_051.sql', 'migration_052.sql', 'migration_053.sql', 'migration_054.sql', 'migration_055.sql', 'migration_056.sql', 'migration_057.sql')

class Problem(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def identifier():
    return str(uuid4())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def initialize(path):
    storage.migrate(path, tuple(Path(__file__).with_name(name) for name in MIGRATIONS))


def field(data, key, maximum=120):
    value = data.get(key)
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= maximum:
        raise Problem(400, 'invalid_' + key)
    return value.strip()


def integer(data, key, maximum=1_000_000_000):
    value = data.get(key)
    if type(value) is not int or not 1 <= value <= maximum:
        raise Problem(400, 'invalid_' + key)
    return value


def setting(data, key, default=None):
    value = data.get(key, default)
    if type(value) is not bool:
        raise Problem(400, 'invalid_' + key)
    return int(value)


def email_address(data):
    value = field(data, 'email', 254).lower()
    if value.count('@') != 1 or any(char.isspace() for char in value):
        raise Problem(400, 'invalid_email')
    return value


def password_digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def encoded_password(password):
    """Shared stored credential format for all account creation paths."""
    salt = secrets.token_bytes(16)
    return salt.hex() + ':' + password_digest(password, salt)


def new_user(db, data, master=False, *, postgres=False):
    from madar import procurement_storage as st
    email = email_address(data)
    password = data.get('password')
    if not isinstance(password, str) or not 12 <= len(password) <= 256:
        raise Problem(400, 'password_length')
    if st.one(db, 'SELECT id FROM users WHERE email=?', (email,),postgres=postgres):
        raise Problem(409, 'email_exists')
    uid = identifier()
    st.execute(db, 'INSERT INTO users(id,email,password,master) VALUES (?,?,?,?)',
               (uid, email, encoded_password(password), int(master)),postgres=postgres)
    return uid


def verify_login(data, user):
    password = data.get('password')
    if not isinstance(password, str) or len(password) > 256:
        raise Problem(401, 'login_failed')
    stored = user['password'] if user else '00' * 16 + ':' + '00' * 64
    salt, expected = stored.split(':')
    if not hmac.compare_digest(password_digest(password, bytes.fromhex(salt)), expected) or not user:
        raise Problem(401, 'login_failed')


def login(db, data, *, backend=storage):
    user = backend.find_login_user(db,email_address(data))
    verify_login(data,user)
    token = secrets.token_urlsafe(32)
    with backend.write(db):
        now = int(time.time())
        backend.create_session(db, digest(token), user['id'], now, now + 28800)
    return token


def identity(db, token, *, backend=storage):
    user = backend.session_identity(db, digest(token), int(time.time()))
    if user is None:
        raise Problem(401, 'login_required')
    return user


def revoke_session(db, token, *, backend=storage):
    # Caller owns the transaction (including any push subscription cleanup).
    backend.delete_session(db, digest(token))


def audit(db, company, actor, action, subject, payload=None, *, backend=storage):
    event_id = backend.record_audit(db, company, actor, action, subject)
    if payload is not None:
        backend.record_event(db, event_id, action, json.dumps({'company':company, **payload}))


def require_master(user):
    if not user['master']:
        raise Problem(403, 'forbidden')


def role_for(db, company, user):
    member = one(db, 'SELECT role FROM members WHERE company=? AND user_id=?', company, user['id'])
    if member is None:
        raise Problem(404, 'company_not_found')
    return member['role']


def require_role(role, *allowed):
    if role not in allowed:
        raise Problem(403, 'forbidden')


def current_flow(db, company, *, postgres=False):
    from madar import procurement_storage as st
    flow = st.one(db, 'SELECT version,approval,fulfillment FROM flows WHERE company=? ORDER BY version DESC LIMIT 1', (company,), postgres=postgres)
    if flow is None:
        raise Problem(404, 'company_not_found')
    return dict(flow)


def provision(db, user, data, *, postgres=False):
    from madar import procurement_storage as st
    require_master(user)
    company = identifier()
    st.execute(db,'INSERT INTO companies(id,name) VALUES (?,?)', (company, field(data, 'name')),postgres=postgres)
    flow_sql = ('INSERT INTO flows(company,version,approval,actor,fulfillment,created) VALUES (?,1,?,?,?,CURRENT_TIMESTAMP)'
                if postgres else 'INSERT INTO flows(company,version,approval,actor,fulfillment) VALUES (?,1,?,?,?)')
    st.execute(db,flow_sql,(company, setting(data, 'approval'), user['id'], setting(data, 'fulfillment', False)),postgres=postgres)
    owner = new_user(db, data,postgres=postgres)
    st.execute(db,'INSERT INTO members(company,user_id,role) VALUES (?,?,?)', (company, owner, 'owner'),postgres=postgres)
    st.audit(db, company, user, 'company.created', company,postgres=postgres)
    return {'id':company, 'version':1}


def workflow_details(db, company, user, *, postgres=False):
    from madar import procurement_storage as st
    require_master(user)
    return workflow_state(db,company,postgres=postgres)


def workflow_state(db, company, *, postgres=False):
    from madar import procurement_storage as st
    active = current_flow(db, company,postgres=postgres)
    draft = st.one(db, 'SELECT id,base_version,approval,fulfillment FROM workflow_drafts WHERE company=?', (company,),postgres=postgres)
    return {
        'active': active,
        'draft': dict(draft) if draft else None,
        'history': st.rows(db, """SELECT version,approval,fulfillment,created FROM flows
                               WHERE company=? ORDER BY version DESC""", (company,),postgres=postgres),
        'open_orders': st.one(db, """SELECT count(*) AS total FROM orders WHERE company=? AND status='waiting'
                                  AND (stage IS NULL OR stage<>'cancelled')""", (company,),postgres=postgres)['total'],
    }


def save_draft(db, company, user, data, *, postgres=False):
    from madar import procurement_storage as st
    info = workflow_details(db, company, user,postgres=postgres)
    version = integer(data, 'expected_version')
    if info['active']['version'] != version:
        raise Problem(409, 'workflow_changed')
    current_id = info['draft']['id'] if info['draft'] else None
    if current_id != data.get('expected_draft'):
        raise Problem(409, 'draft_changed')
    if 'from_version' in data:
        previous = st.one(db, 'SELECT approval,fulfillment FROM flows WHERE company=? AND version=?',
                       (company, integer(data, 'from_version')),postgres=postgres)
        if previous is None:
            raise Problem(404, 'version_not_found')
        approval, fulfillment = previous['approval'], previous['fulfillment']
    else:
        approval, fulfillment = setting(data, 'approval'), setting(data, 'fulfillment')
    draft_id = identifier()
    st.execute(db,"""INSERT INTO workflow_drafts(company,id,base_version,approval,fulfillment,actor) VALUES (?,?,?,?,?,?)
                  ON CONFLICT(company) DO UPDATE SET id=excluded.id,base_version=excluded.base_version,
                  approval=excluded.approval,fulfillment=excluded.fulfillment,actor=excluded.actor""",
               (company, draft_id, version, approval, fulfillment, user['id']),postgres=postgres)
    st.audit(db, company, user, 'workflow.draft_saved', draft_id,postgres=postgres)
    return workflow_details(db, company, user,postgres=postgres)


def publish(db, company, user, data, *, postgres=False):
    from madar import procurement_storage as st
    info = workflow_details(db, company, user,postgres=postgres)
    draft = info['draft']
    if draft is None or draft['id'] != field(data, 'draft_id'):
        raise Problem(409, 'draft_changed')
    if draft['base_version'] != info['active']['version']:
        raise Problem(409, 'workflow_changed')
    version = draft['base_version'] + 1
    st.execute(db, 'INSERT INTO flows(company,version,approval,actor,fulfillment,created) VALUES (?,?,?,?,?,CURRENT_TIMESTAMP)' if postgres else 'INSERT INTO flows(company,version,approval,actor,fulfillment) VALUES (?,?,?,?,?)',
               (company, version, draft['approval'], user['id'], draft['fulfillment']),postgres=postgres)
    st.execute(db,'DELETE FROM workflow_drafts WHERE company=?', (company,),postgres=postgres)
    active = current_flow(db, company,postgres=postgres)
    st.audit(db, company, user, 'workflow.published', str(version), active,postgres=postgres)
    return active


def add_member(db, company, user, data, *, postgres=False):
    from madar import procurement_storage as st
    role = field(data, 'role')
    require_role(role, 'accountant', 'rep')
    member = new_user(db, data,postgres=postgres)
    st.execute(db,'INSERT INTO members(company,user_id,role) VALUES (?,?,?)', (company, member, role),postgres=postgres)
    st.audit(db, company, user, 'member.created', member,postgres=postgres)
    return {'id':member}


def add_customer(db, company, user, data, *, postgres=False):
    from madar import procurement_storage as st
    rep = data.get('rep') or None
    if rep is not None and (not isinstance(rep, str) or not st.one(db, '''
        SELECT user_id FROM members WHERE company=? AND user_id=? AND role='rep'
    ''', (company, rep),postgres=postgres)):
        raise Problem(400, 'invalid_rep')
    from madar import customer_profiles, master_workspace
    phone=customer_profiles.normalize_phone(data.get('phone',''))
    address=data.get('address','')
    if not isinstance(address,str) or len(address.strip())>250: raise Problem(400,'invalid_address')
    address=address.strip()
    master_workspace.contact_policy(db,company,phone,address,postgres=postgres)
    customer = identifier()
    st.execute(db,'INSERT INTO customers(company,id,name,rep) VALUES (?,?,?,?)', (company,customer,field(data,'name'),rep),postgres=postgres)
    if phone or address: st.execute(db,'INSERT INTO customer_contacts(company,customer,phone,address,revision) VALUES (?,?,?,?,1)',(company,customer,phone,address),postgres=postgres)
    st.audit(db,company,user,'customer.created',customer,postgres=postgres)
    return {'id':customer}


def product_category(db, company, category, *, postgres=False):
    from madar import procurement_storage as st
    if category is not None and (not isinstance(category,str) or not st.one(
            db,'SELECT id FROM product_categories WHERE company=? AND id=?',(company,category),postgres=postgres)):
        raise Problem(404,'product_category_not_found')
    return category


def sale_product(db, company, product):
    row = one(db,"""SELECT p.id,p.price,COALESCE(s.active,1) AS active FROM products p
                     LEFT JOIN product_settings s ON s.company=p.company AND s.product=p.id
                    WHERE p.company=? AND p.id=?""",company,product)
    if row is None:
        raise Problem(404,'product_not_found')
    if not row['active']:
        raise Problem(409,'product_archived')
    return row


def add_product(db, company, user, data, *, postgres=False):
    from madar import procurement_storage as st
    category = product_category(db,company,data.get('category'),postgres=postgres)
    product = identifier()
    # New catalog items may begin at zero before the first purchase receipt.
    stock = data.get('stock')
    if type(stock) is not int or not 0 <= stock <= 1_000_000_000:
        raise Problem(400, 'invalid_stock')
    statement=('INSERT INTO products(company,id,name,price,stock,reserved) VALUES (?,?,?,?,?,0)' if postgres else
               'INSERT INTO products(company,id,name,price,stock) VALUES (?,?,?,?,?)')
    st.execute(db,statement,(company,product,field(data,'name'),integer(data,'price'),stock),postgres=postgres)
    st.execute(db,'INSERT INTO inventory_openings(company,product,quantity) VALUES (?,?,?)',(company,product,stock),postgres=postgres)
    if category is not None:
        st.execute(db,'INSERT INTO product_settings(company,product,category,active,revision) VALUES (?,?,?,1,1)',(company,product,category),postgres=postgres)
    st.audit(db,company,user,'product.created',product,postgres=postgres)
    return {'id':product}


def permitted_order(db, company, user, role, order_id):
    order = one(db, '''SELECT o.*,c.rep FROM orders o JOIN customers c
                      ON c.company=o.company AND c.id=o.customer WHERE o.company=? AND o.id=?''',
                company, order_id)
    if order is None or (role == 'rep' and order['rep'] != user['id']):
        raise Problem(404, 'order_not_found')
    return order


ORDER_HISTORY_ACTIONS = (
    'order.created', 'order.approved', 'order.preparing', 'order.ready',
    'order.shipped', 'order.delivered', 'invoice.posted', 'order.cancelled',
)


def order_history(db, company, user, role, order_id):
    permitted_order(db, company, user, role, order_id)
    placeholders = ','.join('?' for _ in ORDER_HISTORY_ACTIONS)
    events = rows(db, f'''SELECT a.action,a.created,u.email AS actor_email
                         FROM audit a JOIN users u ON u.id=a.actor
                         WHERE a.company=? AND a.subject=? AND a.action IN ({placeholders})
                         ORDER BY a.id''', company, order_id, *ORDER_HISTORY_ACTIONS)
    # One transaction can record a side effect before the stage that triggered it.
    events.sort(key=lambda event: ORDER_HISTORY_ACTIONS.index(event['action']))
    return {'events':events}


def post_journal(db, company, kind, ref, debit, credit, amount):
    if credit == 'CASH':
        from madar import financial_wallets
        financial_wallets.guard_cash_credit(db, company, amount)
    posted_at = db.execute('SELECT CURRENT_TIMESTAMP').fetchone()[0]
    lock = one(db, 'SELECT cutoff_utc FROM posting_period_locks WHERE company=?', company)
    if lock and lock['cutoff_utc'] and posted_at < lock['cutoff_utc']:
        raise Problem(409, 'posting_period_closed')
    db.execute("""INSERT INTO journal (company,kind,ref,debit,credit,amount,posted_at)
                  VALUES (?,?,?,?,?,?,?)""", (company,kind,ref,debit,credit,amount,posted_at))


def post_invoice(db, company, user, order, reserved=False):
    qty = order['qty']
    product, rep = order['product'], order['stock_rep']
    stock_custody.require_available(db, company, product, qty, rep, reserved=reserved)
    released = -qty if reserved else 0
    stock_custody.change(db, company, product, rep, stock=-qty, reserved=released)
    db.execute('UPDATE products SET stock=stock-?,reserved=reserved+? WHERE company=? AND id=?',
               (qty, released, company, product))
    db.execute('INSERT INTO moves VALUES (?,?,?)', (company, order['id'], -order['qty']))
    post_journal(db, company, 'invoice', order['id'], 'AR', 'SALES', order['total'])
    db.execute("""INSERT INTO order_reference_costs (company,order_id,unit_cost)
                  SELECT company,?,unit_cost FROM product_reference_costs
                   WHERE company=? AND product=? AND unit_cost IS NOT NULL""",
               (order['id'],company,order['product']))
    db.execute("UPDATE orders SET status='invoiced' WHERE company=? AND id=?", (company, order['id']))
    audit(db, company, user['id'], 'invoice.posted', order['id'], {'order':order['id']})


def delivery_date(value):
    if value is None or value == '':
        return None
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except (TypeError, ValueError):
        pass
    raise Problem(400, 'invalid_order_delivery_date')


def reschedule_delivery(db, company, user, role, order, data):
    require_role(role, 'owner', 'accountant')
    if (set(data) != {'expected_delivery_on', 'revision'} or
            type(data['revision']) is not int or data['revision'] < 0):
        raise Problem(400, 'invalid_order_delivery_date')
    expected = delivery_date(data['expected_delivery_on'])
    flow = one(db, 'SELECT fulfillment FROM flows WHERE company=? AND version=?', company, order['version'])
    if not flow['fulfillment'] or order['status'] != 'waiting' or order['stage'] == 'cancelled':
        raise Problem(409, 'order_delivery_unavailable')
    revision = order['delivery_schedule_revision']
    if revision != data['revision']:
        raise Problem(409, 'order_delivery_schedule_changed')
    previous = order['expected_delivery_on']
    if previous != expected:
        revision += 1
        db.execute('''UPDATE orders SET expected_delivery_on=?,delivery_schedule_revision=?
                      WHERE company=? AND id=?''', (expected, revision, company, order['id']))
        audit(db, company, user['id'], 'order.delivery_rescheduled', order['id'],
              {'previous_expected_delivery_on':previous, 'expected_delivery_on':expected})
    return {'id':order['id'], 'expected_delivery_on':expected, 'revision':revision}


def create_order(db, company, user, role, data, *, quoted_price=None, commercial_total=None):
    customer = permitted_customer(db, company, user, role, field(data, 'customer'))
    product = sale_product(db,company,field(data,'product'))
    qty = integer(data, 'qty', 10000)
    source = data.get('stock_source', 'main')
    rep = stock_custody.validate_location(db, company, source, user['id'] if role == 'rep' else None) if source != 'main' else None
    order = identifier()
    flow = current_flow(db, company)
    expected = delivery_date(data.get('expected_delivery_on'))
    if expected is not None and not flow['fulfillment']:
        raise Problem(409, 'order_delivery_unavailable')
    from madar.commercial import resolve_price
    unit_price = resolve_price(db,company,customer['id'],product) if quoted_price is None else quoted_price
    db.execute('''INSERT INTO orders(company,id,customer,product,actor,version,qty,total,status,stock_rep,expected_delivery_on)
                  VALUES (?,?,?,?,?,?,?,?,?,?,?)''',
               (company, order, customer['id'], product['id'], user['id'],
                flow['version'], qty, qty * unit_price if commercial_total is None else commercial_total, 'waiting', rep, expected))
    db.execute("""INSERT INTO order_sales_teams(company,order_id,team)
                  SELECT company,?,team FROM sales_team_members WHERE company=? AND rep=?""",
               (order, company, customer['rep']))
    audit(db, company, user['id'], 'order.created', order, {'order':order})
    saved = permitted_order(db, company, user, role, order)
    if not flow['approval']:
        start_fulfillment(db, company, user, saved, flow['fulfillment'])
    return order_result(db, company, user, role, order)


def order_result(db, company, user, role, order_id):
    order = permitted_order(db, company, user, role, order_id)
    return {key:order[key] for key in ('id', 'status', 'stage', 'version')}


def transition(db, company, user, order, stage):
    db.execute('UPDATE orders SET stage=? WHERE company=? AND id=?', (stage, company, order['id']))
    audit(db, company, user['id'], 'order.' + stage, order['id'], {'order':order['id']})


def start_fulfillment(db, company, user, order, fulfillment):
    if not fulfillment:
        post_invoice(db, company, user, order)
        return
    qty, product, rep = order['qty'], order['product'], order['stock_rep']
    stock_custody.require_available(db, company, product, qty, rep)
    stock_custody.change(db, company, product, rep, reserved=qty)
    db.execute('UPDATE products SET reserved=reserved+? WHERE company=? AND id=?', (qty, company, product))
    transition(db, company, user, order, 'preparing')


def approve_order(db, company, user, role, order_id):
    require_role(role, 'accountant', 'owner')
    order = permitted_order(db, company, user, role, order_id)
    flow = one(db, 'SELECT approval,fulfillment FROM flows WHERE company=? AND version=?', company, order['version'])
    if order['status'] != 'waiting' or order['stage'] is not None or not flow['approval']:
        raise Problem(409, 'order_not_waiting')
    start_fulfillment(db, company, user, order, flow['fulfillment'])
    audit(db, company, user['id'], 'order.approved', order_id)
    return order_result(db, company, user, role, order_id)


FULFILLMENT = {
    'ready': ('preparing', ('owner',)),
    'ship': ('ready', ('owner',)),
    'deliver': ('shipped', ('owner', 'rep')),
}
NEXT_STAGE = {'ready':'ready', 'ship':'shipped', 'deliver':'delivered'}


def advance_order(db, company, user, role, order_id, action):
    order = permitted_order(db, company, user, role, order_id)
    if action == 'cancel':
        require_role(role, 'owner')
        if order['status'] != 'waiting' or order['stage'] not in (None, 'preparing', 'ready'):
            raise Problem(409, 'invalid_stage')
        if order['stage'] is not None:
            stock_custody.change(db, company, order['product'], order['stock_rep'], reserved=-order['qty'])
            db.execute('UPDATE products SET reserved=reserved-? WHERE company=? AND id=?',
                       (order['qty'], company, order['product']))
        transition(db, company, user, order, 'cancelled')
    else:
        before, allowed_roles = FULFILLMENT[action]
        require_role(role, *allowed_roles)
        if order['status'] != 'waiting' or order['stage'] != before:
            raise Problem(409, 'invalid_stage')
        if action == 'deliver':
            post_invoice(db, company, user, order, reserved=True)
        transition(db, company, user, order, NEXT_STAGE[action])
    return order_result(db, company, user, role, order_id)


def deliver_order(db, company, user, role, order, data):
    if set(data) - {'receipt_amount', 'recipient', 'delivery_note'}:
        raise Problem(400, 'invalid_delivery_fields')
    recipient = data.get('recipient', '')
    note = data.get('delivery_note', '')
    if not isinstance(recipient, str) or not isinstance(note, str):
        raise Problem(400, 'invalid_delivery_fields')
    recipient, note = recipient.strip(), note.strip()
    if len(recipient) > 120 or len(note) > 250:
        raise Problem(400, 'invalid_delivery_fields')

    result = advance_order(db, company, user, role, order['id'], 'deliver')
    if 'receipt_amount' in data:
        result['receipt'] = receive(db, company, user, role, order['customer'], {'amount':data['receipt_amount']})
    if recipient or note:
        db.execute('INSERT INTO order_delivery_details(company,order_id,recipient,note) VALUES (?,?,?,?)',
                   (company, order['id'], recipient, note))
        result['delivery'] = {'recipient':recipient, 'note':note}
    return result


def permitted_customer(db, company, user, role, customer_id, *, postgres=False):
    from madar import procurement_storage as st
    customer = st.one(db,'SELECT id,name,rep FROM customers WHERE company=? AND id=?',(company,customer_id),postgres=postgres)
    if customer is None or (role == 'rep' and customer['rep'] != user['id']):
        raise Problem(404, 'customer_not_found')
    return customer


def customer_statement(db, company, user, role, customer_id):
    customer = permitted_customer(db, company, user, role, customer_id)
    entries = rows(db, """SELECT ref,kind,debit,credit,posted_at,
                        SUM(debit-credit) OVER (ORDER BY sequence ROWS UNBOUNDED PRECEDING) AS balance
                        FROM account_entries WHERE company=? AND customer=? ORDER BY sequence""",
                   company, customer_id)
    return {'customer': dict(customer), 'entries': entries, 'balance': entries[-1]['balance'] if entries else 0}


def receipt_amount(data):
    if set(data) != {'amount'}:
        raise Problem(400, 'invalid_receipt_fields')
    return integer(data, 'amount', 10**13)


def receive(db, company, user, role, customer_id, data):
    customer = permitted_customer(db, company, user, role, customer_id)
    amount = receipt_amount(data)
    receipt = identifier()
    db.execute('INSERT INTO receipts(company,id,customer,actor,amount) VALUES (?,?,?,?,?)',
               (company, receipt, customer['id'], user['id'], amount))
    account = 'REP_CUSTODY' if role == 'rep' else 'CASH'
    post_journal(db, company, 'receipt', receipt, account, 'AR', amount)
    audit(db, company, user['id'], 'receipt.posted', receipt, {'customer':customer['id'], 'receipt':receipt})
    return {'id':receipt, 'balance':customer_balance(db, company, customer['id'])}


def customer_balance(db, company, customer_id):
    return one(db, """SELECT COALESCE(SUM(debit-credit),0) AS balance
                      FROM account_entries WHERE company=? AND customer=?""", company, customer_id)['balance']


def command(db, company, user, key, route, data, execute, *, backend=storage):
    try:
        if not key or str(UUID(key)) != key:
            raise ValueError()
    except (TypeError, ValueError, AttributeError):
        raise Problem(400, 'idempotency_key_required')
    fingerprint = digest(json.dumps([route, data], sort_keys=True, separators=(',', ':')))
    prior = backend.find_command(db, company, key)
    if prior:
        if prior['actor'] != user['id'] or prior['fingerprint'] != fingerprint:
            raise Problem(409, 'idempotency_conflict')
        return json.loads(prior['result'])
    result = execute()
    backend.record_command(db, company, key, user['id'], fingerprint, json.dumps(result))
    return result
