"""Validate team assignment history and reproduce the existing item-movement report."""

from madar import item_reports, postgres_migration, reports, teams


TABLES = (
    postgres_migration.Table('sales_teams', ('company','id','name'), ('company','id')),
    postgres_migration.Table('sales_team_members', ('company','rep','team'), ('company','rep')),
    postgres_migration.Table('order_sales_teams', ('company','order_id','team'), ('company','order_id')),
)


def validate_source(db):
    if db.execute("""
        SELECT 1 FROM sales_team_members t JOIN members m ON m.company=t.company AND m.user_id=t.rep
        WHERE m.role<>'rep' LIMIT 1
    """).fetchone():
        raise ValueError('A sales team assignment must belong to a representative in the same company.')


def workspace(db, company, role):
    if role=='rep':
        return {'items':[], 'members':[]}
    items = list(db.execute("""
        SELECT t.id,t.name,COUNT(DISTINCT m.rep) AS reps,COUNT(c.id) AS customers
        FROM sales_teams t
        LEFT JOIN sales_team_members m ON m.company=t.company AND m.team=t.id
        LEFT JOIN customers c ON c.company=m.company AND c.rep=m.rep
        WHERE t.company=%s GROUP BY t.id,t.name ORDER BY t.name COLLATE "C",t.id COLLATE "C"
    """, (company,)))
    members = list(db.execute("""
        SELECT rep,team FROM sales_team_members WHERE company=%s ORDER BY rep COLLATE "C"
    """, (company,))) if role=='owner' else []
    return {'items':items,'members':members}


def ordered_workspace(reference):
    return {**reference,'members':sorted(reference['members'],key=lambda row:row['rep'])}


def totals(rows):
    return [{**row,**{key:int(row[key]) for key in item_reports.QUANTITIES}} for row in rows]


def metrics(db, company, *, postgres=False):
    if postgres:
        directory = workspace(db,company,'owner')
        movements = totals(db.execute("""
            SELECT product,team,SUM(sold) AS sold,SUM(returned) AS returned,SUM(sellable) AS sellable,SUM(damaged) AS damaged
            FROM sales_item_movements WHERE company=%s GROUP BY product,team
        """, (company,)))
    else:
        directory = ordered_workspace(teams.workspace(db,company,'owner'))
        movements = [dict(row) for row in db.execute(item_reports.MOVEMENT_ROWS + """
            SELECT product,team,SUM(sold) AS sold,SUM(returned) AS returned,SUM(sellable) AS sellable,SUM(damaged) AS damaged
            FROM movement_rows GROUP BY product,team
        """, {'company':company})]
    movements.sort(key=lambda row:(row['product'],row['team'] is not None,row['team'] or ''))
    return {'sales_teams':{'workspace':directory,'item_movements':movements}}


def item_report(db, company, rep, reference):
    first,last,start,end = reports.cairo_period({'from':reference['from'],'to':reference['to']})
    selected = [group['id'] for group in reference['groups'] if group['id'] is not None]
    groups = [{'id':None,'name':None}]
    if selected:
        actual = {row['id']:row for row in db.execute(
            'SELECT id,name FROM sales_teams WHERE company=%s AND id=ANY(%s)', (company,selected))}
        groups = [actual[team] for team in selected if team in actual]
    aggregate = totals(db.execute("""
        WITH filtered AS (
            SELECT v.product,p.name,CASE WHEN %(selected)s THEN v.team END AS report_team,
                   v.sold,v.returned,v.sellable,v.damaged
            FROM sales_item_movements v JOIN products p ON p.company=v.company AND p.id=v.product
            WHERE v.company=%(company)s AND v.moved_at>=%(start)s::timestamptz AND v.moved_at<%(end)s::timestamptz
              AND (%(rep)s::text IS NULL OR v.rep=%(rep)s)
              AND (NOT %(selected)s OR v.team=ANY(%(teams)s::text[]))
        )
        SELECT product,name,report_team,SUM(sold) AS sold,SUM(returned) AS returned,
               SUM(sellable) AS sellable,SUM(damaged) AS damaged
        FROM filtered GROUP BY product,name,report_team ORDER BY name COLLATE "C",product COLLATE "C"
    """, dict(company=company,start=start,end=end,rep=rep,selected=bool(selected),teams=selected)))
    return item_reports.render(first,last,groups,aggregate)
