"""Real disposable PostgreSQL provisioner acceptance; never a customer DB."""
from contextlib import closing
import os
import asyncio
import secrets
import unittest
import json
import tempfile
import ssl
import subprocess
from http.client import HTTPSConnection
from threading import Thread
from pathlib import Path
from unittest.mock import patch

from psycopg import connect, sql
from psycopg.conninfo import make_conninfo, conninfo_to_dict

from madar import core, postgres_live_http, postgres_storage as pg, postgres_auth, postgres_account_reader, postgres_receipt_writer, postgres_sales_writer, postgres_tenant
from preview.phone_roles import bind_roles, bind_return_readers, bind_finance_readers, bind_operational_readers, bind_command_writers, bind_operational_bundle
from preview.phone_https import Runtime, make_local_tls_server
from preview.phone_asgi import PhoneASGI
from preview.phone_postgres import DATABASE, SCHEMA, MARKER, checked_dsn, provision
from preview.phone_seed import ACCOUNTS, new_credentials
from tools.run_staging_acceptance import preflight

class PhonePreviewPostgresTests(unittest.TestCase):
    def test_configuration_refuses_non_preview_target(self):
        with patch.dict(os.environ, {"MADAR_ENV":"test", "MADAR_DATABASE_ENGINE":"sqlite",
                "MADAR_PHONE_PREVIEW_PROVISION":"synthetic-new-database-only",
                "MADAR_PHONE_PREVIEW_TARGET":"isolated-hosted",
                "MADAR_PHONE_PREVIEW_APPROVED_DB_HOST":"db.example.test",
                "MADAR_PHONE_PREVIEW_DSN":"host=db.example.test port=5432 dbname=not_preview user=owner password=synthetic sslmode=verify-full"}):
            with self.assertRaises(ValueError):
                checked_dsn()
            with patch.dict(os.environ, {"MADAR_PHONE_PREVIEW_DSN":
                    "host=db.example.test port=5432 dbname=madar_phone_preview user=owner password=synthetic sslmode=disable"}):
                with self.assertRaises(ValueError):
                    checked_dsn()

    def test_real_once_only_import_and_role_scope(self):
        preflight()
        admin = os.environ["MADAR_TEST_POSTGRES_DSN"]
        login = "phone_seed_" + secrets.token_hex(8)
        password = secrets.token_urlsafe(32)
        with closing(connect(admin, autocommit=True)) as db:
            db.execute(sql.SQL("CREATE ROLE {} LOGIN CREATEROLE PASSWORD {}").format(sql.Identifier(login),sql.Literal(password)))
        def drop_role():
            with closing(connect(admin,autocommit=True)) as db:
                db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(login)))
        self.addCleanup(drop_role)
        with closing(connect(admin, autocommit=True)) as db:
            db.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(sql.Identifier(DATABASE),sql.Identifier(login)))
        created_runtime_roles=[]
        def drop_database():
            with closing(connect(admin,autocommit=True)) as db:
                db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(DATABASE)))
                for principal in created_runtime_roles:
                    db.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(principal)))
        self.addCleanup(drop_database)
        dsn=make_conninfo(admin,dbname=DATABASE,user=login,password=password,sslmode="disable")
        credentials=new_credentials()
        with patch.dict(os.environ, {"MADAR_PHONE_PREVIEW_PROVISION":"synthetic-new-database-only",
                "MADAR_PHONE_PREVIEW_TARGET":"ci", "MADAR_PHONE_PREVIEW_DSN":dsn}):
            result=provision(credentials)
            self.assertEqual(result["status"],"synthetic_database_provisioned")
            self.assertEqual(result["mapped_tables"],94)
            self.assertFalse(result["runtime_enabled"])
            with self.assertRaisesRegex(ValueError,"not empty"):
                provision(new_credentials())
            bindings=bind_roles()
            created_runtime_roles.append(bindings["auth"]["user"])
            for kind in ("accounts","workspace","receipts","sales"):
                created_runtime_roles.extend(info["user"] for info in bindings[kind].values())
            self.assertEqual(len(set(created_runtime_roles)),9)
            with self.assertRaisesRegex(ValueError,"already bound"):
                bind_roles()
            extensions=(
                ("returns","MADAR_PHONE_PREVIEW_RETURN_READ_BIND","synthetic-return-read-only",bind_return_readers),
                ("finance","MADAR_PHONE_PREVIEW_FINANCE_READ_BIND","synthetic-finance-read-only",bind_finance_readers),
                ("operational","MADAR_PHONE_PREVIEW_OPERATIONAL_READ_BIND","synthetic-operational-read-only",bind_operational_readers),
                ("command","MADAR_PHONE_PREVIEW_COMMAND_WRITE_BIND","synthetic-operational-write-only",bind_command_writers),
            )
            for kind,env,value,binder in extensions:
                with patch.dict(os.environ,{env:""}):
                    with self.assertRaisesRegex(ValueError,"authorization"):
                        binder()
            with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_OPERATIONAL_BUNDLE_BIND":""}):
                with self.assertRaisesRegex(ValueError,"authorization"):
                    bind_operational_bundle()
            with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_OPERATIONAL_BUNDLE_BIND":"synthetic-operational-write-only"}):
                new_bindings=bind_operational_bundle()
                self.assertEqual(set(new_bindings),{"returns","finance","operational","command"})
                for kind,config in new_bindings.items():
                    created_runtime_roles.extend(info["user"] for info in config.values())
                    bindings["commands" if kind=="command" else kind]=config
                self.assertEqual(len(set(created_runtime_roles)),17)
                with self.assertRaisesRegex(ValueError,"already bound"):
                    bind_operational_bundle()
            for kind,env,value,binder in extensions:
                with patch.dict(os.environ,{env:value}):
                    with self.assertRaisesRegex(ValueError,"already bound"):
                        binder()

            with tempfile.TemporaryDirectory() as tmp:
                configs={}
                for kind, config in bindings.items():
                    p=Path(tmp)/(kind+".json")
                    p.touch(mode=0o600)
                    p.write_text(json.dumps(config))
                    configs[kind]=p
                auth=postgres_auth.Authentication(dsn,SCHEMA,configs["auth"])
                readers=postgres_account_reader.AccountReader(dsn,SCHEMA,configs["accounts"])
                workspace=postgres_account_reader.WorkspaceReader(dsn,SCHEMA,configs["workspace"])
                receipts=postgres_receipt_writer.ReceiptWriter(dsn,SCHEMA,configs["receipts"])
                sales=postgres_sales_writer.SalesWriter(dsn,SCHEMA,configs["sales"])
                self.assertTrue(auth.restricted)
                self.assertEqual(len(readers.dsns),2)
                self.assertEqual(len(workspace.dsns),2)
                returns=postgres_account_reader.ReturnReader(dsn,SCHEMA,configs["returns"])
                self.assertEqual(len(returns.dsns),2)
                finance=postgres_account_reader.FinanceReader(dsn,SCHEMA,configs["finance"])
                self.assertEqual(len(finance.dsns),2)
                operational=postgres_account_reader.OperationalReader(dsn,SCHEMA,configs["operational"])
                self.assertEqual(len(operational.dsns),2)
                with self.assertRaises(ValueError):
                    postgres_account_reader.OperationalReader(dsn,SCHEMA,configs["workspace"])
                with self.assertRaises(ValueError):
                    postgres_account_reader.FinanceReader(dsn,SCHEMA,configs["returns"])
                with self.assertRaises(ValueError):
                    postgres_account_reader.WorkspaceReader(dsn,SCHEMA,configs["finance"])
                with closing(pg.connect(dsn,SCHEMA)) as fixture:
                    directory={r["company"]:(r["user_id"],r["email"]) for r in pg.rows(fixture,
                        "SELECT m.company,m.user_id,u.email FROM members m JOIN users u ON u.id=m.user_id WHERE m.role='owner'")}
                for own,foreign in ((a,b) for a in directory for b in directory if a!=b):
                    from psycopg.errors import InsufficientPrivilege
                    from madar import postgres_operational_reader as operational_module
                    with operational.transaction(own) as db:
                        self.assertFalse(pg.one(db,"SELECT has_any_column_privilege('users','SELECT') AS readable")["readable"])
                        self.assertFalse(pg.one(db,"SELECT has_any_column_privilege('cash_handovers','SELECT,INSERT,UPDATE') AS granted")["granted"])
                        self.assertIsInstance(operational_module.projection(db,'main_inventory',own,directory[own][0],'owner'),list)
                    with self.assertRaises(InsufficientPrivilege):
                        with operational.transaction(own) as db:
                            db.execute("SELECT pg_catalog.set_config('madar.company',%s,true)",(foreign,))
                            operational_module.projection(db,'main_inventory',foreign,directory[foreign][0],'owner')
                    with self.assertRaises(InsufficientPrivilege):
                        with operational.transaction(own) as db:
                            operational_module.projection(db,'main_inventory',own,directory[own][0],'rep')
                    with finance.transaction(own) as db:
                        self.assertFalse(pg.one(db,"SELECT has_any_column_privilege('users','SELECT') AS readable")["readable"])
                        self.assertFalse(pg.one(db,"SELECT has_any_column_privilege('customer_followups','INSERT,UPDATE') AS writable")["writable"])
                        self.assertEqual(pg.one(db,"SELECT phone_preview_member_email(%s,%s) AS email",own,directory[own][0])["email"],directory[own][1])
                        self.assertIsNone(pg.one(db,"SELECT phone_preview_member_email(%s,%s) AS email",foreign,directory[foreign][0])["email"])
                        db.execute("SELECT pg_catalog.set_config('madar.company',%s,true)",(foreign,))
                        self.assertIsNone(pg.one(db,"SELECT phone_preview_member_email(%s,%s) AS email",foreign,directory[foreign][0])["email"])
                        self.assertEqual(pg.rows(db,"SELECT customer FROM customer_followups WHERE company=%s",foreign),[])

                with self.assertRaises(ValueError):
                    postgres_account_reader.ReturnReader(dsn,SCHEMA,configs["workspace"])
                with self.assertRaises(ValueError):
                    postgres_account_reader.WorkspaceReader(dsn,SCHEMA,configs["returns"])
                company,foreign=sorted(returns.dsns)
                with returns.transaction(company) as db:
                    self.assertEqual(pg.rows(db,"SELECT id FROM sales_returns WHERE company=%s",foreign),[])
                    self.assertFalse(pg.one(db,"SELECT has_any_column_privilege('sales_returns','INSERT,UPDATE') AS writable")["writable"])
                    self.assertFalse(pg.one(db,"SELECT has_any_column_privilege('users','SELECT') AS readable")["readable"])
                with returns.transaction(company) as db:
                    db.execute("SELECT pg_catalog.set_config('madar.company',%s,true)",(foreign,))
                    self.assertEqual(pg.rows(db,"SELECT id FROM sales_returns WHERE company=%s",foreign),[])

                self.assertEqual(len(receipts.dsns),2)
                self.assertEqual(len(sales.dsns),2)
                token=auth.login({"email":ACCOUNTS["rep"],"password":credentials["rep"]})
                self.assertEqual(auth.identity(token)["email"],ACCOUNTS["rep"])
                auth.logout(token)
                from psycopg.errors import InsufficientPrivilege
                with closing(pg.connect(auth.dsn,SCHEMA)) as auth_db:
                    with self.assertRaises(InsufficientPrivilege):
                        auth_db.execute("SELECT id FROM customers")
                company, other=sorted(sales.dsns)
                with closing(pg.connect(sales.dsns[company],SCHEMA)) as scoped:
                    with postgres_tenant.tenant_transaction(scoped,SCHEMA,company):
                        self.assertEqual(pg.rows(scoped,"SELECT id FROM products WHERE company=%s",other),[])
                    with self.assertRaises((ValueError, core.Problem, PermissionError)):
                        with postgres_tenant.tenant_transaction(scoped,SCHEMA,other):
                            self.fail("Cross-company role accepted.")
                self.verify_tls_bootstrap(dsn, credentials, bindings, configs, Path(tmp))
            with closing(pg.connect(dsn,SCHEMA)) as db:
                self.assertEqual(pg.one(db,"SELECT scope FROM phone_preview_marker")["scope"],MARKER)
                identities={}
                for role,email in ACCOUNTS.items():
                    token=core.login(db,{"email":email,"password":credentials[role]},backend=pg)
                    user=core.identity(db,token,backend=pg)
                    self.assertEqual(user["email"],email)
                    membership=pg.one(db,"SELECT company,role FROM members WHERE user_id=%s",user["id"])
                    identities[role]=(user,membership,token)
                company=identities["owner"][1]["company"]
                other=identities["other_owner"][1]["company"]
                self.assertNotEqual(company,other)
                for role in ("owner","accountant","rep"):
                    user,membership,_=identities[role]
                    self.assertEqual(membership["company"],company)
                    self.assertEqual(postgres_live_http.access(db,company,user)[0],role)
                    with self.assertRaises(core.Problem) as denied:
                        postgres_live_http.access(db,other,user)
                    self.assertEqual(denied.exception.status,404)
                other_user=identities["other_owner"][0]
                with self.assertRaises(core.Problem):
                    postgres_live_http.access(db,company,other_user)
                for _,_,token in identities.values():
                    with pg.write(db):
                        core.revoke_session(db,token,backend=pg)
                self.assertEqual(pg.one(db,"SELECT count(*) AS n FROM sessions")["n"],0)

    def verify_tls_bootstrap(self, dsn, credentials, bindings, configs, root):
        address=conninfo_to_dict(dsn)
        base=make_conninfo(**{key:address[key] for key in ("host","port","dbname","sslmode")})
        cert,key=root/"preview-cert.pem",root/"preview-key.pem"
        subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                        "-keyout",str(key),"-out",str(cert),"-days","1","-subj","/CN=localhost",
                        "-addext","subjectAltName=DNS:localhost"],check=True,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version=ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert,key)
        client_context=ssl.create_default_context(cafile=str(cert))
        with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_HTTP":"local-tls-acceptance"}):
            with self.assertRaises(ValueError):
                Runtime(dsn, configs["auth"],configs["workspace"],bindings["company_labels"])
            baseline=Runtime(base,configs["auth"],configs["workspace"],bindings["company_labels"])
            token=baseline.login({"email":ACCOUNTS["owner"],"password":credentials["owner"]})
            with self.assertRaises(core.Problem) as denied:
                baseline.read(token,"/api/v1/companies/"+baseline.companies(baseline.user(token))[0]["id"]+"/mobile/returns-context")
            self.assertEqual(denied.exception.status,404)
            baseline.logout(token)
            runtime=Runtime(base,configs["auth"],configs["workspace"],bindings["company_labels"],configs["returns"],configs["finance"],configs["operational"])
            server=make_local_tls_server(runtime,context)
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                def req(path,body=None,cookie=None,expected=200,origin=None):
                    headers={}
                    if cookie:
                        headers["Cookie"]=cookie
                    if origin:
                        headers["Origin"]=origin
                    if body is not None:
                        headers["Content-Type"]="application/json"
                    with closing(HTTPSConnection("localhost",server.server_port,context=client_context,timeout=10)) as conn:
                        conn.request("GET" if body is None else "POST",path,None if body is None else json.dumps(body),headers)
                        response=conn.getresponse()
                        raw=response.read()
                        self.assertEqual(response.status,expected)
                        return json.loads(raw),response.getheader("Set-Cookie","")
                req("/healthz")
                req("/api/v1/me",expected=401)
                req("/api/v1/login",{"email":ACCOUNTS["owner"],"password":"wrong-password"},expected=401)
                req("/api/v1/login",{"email":ACCOUNTS["owner"],"password":credentials["owner"]},expected=403,origin="https://foreign.example")
                company_ids={label:company for company,label in bindings["company_labels"].items()}
                primary=company_ids["شركة مدار التجريبية"]
                other=company_ids["شركة اختبار العزل"]
                for role in ("owner","accountant","rep","other_owner"):
                    result,header=req("/api/v1/login",{"email":ACCOUNTS[role],"password":credentials[role]})
                    self.assertTrue(result["ok"])
                    self.assertIn("Secure",header)
                    self.assertIn("HttpOnly",header)
                    cookie=header.split(";",1)[0]
                    me,_=req("/api/v1/me",cookie=cookie)
                    self.assertEqual(me["email"],ACCOUNTS[role])
                    own=other if role=="other_owner" else primary
                    foreign=primary if role=="other_owner" else other
                    self.assertEqual([c["id"] for c in me["companies"]],[own])
                    status,_=req("/api/v1/mobile/status",cookie=cookie)
                    self.assertEqual(status["account"],ACCOUNTS[role])
                    self.assertFalse(status["companies"][0]["field_allowed"])
                    customers,_=req("/api/v1/companies/"+own+"/customers",cookie=cookie)
                    self.assertEqual(len(customers),1 if role in ("rep","other_owner") else 2)
                    req("/api/v1/companies/"+foreign+"/customers",cookie=cookie,expected=404)
                    for customer in customers:
                        path="/api/v1/companies/"+own+"/customers/"+customer["id"]
                        detail,_=req(path,cookie=cookie)
                        statement,_=req(path+"/statement",cookie=cookie)
                        account,_=req(path+"/account",cookie=cookie)
                        self.assertEqual(detail["id"],customer["id"])
                        self.assertEqual(account["account"],statement)
                        self.assertEqual(statement["customer"]["id"],customer["id"])
                        if role=="rep":
                            self.assertEqual(statement["customer"]["rep"],me["account_id"])
                        running=0
                        for entry in statement["entries"]:
                            self.assertGreaterEqual(entry["debit"],0)
                            self.assertGreaterEqual(entry["credit"],0)
                            running+=entry["debit"]-entry["credit"]
                            self.assertEqual(running,entry["balance"])
                        self.assertEqual(running,statement["balance"])
                        self.assertEqual(statement["balance"],9500 if role!="other_owner" else 0)
                        self.assertEqual(len(account["orders"]),1 if statement["balance"] else 0)
                        req("/api/v1/companies/"+foreign+"/customers/"+customer["id"]+"/account",cookie=cookie,expected=404)
                        req(path+"/receipts",{},cookie=cookie,expected=404)
                    if role=="rep":
                        with runtime.workspace.transaction(own) as db:
                            hidden=pg.one(db,"SELECT id FROM customers WHERE company=%s AND rep IS NULL",own)["id"]
                        req("/api/v1/companies/"+own+"/customers/"+hidden+"/account",cookie=cookie,expected=404)

                    for action in ("live-summary","mobile/custody-context"):
                        path="/api/v1/companies/"+own+"/"+action
                        actual,_=req(path,cookie=cookie)
                        self.assertEqual(actual,self.expected_operational(dsn,own,me["account_id"],role,action))
                        req("/api/v1/companies/"+foreign+"/"+action,cookie=cookie,expected=404)
                        req(path,{},cookie=cookie,expected=404)
                    finance_path="/api/v1/companies/"+own+"/finance-receivables"
                    if role=="rep":
                        req(finance_path,cookie=cookie,expected=403)
                    else:
                        finance,_=req(finance_path,cookie=cookie)
                        self.check_finance_read(finance,role)
                        from madar import finance_workspace
                        with closing(pg.connect(dsn,SCHEMA)) as fixture,pg.read(fixture):
                            expected=finance_workspace.workspace(fixture,own,{"id":me["account_id"]},
                                "owner" if role=="other_owner" else role,postgres=True)
                        # Equal totals and complete representative rows; equal-due row ordering is not a contract.
                        self.assertEqual({k:v for k,v in finance.items() if k!="reps"},
                                         {k:v for k,v in expected.items() if k!="reps"})
                        self.assertEqual(sorted(finance["reps"],key=lambda r:r["rep"] or ""),
                                         sorted(expected["reps"],key=lambda r:r["rep"] or ""))
                    req("/api/v1/companies/"+foreign+"/finance-receivables",cookie=cookie,expected=404)
                    req(finance_path,{},cookie=cookie,expected=404)
                    returns,_=req("/api/v1/companies/"+own+"/mobile/returns-context",cookie=cookie)
                    self.check_return_read(returns,me,role,own,customers)
                    req("/api/v1/companies/"+foreign+"/mobile/returns-context",cookie=cookie,expected=404)
                    for record in returns["returns"]:
                        req("/api/v1/companies/"+own+"/returns/"+record["id"]+"/approve",{},cookie=cookie,expected=404)
                    again,_=req("/api/v1/companies/"+own+"/mobile/returns-context",cookie=cookie)
                    self.assertEqual(again,returns)
                    req("/api/v1/companies/"+own+"/orders",{},cookie=cookie,expected=404)
                    req("/api/v1/logout",{},cookie=cookie)
                    req("/api/v1/me",cookie=cookie,expected=401)
            finally:
                server.shutdown()
                worker.join()
                server.server_close()

            self.verify_asgi_bootstrap(runtime, credentials, primary, other)
            # Revoked access is rechecked on the next request even with an existing session.
            from madar import master_access
            token=runtime.login({"email":ACCOUNTS["rep"],"password":credentials["rep"]})
            rep_id=runtime.user(token)["id"]
            office_token=runtime.login({"email":ACCOUNTS["accountant"],"password":credentials["accountant"]})
            accountant_id=runtime.user(office_token)["id"]
            with closing(pg.connect(dsn,SCHEMA)) as db,pg.write(db):
                owner_id=pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='owner'",primary)["user_id"]
                from madar import postgres_write, postgres_transactions
                customer=pg.one(db,"SELECT id FROM customers WHERE company=%s AND rep=%s",primary,rep_id)["id"]
                postgres_transactions.receipt_operation(db,primary,rep_id,"rep",customer,{"amount":3000})
                handover=postgres_write._request_handover(db,primary,rep_id,1200)
                postgres_write._review_handover(db,primary,accountant_id,handover["id"],"approved")
            rep_custody=runtime.read(token,"/api/v1/companies/"+primary+"/mobile/custody-context")
            self.assertEqual(rep_custody,self.expected_operational(dsn,primary,rep_id,"rep","mobile/custody-context"))
            self.assertEqual(rep_custody["balances"][0]["custody"],1800)
            self.assertEqual(rep_custody["handovers"][0]["status"],"approved")
            self.assertIsNone(rep_custody["cash"])
            self.assertTrue(rep_custody["positions"])
            self.assertTrue(rep_custody["transfers"])
            office_custody=runtime.read(office_token,"/api/v1/companies/"+primary+"/mobile/custody-context")
            self.assertEqual(office_custody,self.expected_operational(dsn,primary,accountant_id,"accountant","mobile/custody-context"))
            self.assertEqual(office_custody["cash"],1200)
            self.verify_operational_commands(base,configs,bindings["company_labels"],credentials,
                                             context,client_context,primary,other,dsn)
            with closing(pg.connect(dsn,SCHEMA)) as db,pg.write(db):
                version=pg.one(db,"SELECT COALESCE(MAX(version),0)+1 AS n FROM access_releases WHERE company=%s",primary)["n"]
                config=master_access.defaults()
                config["profiles"]["returns-restricted"]={"name":"Customers only","base":"rep","write":[],"read":["customers"]}
                config["assignments"][rep_id]="returns-restricted"
                config["profiles"]["finance-restricted"]={"name":"Customers only","base":"accountant","write":[],"read":["customers"]}
                config["assignments"][accountant_id]="finance-restricted"
                db.execute("INSERT INTO access_releases(company,version,config,actor) VALUES (%s,%s,%s,%s)",
                           (primary,version,json.dumps(config),owner_id))
            try:
                with self.assertRaises(core.Problem) as denied:
                    runtime.read(token,"/api/v1/companies/"+primary+"/mobile/returns-context")
                self.assertEqual(denied.exception.status,403)
                with self.assertRaises(core.Problem) as denied:
                    runtime.read(office_token,"/api/v1/companies/"+primary+"/finance-receivables")
                self.assertEqual(denied.exception.status,403)
                for restricted_token in (token,office_token):
                    for action in ("live-summary","mobile/custody-context"):
                        with self.assertRaises(core.Problem) as denied:
                            runtime.read(restricted_token,"/api/v1/companies/"+primary+"/"+action)
                        self.assertEqual(denied.exception.status,403)
            finally:
                runtime.logout(token)
                runtime.logout(office_token)


    def verify_operational_commands(self,base,configs,labels,credentials,context,client_context,primary,other,operator_dsn):
        """A real scoped writer behind TLS, disabled by default; never owner credentials."""
        from uuid import uuid4
        from madar import master_access
        args=(base,configs["auth"],configs["workspace"],labels,configs["returns"],configs["finance"],configs["operational"])
        with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_COMMANDS":""}):
            with self.assertRaises(ValueError):
                Runtime(*args,command_config=configs["commands"])
        with patch.dict(os.environ,{"MADAR_PHONE_PREVIEW_COMMANDS":"synthetic-operational-write-only"}):
            with self.assertRaises(ValueError):
                Runtime(*args)
            with self.assertRaises(ValueError):
                Runtime(*args,command_config=configs["sales"])
            runtime=Runtime(*args,command_config=configs["commands"])
        server=make_local_tls_server(runtime,context)
        worker=Thread(target=server.serve_forever,daemon=True)
        worker.start()
        cookies={}
        try:
            def request(path,role=None,data=None,key=None,expected=200):
                headers={}
                if role: headers["Cookie"]=cookies[role]
                if data is not None: headers["Content-Type"]="application/json"
                if key is not None: headers["Idempotency-Key"]=key
                with closing(HTTPSConnection("localhost",server.server_port,context=client_context,timeout=10)) as conn:
                    conn.request("GET" if data is None else "POST",path,
                                 None if data is None else json.dumps(data),headers)
                    response=conn.getresponse()
                    body=json.loads(response.read())
                    self.assertEqual(response.status,expected,body.get("error") if isinstance(body,dict) else "")
                    return body,response.getheader("Set-Cookie","")
            for role in ("rep","accountant","other_owner"):
                _,header=request("/api/v1/login",data={"email":ACCOUNTS[role],"password":credentials[role]})
                cookies[role]=header.split(";",1)[0]
            prefix="/api/v1/companies/"+primary
            def get(action,role="rep",expected=200):
                return request(prefix+action,role,expected=expected)[0]
            def post(action,role,data,key=None,expected=200):
                return request(prefix+action,role,data,key or str(uuid4()),expected)[0]
            def replay(action,role,data,key=None):
                key=key or str(uuid4())
                first=post(action,role,data,key)
                self.assertEqual(first,post(action,role,data,key))
                return first
            ctx=get("/mobile/business-context")
            self.assertEqual(set(ctx["operations"]),{"order","collection"})
            self.assertEqual(ctx["planned_visits"],[])
            get("/mobile/business-context","other_owner",404)
            request("/api/v1/companies/"+other+"/mobile/business-context","rep",expected=404)
            customer=ctx["customers"][0]["id"]
            product=ctx["products"][0]
            rep=ctx["account_id"]
            statement="/customers/"+customer+"/statement"
            initial_due=get(statement)["balance"]
            initial_rep=get("/mobile/custody-context")
            initial_office=get("/mobile/custody-context","accountant")
            self.assertEqual(set(initial_rep["actions"]),{"stock_return","stock_receive","cash_request"})
            self.assertEqual(initial_rep["issue_products"],[])
            self.assertEqual(set(initial_office["actions"]),{"stock_return","stock_issue","stock_approve","stock_reject","stock_recover","cash_approve","cash_reject"})
            self.assertIn(product["id"],{item["id"] for item in initial_office["issue_products"]})
            def position(data):
                return next(x["stock"] for x in data["positions"] if x["product"]==product["id"] and x["rep"]==rep)
            def balance(data):
                return next(x["custody"] for x in data["balances"] if x["rep"]==rep)
            transfer=replay("/stock-transfers","accountant",{"rep":rep,"product":product["id"],"qty":1,"direction":"issue"})["id"]
            route="/stock-transfers/"+transfer
            post(route+"/approve","rep",{},expected=403)
            replay(route+"/approve","accountant",{})
            replay(route+"/receive","rep",{"qty":1})
            self.assertEqual(position(get("/mobile/custody-context")),position(initial_rep)+1)
            command="/mobile/business-command"
            sale_key=str(uuid4())
            sale={"operation_id":sale_key,"account_id":rep,"kind":"order","data":{"customer":customer,
                  "stock_source":rep,"lines":[{"product":product["id"],"qty":1,"expected_unit_price":product["price"]}]}}
            request(prefix+command,"rep",sale,expected=400)
            post(command,"rep",{**sale,"account_id":str(uuid4())},sale_key,expected=403)
            post(command,"rep",{**sale,"kind":"visit"},sale_key,expected=403)
            self.assertEqual(replay(command,"rep",sale,sale_key)["status"],"accepted")
            ack=replay(command,"rep",sale,sale_key)
            self.assertEqual(ack["operation_id"],sale_key)
            self.assertEqual(get(statement)["balance"],initial_due+product["price"])
            self.assertEqual(position(get("/mobile/custody-context")),position(initial_rep))
            receipt_key=str(uuid4())
            receipt={"operation_id":receipt_key,"account_id":rep,"kind":"collection","data":{"customer":customer,"amount":500}}
            self.assertEqual(replay(command,"rep",receipt,receipt_key)["status"],"accepted")
            post(command,"rep",{**receipt,"data":{"customer":customer,"amount":501}},receipt_key,expected=409)
            self.assertEqual(get(statement)["balance"],initial_due+product["price"]-500)
            returns=get("/mobile/returns-context")
            self.assertTrue(returns["can_request"])
            self.assertFalse(returns["can_review"])
            self.assertEqual(returns["locations"],[])
            invoice=next(x for x in returns["invoices"] if x["id"]==ack["result_id"])
            line=invoice["returnable"][0]["id"]
            returned=replay("/orders/"+line+"/returns","rep",{"qty":1})
            self.assertEqual(returned["amount"],product["price"])
            route="/returns/"+returned["id"]
            post(route+"/approve","rep",{},expected=403)
            review=get("/mobile/returns-context","accountant")
            self.assertTrue(review["can_review"])
            self.assertIn(rep,[x["id"] for x in review["locations"]])
            replay(route+"/approve","accountant",{})
            replay(route+"/receive","accountant",{"sellable_qty":1,"stock_destination":rep})
            self.assertEqual(get(statement)["balance"],initial_due-500)
            self.assertEqual(position(get("/mobile/custody-context")),position(initial_rep)+1)
            handover=replay("/handovers","rep",{"amount":500})["id"]
            route="/handovers/"+handover
            post(route+"/approve","rep",{},expected=403)
            replay(route+"/approve","accountant",{})
            self.assertEqual(balance(get("/mobile/custody-context")),balance(initial_rep))
            self.assertEqual(get("/mobile/custody-context","accountant")["cash"],initial_office["cash"]+500)
            post("/handovers","other_owner",{"amount":1},expected=404)
            post("/expenses","rep",{},expected=404)
            # Real ASGI command transport must preserve the same UUID and deny ambiguous headers.
            async def asgi_command(cookie,body,headers,expected,path=prefix+command):
                authority="localhost:65432"
                app=PhoneASGI(runtime,authority)
                raw=json.dumps(body).encode()
                messages=[{"type":"http.request","body":raw,"more_body":False}]
                replies=[]
                async def receive(): return messages.pop(0)
                async def send(message): replies.append(message)
                await app({"type":"http","scheme":"https","method":"POST","path":path,"raw_path":path.encode(),"query_string":b"",
                           "headers":[(b"host",authority.encode()),(b"cookie",cookie.encode()),
                                      (b"content-type",b"application/json"),(b"content-length",str(len(raw)).encode())]+headers},receive,send)
                self.assertEqual(replies[0]["status"],expected,replies[1]["body"])
                return json.loads(replies[1]["body"])
            key_header=[(b"idempotency-key",receipt_key.encode())]
            self.assertEqual(asyncio.run(asgi_command(cookies["rep"],receipt,key_header,200))["operation_id"],receipt_key)
            asyncio.run(asgi_command(cookies["rep"],receipt,key_header+key_header,400))
            asyncio.run(asgi_command(cookies["rep"],receipt,[],400))
            asyncio.run(asgi_command(cookies["rep"],receipt,key_header,404,path="/api/v1/companies/"+other+command))
            self.assertEqual(get(statement)["balance"],initial_due-500)
            # Change the actual company profile while the token remains valid.
            with closing(pg.connect(operator_dsn,SCHEMA)) as db,pg.write(db):
                old=pg.one(db,"SELECT config FROM access_releases WHERE company=%s ORDER BY version DESC LIMIT 1",primary)
                previous=master_access.defaults() if old is None else (json.loads(old["config"]) if isinstance(old["config"],str) else old["config"])
                owner=pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='owner'",primary)["user_id"]
                version=pg.one(db,"SELECT COALESCE(MAX(version),0)+1 AS n FROM access_releases WHERE company=%s",primary)["n"]
                limited=master_access.defaults()
                limited["profiles"]["rep-no-command"]={"name":"Read only","base":"rep","write":[],"read":["customers"]}
                limited["assignments"][rep]="rep-no-command"
                db.execute("INSERT INTO access_releases(company,version,config,actor) VALUES (%s,%s,%s,%s)",(primary,version,json.dumps(limited),owner))
            try:
                post(command,"rep",receipt,receipt_key,expected=403)
                denied_key=str(uuid4())
                denied_receipt={**receipt,"operation_id":denied_key}
                post(command,"rep",denied_receipt,denied_key,expected=403)
                asyncio.run(asgi_command(cookies["rep"],receipt,key_header,403))
                get("/mobile/custody-context","rep",403)
            finally:
                with closing(pg.connect(operator_dsn,SCHEMA)) as db,pg.write(db):
                    db.execute("INSERT INTO access_releases(company,version,config,actor) VALUES (%s,%s,%s,%s)",(primary,version+1,json.dumps(previous),owner))
            self.assertEqual(get(statement)["balance"],initial_due-500)
            self.assertEqual(balance(get("/mobile/custody-context")),balance(initial_rep))
            # Warehouse overlay on the same real accountant token: tenant-only
            # function, no direct privileges, commands rechecked inside writer.
            with closing(pg.connect(operator_dsn,SCHEMA)) as db,pg.write(db):
                warehouse_id=pg.one(db,"SELECT user_id FROM members WHERE company=%s AND role='accountant'",primary)["user_id"]
                warehouse_version=pg.one(db,"SELECT COALESCE(MAX(version),0)+1 AS n FROM access_releases WHERE company=%s",primary)["n"]
                warehouse=master_access.defaults()
                warehouse["profiles"]["store"]={"name":"Warehouse","base":"accountant","read":["warehouse"],"write":["inventory"]}
                warehouse["assignments"][warehouse_id]="store"
                db.execute("INSERT INTO access_releases(company,version,config,actor) VALUES (%s,%s,%s,%s)",(primary,warehouse_version,json.dumps(warehouse),owner))
            def warehouse_page(section,role="accountant",expected=200,extra=""):
                return get("/mobile/warehouse?section="+section+extra,role,expected)
            try:
                member=next(c for c in request("/api/v1/me","accountant")[0]["companies"] if c["id"]==primary)
                self.assertEqual(("accountant","warehouse"),(member["role"],member["workspace"]))
                self.assertEqual("warehouse",next(c for c in request("/api/v1/mobile/status","accountant")[0]["companies"] if c["id"]==primary)["workspace"])
                page=warehouse_page("stock")
                self.assertEqual({"stock_issue","stock_approve","stock_reject"},set(page["actions"]))
                self.assertTrue(page["items"]);self.assertTrue(all(set(x)=={"id","name","stock","reserved","available"} for x in page["items"]))
                self.assertTrue(all(set(x)=={"id","email"} for x in warehouse_page("reps")["items"]))
                warehouse_page("transfers")
                # The new SECURITY DEFINER projection must fail closed even if
                # invoked directly from the company's reader connection.
                for foreign_company,foreign_actor in ((other,warehouse_id),(primary,rep)):
                    with self.assertRaises(pg.DatabaseError):
                        with runtime.operational.transaction(primary) as db:
                            db.execute("SELECT * FROM phone_preview_warehouse_page(%s,%s,'stock',1,'')",(foreign_company,foreign_actor)).fetchall()
                async def asgi_warehouse(query,path=prefix+"/mobile/warehouse",expected=200):
                    authority="localhost:65432";app=PhoneASGI(runtime,authority);replies=[]
                    async def receive():return {"type":"http.request","body":b"","more_body":False}
                    async def send(message):replies.append(message)
                    await app({"type":"http","scheme":"https","method":"GET","path":path,"raw_path":path.encode(),
                        "query_string":query,"headers":[(b"host",authority.encode()),(b"cookie",cookies["accountant"].encode())]},receive,send)
                    self.assertEqual(expected,replies[0]["status"],replies[1]["body"])
                    return json.loads(replies[1]["body"])
                self.assertEqual(page,asyncio.run(asgi_warehouse(b"section=stock")))
                asyncio.run(asgi_warehouse(b"section=stock&page=1&page=2",expected=400))
                asyncio.run(asgi_warehouse(b"section=stock",path=prefix+"/mobile/custody-context",expected=400))
                warehouse_page("stock","rep",403)
                warehouse_page("finance",expected=400)
                warehouse_page("stock",expected=400,extra="&page=1&page=2")
                request("/api/v1/companies/"+other+"/mobile/warehouse","accountant",expected=404)
                get("/mobile/custody-context","accountant",403)
                get("/finance-receivables","accountant",403)
                product_row=next(x for x in page["items"] if x["available"]>0)
                warehouse_key=str(uuid4()); issue={"rep":rep,"product":product_row["id"],"qty":1,"direction":"issue"}
                created=post("/stock-transfers","accountant",issue,warehouse_key)
                self.assertEqual(created,post("/stock-transfers","accountant",issue,warehouse_key))
                post("/stock-transfers/"+created["id"]+"/reject","accountant",{})
                post("/handovers","accountant",{"amount":1},expected=403)
                with closing(pg.connect(operator_dsn,SCHEMA)) as db,pg.write(db):
                    warehouse["profiles"]["store"]["write"]=[]
                    db.execute("INSERT INTO access_releases(company,version,config,actor) VALUES (%s,%s,%s,%s)",(primary,warehouse_version+1,json.dumps(warehouse),owner))
                self.assertEqual([],warehouse_page("stock")["actions"])
                post("/stock-transfers","accountant",issue,warehouse_key,expected=403)
            finally:
                with closing(pg.connect(operator_dsn,SCHEMA)) as db,pg.write(db):
                    db.execute("INSERT INTO access_releases(company,version,config,actor) VALUES (%s,%s,%s,%s)",(primary,warehouse_version+2,json.dumps(previous),owner))
            request("/api/v1/logout","rep",{})
            post(command,"rep",receipt,receipt_key,expected=401)
            asyncio.run(asgi_command(cookies["rep"],receipt,key_header,401))
            cookies.pop("rep")
        finally:
            for role in cookies:
                request("/api/v1/logout",role,{})
            server.shutdown()
            worker.join()
            server.server_close()

    def expected_operational(self,dsn,company,actor,role,action):
        from madar import operational_queries as q, treasury, notifications, postgres_stock_custody
        from madar.postgres_http import StagingRuntime
        role='owner' if role=='other_owner' else role
        rep=actor if role=='rep' else None
        with closing(pg.connect(dsn,SCHEMA)) as db,pg.read(db):
            actual_role,access=postgres_live_http.access(db,company,{'id':actor})
            self.assertEqual(role,actual_role)
            if action=='live-summary':
                records=StagingRuntime.order_documents(db,company,rep,role,access)[:10]
                return {'orders':[{k:o[k] for k in ('id','number','customer_name','total','state','channel','acquisition_source')} for o in records],
                    'inventory':pg.rows(db,q.REP_INVENTORY,company,rep) if rep else pg.rows(db,q.MAIN_INVENTORY,company),
                    'notifications_unread':notifications.unread_count(db,company,{'id':actor},role,postgres=True)}
            cash=treasury.workspace(db,company,{'id':actor},role,postgres=True)
            return {'company':company,'account_id':actor,'role':role,'limit':100,'stock_available':True,
                    'positions':pg.rows(db,q.POSITIONS,company,rep,rep),'transfers':postgres_stock_custody.staff_transfers(db,company,rep),
                    'balances':cash['balances'][:100],'handovers':cash['handovers'][:100],'cash':cash.get('cash')}

    def check_finance_read(self,result,role):
        primary=role!="other_owner"
        self.assertEqual((result["due"],result["credit"],result["due_count"]),(19000,0,2) if primary else (0,0,0))
        self.assertEqual(sum(result["ageing"].values()),result["due"])
        self.assertEqual(sum(result["followups"].values()),result["due_count"])
        self.assertEqual(result["followups"]["future"],1 if primary else 0)
        self.assertEqual(result["followups"]["unscheduled"],1 if primary else 0)
        self.assertEqual(sum(r["due"] for r in result["reps"]),result["due"])
        self.assertEqual({r["email"] for r in result["reps"]},{None,ACCOUNTS["rep"]} if primary else set())

    def check_return_read(self,result,me,role,company,customers):
        actual_role="owner" if role=="other_owner" else role
        self.assertEqual((company,me["account_id"],actual_role,100),
                         (result["company"],result["account_id"],result["role"],result["limit"]))
        self.assertIs(result["can_request"],False)
        self.assertIs(result["can_review"],False)
        self.assertEqual(result["locations"],[])
        expected=set() if role=="other_owner" else {c["name"] for c in customers}
        self.assertEqual({i["customer_name"] for i in result["invoices"]},expected)
        self.assertEqual({r["customer"] for r in result["returns"]},expected)
        self.assertEqual(len(result["returns"]),len(expected))
        self.assertEqual(len(result["invoices"]),len(expected))
        for i in result["invoices"]:
            self.assertEqual(len(i["returnable"]),1)
            self.assertEqual(i["returnable"][0]["remaining"],1)
        for r in result["returns"]:
            self.assertEqual((r["qty"],r["amount"],r["status"],r["sellable_qty"]), (1,4750,"pending",None))

    def verify_asgi_bootstrap(self, runtime, credentials, primary, other):
        authority="localhost:65432"
        app=PhoneASGI(runtime,authority)
        async def request(path,body=None,cookie=None,expected=200,extra=(),scheme="https",method=None,host=authority):
            raw=json.dumps(body).encode() if body is not None else b""
            headers=[(b"host",host.encode())]
            if cookie:
                headers.append((b"cookie",cookie.encode()))
            if body is not None:
                headers.extend([(b"content-type",b"application/json"),
                                (b"content-length",str(len(raw)).encode())])
            messages=[{"type":"http.request","body":raw,"more_body":False}]
            replies=[]
            async def receive(): return messages.pop(0)
            async def send(msg): replies.append(msg)
            await app({"type":"http","scheme":scheme,"method":method or ("POST" if body is not None else "GET"),
                       "path":path,"raw_path":path.encode(),"query_string":b"","headers":headers+list(extra)},receive,send)
            self.assertEqual(replies[0]["status"],expected,replies[1]["body"])
            return json.loads(replies[1]["body"]),dict(replies[0]["headers"]).get(b"set-cookie",b"").decode()
        async def run():
            await request("/healthz")
            await request("/healthz",scheme="http",expected=400)
            await request("/healthz",host="foreign.example",expected=400)
            await request("/healthz",extra=[(b"host",authority.encode())],expected=400)
            await request("/api/v1/me",expected=401)
            await request("/api/v1/login",{"email":ACCOUNTS["owner"],"password":credentials["owner"]},
                          extra=[(b"origin",b"https://foreign.example")],expected=403)
            await request("/api/v1/login",{"email":"x","password":"x"*9000},expected=400)
            await request("/api/v1/me",method="PUT",expected=405)
            for role in ("owner","accountant","rep","other_owner"):
                _,header=await request("/api/v1/login",{"email":ACCOUNTS[role],"password":credentials[role]})
                self.assertIn("Secure",header)
                self.assertIn("HttpOnly",header)
                cookie=header.split(";",1)[0]
                me,_=await request("/api/v1/me",cookie=cookie)
                own,foreign=(other,primary) if role=="other_owner" else (primary,other)
                self.assertEqual([c["id"] for c in me["companies"]],[own])
                customers,_=await request("/api/v1/companies/"+own+"/customers",cookie=cookie)
                self.assertEqual(len(customers),1 if role in ("rep","other_owner") else 2)
                await request("/api/v1/companies/"+foreign+"/customers",cookie=cookie,expected=404)
                for customer in customers:
                    path="/api/v1/companies/"+own+"/customers/"+customer["id"]
                    statement,_=await request(path+"/statement",cookie=cookie)
                    account,_=await request(path+"/account",cookie=cookie)
                    self.assertEqual(account["account"],statement)
                    self.assertEqual(statement["customer"]["id"],customer["id"])
                    if role=="rep":
                        self.assertEqual(statement["customer"]["rep"],me["account_id"])
                    running=0
                    for entry in statement["entries"]:
                        self.assertGreaterEqual(entry["debit"],0)
                        self.assertGreaterEqual(entry["credit"],0)
                        running+=entry["debit"]-entry["credit"]
                        self.assertEqual(running,entry["balance"])
                    self.assertEqual(running,statement["balance"])
                    self.assertEqual(statement["balance"],9500 if role!="other_owner" else 0)
                    await request("/api/v1/companies/"+foreign+"/customers/"+customer["id"]+"/statement",cookie=cookie,expected=404)
                    await request(path+"/receipts",{},cookie=cookie,expected=404)
                if role=="rep":
                    with runtime.workspace.transaction(own) as db:
                        hidden=pg.one(db,"SELECT id FROM customers WHERE company=%s AND rep IS NULL",own)["id"]
                    await request("/api/v1/companies/"+own+"/customers/"+hidden+"/statement",cookie=cookie,expected=404)

                for action in ("live-summary","mobile/custody-context"):
                    actual,_=await request("/api/v1/companies/"+own+"/"+action,cookie=cookie)
                    self.assertIsInstance(actual["orders" if action=="live-summary" else "balances"],list)
                    if role=="rep" and action=="mobile/custody-context":
                        self.assertIsNone(actual["cash"])
                    await request("/api/v1/companies/"+foreign+"/"+action,cookie=cookie,expected=404)
                    await request("/api/v1/companies/"+own+"/"+action,{},cookie=cookie,expected=404)

                finance_path="/api/v1/companies/"+own+"/finance-receivables"
                if role=="rep":
                    await request(finance_path,cookie=cookie,expected=403)
                else:
                    finance,_=await request(finance_path,cookie=cookie)
                    self.check_finance_read(finance,role)
                await request("/api/v1/companies/"+foreign+"/finance-receivables",cookie=cookie,expected=404)
                await request(finance_path,{},cookie=cookie,expected=404)
                returns,_=await request("/api/v1/companies/"+own+"/mobile/returns-context",cookie=cookie)
                self.check_return_read(returns,me,role,own,customers)
                await request("/api/v1/companies/"+foreign+"/mobile/returns-context",cookie=cookie,expected=404)
                for record in returns["returns"]:
                    await request("/api/v1/companies/"+own+"/orders/"+record["order_id"]+"/returns",{"qty":1},cookie=cookie,expected=404)
                again,_=await request("/api/v1/companies/"+own+"/mobile/returns-context",cookie=cookie)
                self.assertEqual(again,returns)
                await request("/api/v1/companies/"+own+"/orders",{},cookie=cookie,expected=404)
                await request("/api/v1/logout",{},cookie=cookie)
                await request("/api/v1/me",cookie=cookie,expected=401)
        asyncio.run(run())
