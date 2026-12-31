"""Generate a fresh *synthetic-only* MADAR phone preview snapshot.
No network provider, external snapshot, real customer input or public HTTP.
The snapshot is temporary and contains password hashes, never plaintext secrets.
A separate provisioner must import it into an explicitly isolated PostgreSQL DB.
"""
from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
from threading import Thread
from uuid import uuid4

from madar import core, current_snapshot, operations
from madar.server import make_server

ACCOUNTS = {
    "owner": "owner@madar.example.test",
    "accountant": "accountant@madar.example.test",
    "rep": "rep@madar.example.test",
    "other_owner": "other-owner@madar.example.test",
}
MASTER = "internal-master@madar.example.test"

def new_credentials():
    return {role: secrets.token_urlsafe(32) for role in ACCOUNTS}

def validate_credentials(credentials):
    if (not isinstance(credentials, dict) or set(credentials) != set(ACCOUNTS)
            or any(not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", value)
                   for value in credentials.values())
            or len(set(credentials.values())) != len(ACCOUNTS)):
        raise ValueError("Distinct generated preview credentials required for exactly four synthetic accounts.")

def request(server, path, *, data=None, cookie=None, command=False, expected=200):
    headers = {}
    if cookie:
        headers["Cookie"] = cookie
    if data is not None:
        headers["Content-Type"] = "application/json"
    if command:
        headers["Idempotency-Key"] = str(uuid4())
    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=15)) as connection:
        connection.request("GET" if data is None else "POST", "/api/v1" + path,
                           None if data is None else json.dumps(data), headers)
        response = connection.getresponse()
        body = json.loads(response.read())
        if response.status != expected:
            # No response bodies, credentials, cookies or database contents in logs.
            raise RuntimeError("Synthetic preview setup request failed: HTTP " + str(response.status))
        return body, response.getheader("Set-Cookie", "").split(";")[0]

def login(server, email, password):
    return request(server, "/login", data={"email": email, "password": password})[1]

@contextmanager
def seed_snapshot(credentials):
    """Yield a newly generated local snapshot; remove it on success or failure."""
    validate_credentials(credentials)
    if os.environ.get("MADAR_ENV") != "test" or os.environ.get("MADAR_DATABASE_ENGINE", "sqlite") != "sqlite":
        raise ValueError("Synthetic seed generation must run in the isolated local test runtime.")
    with TemporaryDirectory(prefix="madar-phone-seed-") as root:
        db_path = Path(root) / "seed.sqlite3"
        snapshot = Path(root) / "snapshot.sqlite3"
        core.initialize(db_path)
        master_password = secrets.token_urlsafe(32)
        with closing(core.connect(db_path)) as db, core.write(db):
            core.new_user(db, {"email": MASTER, "password": master_password}, master=True)
        server = make_server(db_path, 0)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            master = login(server, MASTER, master_password)
            def company(role, name):
                body, _ = request(server, "/master/companies", cookie=master,
                                  data={"name": name, "email": ACCOUNTS[role],
                                        "password": credentials[role], "approval": False})
                return "/companies/" + body["id"], login(server, ACCOUNTS[role], credentials[role])
            primary, owner = company("owner", "شركة مدار التجريبية")
            other, other_owner = company("other_owner", "شركة اختبار العزل")
            for role in ("accountant", "rep"):
                member, _ = request(server, primary + "/members", cookie=owner,
                                    data={"role": role, "email": ACCOUNTS[role], "password": credentials[role]})
                if role == "rep":
                    rep_id = member["id"]
            rep = login(server, ACCOUNTS["rep"], credentials["rep"])
            accountant = login(server, ACCOUNTS["accountant"], credentials["accountant"])
            customer, _ = request(server, primary + "/customers", cookie=owner,
                                  data={"name": "عميل تجريبي - المندوب", "rep": rep_id})
            office_customer, _ = request(server, primary + "/customers", cookie=owner, data={"name": "عميل تجريبي - الإدارة"})
            product, _ = request(server, primary + "/products", cookie=owner,
                                 data={"name": "صنف تجريبي", "price": 4750, "stock": 20})
            request(server, other + "/customers", cookie=other_owner, data={"name":"عميل اختبار العزل"})
            request(server, other + "/products", cookie=other_owner,
                    data={"name":"صنف اختبار العزل", "price": 1000, "stock": 5})
            # Actual unified invoices and pending return requests, never raw ledger rows.
            for target,token in ((customer,rep),(office_customer,owner)):
                order, _ = request(server, primary + "/sales-documents/orders", cookie=token, command=True,
                                   data={"customer":target["id"],"lines":[{"product":product["id"],"qty":2,"expected_unit_price":4750}]})
                if order["status"] != "invoiced" or order["total"]!=9500:
                    raise RuntimeError("Synthetic posted invoice missing.")
                returned,_=request(server,primary+"/orders/"+order["lines"][0]["id"]+"/returns",cookie=token,
                                   command=True,data={"qty":1})
                if returned["status"]!="pending" or returned["amount"]!=4750:
                    raise RuntimeError("Synthetic pending return missing.")
            transfer,_=request(server,primary+"/stock-transfers",cookie=accountant,command=True,
                               data={"rep":rep_id,"product":product["id"],"qty":3,"direction":"issue"})
            request(server,primary+"/stock-transfers/"+transfer["id"]+"/approve",cookie=accountant,command=True,data={})
            request(server,primary+"/stock-transfers/"+transfer["id"]+"/receive",cookie=rep,command=True,data={"qty":3})
            from datetime import datetime,timedelta
            from madar import reports
            next_day=(datetime.now(reports.CAIRO).date()+timedelta(days=1)).isoformat()
            request(server,primary+"/followups",cookie=owner,command=True,data={
                "customer":customer["id"],"date":next_day,"reason":"collection","note":"متابعة اختبارية"})
            for role, token in (("owner", owner), ("rep", rep), ("accountant", accountant)):
                me, _ = request(server, "/me", cookie=token)
                if me["email"] != ACCOUNTS[role]:
                    raise RuntimeError("Synthetic account identity mismatch.")
                request(server, other, cookie=token, expected=404)
            request(server, primary, cookie=other_owner, expected=404)
        finally:
            server.shutdown()
            worker.join()
            server.server_close()
        # No master credential is returned; remove every session from the snapshot.
        operations.snapshot(db_path, snapshot, restore=True)
        report = current_snapshot.preflight(snapshot)
        if report["excluded_sessions"] != 0:
            raise RuntimeError("Synthetic snapshot retained sessions.")
        yield snapshot
