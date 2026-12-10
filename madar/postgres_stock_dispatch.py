"""Dispatch history and stock-in-transit reconciliation for PostgreSQL 016."""
from collections import defaultdict
from datetime import datetime, timezone
import json

from madar import dispatch_overdue, postgres_migration, reports


T = postgres_migration.Table
TABLES = (
    T('stock_dispatches', ('company','transfer'), ('company','transfer')),
    T('stock_dispatch_movements', ('company','id','transfer','kind','qty','actor','note','created','source_sequence'),
      ('company','id'), integers=('qty','source_sequence'), timestamps=('created',), source_rowid=True),
    T('stock_dispatch_incidents', ('company','id','transfer','qty','reason','reporter','created','status','settled_qty',
                                  'review_reason','reviewer','reviewed_at','source_sequence'), ('company','id'),
      integers=('qty','settled_qty','source_sequence'), timestamps=('created','reviewed_at'),
      nullable=('review_reason','reviewer','reviewed_at'), source_rowid=True),
    T('stock_dispatch_overdue_alerts', ('company','transfer','schedule_revision','event_id'),
      ('company','transfer','schedule_revision'), integers=('schedule_revision','event_id')),
)

MOVEMENT_EVENTS = """
    UNION ALL
    SELECT t.company,t.product,m.id,'stock_dispatch.' || m.kind,
           CASE WHEN m.kind='recover' THEN m.qty ELSE 0 END,0,
           CASE WHEN m.kind='recover' THEN 1 ELSE 0 END,NULL
    FROM stock_dispatch_movements m JOIN stock_transfers t ON t.company=m.company AND t.id=m.transfer
"""


def _schedule_payload(event):
    try:
        data = json.loads(event['payload'])
        previous,value = (data[key] for key in ('previous_expected_on','expected_on'))
        for day in (previous,value):
            if day is not None and reports.date_option(day).isoformat()!=day:
                raise ValueError()
        if data['company']!=event['company'] or event['outbox_event']!=event['action'] or value==previous:
            raise ValueError()
        return previous,value
    except (KeyError,TypeError,ValueError,OverflowError) as error:
        raise ValueError('Dispatch schedule audit is inconsistent.') from error


