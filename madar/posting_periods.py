from datetime import datetime

from madar import core, reports, procurement_storage as st


def state(db, company, role, *, postgres=False, scoped=False):
    core.require_role(role, 'owner', 'accountant')
    statement = """SELECT p.closed_through,p.revision,p.reason,p.changed_at,u.email AS changed_by
                              FROM posting_period_locks p JOIN users u ON u.id=p.changed_by
                              WHERE p.company=?"""
    if scoped: statement="SELECT * FROM staff_period_state(?)"
    current=st.one(db,statement,(company,),postgres=postgres)
    status = dict(current) if current else {'closed_through': None, 'revision': 0}
    return {**status, 'today': datetime.now(reports.CAIRO).date().isoformat()}


def change(db, company, user, role, action, data, *, postgres=False, scoped=False):
    core.require_role(role, 'owner')
    fields = {'revision', 'reason', 'through'} if action == 'close' else {'revision', 'reason'}
    if set(data) != fields or type(data['revision']) is not int:
        raise core.Problem(400, 'invalid_posting_period')
    reason = core.field(data, 'reason', 250)
    current = state(db,company,role,postgres=postgres,scoped=scoped)
    if data['revision'] != current['revision']:
        raise core.Problem(409, 'posting_period_changed')
    previous = current['closed_through']
    through = cutoff = None
    if action == 'close':
        through = data['through']
        try:
            if not isinstance(through, str):
                raise ValueError()
            _, _, _, cutoff = reports.cairo_period({'from': through, 'to': through})
        except (ValueError, OverflowError):
            raise core.Problem(400, 'invalid_posting_period') from None
        if through > current['today'] or (previous and through <= previous):
            raise core.Problem(400, 'invalid_posting_period')
    elif previous is None:
        raise core.Problem(409, 'posting_period_open')
    revision = current['revision'] + 1
    statement = """INSERT INTO posting_period_locks
                    (company,closed_through,cutoff_utc,revision,reason,changed_by) VALUES (?,?,?,?,?,?)
                  ON CONFLICT(company) DO UPDATE SET closed_through=excluded.closed_through,
                    cutoff_utc=excluded.cutoff_utc,revision=excluded.revision,reason=excluded.reason,
                    changed_by=excluded.changed_by,changed_at=CURRENT_TIMESTAMP"""
    params=(company,through,cutoff,revision,reason,user['id'])
    if postgres:
        statement=statement.replace("reason,changed_by) VALUES (?,?,?,?,?,?)","reason,changed_by,changed_at) VALUES (?,?,?,?,?,?,CURRENT_TIMESTAMP)")
    st.execute(db,statement,params,postgres=postgres)
    event = 'ledger.period_closed' if action == 'close' else 'ledger.period_reopened'
    st.audit(db,company,user,event,company,{'from_closed_through':previous,'closed_through':through,'reason':reason,'revision':revision},postgres=postgres)
    return state(db,company,role,postgres=postgres,scoped=scoped)
