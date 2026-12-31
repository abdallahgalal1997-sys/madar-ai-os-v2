"""TLS-only loopback acceptance for the actual synthetic phone bootstrap API.

No database owner credential, production entrypoint, external bind, write
route, GPS or notification activation. A later hosting gate must explicitly
authorize the external transport and additional business routes.
"""
from collections import deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import ssl
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic
from psycopg.conninfo import conninfo_to_dict

from madar import appearance, core, postgres_auth, postgres_account_reader
from madar import postgres_live_http, postgres_storage as pg
from madar.postgres_http import StagingRuntime
from preview.phone_postgres import DATABASE, SCHEMA, require_neon_address
from preview.phone_seed import ACCOUNTS

ALLOWED_EMAILS = frozenset(ACCOUNTS.values())
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
OPERATIONAL = re.compile(r"/api/v1/companies/([a-f0-9-]{36})/(live-summary|mobile/custody-context)")
OFFICE_FINANCE = re.compile(r"/api/v1/companies/([a-f0-9-]{36})/finance-receivables")
RETURNS = re.compile(r"/api/v1/companies/([a-f0-9-]{36})/mobile/returns-context")
CUSTOMERS = re.compile(r"/api/v1/companies/([a-f0-9-]{36})/customers(?:/([a-f0-9-]{36})(?:/(account|statement))?)?")

def require_local_acceptance(base_dsn):
    if os.environ.get("MADAR_ENV") != "test" or os.environ.get("MADAR_PHONE_PREVIEW_HTTP") != "local-tls-acceptance":
        raise ValueError("Explicit local TLS acceptance required.")
    from tools.run_staging_acceptance import preflight
    preflight()
    cfg = conninfo_to_dict(base_dsn)
    src = conninfo_to_dict(os.environ["MADAR_TEST_POSTGRES_DSN"])
    if (set(cfg) != {"dbname","host","port","sslmode"} or cfg["dbname"] != DATABASE
            or cfg["host"] != "127.0.0.1" or cfg["host"] != src.get("host")
            or cfg["port"] != src.get("port") or cfg["sslmode"] != "disable"):
        raise ValueError("Use the isolated local preview database address without credentials.")

def require_render_acceptance(base_dsn):
    """Hosted synthetic access requires Render HTTPS ingress and direct verified Neon TLS."""
    if (os.environ.get("MADAR_ENV") != "test"
            or os.environ.get("MADAR_PHONE_PREVIEW_HTTP") != "render-synthetic-approved"
            or os.environ.get("RENDER") != "true"):
        raise ValueError("Explicit hosted synthetic authorization required.")
    cfg=conninfo_to_dict(base_dsn)
    hostname=os.environ.get("RENDER_EXTERNAL_HOSTNAME","")
    require_neon_address(cfg, operator=False)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*\.onrender\.com",hostname):
        raise ValueError("Dedicated Render preview ingress required.")
    port=os.environ.get("PORT","")
    if not port.isdigit() or not 1024<=int(port)<=65535:
        raise ValueError("Invalid Render port.")
    return hostname,int(port)

NEON_DISABLED_DSN = "postgresql://no_access@localhost:1/no_access"

def require_neon_function_acceptance(base_dsn):
    """Verify branch-scoped Neon ingress and disable both auto-injected owner DSNs."""
    if (os.environ.get("MADAR_ENV") != "test"
            or os.environ.get("MADAR_PHONE_PREVIEW_HTTP") != "neon-function-synthetic-approved"):
        raise ValueError("Explicit Neon synthetic authorization required.")
    require_neon_address(conninfo_to_dict(base_dsn), operator=False)
    branch=os.environ.get("NEON_BRANCH_ID","")
    suffix=os.environ.get("NEON_FUNCTION_HOST_SUFFIX","")
    if (branch != os.environ.get("MADAR_PHONE_PREVIEW_APPROVED_BRANCH")
            or not re.fullmatch(r"br-[a-z0-9-]+",branch)
            or not re.fullmatch(r"\.compute\.[a-z0-9-]+\.[a-z0-9-]+\.aws\.neon\.tech",suffix)
            or any(os.environ.get(k) != NEON_DISABLED_DSN for k in ("DATABASE_URL","DATABASE_URL_UNPOOLED"))):
        raise ValueError("Exact branch and disabled default DB credentials required.")
    authority=branch+"-madarphone"+suffix
    if authority != os.environ.get("MADAR_PHONE_PREVIEW_HTTPS_HOST"):
        raise ValueError("Exact approved Neon HTTPS authority required.")
    return authority