def _event_date(value):
    if isinstance(value,str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(reports.CAIRO).date().isoformat()


def historical_metrics(db, transfers):
    ships = defaultdict(dict)
    remaining_by_product = defaultdict(int)
    facts = {}
    receives = {}
    for row in db.execute("""
        SELECT d.company,d.transfer,(SELECT MIN(a.id) FROM audit a WHERE a.company=d.company
                 AND a.subject=d.transfer AND a.action='stock_transfer.posted') AS posted
        FROM stock_dispatches d
    """):
        company,identifier = row['company'],row['transfer']
        transfer = transfers[company][identifier]
        if transfer['status']!='posted' or transfer['direction']!='issue' or row['posted'] is None:
            raise ValueError('Dispatch must reference a posted stock issue with audit evidence.')
        transfer['dispatched'] = True
        ships[company][identifier] = {'qty':transfer['qty'],'received':0,'recovered':0,'lost':0,
                                      'remaining':transfer['qty'],'movements':{},'incidents':{},'alerts':{}}
        facts[company,'stock_dispatch.sent',identifier] = (identifier,transfer['reviewer'],row['posted'])

    for row in db.execute("""
        SELECT v.company,v.id,v.transfer,v.kind,v.qty,v.actor,m.role
        FROM stock_dispatch_movements v LEFT JOIN members m ON m.company=v.company AND m.user_id=v.actor
    """):
        company,identifier,transfer_id,kind,qty,actor,role = (
            row[k] for k in ('company','id','transfer','kind','qty','actor','role'))
        rep = transfers[company][transfer_id]['rep']
        allowed = role=='rep' and actor==rep if kind=='receive' else role in ('owner','accountant')
        if not allowed or not 1 <= qty <= 1_000_000_000:
            raise ValueError('Dispatch movement has an invalid actor or quantity.')
        facts[company,'stock_dispatch.'+kind,identifier] = (transfer_id,actor,qty)
        if kind=='receive':
            receives[company,identifier] = (rep,qty)

    for row in db.execute("""
        SELECT i.company,i.id,i.transfer,i.qty,i.status,i.settled_qty,i.reporter,i.reviewer,
               r.role AS report_role,v.role AS review_role,
               i.reviewed_at IS NULL OR i.reviewed_at>=i.created AS ordered_review
        FROM stock_dispatch_incidents i LEFT JOIN members r ON r.company=i.company AND r.user_id=i.reporter
        LEFT JOIN members v ON v.company=i.company AND v.user_id=i.reviewer
    """):
        company,identifier,transfer_id = (row[k] for k in ('company','id','transfer'))
        rep = transfers[company][transfer_id]['rep']
        if (row['report_role'] not in ('owner','accountant','rep')
                or (row['report_role']=='rep' and row['reporter']!=rep)
                or not 1 <= row['qty'] <= 1_000_000_000 or not row['ordered_review']
                or (row['status']!='pending' and row['review_role']!='owner')):
            raise ValueError('Dispatch incident has an invalid reporter, reviewer, quantity or date.')
        facts[company,'stock_dispatch.incident_reported',identifier] = (transfer_id,row['reporter'],row['qty'])
        if row['status']!='pending':
            facts[company,'stock_dispatch.incident_'+row['status'],identifier] = (transfer_id,row['reviewer'],row['settled_qty'])

    for row in db.execute('SELECT company,transfer,schedule_revision,event_id FROM stock_dispatch_overdue_alerts'):
        facts[row['company'],'stock_dispatch.overdue',row['event_id']] = (
            row['transfer'],dispatch_overdue.SYSTEM_ACTOR,row['schedule_revision'])

    schedule = {}
    started = set()
    incidents = {}
    events = list(db.execute("""
        SELECT a.company,a.id,a.action,a.subject,a.actor,a.created,m.role,o.payload,o.event AS outbox_event
        FROM audit a LEFT JOIN members m ON m.company=a.company AND m.user_id=a.actor
        LEFT JOIN outbox o ON o.id=a.id WHERE a.action LIKE 'stock_dispatch.%' ORDER BY a.id
    """))
    for event in events:
        key = event['company'],event['subject']
        if (event['action']=='stock_dispatch.rescheduled' and key not in schedule
                and key[1] in ships.get(key[0],{})):
            previous,_ = _schedule_payload(event)
            schedule[key] = previous,0
    for row in events:
        event = dict(row)
        company,action,ref = (event[k] for k in ('company','action','subject'))
        if action=='stock_dispatch.rescheduled':
            if ref not in ships.get(company,{}):
                continue
            previous,value = _schedule_payload(event)
            current,revision = schedule.get((company,ref),(previous,0))
            if (previous!=current or event['role'] not in ('owner','accountant')
                    or not ships[company][ref]['remaining']):
                raise ValueError('Invalid dispatch schedule transition.')
            schedule[company,ref] = value,revision+1
            continue
        key = company,action,event['id'] if action=='stock_dispatch.overdue' else ref
        match = facts.pop(key,None)
        if match is None or match[1]!=event['actor']:
            raise ValueError('Dispatch audit lacks a matching document or actor.')
        transfer_id,_,amount = match
        ship = ships[company][transfer_id]
        remaining = ship['remaining']
        if action=='stock_dispatch.sent':
            if event['id']<=amount:
                raise ValueError('Dispatch was sent before its stock approval.')
            started.add((company,transfer_id))
            continue
        if (company,transfer_id) not in started:
            raise ValueError('Dispatch movement, incident or alert precedes shipment.')

        if action=='stock_dispatch.overdue':
            date,revision = schedule.get((company,transfer_id),(transfers[company][transfer_id]['expected_on'],0))
            if (ref!=transfer_id or amount!=revision or not remaining
                    or date is None or date>=_event_date(event['created'])):
                raise ValueError('Dispatch overdue alert does not match its historical schedule or open quantity.')
            ship['alerts'][str(revision)] = event['id']
        elif action=='stock_dispatch.incident_reported':
            if amount>remaining or (company,transfer_id) in incidents:
                raise ValueError('Dispatch incident exceeds remaining stock or duplicates a pending incident.')
            incidents[company,transfer_id] = ref
            ship['incidents'][ref] = {'qty':amount,'status':'pending','settled_qty':0}
        elif action in ('stock_dispatch.incident_approved','stock_dispatch.incident_dismissed'):
            if incidents.get((company,transfer_id))!=ref:
                raise ValueError('Dispatch incident review has no matching pending incident.')
            record = ship['incidents'][ref]
            status = 'approved' if action.endswith('approved') else 'dismissed'
            if (status=='approved' and not 0 < amount <= min(remaining,record['qty'])
                    or status=='dismissed' and amount!=0):
                raise ValueError('Dispatch incident settlement exceeds remaining or reported stock.')
            del incidents[company,transfer_id]
            record.update(status=status,settled_qty=amount)
            ship['lost'] += amount
            ship['remaining'] -= amount
        else:
            if amount>remaining:
                raise ValueError('Dispatch movement exceeds the historical quantity in transit.')
            kind = 'receive' if action=='stock_dispatch.receive' else 'recover'
            ship['movements'][ref] = {'kind':kind,'qty':amount}
            ship['received' if kind=='receive' else 'recovered'] += amount
            ship['remaining'] -= amount
    if facts:
        raise ValueError('Dispatch documents do not have all required audit events.')

    for company,documents in ships.items():
        for ref,ship in documents.items():
            transfer = transfers[company][ref]
            expected = transfer['expected_on'],transfer['schedule_revision']
            if schedule.get((company,ref),(expected[0],0))!=expected:
                raise ValueError('Dispatch schedule or revision disagrees with stored history.')
            remaining_by_product[company,transfer['product']] += ship['remaining']
            ship['status'] = ('in_transit' if ship['qty']==ship['remaining'] else 'partial' if ship['remaining']
                              else 'closed' if ship['recovered'] or ship['lost'] else 'posted')
    return ships,remaining_by_product,receives


def metrics(db, company, documents, *, postgres=False):
    marker = '%s' if postgres else '?'
    view = 'sales_dispatch_progress' if postgres else 'stock_dispatch_progress'
    expected = documents.get(company,{})
    checked = set()
    for row in db.execute(f"""
        SELECT id,qty,received,recovered,lost,remaining FROM {view} WHERE company={marker}
    """,(company,)):
        identifier = row['id']
        if identifier not in expected or any(row[k]!=expected[identifier][k] for k in
                                             ('qty','received','recovered','lost','remaining')):
            raise ValueError('Dispatch progress differs from the audited movements.')
        checked.add(identifier)
    if checked!=expected.keys():
        raise ValueError('Dispatch progress is missing an audited shipment.')
    return expected
