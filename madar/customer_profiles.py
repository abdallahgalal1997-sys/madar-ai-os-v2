import re
import unicodedata

from madar import core, followups, quotations, commercial, master_workspace, procurement_storage as st

FEED_LIMIT = 5


def workspace(db, company, user, role, customer_id):
    account = core.customer_statement(db, company, user, role, customer_id)
    contact = core.one(db, """SELECT COALESCE(d.phone,'') AS phone,COALESCE(d.address,'') AS address,
                                    COALESCE(d.revision,0) AS revision,u.email AS rep_email,t.name AS team
                               FROM customers c
                               LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id
                               LEFT JOIN users u ON u.id=c.rep
                               LEFT JOIN sales_team_members m ON m.company=c.company AND m.rep=c.rep
                               LEFT JOIN sales_teams t ON t.company=m.company AND t.id=m.team
                              WHERE c.company=? AND c.id=?""", company, customer_id)
    orders = core.rows(db, """SELECT o.id,o.qty,o.total,o.status,o.stage,p.name AS product
                              FROM orders o JOIN products p ON p.company=o.company AND p.id=o.product
                              WHERE o.company=? AND o.customer=? ORDER BY o.rowid DESC LIMIT ?""",
                       company, customer_id, FEED_LIMIT)
    params = dict(company=company, customer=customer_id, rep=user['id'] if role == 'rep' else None, size=FEED_LIMIT)
    visits = [dict(row) for row in db.execute("""
        SELECT v.id,v.visit_date,v.notes,u.email, l.distance AS location_distance
          FROM visits v JOIN users u ON u.id=v.rep
          LEFT JOIN visit_location_checks l ON l.company=v.company AND l.visit=v.id
         WHERE v.company=:company AND v.customer=:customer AND (:rep IS NULL OR v.rep=:rep)
         ORDER BY v.created DESC,v.rowid DESC LIMIT :size""", params)]
    tasks = followups.workspace(db, company, user, role, '', customer_id)['items']
    latest_receipt = next((entry for entry in reversed(account['entries']) if entry['kind'] == 'receipt'), None)
    return {'account':account, 'price_tier':commercial.tier(db,company,customer_id), 'contact':dict(contact), 'required_contact':master_workspace.settings(db,company)['required_contact'], 'orders':orders, 'visits':visits,
            'quotations':quotations.workspace(db, company, user, role, customer_id, FEED_LIMIT),
            'followups':tasks[:FEED_LIMIT], 'open_followup_count':len(tasks),
            'latest_receipt':latest_receipt, 'feed_limit':FEED_LIMIT}


def normalize_phone(value):
    if not isinstance(value, str) or len(value) > 40:
        raise core.Problem(400, 'invalid_phone')
    normalized = ''.join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in value.strip())
    normalized = re.sub(r'[\s().-]', '', normalized)
    if normalized and not re.fullmatch(r'\+?[0-9]{7,15}', normalized):
        raise core.Problem(400, 'invalid_phone')
    return normalized


def update_contact(db, company, user, customer, data, *, postgres=False):
    if set(data) != {'phone','address','revision'}:
        raise core.Problem(400, 'invalid_contact_fields')
    phone = normalize_phone(data['phone'])
    address = data['address']
    revision = data['revision']
    if not isinstance(address, str) or len(address.strip()) > 250:
        raise core.Problem(400, 'invalid_address')
    if type(revision) is not int or revision < 0:
        raise core.Problem(400, 'invalid_contact_fields')
    current = st.one(db,'SELECT phone,address,revision FROM customer_contacts WHERE company=? AND customer=?',(company,customer),postgres=postgres)
    if revision != (current['revision'] if current else 0):
        raise core.Problem(409, 'contact_changed')
    address = address.strip()
    master_workspace.contact_policy(db,company,phone,address,postgres=postgres)
    if current and (phone, address) == (current['phone'], current['address']):
        return {'revision':revision}
    revision += 1
    st.execute(db,"""INSERT INTO customer_contacts(company,customer,phone,address,revision) VALUES (?,?,?,?,?) ON CONFLICT(company,customer)
                  DO UPDATE SET phone=excluded.phone,address=excluded.address,revision=excluded.revision""",
               (company,customer,phone,address,revision),postgres=postgres)
    st.audit(db,company,user,'customer.contact_changed',customer,postgres=postgres)
    return {'revision':revision}


def validate_import(db, company, role, data, *, postgres=False):
    """Shared preview/commit validation; no writes and no cross-tenant lookups."""
    core.require_role(role, 'owner')
    if set(data) != {'items', 'rep'} or not isinstance(data['items'], list) or not 1 <= len(data['items']) <= 100:
        raise core.Problem(400, 'invalid_customer_import')
    rep = data['rep']
    if rep is not None and (not isinstance(rep, str) or not st.one(db, "SELECT 1 AS present FROM members WHERE company=? AND user_id=? AND role='rep'",(company,rep),postgres=postgres)):
        raise core.Problem(400, 'invalid_rep')
    existing = st.rows(db, "SELECT c.name,COALESCE(d.phone,'') AS phone FROM customers c LEFT JOIN customer_contacts d ON d.company=c.company AND d.customer=c.id WHERE c.company=?", (company,),postgres=postgres)
    def normalize_name(name):
        return ' '.join(unicodedata.normalize('NFKC', name).casefold().split())
    names = {normalize_name(r['name']) for r in existing}
    phones = {r['phone'] for r in existing if r['phone']}
    cleaned, errors = [], []
    for index, item in enumerate(data['items']):
        try:
            if not isinstance(item, dict) or set(item) != {'name', 'phone', 'address'}:
                raise core.Problem(400, 'invalid_customer_import')
            name = core.field(item, 'name')
            phone = normalize_phone(item['phone'])
            address = item['address']
            if not isinstance(address, str) or len(address.strip()) > 250:
                raise core.Problem(400, 'invalid_address')
            address = address.strip()
            master_workspace.contact_policy(db,company,phone,address,postgres=postgres)
            key = normalize_name(name)
            if key in names or (phone and phone in phones):
                raise core.Problem(409, 'customer_import_duplicate')
            names.add(key)
            if phone:
                phones.add(phone)
            cleaned.append({'name': name, 'phone': phone, 'address': address, 'rep': rep})
        except core.Problem as error:
            errors.append({'index': index, 'error': error.code, 'status': error.status})
    return cleaned, errors


def preview_import(db, company, role, data, *, postgres=False):
    cleaned, errors = validate_import(db, company, role, data,postgres=postgres)
    return {'count': len(data['items']), 'valid_count': len(cleaned), 'errors': errors}


def import_batch(db, company, user, role, data, *, postgres=False):
    """Atomic, owner-only import of new customers; no implicit merges or edits."""
    cleaned, errors = validate_import(db, company, role, data,postgres=postgres)
    if errors:
        raise core.Problem(errors[0]['status'], errors[0]['error'])
    ids = [core.add_customer(db, company, user, item,postgres=postgres)['id'] for item in cleaned]
    st.audit(db,company,user,'customer.batch_imported',company,{'customers':ids,'rep':data['rep']},postgres=postgres)
    return {'count': len(ids), 'customers': ids}