class Runtime:
    database_error = pg.DatabaseError

    def __init__(self, base_dsn, auth_config, workspace_config, labels, returns_config=None, finance_config=None, operational_config=None):
        mode=os.environ.get("MADAR_PHONE_PREVIEW_HTTP")
        if mode=="render-synthetic-approved":
            self.authority,self.port=require_render_acceptance(base_dsn)
        elif mode=="neon-function-synthetic-approved":
            self.authority,self.port=require_neon_function_acceptance(base_dsn),None
        else:
            require_local_acceptance(base_dsn)
            self.authority,self.port=None,None
        if auth_config is None or workspace_config is None:
            raise ValueError("Private restricted role configuration required.")
        self.mode=mode
        self.auth = postgres_auth.Authentication(base_dsn,SCHEMA,auth_config)
        self.workspace = postgres_account_reader.WorkspaceReader(base_dsn,SCHEMA,workspace_config)
        if (not self.auth.restricted or len(labels) != 2 or set(labels) != set(self.workspace.dsns)
                or set(labels.values()) != {"شركة مدار التجريبية","شركة اختبار العزل"}):
            raise ValueError("Exact synthetic company directory and restricted auth required.")
        self.returns = (postgres_account_reader.ReturnReader(base_dsn,SCHEMA,returns_config)
                        if returns_config is not None else None)
        if self.returns is not None and set(self.returns.dsns)!=set(labels):
            raise ValueError("Exact return reader company directory required.")
        self.finance = (postgres_account_reader.FinanceReader(base_dsn,SCHEMA,finance_config)
                        if finance_config is not None else None)
        if self.finance is not None and set(self.finance.dsns)!=set(labels):
            raise ValueError("Exact finance reader company directory required.")
        self.operational = (postgres_account_reader.OperationalReader(base_dsn,SCHEMA,operational_config)
                            if operational_config is not None else None)
        if self.operational is not None and set(self.operational.dsns)!=set(labels):
            raise ValueError("Exact operational reader company directory required.")
        self.labels = dict(labels)
        self.attempts = deque()
        self.lock = Lock()

    def login(self, data):
        with self.lock:
            now = monotonic()
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 30:
                raise core.Problem(429,"login_rate_limited")
            self.attempts.append(now)
        if (not isinstance(data,dict) or set(data) != {"email","password"}
                or not isinstance(data["email"],str) or data["email"].strip().lower() not in ALLOWED_EMAILS
                or not isinstance(data["password"],str) or not 12 <= len(data["password"]) <= 256):
            raise core.Problem(401,"invalid_login")
        return self.auth.login(data)

    def user(self, token):
        if not isinstance(token,str) or not TOKEN.fullmatch(token):
            raise core.Problem(401,"login_required")
        user = self.auth.identity(token)
        if user["master"] or user["email"] not in ALLOWED_EMAILS:
            raise core.Problem(403,"preview_account_required")
        return user

    def companies(self, user):
        result=[]
        for company,label in self.labels.items():
            with self.workspace.transaction(company) as db:
                membership=pg.one(db,"SELECT role FROM members WHERE company=%s AND user_id=%s",company,user["id"])
                if membership and membership["role"] in ("owner","accountant","rep"):
                    result.append({"id":company,"name":label,"role":membership["role"]})
        return result

    def read(self, token, path):
        user=self.user(token)
        if path == "/api/v1/me":
            return {"email":user["email"],"account_id":user["id"],"mode":"synthetic_phone_bootstrap",
                    "master":False,"appearance":dict(appearance.DEFAULT),"companies":self.companies(user)}
        if path == "/api/v1/mobile/status":
            # GPS, live notifications and the full business runtime are NOT enabled in this milestone.
            companies=[{**c,"field_allowed":False,"notifications_unread":None} for c in self.companies(user)]
            return {**postgres_live_http.connection(),"database_runtime":"postgresql_synthetic_preview",
                    "account":user["email"],"companies":companies,"preview_scope":"login_customer_and_return_read" if self.returns else "login_and_customer_account_read"}
        if path == "/api/v1/connectivity":
            return {**postgres_live_http.connection(),"database_runtime":"postgresql_synthetic_preview"}
        match=OPERATIONAL.fullmatch(path)
        if match and self.operational is not None:
            company,action=match.groups()
            if company not in self.labels:
                raise core.Problem(404,"company_not_found")
            with self.operational.transaction(company) as db:
                role,access=postgres_live_http.access(db,company,user)
                if access["read"] is not None:
                    raise core.Problem(403,"restricted_read_unavailable")
                from madar import postgres_operational_reader as operational
                if action=="live-summary":
                    return operational.summary(db,company,user["id"],role,access)
                return operational.custody(db,company,user["id"],role,access)
        match=OFFICE_FINANCE.fullmatch(path)
        if match and self.finance is not None:
            company=match.group(1)
            if company not in self.labels:
                raise core.Problem(404,"company_not_found")
            with self.finance.transaction(company) as db:
                role,access=postgres_live_http.access(db,company,user)
                core.require_role(role,"owner","accountant")
                if access["read"] is not None:
                    raise core.Problem(403,"restricted_read_unavailable")
                from madar import finance_workspace
                return finance_workspace.workspace(db,company,user,role,postgres=True,scoped_staff=True)
        match=RETURNS.fullmatch(path)
        if match and self.returns is not None:
            company=match.group(1)
            if company not in self.labels:
                raise core.Problem(404,"company_not_found")
            with self.returns.transaction(company) as db:
                role,access=postgres_live_http.access(db,company,user)
                if access["read"] is not None:
                    raise core.Problem(403,"restricted_read_unavailable")
                rep=user["id"] if role=="rep" else None
                return StagingRuntime.return_context(db,company,user["id"],rep,role,access,read_only=True)
        match=CUSTOMERS.fullmatch(path)
        if match:
            company,customer_id,projection=match.groups()
            if company not in self.labels:
                raise core.Problem(404,"company_not_found")
            with self.workspace.transaction(company) as db:
                role,config=postgres_live_http.access(db,company,user)
                if config["read"] is not None:
                    raise core.Problem(403,"restricted_read_unavailable")
                rep=user["id"] if role=="rep" else None
                if customer_id is None:
                    return StagingRuntime.customers(db,company,rep)
                customer=StagingRuntime.customer(db,company,customer_id,rep)
                if projection=="statement":
                    return StagingRuntime.statement(db,company,customer)
                if projection=="account":
                    return StagingRuntime.customer_account(db,company,customer)
                return customer
        raise core.Problem(404,"preview_route_unavailable")

    def logout(self, token):
        self.user(token)
        self.auth.logout(token)

