"""Scoped current receivable ageing, independent of invoice allocation.

Credits are applied to oldest debits for analysis only. This never posts or
allocates payments. Unknown dates make the customer's entire balance unknown.
"""
from datetime import datetime, timezone
from madar import core, reports, procurement_storage as st

BUCKETS = ('0_30', '31_60', '61_90', 'over_90', 'unknown')


def age_balance(entries, today):
    result = dict.fromkeys(BUCKETS, 0)
    balance = sum(e['debit'] - e['credit'] for e in entries)
    if balance <= 0:
        return result
    dates = []
    for entry in entries:
        try:
            d = datetime.fromisoformat(entry['posted_at']).replace(tzinfo=timezone.utc).astimezone(reports.CAIRO).date()
            if d > today:
                raise ValueError()
        except (ValueError, TypeError, OverflowError):
            result['unknown'] = balance
            return result
        dates.append((d, entry['debit']))
    # Remaining balance is the newest debits after offsetting all credits.
    for d, debit in sorted(dates, reverse=True):
        remaining = min(balance, debit)
        days = (today-d).days
        key = '0_30' if days <= 30 else '31_60' if days <= 60 else '61_90' if days <= 90 else 'over_90'
        result[key] += remaining
        balance -= remaining
        if not balance:
            break
    return result


def workspace(db, company, user, role, *, postgres=False, scoped_staff=False):
    if scoped_staff and not postgres:
        raise ValueError("Scoped staff projection requires PostgreSQL.")
    today = datetime.now(reports.CAIRO).date()
    scope = ' AND c.rep=?' if role == 'rep' else ''
    params = (company,user['id']) if role == 'rep' else (company,)
    sql='''SELECT c.id,c.rep,u.email,COALESCE(SUM(a.debit-a.credit),0) AS balance,
      (SELECT MIN(f.due_date) FROM customer_followups f WHERE f.company=c.company AND f.customer=c.id
       AND f.reason='collection' AND f.completed_at IS NULL) AS next_followup
      FROM customers c LEFT JOIN users u ON u.id=c.rep LEFT JOIN account_entries a
      ON a.company=c.company AND a.customer=c.id WHERE c.company=?''' + scope + \
      ' GROUP BY c.company,c.id,c.rep,u.email'
    if postgres: sql=sql.replace('account_entries a','sales_account_entries a')
    if scoped_staff:
        sql=sql.replace('LEFT JOIN users u ON u.id=c.rep ','').replace(
            'u.email,','phone_preview_member_email(c.company,c.rep) AS email,').replace(
            'c.rep,u.email','c.rep,phone_preview_member_email(c.company,c.rep)')
    customers=st.rows(db,sql,params,postgres=postgres)
    debtors = {c['id']:c for c in customers if c['balance']>0}
    entries = {key:[] for key in debtors}
    sql='''SELECT a.customer,a.debit,a.credit,a.posted_at FROM account_entries a
        JOIN customers c ON c.company=a.company AND c.id=a.customer WHERE c.company=?''' + scope
    if postgres: sql=sql.replace('account_entries a','sales_account_entries a')
    for e in st.rows(db,sql,params,postgres=postgres):
        if e['customer'] in entries:
            entries[e['customer']].append(e)
    ageing = dict.fromkeys(BUCKETS,0)
    followups = dict.fromkeys(('overdue','today','future','unscheduled'),0)
    reps = {}
    for key,c in debtors.items():
        for bucket,amount in age_balance(entries[key],today).items():
            ageing[bucket] += amount
        day = c['next_followup']
        state = 'unscheduled' if not day else 'overdue' if day<today.isoformat() else 'today' if day==today.isoformat() else 'future'
        followups[state] += 1
        rep = reps.setdefault(c['rep'], {'rep':c['rep'],'email':c['email'],'due':0,'count':0})
        rep['due'] += c['balance']; rep['count'] += 1
    return {'as_of':today.isoformat(),'due':sum(c['balance'] for c in debtors.values()),
            'credit':sum(-c['balance'] for c in customers if c['balance']<0), 'due_count':len(debtors),
            'ageing':ageing,'followups':followups,'reps':sorted(reps.values(),key=lambda r:-r['due']),
            'method':'fifo_posting_date_estimate'}
