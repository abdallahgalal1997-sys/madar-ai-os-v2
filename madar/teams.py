from madar import core


def workspace(db, company, role):
    if role == 'rep':
        return {'items': [], 'members': []}
    return {
        'items': core.rows(db, """SELECT t.id,t.name,COUNT(DISTINCT m.rep) AS reps,COUNT(c.id) AS customers
                                  FROM sales_teams t LEFT JOIN sales_team_members m
                                    ON m.company=t.company AND m.team=t.id
                                  LEFT JOIN customers c ON c.company=m.company AND c.rep=m.rep
                                  WHERE t.company=? GROUP BY t.id ORDER BY t.name,t.id""", company),
        'members': core.rows(db, 'SELECT rep,team FROM sales_team_members WHERE company=?', company) if role == 'owner' else [],
    }


def create(db, company, user, data):
    if set(data) != {'name'}:
        raise core.Problem(400, 'invalid_team_fields')
    name = core.field(data, 'name', 100)
    if core.one(db, 'SELECT id FROM sales_teams WHERE company=? AND name=?', company, name):
        raise core.Problem(409, 'sales_team_exists')
    team = core.identifier()
    db.execute('INSERT INTO sales_teams VALUES (?,?,?)', (company, team, name))
    core.audit(db, company, user['id'], 'sales_team.created', team)
    return {'id':team}


def assign(db, company, user, data):
    if set(data) != {'rep','team'}:
        raise core.Problem(400, 'invalid_team_fields')
    rep = core.field(data, 'rep')
    team = data['team']
    if not core.one(db, "SELECT user_id FROM members WHERE company=? AND user_id=? AND role='rep'", company, rep):
        raise core.Problem(404, 'rep_not_found')
    if team is None:
        db.execute('DELETE FROM sales_team_members WHERE company=? AND rep=?', (company, rep))
    else:
        if not isinstance(team, str) or not core.one(
                db, 'SELECT id FROM sales_teams WHERE company=? AND id=?', company, team):
            raise core.Problem(404, 'sales_team_not_found')
        db.execute("""INSERT INTO sales_team_members VALUES (?,?,?) ON CONFLICT(company,rep)
                      DO UPDATE SET team=excluded.team""", (company, rep, team))
    core.audit(db, company, user['id'], 'sales_team.assignment', rep, {'rep':rep, 'team':team})
    return {'rep':rep, 'team':team}
