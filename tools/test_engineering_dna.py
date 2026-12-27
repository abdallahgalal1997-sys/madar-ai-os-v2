"""Offline contract tests; no database, model, or acceptance run."""
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import cloud_bounded_repair as runner

class EngineeringDNA(unittest.TestCase):
    def setUp(self):
        self.task = dict(domains=["postgres", "finance"], root_cause="Confirmed scope mismatch at service boundary", evidence_run_id=1, base_sha="a"*40, source_sha256="b"*64, target="test_scope.Case.test_scope", decision_id="MADAR-DNA-TEST", source_review=dict(base_sha="a"*40, control_commit="f"*40, report_sha256="e"*64, areas=sorted(runner.SOURCE_REVIEW_AREAS)))

    def test_profile(self):
        receipt, guidance = runner.dna_context(self.task)
        self.assertEqual(receipt["skills"], ["owner-contract", "debug", "tdd", "verify", "tenant"])
        self.assertIn("ledger", guidance)
        self.assertIn("pooled", guidance)
        receipt, guidance = runner.dna_context(dict(self.task, domains=["ux"]))
        self.assertIn("ux", receipt["skills"])
        self.assertIn("RTL/LTR", guidance)

    def test_bad_domains_and_cause(self):
        for fields in ({"domains":[]}, {"domains":["unknown"]}, {"domains":["ux","ux"]}, {"root_cause":""}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                runner.dna_context(dict(self.task, **fields))

    def test_tampered_contract(self):
        with tempfile.TemporaryDirectory() as d:
            bad = pathlib.Path(d)/"dna.json"
            bad.write_text("{}")
            with patch.object(runner, "DNA_PATH", bad), self.assertRaisesRegex(ValueError, "pin mismatch"):
                runner.dna_context(self.task)

    def test_receipt_and_real_failure_required(self):
        receipt, _ = runner.dna_context(self.task)
        before = dict(status="failed", target=self.task["target"], decision_id=self.task["decision_id"], tests=1, failures=1, errors=0, skips=0, exit=1, dna=receipt)
        self.assertEqual(runner.verify_before(self.task,before), receipt)
        for fields in ({"status":"passed"},{"dna":{}},{"target":"other"},{"skips":1},{"tests":0},{"exit":0},{"failures":0}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                runner.verify_before(self.task, dict(before, **fields))

    def test_source_review_is_required_and_current(self):
        for fields in ({"base_sha":"c"*40}, {"areas":["backend"]}, {"report_sha256":"bad"}, {"control_commit":"bad"}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                runner.dna_context(dict(self.task, source_review=dict(self.task["source_review"], **fields)))
        with self.assertRaises(ValueError):
            runner.dna_context(dict(self.task, source_review=None))

    def test_receipt_binds_root_cause_and_source(self):
        first, _ = runner.dna_context(self.task)
        for fields in ({"root_cause":"Another cause"},{"source_sha256":"c"*64},{"base_sha":"d"*40,"source_review":dict(self.task["source_review"],base_sha="d"*40)},{"evidence_run_id":2}):
            with self.subTest(fields=fields):
                self.assertNotEqual(first, runner.dna_context(dict(self.task, **fields))[0])

class RecoveryContract(unittest.TestCase):
    def setUp(self):
        EngineeringDNA.setUp(self)
        self.text="def f():\n    return 1\n"
        self.proposal={"old":"    return 1","new":"    return 2"}
        self.task.update(file="madar/example.py", expected_behavior="Return 2")
        self.before=dict(status="failed", target=self.task["target"], decision_id=self.task["decision_id"], tests=1, failures=1, errors=0, skips=0, exit=1, exception_types=["AssertionError"], dna=runner.dna_context(self.task)[0])
    def model_response(self, content):
        return {"choices":[{"message":{"content":content}}]}, "synthetic:free"
    def run_propose(self, side_effect, director=False):
        from contextlib import ExitStack
        task=dict(self.task)
        if director:
            task["director_proposal"]=self.proposal
        before=dict(self.before, dna=runner.dna_context(task)[0])
        with tempfile.TemporaryDirectory() as td, ExitStack() as stack:
            out=pathlib.Path(td)
            (out/"before.json").write_text(json.dumps(before))
            stack.enter_context(patch.object(runner,"OUT",out))
            stack.enter_context(patch.object(runner,"load_task",return_value=(task,None,self.text,self.text)))
            stack.enter_context(patch.dict(runner.os.environ,{"OPENROUTER_API_KEY":"synthetic"}))
            call=stack.enter_context(patch.object(runner,"request_model",side_effect=side_effect))
            failure=None
            try:
                runner.propose()
            except ValueError as exc:
                failure=str(exc)
            results={p.name:json.loads(p.read_text()) for p in out.glob("*.json")}
            return failure,call.call_args_list,results
    def test_retry_corrects_invalid_json(self):
        error,calls,files=self.run_propose([self.model_response("not JSON"),self.model_response(json.dumps(self.proposal))])
        self.assertIsNone(error)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[1].args[-1],"invalid_json_response")
        self.assertEqual(files["attempts.json"][0]["reason"],"invalid_json_response")
        self.assertEqual(files["model.json"]["calls"],2)
        self.assertIn("proposal.json",files)
    def test_retry_exhaustion_no_candidate(self):
        error,calls,files=self.run_propose([self.model_response("{}")]*2)
        self.assertIn("after two attempts",error)
        self.assertEqual(len(calls),2)
        self.assertNotIn("proposal.json",files)
    def test_billing_or_infrastructure_stops_without_retry(self):
        for reason in ("zero cost not confirmed","OpenRouter HTTP 429","OpenRouter connection/response failure"):
            with self.subTest(reason=reason):
                error,calls,files=self.run_propose([ValueError(reason)])
                self.assertEqual(error,reason)
                self.assertEqual(len(calls),1)
                self.assertEqual(files["attempts.json"][0]["status"],"blocked")
                self.assertNotIn("proposal.json",files)
    def test_unsafe_patch_not_retried(self):
        unsafe=dict(self.proposal,new="    return open('private')")
        error,calls,files=self.run_propose([self.model_response(json.dumps(unsafe))])
        self.assertIn("unsafe",error)
        self.assertEqual(len(calls),1)
        self.assertNotIn("proposal.json",files)
    def test_director_uses_same_gate_without_model_call(self):
        error,calls,files=self.run_propose([],director=True)
        self.assertIsNone(error)
        self.assertEqual(len(calls),0)
        self.assertEqual(files["model.json"]["calls"],0)
        self.assertIn("director_proposal_sha256",files["proposal.json"]["dna"])
        self.proposal["old"]="not present"
        error,calls,files=self.run_propose([],director=True)
        self.assertIn("replacement_not_unique",error)
        self.assertEqual(len(calls),0)
        self.assertNotIn("proposal.json",files)
    def test_qualified_exception_names_and_environment_block(self):
        from subprocess import CompletedProcess
        for kind,status in (("psycopg.Error","failed"),("psycopg.OperationalError","blocked"),("ModuleNotFoundError","blocked")):
            synthetic=f"ERROR: case\n{kind}: SYNTHETIC_DETAIL\nRan 1 test in 0.01s\nFAILED (errors=1)\n"
            with self.subTest(kind=kind),patch.object(runner.subprocess,"run",return_value=CompletedProcess([],1,synthetic)):
                result=runner.run_target(self.task)
                self.assertEqual(result["status"],status)
                self.assertIn(kind,result["exception_types"])
                self.assertNotIn("SYNTHETIC_DETAIL",json.dumps(result))
    def test_json_fence_and_duplicate_key_handling(self):
        fence=chr(96)*3
        self.assertEqual(runner.parse_response(self.model_response(fence+"json\n"+json.dumps(self.proposal)+"\n"+fence)[0]),self.proposal)
        with self.assertRaisesRegex(ValueError,"duplicate_json_key"):
            runner.parse_response(self.model_response('{"old":"a","old":"b","new":"c"}')[0])


class OpenRouterRecovery(unittest.TestCase):
    def test_daily_exhaustion_never_calls_inference(self):
        with patch.object(runner,"free_quota",return_value="exhausted"), patch.object(runner.urllib.request,"urlopen") as call:
            with self.assertRaisesRegex(ValueError,"daily quota exhausted"):
                runner.request_model("synthetic","p","d")
            call.assert_not_called()

    def test_rate_retry_uses_free_only_and_waits(self):
        import io
        def response(value):
            return io.BytesIO(json.dumps(value).encode())
        error=runner.urllib.error.HTTPError("https://openrouter.ai/api/v1/chat/completions",429,"rate",
            {"Retry-After":"30"},response({"error":{"metadata":{"limit_source":"not_trusted","secret":"DO_NOT_LOG"}}}))
        ok={"usage":{"cost":0},"model":"example/coder:free"}
        with patch.object(runner,"free_quota",return_value="available"), patch.object(runner,"free_fallback_models",return_value=["example/coder:free"]), patch.object(runner.time,"sleep") as sleep, patch.object(runner.urllib.request,"urlopen",side_effect=[error,response(ok)]) as call:
            self.assertEqual(runner.request_model("synthetic","p","d"),(ok,"example/coder:free"))
            sleep.assert_called_once_with(30)
            self.assertEqual(call.call_count,2)
            first,second=[json.loads(c.args[0].data) for c in call.call_args_list]
            self.assertEqual(first["model"],"openrouter/free")
            self.assertEqual(second["models"],["example/coder:free"])
            self.assertEqual(second["provider"]["data_collection"],"deny")
            self.assertEqual(second["provider"]["max_price"]["prompt"],0)

    def test_long_wait_defers_without_second_inference(self):
        import io
        error=runner.urllib.error.HTTPError("https://openrouter.ai/api/v1/chat/completions",429,"rate",
            {"Retry-After":"3600"},io.BytesIO(b"{}"))
        with patch.object(runner,"free_quota",return_value="available"), patch.object(runner.time,"sleep") as sleep, patch.object(runner.urllib.request,"urlopen",side_effect=error) as call:
            with self.assertRaisesRegex(ValueError,"deferred"):
                runner.request_model("synthetic","p","d")
            self.assertEqual(call.call_count,1)
            sleep.assert_not_called()

    def test_catalog_excludes_paid_and_nontext_models(self):
        import io
        def row(mid,pricing,output=("text",)):
            return dict(id=mid,pricing=pricing,context_length=32000,architecture=dict(input_modalities=["text"],output_modalities=list(output)))
        rows=[row("example/coder:free",{"prompt":"0","completion":"0"}),row("example/paid:free",{"prompt":"0","completion":"1"}),row("example/not-free",{"prompt":"0","completion":"0"}),row("example/image:free",{"prompt":"0","completion":"0"},("image",))]
        with patch.object(runner.urllib.request,"urlopen",return_value=io.BytesIO(json.dumps({"data":rows}).encode())):
            self.assertEqual(runner.free_fallback_models(),["example/coder:free"])

    def test_paid_response_rejected_without_retry(self):
        import io
        with patch.object(runner,"free_quota",return_value="available"), patch.object(runner.urllib.request,"urlopen",return_value=io.BytesIO(b'{"usage":{"cost":0.01}}')) as call:
            with self.assertRaisesRegex(ValueError,"zero cost not confirmed"):
                runner.request_model("synthetic","p","d")
            self.assertEqual(call.call_count,1)

if __name__ == "__main__":
    unittest.main()
