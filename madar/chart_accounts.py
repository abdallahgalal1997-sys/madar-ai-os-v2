from madar import core

CHART = """
SELECT a.code,a.standard_name,a.category,a.normal_side,
       n.display_name,COALESCE(n.display_name,a.standard_name) AS name,
       COALESCE(n.revision,0) AS revision
  FROM operating_accounts a
  LEFT JOIN company_account_names n ON n.account=a.code AND n.company=?
"""


def accounts(db, company):
    return core.rows(db, CHART + ' ORDER BY a.display_order', company)


def report(db, company, role):
    core.require_role(role, 'owner', 'accountant')
    return {'accounts': accounts(db, company)}


def rename(db, company, user, role, code, data):
    core.require_role(role, 'owner')
    if set(data) != {'display_name', 'revision'} or type(data['revision']) is not int:
        raise core.Problem(400, 'invalid_account_name')
    name = data['display_name']
    if not isinstance(name, str):
        raise core.Problem(400, 'invalid_account_name')
    name = name.strip() or None
    if name and (len(name) > 80 or not name.isprintable()):
        raise core.Problem(400, 'invalid_account_name')
    current = core.one(db, CHART + ' WHERE a.code=?', company, code)
    if current is None:
        raise core.Problem(404, 'ledger_account_not_found')
    if current['revision'] != data['revision']:
        raise core.Problem(409, 'ledger_account_changed')
    if current['display_name'] == name:
        return dict(current)
    revision = current['revision'] + 1
    db.execute("""INSERT INTO company_account_names (company,account,display_name,revision) VALUES (?,?,?,?)
                  ON CONFLICT(company,account) DO UPDATE
                    SET display_name=excluded.display_name,revision=excluded.revision""",
               (company, code, name, revision))
    resolved_name = name or current['standard_name']
    core.audit(db, company, user['id'], 'ledger.account_renamed', code,
               {'account': code, 'previous_name': current['name'], 'name': resolved_name, 'revision': revision})
    return dict(current) | {'display_name': name, 'name': resolved_name, 'revision': revision}
