"""Weekly performance, named territory assignments and indicative incentives (shared storage)."""
from datetime import timedelta
from madar import core, reports, fieldwork, growth, procurement_storage as st

KEYS = ('sales','collections','customers','commission_bps','bonus')
LIMITS = (10**12,10**12,10000,10000,10**12)
ZERO = dict.fromkeys(KEYS,0)


def week_of(value):
    try:
        return fieldwork.week_start(reports.date_option(value))
    except (ValueError,TypeError,OverflowError):
        raise core.Problem(400,'invalid_field_date') from None


def rep_check(db,company,rep,*,postgres=False):
    if not isinstance(rep,str) or not st.one(db,"SELECT 1 FROM members WHERE company=? AND user_id=? AND role='rep'",(company,rep),postgres=postgres):
        raise core.Problem(400,'invalid_rep')


def configure(db,company,user,role,data,*,postgres=False):
    core.require_role(role,'owner')
    if set(data)!={'week','rep','policy'}: raise core.Problem(400,'invalid_performance_policy')
    week=week_of(data['week']); rep=data['rep']; policy=data['policy']
    if week<fieldwork.week_start(fieldwork.today()): raise core.Problem(400,'past_target_week')
    if rep is not None: rep_check(db,company,rep,postgres=postgres)
    if policy is None and rep is not None: values=[None]*len(KEYS)
    else:
        if not isinstance(policy,dict) or set(policy)!=set(KEYS): raise core.Problem(400,'invalid_performance_policy')
        values=[policy[k] for k in KEYS]
        if any(type(v) is not int or not 0<=v<=limit for v,limit in zip(values,LIMITS)): raise core.Problem(400,'invalid_performance_policy')
    st.execute(db,'''INSERT INTO field_performance_policies VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(company,scope,week) DO UPDATE SET
      sales=excluded.sales,collections=excluded.collections,customers=excluded.customers,commission_bps=excluded.commission_bps,bonus=excluded.bonus''',
      (company,rep or '',str(week),*values),postgres=postgres)
    st.audit(db,company,user,'field.performance_policy',rep or company,{'week':str(week),'policy':policy},postgres=postgres)
    return {'week':str(week),'rep':rep,'policy':policy}


def territory(db,company,user,role,data,*,postgres=False):
    core.require_role(role,'owner')
    if set(data)!={'name','rep'}: raise core.Problem(400,'invalid_territory')
    name=core.field(data,'name',100); rep=data['rep']
    if rep is not None: rep_check(db,company,rep,postgres=postgres)
    match='name=?' if not postgres else "translate(name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')=translate(?,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')"
    existing=st.one(db,'SELECT id FROM field_territories WHERE company=? AND '+match,(company,name),postgres=postgres)
    tid=existing['id'] if existing else core.identifier()
    st.execute(db,'''INSERT INTO field_territories(company,id,name,rep) VALUES (?,?,?,?) ON CONFLICT(company,id) DO UPDATE SET rep=excluded.rep''',(company,tid,name,rep),postgres=postgres)
    st.audit(db,company,user,'field.territory_assignment',tid,{'name':name,'rep':rep},postgres=postgres)
    return {'id':tid,'name':name,'rep':rep}


def policy_at(db,company,scope,week,*,postgres=False):
    row=st.one(db,'SELECT sales,collections,customers,commission_bps,bonus FROM field_performance_policies WHERE company=? AND scope=? AND week<=? ORDER BY week DESC LIMIT 1',(company,scope,week),postgres=postgres)
    return dict(row) if row and row['sales'] is not None else None


def calculate(actual,policy,visit_target):
    targets={'visits':visit_target,**{k:policy[k] for k in ('sales','collections','customers')}}
    active=[k for k,v in targets.items() if v>0]
    qualifies=bool(active) and all(actual[k]>=targets[k] for k in active)
    # integer piastre rounding, half up; commission on actual posted receipts only.
    commission=(max(0,actual['collections'])*policy['commission_bps']+5000)//10000
    bonus=policy['bonus'] if qualifies else 0
    return {'targets':targets,'commission':commission,'bonus':bonus,'total':commission+bonus,'qualifies':qualifies}


