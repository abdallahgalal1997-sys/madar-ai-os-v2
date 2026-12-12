"""Account names, ledger and balance reconciliation for PostgreSQL 018."""
from datetime import datetime, timezone
from hashlib import sha256
import json
import re

from madar import account_ledger, chart_accounts, postgres_migration, reports, trial_balance


ACCOUNT_NAME_TABLE = postgres_migration.Table(
    'company_account_names', ('company','account','display_name','revision'), ('company','account'),
    integers=('revision',), nullable=('display_name',),
)

DATED = """
WITH dated AS (
    SELECT seq,ref,kind,debit,credit,amount,posted_at,customer
    FROM sales_ledger_journal WHERE company=:company
)
"""


def utc(value):
    if value is None:
        return None
    parsed = datetime.fromisoformat(value) if isinstance(value,str) else value
    return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)


def chart(db, company):
    return list(db.execute(chart_accounts.CHART.replace('n.company=?','n.company=%s')+' ORDER BY a.display_order',
                           (company,)))


def validate_source_history(db):
    base = {row['code']:row['standard_name'] for row in db.execute('SELECT code,standard_name FROM operating_accounts')}
    current = {}
    for row in db.execute("""
        SELECT a.company,a.subject,a.actor,m.role,o.event,o.payload
        FROM audit a LEFT JOIN outbox o ON o.id=a.id
        LEFT JOIN members m ON m.company=a.company AND m.user_id=a.actor
        WHERE a.action='ledger.account_renamed' ORDER BY a.id
    """):
        key = row['company'],row['subject']
        try:
            payload = json.loads(row['payload'])
            revision,previous,name = (payload[k] for k in ('revision','previous_name','name'))
            expected_previous,last_revision = current.get(key,(base[row['subject']],0))
            if (row['role']!='owner' or row['event']!='ledger.account_renamed'
                    or payload['company']!=key[0] or payload['account']!=key[1]
                    or previous!=expected_previous or type(revision) is not int or revision!=last_revision+1
                    or not isinstance(name,str) or not 1 <= len(name) <= 80 or name!=name.strip() or not name.isprintable()):
                raise ValueError()
        except (KeyError,ValueError,TypeError) as error:
            raise ValueError('Account name history does not match the company, account or revision.') from error
        current[key] = name,revision
    for row in db.execute('SELECT company,account,display_name,revision FROM company_account_names'):
        key = row['company'],row['account']
        name = row['display_name']
        if name is not None and (not 1 <= len(name) <= 80 or not name.isprintable() or name!=name.strip()):
            raise ValueError('Stored account name is invalid.')
        if current.pop(key,None)!=(name if name is not None else base[key[1]],row['revision']):
            raise ValueError('Stored account name or revision differs from audited history.')
    if current:
        raise ValueError('An audited account rename lacks its stored company revision.')


def migration_metrics(db, company, *, postgres=False):
    names = chart(db,company) if postgres else chart_accounts.accounts(db,company)
    if postgres:
        cursor = db.execute('SELECT seq,ref,kind,debit,credit,amount,posted_at,customer FROM sales_ledger_journal '
                            'WHERE company=%s ORDER BY seq',(company,))
    else:
        cursor = db.execute(trial_balance.DATED_JOURNAL+'SELECT * FROM dated ORDER BY seq',{'company':company})
    digest = sha256()
    count = 0
    undated = 0
    for row in cursor:
        posted_at = utc(row['posted_at'])
        entry = [row[key] for key in ('seq','ref','kind','debit','credit','amount')]
        entry += [posted_at.isoformat() if posted_at is not None else None,row['customer']]
        digest.update(json.dumps(entry,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
        digest.update(b'\n')
        count += 1
        undated += posted_at is None
    return {'account_chart':names,'account_ledger_digest':digest.hexdigest(),
            'account_ledger_rows':count,'account_ledger_undated':undated}


def _execute(db, sql, params):
    template = DATED + sql.removeprefix(trial_balance.DATED_JOURNAL)
    return db.execute(re.sub(r':([a-z_]+)',r'%(\1)s',template),params)


def trial_report(db, company, reference):
    first,last,start,end = _window(reference)
    rows = {row['account']:{key:int(row[key]) for key in ('opening','debit','credit','undated_sides')}
            for row in _execute(db,trial_balance.BALANCES,dict(company=company,start=start,end=end))}
    names = {row['code']:row['name'] for row in chart(db,company)}
    return trial_balance.render(first,last,rows,names)


def _window(reference):
    first,last,start,end = reports.cairo_period({'from':reference['from'],'to':reference['to']})
    return first,last,utc(start),utc(end)


def ledger_report(db, company, reference, *, staff=False):
    first,last,start,end = _window(reference)
    account,page = reference['account'],reference['page']
    params = dict(company=company,account=account,start=start,end=end,
                  size=reports.PAGE_SIZE,offset=(page-1)*reports.PAGE_SIZE)
    raw = _execute(db,account_ledger.SUMMARY,params).fetchone()
    totals = {key:int(value) for key,value in raw.items() if key!='all_entries'}
    names = {row['code']:row['name'] for row in chart(db,company)}
    if staff and account not in names and not raw['all_entries']:
        from madar import core
        raise core.Problem(404,'ledger_account_not_found')
    entries = list(_execute(db,account_ledger.ENTRIES,{**params,'opening':totals['opening']}))
    for entry in entries:
        entry['balance'] = int(entry['balance'])
    if staff:
        from madar.procurement_storage import normalize
        entries=[normalize(e) for e in entries]
    return account_ledger.render(account,first,last,page,totals,entries,names)
