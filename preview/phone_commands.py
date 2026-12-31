"""Explicit synthetic-only operational command gateway; no privileged fallback."""
import re
from contextlib import closing
from uuid import UUID
from psycopg.conninfo import conninfo_to_dict
from madar.postgres_account_reader import load_company_dsns
from madar import core, master_access, postgres_live_http, postgres_mobile_business, postgres_sales_writer
from madar import postgres_storage as pg, postgres_tenant

BUSINESS_KINDS = frozenset(("order", "collection"))
UUID_PATH = r"[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}"
COMPANY = re.compile(r"/api/v1/companies/("+UUID_PATH+r")(/.+)")
RETURN_REQUEST = re.compile(r"/orders/("+UUID_PATH+r")/returns")
RETURN_REVIEW = re.compile(r"/returns/("+UUID_PATH+r")/(approve|reject|receive)")
ORDER_REVIEW = re.compile(r"/orders/("+UUID_PATH+r")/(approve|ready|ship|deliver|cancel)")
STOCK_REVIEW = re.compile(r"/stock-transfers/("+UUID_PATH+r")/(approve|reject|receive|recover)")
HANDOVER_REVIEW = re.compile(r"/handovers/("+UUID_PATH+r")/(approve|reject)")
EXACT_ROUTES = frozenset(("/mobile/business-command", "/stock-transfers", "/handovers"))

def route_allowed(action):
    return action in EXACT_ROUTES or any(pattern.fullmatch(action) for pattern in (
        RETURN_REQUEST, RETURN_REVIEW, ORDER_REVIEW, STOCK_REVIEW, HANDOVER_REVIEW))

def key_required(key):
    try:
        if not isinstance(key,str) or str(UUID(key)) != key:
            raise ValueError()
    except (ValueError,TypeError,AttributeError):
        raise core.Problem(400,"idempotency_key_required") from None
    return key

class PhoneCommands:
    def __init__(self,base_dsn,schema,config,labels):
        dsns=load_company_dsns(base_dsn,config)
        if set(dsns)!=set(labels) or any(not re.fullmatch(r"madar_phone_command_[a-f0-9]{24}",conninfo_to_dict(dsn).get("user","")) for dsn in dsns.values()):
            raise ValueError("Dedicated synthetic command writer credentials required.")
        self.writer=postgres_sales_writer.SalesWriter(base_dsn,schema,config)
        if self.writer.dsns!=dsns:
            raise ValueError("Synthetic writer configuration changed.")
        self.schema=schema
        if set(self.writer.dsns)!=set(labels):
            raise ValueError("Exact synthetic writer company directory required.")

    def business_context(self,company,user):
        # Read-only tenant transaction, no location information or privileged fallback.
        with closing(pg.connect(self.writer.dsns[company],self.schema)) as db, postgres_tenant.tenant_transaction(db,self.schema,company):
            self.writer.require_role(db)
            role,access=postgres_live_http.access(db,company,user)
            return postgres_mobile_business.context(db,company,user,role,access,operation_kinds=BUSINESS_KINDS)

    def custody_options(self,company,user,expected_role):
        with closing(pg.connect(self.writer.dsns[company],self.schema)) as db, postgres_tenant.tenant_transaction(db,self.schema,company):
            self.writer.require_role(db)
            role,access=postgres_live_http.access(db,company,user)
            if role!=expected_role or access["read"] is not None:
                raise core.Problem(403,"profile_read_denied")
            actions=[]
            for route,kinds in (("/stock-transfers", ("stock_return","stock_receive") if role=="rep" else ("stock_return","stock_issue","stock_approve","stock_reject","stock_recover")),
                                ("/handovers", ("cash_request",) if role=="rep" else ("cash_approve","cash_reject"))):
                try:
                    master_access.require_command(access,route,{})
                except core.Problem:
                    continue
                actions.extend(kinds)
            products=pg.rows(db,"SELECT id,name FROM products WHERE company=%s ORDER BY name,id LIMIT 100",company) if "stock_issue" in actions else []
            return {"actions":actions,"issue_products":products}

    def execute(self,company,actor,action,key,data):
        if not route_allowed(action):
            raise core.Problem(404,"preview_route_unavailable")
        key=key_required(key)
        if not isinstance(data,dict):
            raise core.Problem(400,"invalid_request")
        w=self.writer
        if action=="/mobile/business-command":
            if not isinstance(data.get("kind"),str) or data["kind"] not in BUSINESS_KINDS:
                raise core.Problem(403,"preview_operation_not_enabled")
            return postgres_mobile_business.command(w,company,actor,key,data)
        if (match:=RETURN_REQUEST.fullmatch(action)):
            return w.request_return(company,actor,match[1],key,data)
        if (match:=RETURN_REVIEW.fullmatch(action)):
            return w.advance_return(company,actor,match[1],key,match[2],data)
        if (match:=ORDER_REVIEW.fullmatch(action)):
            return w.transition(company,actor,match[1],key,match[2],data)
        if action=="/stock-transfers":
            return w.transfer(company,actor,key,action,data)
        if (match:=STOCK_REVIEW.fullmatch(action)):
            return w.transfer(company,actor,key,action,data,reference=match[1],action=match[2])
        if action=="/handovers" or HANDOVER_REVIEW.fullmatch(action):
            return w.finance(company,actor,key,action,data)
        raise core.Problem(404,"preview_route_unavailable")