def activity_totals(db,company,rep,first,last,*,postgres=False):
    _,_,start,stop=reports.cairo_period({'from':str(first),'to':str(last)})
    params=reports.utc_bounds({'company':company,'rep':rep,'start':start,'stop':stop,'week':str(first),'end':str(last)},postgres,'start','stop')
    # Sales credited to original order actor, returns reduce that actor's net sales in the return period.
    # Collections credited to actual receipt actor. No reassignment of past sales when customers move.
    sql='''WITH activity AS (
      SELECT o.actor AS rep, 'sales' AS kind, j.amount AS value FROM journal j JOIN orders o ON o.company=j.company AND o.id=j.ref
      WHERE j.company=:company AND j.kind='invoice' AND COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company AND a.action='invoice.posted' AND a.subject=j.ref))>=:start AND COALESCE(j.posted_at,(SELECT MIN(a.created) FROM audit a WHERE a.company=j.company AND a.action='invoice.posted' AND a.subject=j.ref))<:stop
      UNION ALL SELECT o.actor,'sales',-j.amount FROM journal j JOIN sales_returns r ON r.company=j.company AND r.id=j.ref JOIN orders o ON o.company=r.company AND o.id=r.order_id
      WHERE j.company=:company AND j.kind='sale_return' AND COALESCE(j.posted_at,r.received_at)>=:start AND COALESCE(j.posted_at,r.received_at)<:stop
      UNION ALL SELECT r.actor,'collections',j.amount FROM journal j JOIN receipts r ON r.company=j.company AND r.id=j.ref
      WHERE j.company=:company AND j.kind='receipt' AND COALESCE(j.posted_at,r.created)>=:start AND COALESCE(j.posted_at,r.created)<:stop
      UNION ALL SELECT v.rep,'visits',1 FROM visits v WHERE v.company=:company AND v.visit_date BETWEEN :week AND :end
      UNION ALL SELECT p.rep,'customers',1 FROM field_prospects p JOIN field_prospect_first_sale s ON s.company=p.company AND s.prospect=p.id WHERE p.company=:company AND s.acquired_at>=:start AND s.acquired_at<:stop
    ) SELECT rep,kind,SUM(value) AS total FROM activity WHERE (:rep IS NULL OR rep=:rep) GROUP BY rep,kind'''
    totals={}
    for row in st.rows(db,reports.activity_sql(sql,postgres),params,postgres=postgres): totals.setdefault(row['rep'],{})[row['kind']]=row['total']
    return totals


def workspace(db,company,user,role,query,*,postgres=False):
    try: fields=reports.query_fields(query,('week','period'))
    except ValueError: raise core.Problem(400,'invalid_field_date') from None
    week=week_of(fields.get('week',str(fieldwork.today())))
    try:
        end=week+timedelta(days=6)
        anchor=reports.date_option(fields.get('week',str(fieldwork.today())))
        period=fields.get('period','week')
        if period=='day': first=last=anchor
        elif period=='month':
            first=anchor.replace(day=1)
            last=(first.replace(day=28)+timedelta(days=4)).replace(day=1)-timedelta(days=1)
        elif period=='week': first,last=week,end
        else: raise ValueError()
        reports.cairo_period({'from':str(first),'to':str(last)})
        reports.cairo_period({'from':str(week),'to':str(end)})
    except (ValueError,OverflowError):
        raise core.Problem(400,'invalid_field_date') from None
    rep=user['id'] if role=='rep' else None
    default=policy_at(db,company,'',str(week),postgres=postgres) or ZERO.copy()
    _, reps=growth.targets(db,company,rep,str(week),postgres=postgres)
    params={'company':company,'rep':rep}
    totals=activity_totals(db,company,rep,week,end,postgres=postgres)
    selected=totals if period=='week' else activity_totals(db,company,rep,first,last,postgres=postgres)
    rows=[]
    for r in reps:
        override=policy_at(db,company,r['id'],str(week),postgres=postgres); policy=override or default
        actual={k:totals.get(r['id'],{}).get(k,0) for k in ('visits','sales','collections','customers')}
        rows.append({**r,'actual':actual,'policy':policy,'override_policy':override,'period_actual':{k:selected.get(r['id'],{}).get(k,0) for k in actual},**calculate(actual,policy,r['target'])})
    sql='''SELECT t.id,t.name,t.rep,u.email,
      (SELECT COUNT(*) FROM field_prospects p WHERE p.company=t.company AND p.region=t.name COLLATE NOCASE AND (:rep IS NULL OR p.rep=:rep)) AS prospects
      FROM field_territories t LEFT JOIN users u ON u.id=t.rep WHERE t.company=:company AND (:rep IS NULL OR t.rep=:rep) ORDER BY t.name'''
    if postgres:sql=sql.replace('p.region=t.name COLLATE NOCASE',"translate(p.region,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')=translate(t.name,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz')")
    territories=st.rows(db,reports.activity_sql(sql,postgres),params,postgres=postgres)
    return {'week':str(week),'end':str(end),'today':str(fieldwork.today()),'default_policy':default,'reps':rows,'territories':territories,'estimate_only':True,'period':period,'period_from':str(first),'period_to':str(last)}
