"""Private, company-bound synthetic-preview operational read routines.

All SQL is shared with the ordinary workplace or notification projection.
The runtime receives no new relation grants, no arbitrary SQL execution,
and no database owner credentials.
"""
import re

from psycopg import sql
from madar import notifications, operational_queries as q, postgres_storage as pg, restricted_views, master_access, core

def fixed(statement, *params, marker='%s'):
    parts=statement.split(marker)
    if len(parts)!=len(params)+1:
        raise ValueError('Unexpected operational projection parameters.')
    return ''.join(part+value for part,value in zip(parts,(*params,'')))

def queries():
    company='p_company'
    rep='v_rep'
    balances=fixed(q.BALANCES+' AND (v_rep IS NULL OR m.user_id=v_rep) ORDER BY u.email LIMIT 100',
                   *([company]*6),marker='?')
    handovers=fixed(q.HANDOVERS+' AND (v_rep IS NULL OR h.rep=v_rep) ORDER BY h.source_sequence DESC LIMIT 100',
                    company,marker='?')
    # treasury normalized date/time values are identical to its existing adapter.
    handovers=handovers.replace('h.created,h.reviewed_at',
        "to_char(h.created AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS') AS created,"
        "to_char(h.reviewed_at AT TIME ZONE 'UTC','YYYY-MM-DD HH24:MI:SS') AS reviewed_at")
    # The migration stores these fields as timestamptz; verify on disposable PostgreSQL.
    cash=fixed(q.CASH.replace('MAX(rowid)','MAX(source_sequence)'),company,marker='?')
    unread=re.sub(r':(company|user|role)\b',lambda m: {'company':company,'user':'p_actor','role':'p_role'}[m[1]],
        notifications.inbox_sql(True).replace('%%','%'))+'SELECT COUNT(*) AS unread FROM visible WHERE active AND read_at IS NULL'
    return {
        'positions':fixed(q.POSITIONS,company,rep,rep),
        'transfers':fixed(q.TRANSFERS,company,rep,rep),
        'main_inventory':fixed(q.MAIN_INVENTORY,company),
        'rep_inventory':fixed(q.REP_INVENTORY,company,rep),
        'balances':balances,'handovers':handovers,'cash':cash,'unread':unread,
    }

HELPERS={f'phone_preview_operational_{key}':'text,text,text' for key in queries()}
HELPERS['phone_preview_warehouse_page']='text,text,text,integer,text'

def bind(db,schema,principal):
    for key,query in queries().items():
        name=sql.Identifier(schema,'phone_preview_operational_'+key)
        condition={'main_inventory':"p_role='rep'",'rep_inventory':"p_role<>'rep'",'cash':"p_role='rep'"}.get(key,'FALSE')
        body="""DECLARE v_rep text; v_config jsonb; v_key text; v_profile jsonb;
        BEGIN
          IF p_role NOT IN ('owner','accountant','rep') OR p_role IS NULL
            OR p_company IS DISTINCT FROM pg_catalog.current_setting('madar.company',true)
            OR NOT EXISTS (SELECT 1 FROM tenant_bindings b JOIN members m ON m.company=b.company
                WHERE b.company=p_company AND m.user_id=p_actor AND m.role=p_role
                  AND b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER))
            OR ("""+condition+""") THEN
            RAISE insufficient_privilege USING MESSAGE='Operational read scope denied';
          END IF;
          IF p_role <> 'owner' THEN
            SELECT config::jsonb INTO v_config FROM access_releases
              WHERE company=p_company ORDER BY version DESC LIMIT 1;
            v_key := v_config->'assignments'->>p_actor;
            IF v_key IS NOT NULL THEN
              v_profile := v_config->'profiles'->v_key;
              IF v_profile IS NULL OR v_profile->>'base' IS DISTINCT FROM p_role
                  OR (v_profile->'read' IS NOT NULL AND v_profile->'read' <> 'null'::jsonb)
                  OR ("""+("TRUE" if key in ('positions','transfers','main_inventory','rep_inventory') else "FALSE")+"""
                      AND NOT COALESCE((v_profile->'write') ?| ARRAY['sales','inventory','procurement'],false)) THEN
                RAISE insufficient_privilege USING MESSAGE='Operational profile scope denied';
              END IF;
            END IF;
          END IF;
          v_rep := CASE WHEN p_role='rep' THEN p_actor ELSE NULL END;
          RETURN QUERY SELECT pg_catalog.to_jsonb(projected) FROM ("""+query+""") projected;
        END;"""
        db.execute(sql.SQL("CREATE OR REPLACE FUNCTION {}(p_company text,p_actor text,p_role text) RETURNS SETOF jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}").format(
            name,sql.Identifier(schema),sql.Literal(body)))
        db.execute(sql.SQL("REVOKE ALL ON FUNCTION {}(text,text,text) FROM PUBLIC").format(name))
        db.execute(sql.SQL("GRANT EXECUTE ON FUNCTION {}(text,text,text) TO {}").format(name,sql.Identifier(principal)))

    bind_warehouse(db,schema,principal)


