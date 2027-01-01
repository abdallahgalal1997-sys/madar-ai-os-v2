"""Bounded Neon ASGI transport for the existing synthetic bootstrap dispatcher.

No database owner credentials, migrations or implicit production mode.
Optional synthetic command transport requires explicit scoped writer configuration.
"""
import asyncio
from email.message import Message
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace

from preview.phone_https import BootstrapDispatch, Runtime, WAREHOUSE, require_neon_function_acceptance

MAX_BODY = 8192
AUTH_HEADERS = {b"host", b"origin", b"cookie", b"content-type", b"content-length", b"transfer-encoding", b"idempotency-key"}

def response(status, body, cookie=None):
    raw=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode("utf-8")
    headers=[(b"content-type",b"application/json; charset=utf-8"),(b"content-length",str(len(raw)).encode()),
             (b"cache-control",b"no-store"),(b"x-content-type-options",b"nosniff")]
    if cookie is not None:
        headers.append((b"set-cookie",cookie.encode("ascii")))
    return status,headers,raw

class Request(BootstrapDispatch):
    def __init__(self, runtime, authority, method, path, headers, raw):
        self.server=SimpleNamespace(runtime=runtime,authority=authority)
        self.command,self.path,self.headers=method,path,headers
        self.rfile=BytesIO(raw)
        self.result=None

    def reply(self,status,body,cookie=None):
        self.result=response(status,body,cookie)

def start_runtime():
    address=os.environ["MADAR_PHONE_PREVIEW_RUNTIME_ADDRESS"]
    require_neon_function_acceptance(address)
    labels=json.loads(os.environ["MADAR_PHONE_PREVIEW_COMPANY_LABELS"])
    with TemporaryDirectory(prefix="madar-phone-runtime-") as folder:
        config={}
        kinds=("auth","workspace")
        if "MADAR_PHONE_PREVIEW_RETURNS_JSON" in os.environ:
            kinds+=("returns",)
        if "MADAR_PHONE_PREVIEW_FINANCE_JSON" in os.environ:
            kinds+=("finance",)
        if "MADAR_PHONE_PREVIEW_OPERATIONAL_JSON" in os.environ:
            kinds+=("operational",)
        if "MADAR_PHONE_PREVIEW_SALES_JSON" in os.environ:
            kinds+=("sales",)
        for kind in kinds:
            path=Path(folder)/(kind+".json")
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w",encoding="utf-8") as stream:
                stream.write(os.environ["MADAR_PHONE_PREVIEW_"+kind.upper()+"_JSON"])
            config[kind]=path
        return Runtime(address,config["auth"],config["workspace"],labels,config.get("returns"),config.get("finance"),config.get("operational"),config.get("sales"))

class PhoneASGI:
    def __init__(self, runtime=None, authority=None):
        if runtime is not None and (not isinstance(runtime,Runtime) or runtime.mode!="local-tls-acceptance"
                or not isinstance(authority,str) or not authority.startswith("localhost:")):
            raise ValueError("Injected runtime only permitted for local disposable tests.")
        self.runtime,self.authority=runtime,authority
        self.lock=Lock()

    def get_runtime(self):
        with self.lock:
            if self.runtime is None:
                self.runtime=start_runtime()
                self.authority=self.runtime.authority
            return self.runtime

    async def __call__(self,scope,receive,send):
        if scope["type"]=="lifespan":
            while True:
                msg=await receive()
                if msg["type"]=="lifespan.startup":
                    try:
                        await asyncio.to_thread(self.get_runtime)
                    except Exception:
                        await send({"type":"lifespan.startup.failed","message":"Synthetic preview startup refused."})
                        return
                    await send({"type":"lifespan.startup.complete"})
                elif msg["type"]=="lifespan.shutdown":
                    await send({"type":"lifespan.shutdown.complete"})
                    return
        if scope["type"]!="http":
            return
        try:
            rt=await asyncio.to_thread(self.get_runtime)
            result=await self.handle(rt,scope,receive)
        except (ValueError,TypeError,UnicodeError,TimeoutError):
            result=response(400,{"error":"invalid_request"})
        except Exception:
            result=response(503,{"error":"preview_unavailable"})
        status,headers,raw=result
        await send({"type":"http.response.start","status":status,"headers":headers})
        await send({"type":"http.response.body","body":raw})

    async def handle(self,rt,scope,receive):
        if scope.get("scheme")!="https":
            return response(400,{"error":"https_required"})
        method=scope.get("method")
        if method not in ("GET","POST"):
            return response(405,{"error":"method_not_allowed"})
        path=scope.get("path","")
        query=scope.get("query_string",b"")
        if scope.get("raw_path",path.encode("ascii"))!=path.encode("ascii"):
            return response(400,{"error":"invalid_path"})
        if query:
            if method!="GET" or not WAREHOUSE.fullmatch(path) or len(query)>2048:
                return response(400,{"error":"invalid_path"})
            path+="?"+query.decode("ascii")
        headers=Message()
        seen=set()
        for key,value in scope.get("headers",[]):
            key=key.lower()
            if key not in AUTH_HEADERS:
                continue
            if key in seen or b"\r" in value or b"\n" in value or b"\x00" in value:
                return response(400,{"error":"invalid_headers"})
            seen.add(key)
            headers[key.decode("ascii")]=value.decode("latin-1")
        if headers.get("Host")!=self.authority:
            return response(400,{"error":"invalid_host"})
        if headers.get("Origin") and headers["Origin"]!="https://"+self.authority:
            return response(403,{"error":"invalid_origin"})
        if headers.get("Transfer-Encoding"):
            return response(400,{"error":"invalid_body"})
        length=int(headers.get("Content-Length","0"))
        if length<0 or length>MAX_BODY or (method=="GET" and length):
            return response(400,{"error":"invalid_body"})
        raw=bytearray()
        while True:
            msg=await asyncio.wait_for(receive(),timeout=10)
            if msg["type"]!="http.request":
                return response(400,{"error":"invalid_body"})
            raw.extend(msg.get("body",b""))
            if len(raw)>MAX_BODY or len(raw)>length:
                return response(400,{"error":"invalid_body"})
            if not msg.get("more_body",False):
                break
        if len(raw)!=length:
            return response(400,{"error":"invalid_body"})
        req=Request(rt,self.authority,method,path,headers,bytes(raw))
        await asyncio.to_thread(req.dispatch)
        return req.result

app=PhoneASGI()
