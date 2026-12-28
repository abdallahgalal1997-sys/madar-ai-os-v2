"""Process a bounded list of reviewed patches in the existing cloud repair workflow.

Only the trigger contains source replacements. Evidence is data, never a patch.
Each task has a distinct tracked file. Acceptance is atomic across the batch.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

import cloud_bounded_repair as runner


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=runner.strict_object)


def check_trigger():
    head = runner.git("rev-parse", "HEAD")
    require(head == os.environ["GITHUB_SHA"], "unexpected_checkout")
    marker = str(runner.TASK.relative_to(runner.ROOT))
    require(runner.git("diff", "--name-only", "HEAD^", "HEAD") == marker,
            "only_the_task_marker_can_trigger_repairs")
    return head


def mode():
    check_trigger()
    data = read(runner.TASK)
    if "tasks" in data:
        manifest()
        runner.output("mode", "sequence")
    else:
        runner.load_task()
        require("director_proposal" in data, "external_inference_disabled")
        runner.output("mode", "director")


def manifest():
    batch = read(runner.TASK)
    require(set(batch) == {"version", "sequence_id", "tasks"} and batch["version"] == 2,
            "unknown_sequence_format")
    require(re.fullmatch(r"MADAR-[A-Z0-9-]{1,60}", batch["sequence_id"]), "invalid_sequence_id")
    tasks = batch["tasks"]
    require(isinstance(tasks, list) and 1 <= len(tasks) <= 8, "invalid_queue_size")
    for key in ("file", "decision_id", "target"):
        require(len({t[key] for t in tasks}) == len(tasks), "overlap_or_duplicate")
    for t in tasks:
        require("director_proposal" in t and t["target"].count(".") == 2,
                "reviewed_single_case_required")
    return batch


def plan():
    head = check_trigger()
    check_tree({})
    batch = manifest()
    rows = []
    for t in batch["tasks"]:
        _, path, source, excerpt = runner.load_task(t)
        replacement = runner.proposal_valid(t, source, excerpt, t["director_proposal"])
        rows.append((t, path, source, replacement))
    identity = {"sequence_id": batch["sequence_id"], "trigger_sha": head,
                "marker_sha256": runner.sha(runner.TASK.read_text()),
                "calls": 0, "cost": 0, "source": "director-reviewed"}
    return identity, rows


def check_tree(expected):
    require(runner.git("rev-parse", "HEAD") == os.environ["GITHUB_SHA"], "checkout_changed")
    require(not runner.git("diff", "--cached", "--name-only"), "unexpected_staged_files")
    changed = runner.git("diff", "--name-only", "HEAD").splitlines()
    require(sorted(changed) == sorted(expected), "unexpected_tracked_diff")
    require(not runner.git("diff", "--summary", "HEAD"), "unexpected_mode_change")
    for name, digest in expected.items():
        path = runner.ROOT / name
        require(not path.is_symlink() and runner.sha(path.read_bytes().decode()) == digest,
                "source_changed_after_verification")


def red(t, result):
    runner.verify_before(t, result)
    require(result.get("matched_regression") is True and result["tests"] == 1
            and result["failures"] == 1 and result["errors"] == 0 and result["exit"] == 1,
            "unrelated_failure_or_setup_error")


def green(result):
    require(result["status"] == "passed" and result["tests"] == 1
            and result["exit"] == 0 and result["failures"] == result["errors"] == result["skips"] == 0,
            "target_not_green")


def run_case(t):
    return dict(decision_id=t["decision_id"], target=t["target"], dna=runner.dna_context(t)[0],
                **runner.run_target(t))


def prepare():
    identity, rows = plan()
    before = []
    for t, _, _, _ in rows:
        result = run_case(t)
        before.append(result)
        runner.write("baseline.json", {**identity, "cases": before})
        if result["status"] == "passed":
            green(result)
        else:
            red(t, result)
        print("Baseline", t["decision_id"], result["status"], flush=True)
    check_tree({})
    needed = any(r["status"] == "failed" for r in before)
    runner.output("repair_needed", "true" if needed else "false")
    if not needed:
        print("No changes: all approved targets already pass")


def checked_baseline(path, identity, rows):
    before = read(path)
    require(before == {**identity, "cases": before["cases"]}, "baseline_identity_mismatch")
    for row, case in zip(rows, before["cases"], strict=True):
        t = row[0]
        require((case["decision_id"], case["target"], case["dna"]) ==
                (t["decision_id"], t["target"], runner.dna_context(t)[0]), "baseline_case_mismatch")
        if case["status"] == "passed":
            green(case)
        else:
            red(t, case)
    return before["cases"]


def execute():
    identity, rows = plan()
    cases = checked_baseline(runner.OUT / "baseline.json", identity, rows)
    done, changed = [], {}
    for row, before in zip(rows, cases, strict=True):
        t, path, original, updated = row
        key = t["decision_id"]
        print("Starting", key, flush=True)
        runner.write("sequence.json", {**identity, "results": done, "active": key, "status": "checking"})
        check_tree(changed)
        require(path.read_bytes() == original.encode(), "stale_task_input")
        current = run_case(t)
        check_tree(changed)
        applied = current["status"] != "passed"
        if applied:
            red(t, before)
            red(t, current)
            path.write_bytes(updated.encode())
            changed[t["file"]] = runner.sha(updated)
            check_tree(changed)
            current = run_case(t)
        green(current)
        check_tree(changed)
        done.append({"decision_id": key, "file": t["file"], "applied": applied,
                     "tested_sha256": runner.sha(updated if applied else original), "after": current})
        runner.write("sequence.json", {**identity, "results": done, "active": None, "status": "target_passed"})
        print("Verified", key, "applied" if applied else "already green", flush=True)
    require(changed, "no_patch_applied")
    runner.write("sequence.json", {**identity, "results": done, "active": None, "status": "targets_passed"})


def check_suite(report, tasks):
    require(report["source_commit"] == os.environ["GITHUB_SHA"] and
            report["status"] == "staging_tests_passed" and report["production_approved"] is False
            and report["environment"] == "disposable_staging"
            and report["expected_tests"] == report["passed"] == report["tests_run"] >= 714
            and all(report[k] == 0 for k in ("failures", "errors", "skipped",
                                              "expected_failures", "unexpected_successes")),
            "incomplete_staging_suite")
    passed = {r["test"] for r in report["cases"] if r["status"] == "passed"}
    require(len(passed) == report["tests_run"] and all(t["target"] in passed for t in tasks),
            "missing_case_in_staging_suite")


def integrity():
    check_trigger()
    tasks = manifest()["tasks"]
    report = read(Path("acceptance-evidence/python.json"))
    check_suite(report, tasks)
    proof = read(runner.OUT / "sequence.json")
    require(proof["status"] == "targets_passed", "incomplete_sequence")
    check_tree({r["file"]: r["tested_sha256"] for r in proof["results"] if r["applied"]})
    runner.write("verified.json", {"status": "staging_passed", "trigger_sha": os.environ["GITHUB_SHA"],
                                    "passed": report["passed"], "calls": 0, "cost": 0,
                                    "sequence_sha256": runner.sha((runner.OUT / "sequence.json").read_text())})
    print("Strict staging tests passed:", report["passed"])


def reconstruct():
    # Fresh checkout in publish job: replay the immutable approved inputs only.
    identity, rows = plan()
    original = Path("original/baseline.json")
    evidence = Path("validated/repair-evidence")
    before = checked_baseline(original, identity, rows)
    require(original.read_bytes() == (evidence / "baseline.json").read_bytes(), "baseline_changed")
    report = read(Path("validated/acceptance-evidence/python.json"))
    check_suite(report, [r[0] for r in rows])
    verified = read(evidence / "verified.json")
    require(verified == {"status": "staging_passed", "trigger_sha": identity["trigger_sha"],
                         "passed": report["passed"], "calls": 0, "cost": 0,
                         "sequence_sha256": runner.sha((evidence / "sequence.json").read_text())},
            "unverified_sequence")
    proof = read(evidence / "sequence.json")
    require(proof == {**identity, "results": proof["results"], "active": None,
                      "status": "targets_passed"}, "sequence_identity_mismatch")
    updated_files = {}
    for row, old, item in zip(rows, before, proof["results"], strict=True):
        t, path, source, updated = row
        after = item["after"]
        require(item["file"] == t["file"] and item["decision_id"] == after["decision_id"] == t["decision_id"]
                and after["target"] == t["target"] and after["dna"] == old["dna"]
                and type(item["applied"]) is bool, "result_mismatch")
        green(after)
        require(item["tested_sha256"] == runner.sha(updated if item["applied"] else source),
                "unapproved_tested_bytes")
        if item["applied"]:
            red(t, old)
            updated_files[t["file"]] = updated
    require(updated_files, "no_verified_changes")
    for name, content in updated_files.items():
        (runner.ROOT / name).write_bytes(content.encode())
    check_tree({k: runner.sha(v) for k, v in updated_files.items()})
    subprocess.run(["git", "add", "--", *updated_files], check=True)
    print("Reconstructed verified files:", len(updated_files))


if __name__ == "__main__":
    try:
        {"mode": mode, "prepare": prepare, "execute": execute,
         "integrity": integrity, "reconstruct": reconstruct}[sys.argv[1]]()
    except (ValueError, TypeError, KeyError, IndexError, OSError, SyntaxError, subprocess.CalledProcessError) as exc:
        code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]{1,80}", str(exc)) else type(exc).__name__
        print("Sequence stopped:", code, file=sys.stderr)
        sys.exit(1)
