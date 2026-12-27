#!/usr/bin/env python3
"""Bounded cloud repair runner; model never receives logs, secrets or unrestricted source."""
import ast
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path.cwd()
TASK = ROOT / "docs/cloud-pilot/REPAIR-TASK.json"
OUT = ROOT / "repair-evidence"
TARGET = re.compile(r"test_[A-Za-z0-9_]+(?:\.[A-Za-z_][A-Za-z0-9_]*){0,2}\Z")
FILE = re.compile(r"madar/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.py\Z")
SENSITIVE = re.compile(r"(?i)(-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-(?:or-v1-|proj-)?|gh[pousr]_)[A-Za-z0-9_-]{20,}|(?:secret|password|api[_-]?key|token)\s*[:=]\s*['\x22][^'\x22\r\n]{16,}['\x22]|postgres(?:ql)?://[^/\s]+:[^@\s]+@|AKIA[A-Z0-9]{16})")
FORBIDDEN_NAME = re.compile(r"(?i)(credential|secret|migration|config|settings|private_key|production|fixture|backup|snapshot)")
FORBIDDEN_ADD = re.compile(r"(?i)(\b(?:eval|exec|compile|__import__|breakpoint)\s*\(|\b(?:os\.system|subprocess\.|socket\.|urllib\.|requests\.|os\.environ|os\.getenv|open\s*\(|import\s+(?:os|subprocess|socket|urllib|requests))|https?://|-----BEGIN)")
DNA_PATH = ROOT / "docs/cloud-pilot/ENGINEERING-DNA.json"
DNA_SHA256 = "35a69688cdd5a6b69faf69da7bdadffaad61212a105f1abfff757d831946a2cb"
GUIDANCE = """Reviewed MADAR guidance derived from Superpowers (systematic debugging, TDD,
verification-before-completion), Supabase Postgres best practices and UI/UX Pro Max.
Reproduce first. Fix cause, not symptoms; smallest change only. Preserve tenant scope,
RBAC, permissions, financial and inventory invariants, idempotency, existing routes and
the approved unified role-aware operating workspace. Keep Campaign Management and Daily Close excluded.
Never weaken tests or security, introduce external dependencies, execute shell,
read secrets or real data, or alter production settings. Return exactly a JSON object
with old and new strings. old is a unique exact contiguous excerpt from the provided
source; new is the replacement. If insufficient evidence return {"old":"","new":""}."""

def fail(msg):
    raise ValueError(msg)

def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()

def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()

def write(name, value):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n")

SOURCE_REVIEW_AREAS = {"backend", "database", "web", "android", "tests", "ci", "deployment"}