def bind_warehouse(db,schema,principal):
    # Existing operational reader gets a typed company-bound function.
    # No direct product/stock/users grant; no financial projection for warehouse.
    name=sql.Identifier(schema,'phone_preview_warehouse_page')
    branches=[]
    for section in ('stock','reps','transfers'):
        query=restricted_views.warehouse_sql(section,postgres=True)
        values={'company':'p_company','search':'p_search','limit':'51','offset':'((p_page-1)*50)'}
        query=re.sub(r':(company|search|limit|offset)\b',lambda m: values[m[1]],query)
        branches.append(("IF" if not branches else "ELSIF")+" p_section='"+section+"' THEN RETURN QUERY SELECT pg_catalog.to_jsonb(projected) FROM ("+query+") projected;")
    body="""DECLARE v_config jsonb; v_key text; v_profile jsonb;
    BEGIN
      IF p_section IS NULL OR p_section NOT IN ('stock','reps','transfers')
        OR p_page IS NULL OR p_page<1 OR p_page>10000 OR p_search IS NULL OR char_length(p_search)>120
        OR p_company IS DISTINCT FROM pg_catalog.current_setting('madar.company',true)
        OR NOT EXISTS (SELECT 1 FROM tenant_bindings b JOIN members m ON m.company=b.company
             WHERE b.company=p_company AND m.user_id=p_actor AND m.role='accountant'
             AND b.principal=(SELECT oid FROM pg_catalog.pg_roles WHERE rolname=SESSION_USER)) THEN
        RAISE insufficient_privilege USING MESSAGE='Warehouse read scope denied';
      END IF;
      SELECT config::jsonb INTO v_config FROM access_releases WHERE company=p_company ORDER BY version DESC LIMIT 1;
      v_key:=v_config->'assignments'->>p_actor;
      v_profile:=v_config->'profiles'->v_key;
      IF v_profile IS NULL OR v_profile->>'base' IS DISTINCT FROM 'accountant'
        OR v_profile->'read' IS DISTINCT FROM '["warehouse"]'::jsonb
        OR NOT COALESCE(v_profile->'write' IN ('[]'::jsonb,'["inventory"]'::jsonb),false) THEN
        RAISE insufficient_privilege USING MESSAGE='Warehouse profile scope denied';
      END IF;
    """+' '.join(branches)+" END IF; END;"
    db.execute(sql.SQL("CREATE OR REPLACE FUNCTION {}(p_company text,p_actor text,p_section text,p_page integer,p_search text) RETURNS SETOF jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,{},pg_temp AS {}").format(name,sql.Identifier(schema),sql.Literal(body)))
    db.execute(sql.SQL("REVOKE ALL ON FUNCTION {}(text,text,text,integer,text) FROM PUBLIC").format(name))
    db.execute(sql.SQL("GRANT EXECUTE ON FUNCTION {}(text,text,text,integer,text) TO {}").format(name,sql.Identifier(principal)))


def warehouse(db,company,user,role,access,query,*,commands=False):
    from urllib.parse import parse_qs
    if not master_access.warehouse_only(role,access):
        raise core.Problem(403,'profile_read_denied')
    section,page,search=restricted_views.warehouse_filters(parse_qs(query,keep_blank_values=True))
    rows=pg.rows(db,"SELECT value AS item FROM phone_preview_warehouse_page(%s,%s,%s,%s,%s) AS result(value)",
                 company,user['id'],section,page,search)
    result=restricted_views.warehouse_result([row['item'] for row in rows],section,page)
    return restricted_views.native_warehouse_envelope(company,user,role,access,result,commands=commands)


def projection(db,key,company,actor,role):
    if key not in queries():
        raise ValueError('Unknown operational projection.')
    return [row['item'] for row in db.execute(sql.SQL("SELECT value AS item FROM {}(%s,%s,%s) AS result(value)").format(
        sql.Identifier('phone_preview_operational_'+key)),(company,actor,role)).fetchall()]

def stock_allowed(access):
    return access['write'] is None or bool({'sales','inventory','procurement'}.intersection(access['write']))

def summary(db,company,actor,role,access):
    from madar.postgres_http import StagingRuntime
    rep=actor if role=='rep' else None
    records=StagingRuntime.order_documents(db,company,rep,role,access)[:10]
    fetch=lambda key:projection(db,key,company,actor,role)
    return {'orders':[{k:o[k] for k in ('id','number','customer_name','total','state','channel','acquisition_source')} for o in records],
            'inventory':fetch('rep_inventory' if rep else 'main_inventory') if stock_allowed(access) else [],
            'notifications_unread':fetch('unread')[0]['unread']}

def custody(db,company,actor,role,access):
    fetch=lambda key:projection(db,key,company,actor,role)
    allowed=stock_allowed(access)
    return {'company':company,'account_id':actor,'role':role,'limit':100,'stock_available':allowed,
            'positions':fetch('positions') if allowed else [],'transfers':fetch('transfers') if allowed else [],
            'balances':fetch('balances'),'handovers':fetch('handovers'),
            'cash':fetch('cash')[0]['expected'] if role!='rep' else None}
