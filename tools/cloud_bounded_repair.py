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
DNA_SHA256 = "6afd919acf24455e75a32a955d7db07f3ecffc8e983a2e344d5e5f9f084aec55"
GUIDANCE = """Reviewed MADAR guidance derived from Superpowers (systematic debugging, TDD,
verification-before-completion), Supabase Postgres best practices and UI/UX Pro Max.
Reproduce first. Fix cause, not symptoms; smallest change only. Preserve tenant scope,
RBAC, permissions, financial and inventory invariants, idempotency, existing routes and
the four distinct UI experiences. Keep Campaign Management and Daily Close excluded.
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

def load_task():
    t = json.loads(TASK.read_text())
    if set(t) != {"decision_id", "base_sha", "target", "file", "start", "end", "expected_behavior", "source_sha256", "evidence_run_id", "domains", "root_cause", "source_review"}:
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
    invalid = bool(re.search(r"(?m)^(?:ModuleNotFoundError|ImportError|ConnectionError|OperationalError|TimeoutError):",s))
    status = "passed" if ok else "failed" if n and failures+errors and not skips and not invalid else "blocked"
    kinds = sorted(set(re.findall(r"(?m)^([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):",s)))[:12]
    return {"status":status,"exit":p.returncode,"tests":n,"failures":failures,"errors":errors,"skips":skips,"exception_types":kinds}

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

def proposal_valid(t, text, excerpt, p):
    if not isinstance(p,dict) or set(p)!={"old","new"} or not all(isinstance(v,str) for v in p.values()):
        fail("invalid model response shape")
    old,new = p["old"],p["new"]
    if not old.strip() or not new.strip() or old==new or old not in excerpt or text.count(old)!=1:
        fail("replacement must occur exactly once within the approved excerpt")
    if len(old)>7000 or len(new)>7000 or old.count("\n")>45 or new.count("\n")>45:
        fail("replacement exceeds small patch budget")
    if SENSITIVE.search(new) or FORBIDDEN_ADD.search(new):
        fail("unsafe replacement refused")
    updated=text.replace(old,new,1)
    ast.parse(updated)
    return updated

def propose():
    t,_,text,excerpt=load_task()
    before=json.loads((OUT/"before.json").read_text())
    receipt = verify_before(t, before)
    _, dna_guidance = dna_context(t)
    key=os.environ.get("OPENROUTER_API_KEY")
    if not key:
        fail("missing OpenRouter secret")
    # Only exact, reviewed excerpt; no raw logs, fixtures, repo-wide files, env, or test data.
    prompt=json.dumps({"target":t["target"],"failure":{k:before[k] for k in ("tests","failures","errors","exception_types")},"expected_behavior":t["expected_behavior"],"root_cause":t["root_cause"],"file":t["file"],"source_excerpt":excerpt},ensure_ascii=True)
    req=urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",data=json.dumps({"model":"openrouter/free","messages":[{"role":"system","content":GUIDANCE+"\nMandatory MADAR Engineering DNA:\n"+dna_guidance},{"role":"user","content":prompt}],"max_tokens":2200,"temperature":0,"provider":{"data_collection":"deny"}}).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=90) as response:
            res=json.load(response)
    except urllib.error.HTTPError as e:
        fail("OpenRouter HTTP "+str(e.code))
    except (OSError, ValueError):
        fail("OpenRouter connection/response failure")
    cost=res.get("usage",{}).get("cost")
    if cost is None or float(cost)!=0:
        fail("zero cost not confirmed")
    model=res.get("model","unknown")
    if not isinstance(model,str) or not re.fullmatch(r"[A-Za-z0-9_.:/-]{1,160}",model):
        model="unreported"
    write("model.json",{"model":model,"cost":0,"calls":1})
    try:
        proposed=json.loads(res["choices"][0]["message"]["content"].strip())
        updated=proposal_valid(t,text,excerpt,proposed)
    except (KeyError,IndexError,TypeError,ValueError,SyntaxError):
        fail("model patch rejected; no source modified")
    write("proposal.json",{"decision_id":t["decision_id"],"file":t["file"],"before_sha256":sha(text),"after_sha256":sha(updated),"replacement":proposed,"dna":receipt})
    print("Bounded proposal prepared; actual model:",model,"cost: 0")

def apply():
    t,path,text,excerpt=load_task()
    p=json.loads((OUT/"proposal.json").read_text())
    receipt = verify_before(t, json.loads((OUT/"before.json").read_text()))
    if p.get("dna") != receipt:
        fail("proposal DNA receipt mismatch")
    if p.get("file")!=t["file"] or p.get("decision_id")!=t["decision_id"] or p.get("before_sha256")!=sha(text):
        fail("proposal identity mismatch")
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
