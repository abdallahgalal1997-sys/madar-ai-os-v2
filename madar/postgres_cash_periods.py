"""Cash count and posting-period reconciliation for the isolated PostgreSQL pilot."""
from collections import defaultdict
from datetime import date, datetime, timezone
import json

from madar import postgres_migration, reports


T = postgres_migration.Table
COUNT_TABLES = (
    T('cash_counts', ('company','id','actor','expected','counted','journal_revision','note','created','source_sequence'),
      ('company','id'), integers=('expected','counted','journal_revision','source_sequence'), timestamps=('created',),
      source_rowid=True),
    T('cash_count_reviews', ('company','count_id','reviewer','decision','reason','created'), ('company','count_id'),
      timestamps=('created',)),
)
# Import this last: the guard must remain active for new writes after historical journals have been inserted.
PERIOD_TABLE = T('posting_period_locks',
                 ('company','closed_through','cutoff_utc','revision','reason','changed_by','changed_at'), ('company',),
                 integers=('revision',), dates=('closed_through',), timestamps=('cutoff_utc','changed_at'),
                 nullable=('closed_through','cutoff_utc'))

PERIOD_CLOSED = 'ledger.period_closed'
PERIOD_REOPENED = 'ledger.period_reopened'

EVENTS = """
WITH scoped AS (
    SELECT company FROM cash_counts UNION SELECT company FROM posting_period_locks
    UNION SELECT company FROM audit WHERE action IN ('ledger.period_closed','ledger.period_reopened')
), facts AS (
    SELECT j.company,j.ref,
           CASE j.kind WHEN 'handover' THEN 'handover.approved'
                       WHEN 'expense' THEN 'expense.approved'
                       WHEN 'sale_return' THEN 'sale_return.received'
                       ELSE j.kind || '.posted' END AS action,
           j.kind,j.amount,j.debit,j.credit,j.posted_at,j.{sequence} AS revision
    FROM journal j JOIN scoped s ON s.company=j.company
    WHERE j.kind NOT IN ('cash_shortage','cash_surplus')
    UNION ALL
    SELECT company,id,'cash_count.recorded',NULL,NULL,NULL,NULL,NULL,NULL FROM cash_counts
    UNION ALL
    SELECT r.company,r.count_id,'cash_count.reviewed',j.kind,j.amount,j.debit,j.credit,j.posted_at,j.{sequence}
    FROM cash_count_reviews r LEFT JOIN journal j ON j.company=r.company AND j.ref=r.count_id
       AND j.kind IN ('cash_shortage','cash_surplus')
)
SELECT f.*,a.id AS event_id,a.actor,a.created AS event_time,NULL AS payload,NULL AS outbox_action
FROM facts f LEFT JOIN audit a ON a.company=f.company AND a.subject=f.ref AND a.action=f.action
UNION ALL
SELECT a.company,a.subject,a.action,NULL,NULL,NULL,NULL,NULL,NULL,a.id,a.actor,a.created,o.payload,o.event
FROM audit a LEFT JOIN outbox o ON o.id=a.id
WHERE a.action IN ('ledger.period_closed','ledger.period_reopened')
ORDER BY event_id
"""


