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

if __name__ == "__main__":
    unittest.main()