class BootstrapDispatch:
    def token(self):
        jar=SimpleCookie()
        jar.load(self.headers.get("Cookie",""))
        return jar["madar"].value if "madar" in jar else ""

    def dispatch(self):
        try:
            # A minimal health reply has no tenant data; provider health checks may
            # use the internal authority, unlike all authenticated application traffic.
            if self.command=="GET" and self.path=="/healthz":
                self.reply(200,{"status":"ok","scope":"synthetic_bootstrap"});return
            if self.headers.get("Host") != self.server.authority:
                raise core.Problem(400,"invalid_host")
            origin=self.headers.get("Origin")
            if origin and origin != "https://"+self.server.authority:
                raise core.Problem(403,"invalid_origin")
            rt=self.server.runtime
            if self.command=="GET":
                self.reply(200,rt.read(self.token(),self.path));return
            if self.command!="POST":
                raise core.Problem(405,"method_not_allowed")
            if self.path not in ("/api/v1/login","/api/v1/logout"):
                raise core.Problem(404,"preview_route_unavailable")
            if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/json":
                raise core.Problem(400,"invalid_body")
            length=int(self.headers.get("Content-Length","0"))
            if not 0 < length <= 8192:
                raise core.Problem(400,"invalid_body")
            data=json.loads(self.rfile.read(length))
            if self.path=="/api/v1/login":
                token=rt.login(data)
                self.reply(200,{"ok":True},"madar="+token+"; Path=/; Secure; HttpOnly; SameSite=Strict")
            elif data=={}:
                rt.logout(self.token())
                self.reply(200,{"ok":True},"madar=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict")
            else:
                raise core.Problem(400,"invalid_body")
        except core.Problem as exc:
            self.reply(exc.status,{"error":exc.code})
        except (ValueError,TypeError,UnicodeError):
            self.reply(400,{"error":"invalid_request"})
        except (pg.DatabaseError,PermissionError,RuntimeError):
            self.reply(503,{"error":"preview_unavailable"})


