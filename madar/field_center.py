"""Field operations read model. Coordinates follow existing owner/rep site and owner tracking access."""
from madar import core, fieldwork, location, tracking_report


def workspace(db, company, user, role, query):
    core.require_role(role, 'owner', 'accountant', 'rep')
    # Reuse date validation, plan and manual visit semantics.
    field = fieldwork.workspace(db, company, user, role, query)
    rep = user['id'] if role == 'rep' else None
    params = dict(company=company, rep=rep, week=field['week'], end=field['end'])
    reps = field['targets']
    territories = [dict(r) for r in db.execute('''SELECT t.id,t.name,t.rep,u.email FROM field_territories t
        LEFT JOIN users u ON u.id=t.rep WHERE t.company=:company AND (:rep IS NULL OR t.rep=:rep)
        ORDER BY t.name''', params)]
    customers = [dict(r) for r in db.execute('''SELECT c.id,c.name,c.rep,COALESCE(cc.address,'') AS address,
        (SELECT p.region FROM field_prospects p WHERE p.company=c.company AND p.customer=c.id AND p.status='converted'
          AND (:rep IS NULL OR p.rep=:rep) ORDER BY p.updated DESC,p.id LIMIT 1) AS prospect_region,
        EXISTS(SELECT 1 FROM customer_visit_sites v WHERE v.company=c.company AND v.customer=c.id) AS manual_site,
        EXISTS(SELECT 1 FROM customer_tracking_sites s WHERE s.company=c.company AND s.customer=c.id AND s.active=1
          AND NOT EXISTS(SELECT 1 FROM customer_tracking_sites n WHERE n.company=s.company AND n.customer=s.customer AND n.id=s.id AND n.version>s.version)) AS tracking_site
        FROM customers c LEFT JOIN customer_contacts cc ON cc.company=c.company AND cc.customer=c.id
        WHERE c.company=:company AND (:rep IS NULL OR c.rep=:rep) ORDER BY c.name,c.id''', params)]
    territory_by_name = {t['name'].strip().casefold():t['id'] for t in territories}
    for c in customers:
        # No polygon or address parsing: exact declared name only.
        c['territory'] = territory_by_name.get((c.pop('prospect_region') or c['address']).strip().casefold())
        manual, tracking = c.pop('manual_site'), c.pop('tracking_site')
        c['located'] = bool(manual or tracking)
    items = [dict(r) for r in db.execute('''SELECT i.id,i.customer AS customer_id,i.visit_date,p.rep,p.status,c.name AS customer,v.id AS visit_id
        FROM plan_items i JOIN weekly_plans p ON p.company=i.company AND p.id=i.plan
        JOIN customers c ON c.company=i.company AND c.id=i.customer
        LEFT JOIN visits v ON v.company=i.company AND v.plan_item=i.id
        WHERE i.company=:company AND p.week=:week AND (:rep IS NULL OR (p.rep=:rep AND c.rep=:rep))
        ORDER BY i.visit_date,c.name,i.id''', params)]
    visits = [dict(r) for r in db.execute('''SELECT v.id,v.customer AS customer_id,v.rep,v.visit_date,c.name AS customer,v.plan_item
        FROM visits v JOIN customers c ON c.company=v.company AND c.id=v.customer
        WHERE v.company=:company AND v.visit_date BETWEEN :week AND :end AND (:rep IS NULL OR (v.rep=:rep AND c.rep=:rep))
        ORDER BY v.visit_date DESC,v.created DESC,v.id''', params)]
    prospects = [dict(r) for r in db.execute('''SELECT id,name,rep,region,status FROM field_prospects
        WHERE company=:company AND (:rep IS NULL OR rep=:rep) ORDER BY name,id''',params)]
    points = []
    if role in ('owner','rep'):
        points = [dict(r) for r in db.execute('''SELECT v.customer AS customer_id,v.latitude,v.longitude,'manual' AS source,'مرجع الزيارة' AS label
            FROM customer_visit_sites v JOIN customers c ON c.company=v.company AND c.id=v.customer
            WHERE v.company=:company AND (:rep IS NULL OR c.rep=:rep)
            UNION ALL SELECT s.customer,s.latitude,s.longitude,'tracking',s.label FROM customer_tracking_sites s
            JOIN customers c ON c.company=s.company AND c.id=s.customer
            WHERE s.company=:company AND (:rep IS NULL OR c.rep=:rep) AND s.active=1
            AND NOT EXISTS(SELECT 1 FROM customer_tracking_sites n WHERE n.company=s.company AND n.customer=s.customer AND n.id=s.id AND n.version>s.version)''',params)]
    now=location.now_ms()
    sessions=[]
    if role=='owner':
        rows=db.execute('''SELECT s.id,s.rep,s.started_at,s.expires_at,1 AS active,p.settings,
            e.captured_at AS last_event_at,e.received_at AS last_event_received_at,e.kind,e.mock,e.accuracy,e.latitude,e.longitude
            FROM tracking_sessions s JOIN location_policies p ON p.company=s.company AND p.version=s.policy_version
            JOIN members m ON m.company=s.company AND m.user_id=s.rep AND m.role='rep'
            LEFT JOIN location_events e ON e.company=s.company AND e.id=(SELECT x.id FROM location_events x
              WHERE x.company=s.company AND x.session=s.id AND x.captured_at<s.expires_at ORDER BY x.captured_at DESC,x.id DESC LIMIT 1)
            WHERE s.company=? AND s.ended_at IS NULL AND s.expires_at>? ORDER BY s.rep''',(company,now))
        for row in rows:
            state=tracking_report.fix_state(row,now)
            sessions.append(dict(id=row['id'],rep=row['rep'],fix_state=state,started_at=row['started_at'],last_event_at=row['last_event_at'],
                latitude=row['latitude'] if state=='recent' else None,longitude=row['longitude'] if state=='recent' else None))
    return {**{k:field[k] for k in ('week','end','today')},'as_of':now,'reps':reps,'territories':territories,'customers':customers,'plans':items,'visits':visits,'prospects':prospects,'points':points,'sessions':sessions,'tracking_visible':role=='owner'}
