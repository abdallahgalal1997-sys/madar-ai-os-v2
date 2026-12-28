"""Isolated synthetic Git fixtures for the reviewed queue. No provider or database."""
import contextlib
import json
import io
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import cloud_repair_sequence as seq

r = seq.runner


class SequenceTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.enter_context(contextlib.chdir(root))
        for key, value in {"ROOT": root, "TASK": root/"queue.json", "OUT": root/"repair-evidence"}.items():
            stack.enter_context(patch.object(r, key, value))
        stack.enter_context(patch.dict(os.environ, {"PYTHONPATH": "tests:.", "GITHUB_OUTPUT": str(root/"outputs")}))
        self.external = stack.enter_context(patch.object(r, "request_model", side_effect=AssertionError("no model")))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        r.git("init", "-q")
        r.git("config", "user.name", "Fixture")
        r.git("config", "user.email", "fixture@example.test")
        Path("madar").mkdir()
        Path("tests").mkdir()
        for i in (1, 2):
            Path(f"madar/file{i}.py").write_text("value = 1\n")
            Path(f"tests/test_item{i}.py").write_text(
                f"import unittest\nfrom madar.file{i} import value\n"
                f"class Check(unittest.TestCase):\n    def test_value(self):\n"
                f"        if value != 2: self.fail('MADAR-ITEM-{i}')\n")
        r.git("add", "madar", "tests")
        r.git("commit", "-qm", "synthetic fixture")
        self.parent = r.git("rev-parse", "HEAD")
        review = dict(base_sha=self.parent, control_commit="b"*40, report_sha256="c"*64,
                      areas=sorted(r.SOURCE_REVIEW_AREAS))
        self.tasks = [dict(decision_id=f"MADAR-ITEM-{i}", target=f"test_item{i}.Check.test_value",
                           base_sha=self.parent, source_review=review, file=f"madar/file{i}.py",
                           start=1, end=1, root_cause="synthetic mismatch", expected_behavior="return two",
                           source_sha256=r.sha("value = 1\n"), domains=["backend"], evidence_run_id=1,
                           director_proposal={"old": "value = 1", "new": "value = 2"}) for i in (1, 2)]

    def commit_marker(self):
        r.TASK.write_text(json.dumps(dict(version=2, sequence_id="MADAR-FIXTURE", tasks=self.tasks)))
        r.git("add", "queue.json")
        r.git("commit", "-qm", "trigger")
        os.environ["GITHUB_SHA"] = r.git("rev-parse", "HEAD")

    def suite(self):
        cases = [{"test": t["target"], "status": "passed"} for t in self.tasks]
        cases.extend({"test": f"fixture.{i}", "status": "passed"} for i in range(712))
        return dict(source_commit=os.environ["GITHUB_SHA"], status="staging_tests_passed",
                    environment="disposable_staging", production_approved=False,
                    tests_run=714, expected_tests=714, passed=714, errors=0, failures=0,
                    expected_failures=0, unexpected_successes=0, skipped=0, cases=cases)

    def test_two_real_subprocesses_in_order_and_clean_publication_replay(self):
        self.commit_marker()
        seq.mode()
        seq.prepare()
        self.assertIn("mode=sequence\nrepair_needed=true", Path("outputs").read_text())
        seq.execute()
        result = seq.read(r.OUT / "sequence.json")
        self.assertEqual([t["decision_id"] for t in self.tasks], [s["decision_id"] for s in result["results"]])
        self.assertTrue(all(s["applied"] for s in result["results"]))
        Path("acceptance-evidence").mkdir()
        Path("acceptance-evidence/python.json").write_text(json.dumps(self.suite()))
        seq.integrity()
        shutil.copytree(r.OUT, "original")
        shutil.copytree(r.OUT, "validated/repair-evidence")
        shutil.copytree("acceptance-evidence", "validated/acceptance-evidence")
        r.git("restore", "--", "madar")
        proof = Path("validated/repair-evidence/sequence.json")
        saved = proof.read_bytes()
        proof.write_bytes(saved + b" ")
        with self.assertRaisesRegex(ValueError, "unverified_sequence"):
            seq.reconstruct()
        proof.write_bytes(saved)
        seq.reconstruct()
        self.assertEqual(r.git("diff", "--cached", "--name-only").splitlines(),
                         ["madar/file1.py", "madar/file2.py"])
        self.external.assert_not_called()

    def test_single_model_only_marker_rejected(self):
        task=dict(self.tasks[0])
        task.pop("director_proposal")
        r.TASK.write_text(json.dumps(task))
        r.git("add","queue.json")
        r.git("commit","-qm","legacy model marker")
        os.environ["GITHUB_SHA"]=r.git("rev-parse","HEAD")
        with self.assertRaisesRegex(ValueError,"external inference disabled"):
            seq.mode()
        self.external.assert_not_called()

    def test_duplicate_or_conflicting_work_refused(self):
        self.tasks[1]["file"] = self.tasks[0]["file"]
        self.commit_marker()
        with self.assertRaisesRegex(ValueError, "overlap_or_duplicate"):
            seq.plan()

    def test_failure_is_not_a_license_for_unrelated_repairs(self):
        self.tasks[0]["decision_id"] = "MADAR-WRONG"
        self.commit_marker()
        with self.assertRaisesRegex(ValueError, "unrelated_failure"):
            seq.prepare()
        self.assertFalse(r.git("diff", "--name-only"))

    def test_do_not_start_next_case_after_failed_patch(self):
        self.tasks[0]["director_proposal"]["new"] = "value = 3"
        self.commit_marker()
        seq.prepare()
        with self.assertRaisesRegex(ValueError, "target_not_green"):
            seq.execute()
        self.assertEqual(Path("madar/file2.py").read_text(), "value = 1\n")
        self.assertEqual(seq.read(r.OUT / "sequence.json")["active"], "MADAR-ITEM-1")
        self.assertFalse((r.OUT / "verified.json").exists())

    def test_stale_input_or_unexpected_staged_changes_refused(self):
        self.commit_marker()
        os.environ["GITHUB_SHA"] = self.parent
        with self.assertRaisesRegex(ValueError, "unexpected_checkout"):
            seq.mode()
        os.environ["GITHUB_SHA"] = r.git("rev-parse", "HEAD")
        Path("tests/test_item1.py").write_text("")
        with self.assertRaisesRegex(ValueError, "unexpected_tracked_diff"):
            seq.plan()
        r.git("add", "tests")
        with self.assertRaisesRegex(ValueError, "unexpected_staged_files"):
            seq.plan()

    def test_green_input_is_recorded_without_reapplying(self):
        self.commit_marker()
        with patch.object(r, "run_target", return_value=dict(status="passed", tests=1,
                          failures=0, errors=0, skips=0, exit=0)):
            seq.prepare()
        self.assertIn("repair_needed=false", Path("outputs").read_text())
        self.assertFalse(r.git("diff", "--name-only"))

    def test_strict_report_blocks_skips_missing_targets_wrong_sha_or_empty_suite(self):
        self.commit_marker()
        report = self.suite()
        for overrides in (dict(skipped=1), dict(source_commit=self.parent), dict(tests_run=0),
                          dict(production_approved=True), dict(cases=report["cases"][1:])):
            with self.subTest(fields=list(overrides)), self.assertRaises(ValueError):
                seq.check_suite(dict(report, **overrides), self.tasks)


if __name__ == "__main__":
    unittest.main()