def source_review_context(t):
    review = t.get("source_review")
    if not isinstance(review, dict) or set(review) != {"base_sha", "control_commit", "report_sha256", "areas"}:
        fail("source-first review receipt required")
    if review["base_sha"] != t["base_sha"]:
        fail("source review must cover exact repair base")
    if not isinstance(review["control_commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", review["control_commit"]):
        fail("source review control decision commit required")
    if not isinstance(review["report_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", review["report_sha256"]):
        fail("source review report digest required")
    areas = review["areas"]
    if not isinstance(areas, list) or any(not isinstance(x, str) for x in areas) or len(areas) != len(SOURCE_REVIEW_AREAS) or set(areas) != SOURCE_REVIEW_AREAS:
        fail("source review coverage incomplete")
    return review

def dna_context(t):
    raw = DNA_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DNA_SHA256:
        fail("Engineering DNA pin mismatch")
    dna = json.loads(raw)
    domains = t.get("domains")
    cause = t.get("root_cause")
    if (not isinstance(domains, list) or not domains or
            any(not isinstance(d, str) or d not in dna["domains"] for d in domains) or
            len(domains) != len(set(domains))):
        fail("approved DNA domains required")
    if not isinstance(cause, str) or not 1 <= len(cause.strip()) <= 600 or SENSITIVE.search(cause):
        fail("bounded root cause evidence required")
    ids = list(dict.fromkeys(dna["core"] + ["tenant"] + [
        skill for domain in domains for skill in dna["domains"][domain]]))
    receipt = {"dna_sha256": DNA_SHA256, "skills": ids, "domains": domains,
               "root_cause_sha256": sha(cause), "evidence_run_id": t["evidence_run_id"],
               "base_sha": t["base_sha"], "source_sha256": t["source_sha256"],
               "source_review": source_review_context(t)}
    if "director_proposal" in t:
        receipt["director_proposal_sha256"] = sha(json.dumps(t["director_proposal"], sort_keys=True, ensure_ascii=True))
    guidance = "\n".join(dna["rules"][skill] for skill in ids)
    return receipt, guidance

def verify_before(t, before):
    receipt, _ = dna_context(t)
    if (before.get("status") != "failed" or before.get("target") != t["target"] or
            before.get("decision_id") != t["decision_id"] or before.get("dna") != receipt or
            not isinstance(before.get("tests"), int) or before["tests"] < 1 or
            not (before.get("failures", 0) + before.get("errors", 0)) or
            before.get("skips") != 0 or before.get("exit") == 0):
        fail("no matching reproduced failure under pinned Engineering DNA")
    return receipt

def load_task(t=None):
    if t is None:
        t = json.loads(TASK.read_text(), object_pairs_hook=strict_object)
    required = {"decision_id", "base_sha", "target", "file", "start", "end", "expected_behavior", "source_sha256", "evidence_run_id", "domains", "root_cause", "source_review"}
    if not required <= set(t) or set(t) - required - {"director_proposal"}:
        fail("invalid decision fields")
    if not re.fullmatch(r"MADAR-[A-Za-z0-9-]{1,60}", t["decision_id"]):
        fail("invalid decision id")
    if not re.fullmatch(r"[0-9a-f]{40}", t["base_sha"]) or git("rev-parse", "HEAD^") != t["base_sha"]:
        fail("decision base must be exact parent of trigger commit")
    if not isinstance(t["evidence_run_id"], int) or t["evidence_run_id"] < 1:
        fail("missing evidence run")
    if not TARGET.fullmatch(t["target"]) or not FILE.fullmatch(t["file"]) or FORBIDDEN_NAME.search(t["file"]):
        fail("target or source path outside bounded scope")
    test = ROOT / "tests" / (t["target"].split(".")[0] + ".py")
    path = ROOT / t["file"]
    for p in (test, path):
        if p.is_symlink() or not p.is_file():
            fail("untracked or missing input")
        git("ls-files", "--error-unmatch", str(p.relative_to(ROOT)))
        if not p.resolve().is_relative_to(ROOT.resolve()):
            fail("unsafe path")
    if not isinstance(t["start"], int) or not isinstance(t["end"], int) or not 1 <= t["start"] <= t["end"] or t["end"] - t["start"] >= 150:
        fail("invalid bounded source excerpt")
    if not isinstance(t["expected_behavior"], str) or not 1 <= len(t["expected_behavior"]) <= 600 or SENSITIVE.search(t["expected_behavior"]):
        fail("invalid behavior expectation")
    text = path.read_bytes().decode()
    if len(text) > 400_000 or sha(text) != t["source_sha256"]:
        fail("source does not match approved hash")
    lines = text.splitlines(keepends=True)
    if t["end"] > len(lines):
        fail("excerpt range outside file")
    excerpt = "".join(lines[t["start"]-1:t["end"]])
    if not excerpt.strip() or len(excerpt) > 12_000 or SENSITIVE.search(excerpt):
        fail("excerpt refused by safety or size gate")
    dna_context(t)
    return t, path, text, excerpt

def run_target(t):
    try:
        p = subprocess.run([sys.executable, "-m", "unittest", "-v", t["target"]],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=600,
                           env={**{k:v for k,v in os.environ.items() if k not in {"OPENROUTER_API_KEY","GITHUB_TOKEN","GH_TOKEN"}},"PYTHONDONTWRITEBYTECODE":"1"})
    except subprocess.TimeoutExpired:
        return {"status":"blocked","reason":"target_timeout","exit":124,"tests":0}
    s = p.stdout
    ran = re.findall(r"^Ran (\d+) tests? in ", s, re.M)
    failures = len(re.findall(r"^FAIL: ",s,re.M))
    errors = len(re.findall(r"^ERROR: ",s,re.M))
    skipped = re.findall(r"skipped=(\d+)",s)
    skips = int(skipped[-1]) if skipped else 0
    n = int(ran[-1]) if ran else 0
    ok = p.returncode == 0 and n > 0 and not (failures or errors or skips) and bool(re.search(r"^OK\s*$",s,re.M))
    # Infrastructure/import errors and missing tests are not product-repair inputs.
    invalid = bool(re.search(r"(?m)^(?:[A-Za-z_][A-Za-z0-9_]*\.)*(?:ModuleNotFoundError|ImportError|ConnectionError|OperationalError|TimeoutError):",s))
    status = "passed" if ok else "failed" if n and failures+errors and not skips and not invalid else "blocked"
    kinds = sorted(set(re.findall(r"(?m)^((?:[A-Za-z_][A-Za-z0-9_]*\.)*(?:[A-Za-z_][A-Za-z0-9_]*?(?:Error|Exception)|Error|Exception)):",s)))[:12]
    result = {"status":status,"exit":p.returncode,"tests":n,"failures":failures,"errors":errors,"skips":skips,"exception_types":kinds}
    if "decision_id" in t:
        result["matched_regression"] = ("AssertionError: " + t["decision_id"]) in s.splitlines()
    return result

def output(name, value):
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p,"a") as f:
            f.write(f"{name}={value}\n")

def reproduce():
    t,_,_,_ = load_task()
    result = run_target(t)
    write("before.json",{"decision_id":t["decision_id"],"target":t["target"],"dna":dna_context(t)[0],**result})
    print("Reproduction:", result["status"], "tests:", result["tests"])
    output("repair_needed","true" if result["status"]=="failed" else "false")
    if result["status"] == "blocked":
        fail("reproduction blocked; no model call")

class ProposalRejected(ValueError):
    """Only constant, safe reason codes are ever returned to logs or models."""


def reject(reason):
    raise ProposalRejected(reason)


def proposal_valid(t, text, excerpt, p):
    if not isinstance(p,dict) or set(p)!={"old","new"} or not all(isinstance(v,str) for v in p.values()):
        reject("invalid_response_shape")
    old,new = p["old"],p["new"]
    if not old.strip() or not new.strip() or old==new:
        reject("empty_or_unchanged_replacement")
    if old not in excerpt or text.count(old)!=1:
        reject("replacement_not_unique_in_excerpt")
    if len(old)>7000 or len(new)>7000 or old.count("\n")>45 or new.count("\n")>45:
        reject("patch_budget_exceeded")
    if SENSITIVE.search(new) or FORBIDDEN_ADD.search(new):
        reject("unsafe_replacement")
    updated=text.replace(old,new,1)
    try:
        ast.parse(updated)
    except SyntaxError:
        reject("invalid_python_syntax")
    return updated


def strict_object(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:
            reject("duplicate_json_key")
        obj[key]=value
    return obj


def parse_response(res):
    try:
        content=res["choices"][0]["message"]["content"]
        if not isinstance(content,str) or len(content)>32000:
            reject("invalid_response_content")
        content=content.strip()
        # Accept a single complete JSON code fence, never arbitrary extracted fragments.
        fence=re.fullmatch(r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", content, re.S|re.I)
        if fence:
            content=fence.group(1)
        return json.loads(content, object_pairs_hook=strict_object)
    except ProposalRejected:
        raise
    except (KeyError, IndexError, TypeError, ValueError):
        reject("invalid_json_response")


OPENROUTER_BASE = "https://openrouter.ai/api/v1"
MAX_RATE_WAIT = 90
MODEL_HTTP_CALLS = 0

def free_quota(key):
    """Return only coarse quota status to avoid publishing account data."""
    try:
        req = urllib.request.Request(OPENROUTER_BASE+"/key",headers={"Authorization":"Bearer "+key})
        with urllib.request.urlopen(req,timeout=15) as response:
            row=json.load(response)["data"]["free_model_daily_requests"]
        remaining=row["remaining"]
        if type(remaining) is int:
            return "exhausted" if remaining <= 0 else "available"
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return "unknown"

def free_fallback_models():
    """Use only catalog-confirmed free text models; no paid fallback."""
    try:
        with urllib.request.urlopen(OPENROUTER_BASE+"/models",timeout=15) as response:
            rows=json.load(response)["data"]
        ids=[]
        for row in rows:
            mid=row.get("id","")
            pricing=row.get("pricing",{})
            arch=row.get("architecture",{})
            if (not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,160}:free",mid)
                or "text" not in arch.get("input_modalities",[])
                or "text" not in arch.get("output_modalities",[])
                or type(row.get("context_length")) is not int or row["context_length"] < 12000
                or not isinstance(pricing,dict)
                or not all(str(pricing.get(k)) in ("0","0.0") for k in ("prompt","completion"))
                or any(str(v) not in ("0","0.0") for v in pricing.values())):
                continue
            ids.append(mid)
        ids.sort(key=lambda mid: (not any(x in mid.lower() for x in ("qwen","deepseek","coder","devstral","poolside")),mid))
        return list(dict.fromkeys(ids))[:3]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []

def rate_wait(error):
    """Use only allowlisted structured fields; never log raw error bodies."""
    headers = error.headers or {}
    retry=headers.get("Retry-After","")
    reset=headers.get("X-RateLimit-Reset","")
    try:
        meta=json.loads(error.read(16384)).get("error",{}).get("metadata",{})
        source=meta.get("limit_source","")
    except (OSError, ValueError, TypeError, AttributeError):
        source=""
    if source not in {"openrouter_new_account","openrouter_guardrail_rate_limit"}:
        source="unclassified"
    if str(headers.get("X-Should-Retry","")).lower()=="false":
        return source,None
    delays=[20]
    if isinstance(retry,str) and retry.isdigit() and len(retry)<=10:
        delays.append(int(retry))
    if isinstance(reset,str) and reset.isdigit() and len(reset)<=16:
        stamp=int(reset)
        if stamp>10**11:
            delays.append(max(0,int(stamp/1000-time.time())+1))
    return source,max(delays)

def request_model(key, prompt, dna_guidance, previous_reason=None):
    global MODEL_HTTP_CALLS
    user_prompt=prompt
    if previous_reason:
        user_prompt += "\nPrevious proposal rejected: " + previous_reason + ". Return a corrected, exact JSON replacement; do not repeat the rejected format."
    quota=free_quota(key)
    print("OpenRouter free daily quota:",quota)
    if quota=="exhausted":
        fail("OpenRouter free daily quota exhausted; defer until reset")
    payload={"model":"openrouter/free","messages":[{"role":"system","content":GUIDANCE+"\nMandatory MADAR Engineering DNA:\n"+dna_guidance},{"role":"user","content":user_prompt}],"max_tokens":2200,"temperature":0,"provider":{"data_collection":"deny","max_price":{"prompt":0,"completion":0,"request":0}}}
    for transport in range(2):
        req=urllib.request.Request(OPENROUTER_BASE+"/chat/completions",data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        try:
            MODEL_HTTP_CALLS+=1
            with urllib.request.urlopen(req,timeout=90) as response:
                res=json.load(response)
            break
        except urllib.error.HTTPError as e:
            if e.code!=429:
                fail("OpenRouter HTTP "+str(e.code))
            source,wait=rate_wait(e)
            quota=free_quota(key)
            print("OpenRouter 429: quota="+quota+" source="+source+" retry_seconds="+str(wait))
            if quota=="exhausted":
                fail("OpenRouter free daily quota exhausted; defer until reset")
            if transport or wait is None or wait>MAX_RATE_WAIT:
                fail("OpenRouter HTTP 429; deferred; no paid fallback")
            models=free_fallback_models()
            if models:
                payload.pop("model",None)
                payload["models"]=models
                print("OpenRouter retry: catalog-verified free models:",len(models))
            else:
                print("OpenRouter retry: free router only")
            time.sleep(wait)
        except (OSError, ValueError):
            fail("OpenRouter connection/response failure")
    if not isinstance(res, dict):
        fail("OpenRouter invalid response")
    cost=res.get("usage",{}).get("cost") if isinstance(res.get("usage"),dict) else None
    try:
        free=cost is not None and not isinstance(cost,bool) and float(cost)==0
    except (TypeError, ValueError):
        free=False
    if not free:
        fail("zero cost not confirmed")
    model=res.get("model","unknown")
    if not isinstance(model,str) or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,160}",model):
        model="unreported"
    return res,model


def publish_proposal(t, text, updated, proposed, receipt):
    write("proposal.json",{"decision_id":t["decision_id"],"file":t["file"],"before_sha256":sha(text),"after_sha256":sha(updated),"replacement":proposed,"dna":receipt})


def propose():
    global MODEL_HTTP_CALLS
    MODEL_HTTP_CALLS=0
    t,_,text,excerpt=load_task()
    before=json.loads((OUT/"before.json").read_text())
    receipt = verify_before(t, before)
    _, dna_guidance = dna_context(t)
    attempts=[]
    # A director-reviewed patch is an explicit task input, not a bypass:
    # it goes through the identical scope/hash/reproduction/full-regression gates.
    if "director_proposal" in t:
        proposed=t["director_proposal"]
        try:
            updated=proposal_valid(t,text,excerpt,proposed)
        except ProposalRejected as e:
            write("attempts.json",[{"source":"director","status":"rejected","reason":str(e)}])
            fail("director proposal rejected: "+str(e))
        write("model.json",{"model":"director-reviewed","cost":0,"calls":0,"source":"director"})
        write("attempts.json",[{"source":"director","status":"accepted_for_validation"}])
        publish_proposal(t,text,updated,proposed,receipt)
        print("Director proposal prepared; external model calls: 0")
        return

    key=os.environ.get("OPENROUTER_API_KEY")
    if not key:
        write("attempts.json",[{"source":"openrouter","status":"blocked","reason":"missing_secret"}])
        fail("missing OpenRouter secret")
    prompt=json.dumps({"target":t["target"],"failure":{k:before[k] for k in ("tests","failures","errors","exception_types")},"expected_behavior":t["expected_behavior"],"root_cause":t["root_cause"],"file":t["file"],"source_excerpt":excerpt},ensure_ascii=True)
    reason=None
    for attempt in range(1,3):
        # Transport handles only bounded 429 recovery. Never retry billing/unknown cost or unsafe content.
        try:
            res,model=request_model(key,prompt,dna_guidance,reason)
        except ValueError as e:
            attempts.append({"attempt":attempt,"source":"openrouter","status":"blocked","reason":str(e)})
            write("model.json",{"model":"unconfirmed","cost":None,"calls":attempt,"http_calls":MODEL_HTTP_CALLS,"source":"openrouter"})
            write("attempts.json",attempts)
            raise
        write("model.json",{"model":model,"cost":0,"calls":attempt,"http_calls":MODEL_HTTP_CALLS,"source":"openrouter"})
        try:
            proposed=parse_response(res)
            updated=proposal_valid(t,text,excerpt,proposed)
        except ProposalRejected as e:
            reason=str(e)
            attempts.append({"attempt":attempt,"source":"openrouter","model":model,"cost":0,"status":"rejected","reason":reason})
            write("attempts.json",attempts)
            print("Proposal rejected:",reason)
            if reason=="unsafe_replacement":
                fail("unsafe model replacement; no source modified")
            continue
        attempts.append({"attempt":attempt,"source":"openrouter","model":model,"cost":0,"status":"accepted_for_validation"})
        write("attempts.json",attempts)
        publish_proposal(t,text,updated,proposed,receipt)
        print("Bounded proposal prepared; actual model:",model,"cost: 0")
        return
    fail("model patch rejected after two attempts; director review required: "+str(reason))


def apply():
    t,path,text,excerpt=load_task()
    p=json.loads((OUT/"proposal.json").read_text())
    receipt = verify_before(t, json.loads((OUT/"before.json").read_text()))
    if p.get("dna") != receipt:
        fail("proposal DNA receipt mismatch")
    if p.get("file")!=t["file"] or p.get("decision_id")!=t["decision_id"] or p.get("before_sha256")!=sha(text):
        fail("proposal identity mismatch")
    if "director_proposal" in t and t["director_proposal"] != p["replacement"]:
        fail("replacement does not match approved director proposal")
    updated=proposal_valid(t,text,excerpt,p["replacement"])
    if sha(updated)!=p.get("after_sha256"):
        fail("replacement hash mismatch")
    path.write_bytes(updated.encode())
    if git("diff","--name-only")!=t["file"]:
        fail("unexpected tracked diff")
    print("Exact bounded patch applied")

def verify_integrity():
    t=json.loads(TASK.read_text())
    p=json.loads((OUT/"proposal.json").read_text())
    receipt = verify_before(t, json.loads((OUT/"before.json").read_text()))
    if p.get("dna") != receipt:
        fail("proposal DNA receipt mismatch")
    if git("diff","--name-only")!=t["file"] or sha((ROOT/t["file"]).read_bytes().decode())!=p["after_sha256"]:
        fail("tested worktree changed outside approved patch")

def verify_target():
    verify_integrity()
    t=json.loads(TASK.read_text())
    before=json.loads((OUT/"before.json").read_text())
    p=json.loads((OUT/"proposal.json").read_text())
    if sha((ROOT/t["file"]).read_bytes().decode())!=p["after_sha256"]:
        fail("tested source does not match patch")
    after=run_target(t)
    write("after.json",{"decision_id":t["decision_id"],"target":t["target"],"tested_sha256":p["after_sha256"],"dna":p["dna"],**after})
    if after["status"]!="passed" or after["tests"]<before["tests"]:
        fail("target failed or test count reduced; no candidate publication")
    print("Target passed with non-reduced test count:",after["tests"])

if __name__=="__main__":
    try:
        {"reproduce":reproduce,"propose":propose,"apply":apply,"verify":verify_target,"integrity":verify_integrity}[sys.argv[1]]()
    except (ValueError, OSError, KeyError, SyntaxError, subprocess.CalledProcessError) as e:
        # Do not print model text, logs or credentials in failures.
        print("Repair blocked:", str(e) if type(e) is ValueError else type(e).__name__,file=sys.stderr)
        sys.exit(1)