def _utc(value):
    if isinstance(value,str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _cutoff(through):
    date_value = date.fromisoformat(through)
    if date_value.isoformat() != through:
        raise ValueError('Non-canonical posting period date.')
    return _utc(reports.cairo_period({'from':through,'to':through})[3])


def _period_change(event, previous):
    try:
        state = json.loads(event['payload'])
        through = state['closed_through']
        revision = state['revision']
        reason = state['reason']
        if (event['company'] != event['ref'] or event['outbox_action'] != event['action']
                or state['company'] != event['company'] or state['from_closed_through'] != previous['closed_through']
                or type(revision) is not int or revision != previous['revision']+1
                or not isinstance(reason,str) or not 1 <= len(reason.strip()) <= 250):
            raise ValueError()
        if event['action'] == PERIOD_CLOSED:
            cutoff = _cutoff(through)
            if (date.fromisoformat(through) > _utc(event['event_time']).astimezone(reports.CAIRO).date()
                    or (previous['closed_through'] and through <= previous['closed_through'])):
                raise ValueError()
        else:
            if through is not None or previous['closed_through'] is None:
                raise ValueError()
            cutoff = None
    except (KeyError,TypeError,ValueError,OverflowError) as error:
        raise ValueError('Posting period audit history is inconsistent.') from error
    return {'closed_through':through,'cutoff_utc':cutoff,'revision':revision,'reason':reason,'changed_by':event['actor']}


def _assert_open(event, cutoff):
    if cutoff is not None and (event['posted_at'] is None or _utc(event['posted_at']) < cutoff):
        raise ValueError('Journal evidence contains a posting inside a closed period.')


def historical_metrics(db, *, postgres=False):
    sequence = 'source_sequence' if postgres else 'rowid'
    counts = {}
    for row in db.execute(f"""
        SELECT c.*,c.{sequence} AS count_sequence,r.reviewer,r.decision,m.role,u.role AS review_role
        FROM cash_counts c LEFT JOIN cash_count_reviews r ON r.company=c.company AND r.count_id=c.id
        JOIN members m ON c.company=m.company AND c.actor=m.user_id
        LEFT JOIN members u ON r.company=u.company AND r.reviewer=u.user_id
    """):
        values = dict(row)
        if (values['role'] not in ('owner','accountant') or not 0 <= values['counted'] <= 9_999_999_999
                or values['journal_revision'] < 0 or (values['decision'] is not None and
                    (values['review_role'] != 'owner' or values['counted'] == values['expected']))):
            raise ValueError('Cash count has an invalid actor, reviewer, quantity or review.')
        counts[values['company'],values['id']] = values

    position = defaultdict(lambda:[0,0])
    periods = defaultdict(lambda:{'closed_through':None,'revision':0,'cutoff_utc':None})
    transitions = defaultdict(list)
    latest = {}
    documents = defaultdict(dict)
    observed = set()
    for row in db.execute(EVENTS.format(sequence=sequence)):
        event = dict(row)
        company,identifier,action,event_id = (event[key] for key in ('company','ref','action','event_id'))
        if event_id is None or event_id in observed:
            raise ValueError('Cash or posting period history requires one distinct audit event per operation.')
        observed.add(event_id)
        if action in (PERIOD_CLOSED,PERIOD_REOPENED):
            periods[company] = _period_change(event,periods[company])
            transitions[company].append(periods[company]['closed_through'])
            continue
        balance,revision = position[company]
        if action == 'cash_count.recorded':
            count = counts[company,identifier]
            previous = latest.get(company)
            if (count['actor'] != event['actor'] or
                    (previous and counts[company,previous]['count_sequence'] >= count['count_sequence']) or
                    (count['expected'],count['journal_revision']) != (balance,revision)):
                raise ValueError('Historical cash count balance, journal revision or audit order differs.')
            latest[company] = identifier
            difference = count['counted']-balance
            documents[company][identifier] = {
                'expected':balance,'counted':count['counted'],'difference':difference,'journal_revision':revision,
                'decision':count['decision'],'balance_before_review':None,'balance_after_review':None,
                'posted_kind':None,'posted_amount':None,'posted_debit':None,'posted_credit':None,
            }
            continue
        if action == 'cash_count.reviewed':
            document = documents[company].get(identifier)
            if document is None or counts[company,identifier]['reviewer'] != event['actor']:
                raise ValueError('Cash count review is missing its prior count or reviewer.')
            difference = document['difference']
            adjustment = document['decision']=='adjust'
            actual = tuple(event[k] for k in ('kind','amount','debit','credit'))
            if adjustment:
                if (latest[company] != identifier or (balance,revision) != (document['expected'],document['journal_revision'])):
                    raise ValueError('Historical cash settlement was approved against a stale count.')
                expected = (('cash_shortage',-difference,'CASH_SHORTAGE','CASH') if difference<0 else
                            ('cash_surplus',difference,'CASH','CASH_SURPLUS'))
            else:
                expected = (None,None,None,None)
            if actual != expected:
                raise ValueError('Cash settlement journal does not match the reviewed difference.')
            document.update(zip(('posted_kind','posted_amount','posted_debit','posted_credit'),actual))
            document.update(balance_before_review=balance,balance_after_review=balance+(difference if adjustment else 0))
        if event['kind'] is not None:
            _assert_open(event,periods[company]['cutoff_utc'])
        if event['debit']=='CASH' or event['credit']=='CASH':
            position[company] = [balance+(event['amount'] if event['debit']=='CASH' else -event['amount']),
                                 max(revision,event['revision'])]

    result = {}
    for row in db.execute('SELECT company,closed_through,cutoff_utc,revision,reason,changed_by FROM posting_period_locks'):
        state = dict(row)
        company = state.pop('company')
        if state['closed_through'] is not None and postgres:
            state['closed_through'] = state['closed_through'].isoformat()
        if state['cutoff_utc'] is not None:
            state['cutoff_utc'] = _utc(state['cutoff_utc'])
        if state != periods[company] or not transitions[company]:
            raise ValueError('Stored posting period disagrees with the audit history or Cairo cutoff.')
        result[company] = {k:state[k] for k in ('closed_through','revision')}
        result[company].update(cutoff_utc=state['cutoff_utc'].isoformat() if state['cutoff_utc'] else None,
                               transitions=transitions[company])
    if result.keys() != transitions.keys():
        raise ValueError('Posting period audit exists without its stored state.')
    return documents,result


def target_documents(db, company, history):
    result = {}
    for row in db.execute("""
        SELECT id,expected,counted,journal_revision,difference,decision,posted_kind,posted_amount,posted_debit,posted_credit
        FROM sales_cash_count_check WHERE company=%s
    """,(company,)):
        identifier = row.pop('id')
        document = history.get(identifier)
        if identifier in result or document is None or any(document[key]!=value for key,value in row.items()):
            raise ValueError('PostgreSQL cash count documents differ from their audited history.')
        result[identifier] = document
    if result.keys() != history.keys():
        raise ValueError('PostgreSQL cash counts are missing from the reconciliation view.')
    return result