class Handler(BootstrapDispatch, BaseHTTPRequestHandler):
    server_version = "MADAR-Preview"
    sys_version = ""
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def reply(self, status, body, cookie=None):
        data=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        if cookie is not None:
            self.send_header("Set-Cookie",cookie)
        self.end_headers()
        self.wfile.write(data)

    do_GET=BootstrapDispatch.dispatch
    do_POST=BootstrapDispatch.dispatch


def make_local_tls_server(runtime, context):
    if (not isinstance(context,ssl.SSLContext) or not isinstance(runtime,Runtime)
            or runtime.mode!="local-tls-acceptance"):
        raise ValueError("TLS context and restricted runtime required.")
    server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    server.runtime=runtime
    server.authority="localhost:"+str(server.server_port)
    try:
        server.socket=context.wrap_socket(server.socket,server_side=True)
    except Exception:
        server.server_close()
        raise
    return server

def make_render_server(runtime):
    if not isinstance(runtime,Runtime) or runtime.mode!="render-synthetic-approved":
        raise ValueError("Hosted synthetic runtime approval required.")
    # Render terminates HTTPS and redirects public HTTP. This socket is only
    # the provider's internal upstream; credentials remain in Secure cookies.
    server=ThreadingHTTPServer(("0.0.0.0",runtime.port),Handler)
    server.runtime=runtime
    server.authority=runtime.authority
    return server

def main():
    """Read secrets from provider configuration, never stdout or Git."""
    try:
        base=os.environ["MADAR_PHONE_PREVIEW_RUNTIME_ADDRESS"]
        require_render_acceptance(base)
        labels=json.loads(os.environ["MADAR_PHONE_PREVIEW_COMPANY_LABELS"])
        with TemporaryDirectory(prefix="madar-phone-runtime-") as folder:
            config={}
            for kind in ("auth","workspace"):
                path=Path(folder)/(kind+".json")
                fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                with os.fdopen(fd,"w",encoding="utf-8") as stream:
                    stream.write(os.environ["MADAR_PHONE_PREVIEW_"+kind.upper()+"_JSON"])
                config[kind]=path
            rt=Runtime(base,config["auth"],config["workspace"],labels)
            with make_render_server(rt) as server:
                server.serve_forever()
    except Exception:
        # Provider logs must not reveal DSNs, credentials, connection errors,
        # configuration JSON, or account identities.
        raise SystemExit("Synthetic preview startup refused.") from None

if __name__=="__main__":
    main()
