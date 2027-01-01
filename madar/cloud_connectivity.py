"""V10.2 foundation. Development only until the PostgreSQL cutover passes M280."""
import hmac
import hashlib
from datetime import datetime, timezone

from madar import core, master_access, storage


from madar.runtime_policy import require_runtime


def connection(db):
    if storage.schema_version(db) != len(core.MIGRATIONS):
        raise core.Problem(503, 'schema_not_ready')
    return {'status': 'ONLINE', 'server_time': datetime.now(timezone.utc).isoformat(),
            'api_version': 'v1', 'database_runtime': 'sqlite_development'}


# Known existing outbox event prefixes; these are invalidation categories, not
# invented event contracts. Unknown event types fall into the generic revision.
GROUPS = {
    'customers': ('customer.', 'prospect.', 'followup.'),
    'orders': ('order.', 'invoice.', 'sales_document.', 'quotation.', 'sale_return.'),
    'inventory': ('product.', 'stock_', 'inventory_count.'),
    'finance': ('receipt.', 'customer_refund.', 'handover.', 'wallet.', 'expense.', 'cash_count.'),
    'field': ('visit.', 'location.', 'plan.', 'field.'),
}


def revisions(db, company, user, session_token):
    role = core.role_for(db, company, user)
    access = master_access.effective(db, company, user, role)
    # An owner-only pilot. No timing/subject/payload exposure to restricted
    # users or reps, until object-level event authorization exists.
    if role != 'owner' or access['read'] is not None or not all(access['modules'].values()):
        raise core.Problem(403, 'event_scope_unavailable')
    rows = core.rows(db, '''SELECT o.event, MAX(o.id) AS latest FROM outbox o
        JOIN audit a ON a.id=o.id WHERE a.company=? GROUP BY o.event''', company)
    latest = {group: 0 for group in GROUPS}
    latest['all'] = 0
    for row in rows:
        latest['all'] = max(latest['all'], row['latest'])
        for group, prefixes in GROUPS.items():
            if row['event'].startswith(prefixes):
                latest[group] = max(latest[group], row['latest'])
    # A revision is a session-scoped opaque equality token, never a global
    # audit sequence or raw event payload. No persistence outside the outbox.
    def token(group, value):
        return hmac.new(session_token.encode(), f'{company}:{group}:{value}'.encode(), hashlib.sha256).hexdigest()
    return {'scope': 'owner_outbox_only', 'revisions': {k: token(k, v) for k, v in latest.items()}}


# Live snapshots are intentionally narrower than the main workspace. Audit rows
# without an outbox payload (e.g. published access policies) also invalidate it.
# Count + max avoids missing a late commit with a lower PostgreSQL identity.
LIVE_GROUPS = {**GROUPS,
    'commerce': ('online.', 'online_', 'affiliate.', 'price.'),
    'inventory': (*GROUPS['inventory'], 'inventory.', 'price.'),
    'configuration': ('access.', 'workflow.', 'workspace.', 'branding.', 'member.', 'configuration.'),
    'notifications': ('notification.', 'notifications.', 'task.'),
}


def live_projection(db, company, session_token, *, backend=storage, placeholder='?'):
    """Trusted caller must authorize a full owner within the same read snapshot.

    No subject, payload, actor, raw sequence or cross-tenant event is returned.
    This is state reconciliation, not delivery of every individual event.
    """
    query = 'SELECT action,COUNT(*) AS n,MAX(id) AS latest FROM audit WHERE company='+placeholder+' GROUP BY action'
    groups = {group: [] for group in (*LIVE_GROUPS, 'all')}
    for row in backend.rows(db, query, company):
        item = (row['action'], row['n'], row['latest'])
        groups['all'].append(item)
        for group, prefixes in LIVE_GROUPS.items():
            if row['action'].startswith(prefixes):
                groups[group].append(item)
    import json
    def revision(group, items):
        value = json.dumps([company, group, sorted(items)], separators=(',', ':'))
        return hmac.new(session_token.encode(), value.encode(), hashlib.sha256).hexdigest()
    counts = {}
    # These are counts of records, not stock quantities or sales documents.
    for key, table in (('customers','customers'), ('order_lines','orders'), ('products','products')):
        counts[key] = backend.one(db, 'SELECT COUNT(*) AS n FROM '+table+' WHERE company='+placeholder, company)['n']
    return {'revisions': {key:revision(key,items) for key,items in groups.items()}, 'counts': counts}


def live_state(db, company, user, session_token):
    role = core.role_for(db, company, user)
    access = master_access.effective(db, company, user, role)
    result = {'role':role, 'access':access, 'account':user['email'],
              'scope':'access_only', 'database_runtime':'sqlite_development'}
    if role == 'owner' and access['read'] is None and all(access['modules'].values()):
        result.update(scope='owner_snapshot', **live_projection(db, company, session_token))
    return result


def field_allowed(role, access):
    return (role == 'rep' and access['read'] is None
            and (access['write'] is None or 'field' in access['write']))


def mobile_field_access(db, company, user):
    """Minimal scoped authorization heartbeat for the native background worker."""
    role = core.role_for(db, company, user)
    access = master_access.effective(db, company, user, role)
    return {'account': user['email'], 'company': company,
            'field_allowed': field_allowed(role, access)}


def mobile_status(db, user):
    """Authenticated, membership-scoped native heartbeat; no raw audit or customer data."""
    from madar import notifications
    result = connection(db)
    companies = core.rows(db, """SELECT c.id,c.name,m.role FROM companies c JOIN members m
        ON c.id=m.company WHERE m.user_id=? ORDER BY c.name,c.id""", user['id'])
    for company in companies:
        access = master_access.effective(db, company['id'], user, company['role'])
        master_access.mark_native_workspace(company,access)
        company['field_allowed'] = field_allowed(company['role'], access)
        company['notifications_unread'] = (notifications.unread_count(db, company['id'], user,
            company['role']) if access['read'] is None else None)
    return {**result, 'companies': companies, 'account': user['email']}
