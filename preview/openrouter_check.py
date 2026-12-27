"""Free model advice only; never execute model output or pass product/customer data."""
import json
import os
import urllib.request
import urllib.error
from pathlib import Path
from decimal import Decimal, InvalidOperation

out = Path("preview-evidence")
out.mkdir(exist_ok=True)
report = {"requested_model":"openrouter/free","status":"blocked","cost":None,"calls":0}
try:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        report["reason"]="missing_secret"
    else:
        prompt = "For a synthetic isolated business application preview, choose the highest priority among AUTH, TENANT, SALE_RECEIPT, BROWSER. Reply with just one of these identifiers. No product source or customer data is provided."
        req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions",
            data=json.dumps({"model":"openrouter/free","messages":[{"role":"user","content":prompt}],
                             "provider":{"data_collection":"deny"},"temperature":0,"max_tokens":16}).encode(),
            headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"})
        report["calls"]=1
        with urllib.request.urlopen(req,timeout=45) as response:
            result=json.load(response)
        value=result.get("usage",{}).get("cost")
        if value is None or isinstance(value,bool) or Decimal(str(value)) != 0:
            report["reason"]="zero_cost_not_confirmed"
        else:
            report.update(status="success",cost=0,model=result.get("model","unreported"))
            choice=(result["choices"][0]["message"].get("content") or "").strip().upper()
            report["priority"]=choice if choice in ("AUTH","TENANT","SALE_RECEIPT","BROWSER") else "unrecognized"
except urllib.error.HTTPError as e:
    report["reason"]="HTTP_"+str(e.code)
except (OSError, ValueError, KeyError, TypeError, InvalidOperation):
    report["reason"]="unavailable_or_invalid_response"
(out/"openrouter.json").write_text(json.dumps(report,indent=2)+"\n")
print("OPENROUTER_PREVIEW_ADVICE",json.dumps(report))
